"""
Gateway status resolution and multi-target discovery.

Resolves gateway targets (local loopback, configured remote, SSH tunnel)
and probes them for health and configuration. Mirrors the behavior of
`openclaw gateway status`.
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Optional

from src.health.probe import probe_gateway, GatewayProbeResult
from src.utils.platform import detect_platform

logger = logging.getLogger(__name__)

DEFAULT_GATEWAY_PORT = 18789


@dataclass
class GatewayTarget:
    """A discovered or configured gateway target."""

    id: str
    kind: str  # "explicit", "configRemote", "localLoopback"
    url: str
    active: bool = False
    probe_result: Optional[GatewayProbeResult] = None


@dataclass
class GatewayStatus:
    """
    Comprehensive gateway status report.

    Includes all discovered targets, probe results, and the
    primary reachable gateway.
    """

    targets: list[GatewayTarget] = field(default_factory=list)
    primary: Optional[GatewayTarget] = None
    multi_gateway_warning: bool = False

    @property
    def is_reachable(self) -> bool:
        return self.primary is not None and self.primary.active

    @property
    def reachable_count(self) -> int:
        return sum(1 for t in self.targets if t.active)


def get_gateway_status(
    host: Optional[str] = None,
    port: int = DEFAULT_GATEWAY_PORT,
    token: Optional[str] = None,
    config_path: Optional[str] = None,
    timeout_ms: int = 5000,
) -> GatewayStatus:
    """
    Discover and probe gateway targets.

    Checks local loopback, configured remotes, and explicit URLs,
    probing each for health and status. Reports multi-gateway
    situations.

    Args:
        host: Explicit gateway host (skips discovery if set).
        port: Gateway port.
        token: Authentication token.
        config_path: Path to openclaw.json for remote config.
        timeout_ms: Probe timeout per target.

    Returns:
        GatewayStatus with all targets and probe results.

    Example:
        >>> status = get_gateway_status()
        >>> if status.is_reachable:
        ...     print(f"Gateway at {status.primary.url}")
        ... else:
        ...     print("No gateway reachable")
    """
    targets: list[GatewayTarget] = []

    if host:
        # Explicit target only
        targets.append(
            GatewayTarget(
                id="explicit",
                kind="explicit",
                url=f"ws://{host}:{port}",
            )
        )
    else:
        # Auto-discover targets
        targets.extend(_discover_targets(port, config_path))

    # Probe all targets
    for target in targets:
        probe_host, probe_port = _parse_ws_url(target.url)
        result = probe_gateway(
            host=probe_host,
            port=probe_port,
            token=token,
            timeout_ms=timeout_ms,
        )
        target.probe_result = result
        target.active = result.ok

    # Select primary
    active_targets = [t for t in targets if t.active]
    primary = active_targets[0] if active_targets else None

    return GatewayStatus(
        targets=targets,
        primary=primary,
        multi_gateway_warning=len(active_targets) > 1,
    )


def format_gateway_status(
    status: GatewayStatus, json_output: bool = False
) -> str:
    """
    Format gateway status for terminal display.

    Args:
        status: The gateway status to format.
        json_output: If True, return JSON format.

    Returns:
        Formatted string for terminal output.
    """
    if json_output:
        return json.dumps(
            {
                "reachable": status.is_reachable,
                "primaryUrl": status.primary.url if status.primary else None,
                "multiGatewayWarning": status.multi_gateway_warning,
                "targets": [
                    {
                        "id": t.id,
                        "kind": t.kind,
                        "url": t.url,
                        "active": t.active,
                        "latencyMs": (
                            t.probe_result.connect_latency_ms
                            if t.probe_result
                            else None
                        ),
                    }
                    for t in status.targets
                ],
            },
            indent=2,
        )

    from src.utils.formatting import colorize, Colors, format_duration

    lines = []

    if status.multi_gateway_warning:
        lines.append(
            colorize(
                "Warning: Multiple gateways detected", Colors.YELLOW
            )
        )
        lines.append("")

    if status.is_reachable:
        lines.append(
            f"Gateway: {colorize('reachable', Colors.GREEN)} at {status.primary.url}"
        )
        if status.primary.probe_result and status.primary.probe_result.connect_latency_ms:
            lines.append(
                f"Latency: {format_duration(status.primary.probe_result.connect_latency_ms)}"
            )
    else:
        lines.append(f"Gateway: {colorize('unreachable', Colors.RED)}")

    lines.append("")
    lines.append("Targets:")
    for target in status.targets:
        active_str = (
            colorize("active", Colors.GREEN)
            if target.active
            else colorize("inactive", Colors.DIM)
        )
        lines.append(f"  [{target.kind}] {target.url} - {active_str}")

    return "\n".join(lines)


def _discover_targets(
    port: int, config_path: Optional[str]
) -> list[GatewayTarget]:
    """Discover gateway targets from config and local loopback."""
    targets = []

    # Local loopback is always checked
    targets.append(
        GatewayTarget(
            id="local",
            kind="localLoopback",
            url=f"ws://127.0.0.1:{port}",
        )
    )

    # Check config for remote gateway
    if config_path:
        from pathlib import Path

        try:
            with open(config_path, "r") as f:
                config = json.load(f)
            gateway = config.get("gateway", {})
            remote_url = gateway.get("url")
            if remote_url:
                targets.append(
                    GatewayTarget(
                        id="configRemote",
                        kind="configRemote",
                        url=remote_url,
                    )
                )
        except (json.JSONDecodeError, OSError):
            pass

    return targets


def _parse_ws_url(url: str) -> tuple[str, int]:
    """Extract host and port from a WebSocket URL."""
    # Strip protocol
    stripped = url
    for prefix in ("ws://", "wss://", "http://", "https://"):
        if stripped.startswith(prefix):
            stripped = stripped[len(prefix):]
            break

    # Split host:port
    if ":" in stripped:
        host, port_str = stripped.rsplit(":", 1)
        try:
            return host, int(port_str.split("/")[0])
        except ValueError:
            pass

    return stripped.split("/")[0], DEFAULT_GATEWAY_PORT
