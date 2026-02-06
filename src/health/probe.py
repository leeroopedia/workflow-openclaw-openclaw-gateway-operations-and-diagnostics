"""
Low-level gateway probing for connectivity and status.

Performs a multi-method probe against the gateway, collecting health,
status, system presence, and configuration data. This mirrors the
behavior of `probeGateway` in OpenClaw's gateway/probe.ts.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.utils.rpc import GatewayRPCClient, GatewayConnection

logger = logging.getLogger(__name__)

# Minimum probe timeout (matches OpenClaw's 250ms floor)
MIN_PROBE_TIMEOUT_MS = 250


@dataclass
class GatewayProbeResult:
    """
    Result of a comprehensive gateway probe.

    Collects responses from multiple RPC methods to build
    a full picture of gateway state.
    """

    ok: bool
    url: str
    connect_latency_ms: Optional[float] = None
    error: Optional[str] = None
    health: Optional[dict] = None
    status: Optional[dict] = None
    presence: Optional[list[dict]] = None
    config_snapshot: Optional[dict] = None
    close_code: Optional[int] = None
    close_reason: Optional[str] = None


def probe_gateway(
    host: str = "127.0.0.1",
    port: int = 18789,
    token: Optional[str] = None,
    timeout_ms: int = 5000,
) -> GatewayProbeResult:
    """
    Probe a gateway with multiple RPC methods concurrently.

    Issues health, status, system-presence, and config.get calls
    in parallel and collects the results. Used by gateway status
    commands and the doctor diagnostic flow.

    Args:
        host: Gateway hostname or IP.
        port: Gateway port.
        token: Authentication token.
        timeout_ms: Total timeout for all probes.

    Returns:
        GatewayProbeResult with data from all probe methods.

    Example:
        >>> result = probe_gateway(port=18789)
        >>> if result.ok:
        ...     print(f"Gateway healthy, latency: {result.connect_latency_ms}ms")
    """
    effective_timeout = max(timeout_ms, MIN_PROBE_TIMEOUT_MS)
    conn = GatewayConnection(
        host=host, port=port, token=token, timeout_ms=effective_timeout
    )
    url = conn.ws_url

    start = time.monotonic()

    # Run probe methods concurrently
    methods = {
        "health": ("health", None),
        "status": ("status", None),
        "presence": ("system-presence", None),
        "config": ("config.get", {}),
    }

    results: dict[str, Any] = {}
    errors: list[str] = []

    client = GatewayRPCClient(conn)

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            executor.submit(client.call, method, params): key
            for key, (method, params) in methods.items()
        }

        for future in as_completed(futures, timeout=effective_timeout / 1000):
            key = futures[future]
            try:
                resp = future.result()
                if resp.ok:
                    results[key] = resp.data
                else:
                    errors.append(f"{key}: {resp.error}")
            except Exception as exc:
                errors.append(f"{key}: {exc}")

    elapsed = (time.monotonic() - start) * 1000

    # Determine overall probe success (health is required)
    health_ok = "health" in results

    if not health_ok and not errors:
        errors.append("No health response received")

    return GatewayProbeResult(
        ok=health_ok,
        url=url,
        connect_latency_ms=elapsed if health_ok else None,
        error="; ".join(errors) if errors else None,
        health=results.get("health"),
        status=results.get("status"),
        presence=results.get("presence"),
        config_snapshot=results.get("config"),
    )


def probe_http_health(
    host: str = "127.0.0.1",
    port: int = 18789,
    timeout_ms: int = 5000,
) -> GatewayProbeResult:
    """
    Simple HTTP health probe (GET /health).

    A lightweight alternative to the full WebSocket probe,
    useful for basic liveness checks.

    Args:
        host: Gateway hostname or IP.
        port: Gateway port.
        timeout_ms: Request timeout.

    Returns:
        GatewayProbeResult with health data only.
    """
    import json
    import urllib.request
    import urllib.error

    url = f"http://{host}:{port}/health"
    start = time.monotonic()

    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_ms / 1000) as resp:
            body = resp.read().decode()
            elapsed = (time.monotonic() - start) * 1000
            health_data = json.loads(body)
            return GatewayProbeResult(
                ok=True,
                url=url,
                connect_latency_ms=elapsed,
                health=health_data,
            )
    except Exception as exc:
        elapsed = (time.monotonic() - start) * 1000
        return GatewayProbeResult(
            ok=False,
            url=url,
            connect_latency_ms=elapsed,
            error=str(exc),
        )
