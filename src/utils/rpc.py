"""
Gateway RPC client for communicating with a running OpenClaw gateway.

The gateway exposes a WebSocket-based RPC interface for health checks,
status queries, log streaming, and administrative operations.
"""

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Default gateway connection settings
DEFAULT_GATEWAY_HOST = "127.0.0.1"
DEFAULT_GATEWAY_PORT = 18789
DEFAULT_TIMEOUT_MS = 10_000


@dataclass
class RPCResponse:
    """Response from a gateway RPC call."""

    ok: bool
    data: Any = None
    error: Optional[str] = None
    latency_ms: Optional[float] = None


@dataclass
class GatewayConnection:
    """Connection parameters for the gateway."""

    host: str = DEFAULT_GATEWAY_HOST
    port: int = DEFAULT_GATEWAY_PORT
    token: Optional[str] = None
    timeout_ms: int = DEFAULT_TIMEOUT_MS

    @property
    def ws_url(self) -> str:
        return f"ws://{self.host}:{self.port}"

    @property
    def http_url(self) -> str:
        return f"http://{self.host}:{self.port}"


class GatewayRPCClient:
    """
    Client for the OpenClaw gateway WebSocket RPC interface.

    Supports health queries, channel status, log tailing, and
    configuration operations.

    Example:
        >>> client = GatewayRPCClient(GatewayConnection(port=18789))
        >>> result = client.call("health")
        >>> print(result.data)
    """

    def __init__(self, connection: Optional[GatewayConnection] = None) -> None:
        self.connection = connection or GatewayConnection()
        self._ws = None

    def call(self, method: str, params: Optional[dict] = None) -> RPCResponse:
        """
        Make an RPC call to the gateway.

        Args:
            method: RPC method name (e.g., "health", "channels.status",
                    "logs.tail", "config.get").
            params: Optional parameters for the RPC call.

        Returns:
            RPCResponse with the result or error.
        """
        try:
            import websocket
        except ImportError:
            logger.warning(
                "websocket-client not installed; using HTTP fallback for '%s'",
                method,
            )
            return self._call_http(method, params)

        start = time.monotonic()
        try:
            ws = websocket.create_connection(
                self.connection.ws_url,
                timeout=self.connection.timeout_ms / 1000,
            )
            request = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params or {},
                "id": 1,
            }
            if self.connection.token:
                request["auth"] = {"token": self.connection.token}

            ws.send(json.dumps(request))
            raw = ws.recv()
            ws.close()

            elapsed = (time.monotonic() - start) * 1000
            response = json.loads(raw)

            if "error" in response:
                return RPCResponse(
                    ok=False,
                    error=response["error"].get("message", "Unknown RPC error"),
                    latency_ms=elapsed,
                )

            return RPCResponse(
                ok=True,
                data=response.get("result"),
                latency_ms=elapsed,
            )

        except Exception as exc:
            elapsed = (time.monotonic() - start) * 1000
            logger.debug("RPC call '%s' failed: %s", method, exc)
            return RPCResponse(ok=False, error=str(exc), latency_ms=elapsed)

    def _call_http(self, method: str, params: Optional[dict] = None) -> RPCResponse:
        """Fallback HTTP-based health check (GET /health)."""
        import urllib.request
        import urllib.error

        if method != "health":
            return RPCResponse(
                ok=False,
                error=f"HTTP fallback only supports 'health', got '{method}'",
            )

        start = time.monotonic()
        url = f"{self.connection.http_url}/health"
        try:
            req = urllib.request.Request(url, method="GET")
            timeout_s = self.connection.timeout_ms / 1000
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                body = resp.read().decode()
                elapsed = (time.monotonic() - start) * 1000
                return RPCResponse(
                    ok=True, data=json.loads(body), latency_ms=elapsed
                )
        except (urllib.error.URLError, Exception) as exc:
            elapsed = (time.monotonic() - start) * 1000
            return RPCResponse(ok=False, error=str(exc), latency_ms=elapsed)

    def is_reachable(self) -> bool:
        """Quick check whether the gateway is reachable."""
        result = self.call("health")
        return result.ok
