"""
Health check implementation for the OpenClaw gateway.

Queries the gateway RPC interface to collect a comprehensive health
snapshot including channel status, agent info, and session counts.
Mirrors the behavior of `openclaw health` and `openclaw gateway status`.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from src.utils.rpc import GatewayRPCClient, GatewayConnection, RPCResponse
from src.utils.formatting import (
    colorize,
    Colors,
    format_duration,
    format_age,
    print_table,
)

logger = logging.getLogger(__name__)

# Default timeout for health checks (matches OpenClaw's 10s default)
DEFAULT_HEALTH_TIMEOUT_MS = 10_000


@dataclass
class ChannelAccountHealth:
    """Health status of a single channel account."""

    account_id: str
    configured: bool = True
    linked: bool = False
    auth_age_ms: Optional[float] = None
    probe_ok: Optional[bool] = None
    probe_error: Optional[str] = None
    last_probe_at: Optional[float] = None


@dataclass
class ChannelHealth:
    """Health status of a channel (e.g., telegram, discord)."""

    channel: str
    label: str
    accounts: list[ChannelAccountHealth] = field(default_factory=list)

    @property
    def is_healthy(self) -> bool:
        if not self.accounts:
            return False
        return all(a.linked for a in self.accounts)


@dataclass
class AgentHealth:
    """Health summary for a single agent."""

    agent_id: str
    name: str
    is_default: bool = False
    workspace: Optional[str] = None
    model: Optional[str] = None


@dataclass
class SessionInfo:
    """Summary of active sessions."""

    count: int = 0
    path: Optional[str] = None


@dataclass
class HealthSummary:
    """
    Complete health snapshot of the gateway.

    Mirrors the HealthSummary type from OpenClaw's health system,
    providing channel status, agent info, session counts, and timing.
    """

    ok: bool
    timestamp: float = 0.0
    duration_ms: float = 0.0
    channels: list[ChannelHealth] = field(default_factory=list)
    agents: list[AgentHealth] = field(default_factory=list)
    sessions: SessionInfo = field(default_factory=SessionInfo)
    heartbeat_seconds: int = 0
    default_agent_id: Optional[str] = None
    gateway_version: Optional[str] = None
    raw_data: Optional[dict] = None

    @property
    def connected_channels(self) -> int:
        return sum(1 for ch in self.channels if ch.is_healthy)

    @property
    def total_channels(self) -> int:
        return len(self.channels)


def check_health(
    host: str = "127.0.0.1",
    port: int = 18789,
    token: Optional[str] = None,
    timeout_ms: int = DEFAULT_HEALTH_TIMEOUT_MS,
    probe: bool = True,
    verbose: bool = False,
) -> HealthSummary:
    """
    Perform a health check against a running OpenClaw gateway.

    Connects to the gateway via RPC, queries the health endpoint,
    and optionally probes each channel for connectivity.

    Args:
        host: Gateway hostname or IP address.
        port: Gateway port (default 18789).
        token: Authentication token for the gateway.
        timeout_ms: Timeout for the health check in milliseconds.
        probe: Whether to probe individual channels (default True).
        verbose: Include extra detail in the summary.

    Returns:
        HealthSummary with channel, agent, and session status.

    Example:
        >>> summary = check_health(port=18789)
        >>> print(f"Gateway OK: {summary.ok}")
        >>> print(f"Channels: {summary.connected_channels}/{summary.total_channels}")
    """
    conn = GatewayConnection(host=host, port=port, token=token, timeout_ms=timeout_ms)
    client = GatewayRPCClient(conn)

    start = time.monotonic()

    # Query gateway health
    health_resp = client.call("health")
    if not health_resp.ok:
        elapsed = (time.monotonic() - start) * 1000
        logger.warning("Health check failed: %s", health_resp.error)
        return HealthSummary(
            ok=False,
            timestamp=time.time(),
            duration_ms=elapsed,
            raw_data={"error": health_resp.error},
        )

    data = health_resp.data or {}

    # Parse channel health
    channels = _parse_channels(data)

    # Optionally probe channels for live connectivity
    if probe:
        channels_resp = client.call(
            "channels.status", {"probe": True, "timeout": 5000}
        )
        if channels_resp.ok and channels_resp.data:
            _apply_probe_results(channels, channels_resp.data)

    # Parse agents
    agents = _parse_agents(data)

    # Parse sessions
    sessions = _parse_sessions(data)

    elapsed = (time.monotonic() - start) * 1000

    return HealthSummary(
        ok=True,
        timestamp=time.time(),
        duration_ms=elapsed,
        channels=channels,
        agents=agents,
        sessions=sessions,
        heartbeat_seconds=data.get("heartbeatSeconds", 0),
        default_agent_id=data.get("defaultAgentId"),
        gateway_version=data.get("version"),
        raw_data=data if verbose else None,
    )


def format_health_report(summary: HealthSummary, json_output: bool = False) -> str:
    """
    Format a health summary for terminal display.

    Args:
        summary: The health summary to format.
        json_output: If True, return JSON instead of formatted text.

    Returns:
        Formatted string for terminal output.
    """
    if json_output:
        import json

        return json.dumps(_summary_to_dict(summary), indent=2)

    lines: list[str] = []

    # Status header
    if summary.ok:
        status = colorize("healthy", Colors.GREEN)
    else:
        status = colorize("unhealthy", Colors.RED)
    lines.append(f"Gateway Status: {status}")

    if summary.gateway_version:
        lines.append(
            f"Version: {colorize(summary.gateway_version, Colors.CYAN)}"
        )

    lines.append(f"Latency: {format_duration(summary.duration_ms)}")
    lines.append("")

    # Channels
    lines.append(
        f"Channels: {summary.connected_channels}/{summary.total_channels} connected"
    )
    for ch in summary.channels:
        for account in ch.accounts:
            if account.linked:
                icon = colorize("connected", Colors.GREEN)
            elif account.configured:
                icon = colorize("disconnected", Colors.YELLOW)
            else:
                icon = colorize("not configured", Colors.DIM)

            age_str = ""
            if account.auth_age_ms is not None:
                age_str = f" ({format_age(account.auth_age_ms)})"

            lines.append(f"  {ch.label}/{account.account_id}: {icon}{age_str}")

    lines.append("")

    # Agents
    lines.append(f"Agents: {len(summary.agents)}")
    for agent in summary.agents:
        default_tag = " (default)" if agent.is_default else ""
        lines.append(f"  {agent.name}{default_tag}")

    # Sessions
    lines.append(f"Sessions: {summary.sessions.count}")

    return "\n".join(lines)


def _parse_channels(data: dict) -> list[ChannelHealth]:
    """Parse channel health from gateway RPC response."""
    channels_data = data.get("channels", {})
    channel_order = data.get("channelOrder", list(channels_data.keys()))
    channel_labels = data.get("channelLabels", {})

    result = []
    for channel_id in channel_order:
        ch_data = channels_data.get(channel_id, {})
        label = channel_labels.get(channel_id, channel_id)

        accounts = []
        for acc_id, acc_data in ch_data.get("accounts", {}).items():
            accounts.append(
                ChannelAccountHealth(
                    account_id=acc_id,
                    configured=acc_data.get("configured", True),
                    linked=acc_data.get("linked", False),
                    auth_age_ms=acc_data.get("authAgeMs"),
                    last_probe_at=acc_data.get("lastProbeAt"),
                )
            )

        result.append(ChannelHealth(channel=channel_id, label=label, accounts=accounts))

    return result


def _parse_agents(data: dict) -> list[AgentHealth]:
    """Parse agent health from gateway RPC response."""
    agents_data = data.get("agents", [])
    default_id = data.get("defaultAgentId")

    return [
        AgentHealth(
            agent_id=a.get("id", "unknown"),
            name=a.get("name", a.get("id", "unknown")),
            is_default=(a.get("id") == default_id),
            workspace=a.get("workspace"),
            model=a.get("model"),
        )
        for a in agents_data
    ]


def _parse_sessions(data: dict) -> SessionInfo:
    """Parse session info from gateway RPC response."""
    sessions_data = data.get("sessions", {})
    return SessionInfo(
        count=sessions_data.get("count", 0),
        path=sessions_data.get("path"),
    )


def _apply_probe_results(channels: list[ChannelHealth], probe_data: Any) -> None:
    """Apply channel probe results to existing channel health data."""
    if not isinstance(probe_data, dict):
        return

    for ch in channels:
        ch_probe = probe_data.get(ch.channel, {})
        accounts_probe = ch_probe.get("accounts", {})
        for account in ch.accounts:
            acc_probe = accounts_probe.get(account.account_id, {})
            if "ok" in acc_probe:
                account.probe_ok = acc_probe["ok"]
            if "error" in acc_probe:
                account.probe_error = acc_probe["error"]


def _summary_to_dict(summary: HealthSummary) -> dict:
    """Convert HealthSummary to a JSON-serializable dict."""
    return {
        "ok": summary.ok,
        "timestamp": summary.timestamp,
        "durationMs": summary.duration_ms,
        "channels": [
            {
                "channel": ch.channel,
                "label": ch.label,
                "healthy": ch.is_healthy,
                "accounts": [
                    {
                        "accountId": a.account_id,
                        "configured": a.configured,
                        "linked": a.linked,
                        "probeOk": a.probe_ok,
                    }
                    for a in ch.accounts
                ],
            }
            for ch in summary.channels
        ],
        "agents": [
            {
                "id": a.agent_id,
                "name": a.name,
                "isDefault": a.is_default,
            }
            for a in summary.agents
        ],
        "sessions": {"count": summary.sessions.count},
        "version": summary.gateway_version,
    }
