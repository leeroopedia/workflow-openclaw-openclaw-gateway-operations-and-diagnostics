"""
Gateway service lifecycle management.

Provides start, stop, and restart operations for the OpenClaw
gateway daemon across platforms (launchd, systemd, schtasks).
"""

from src.restart.lifecycle import (
    restart_gateway,
    stop_gateway,
    is_gateway_loaded,
    GatewayServiceInfo,
)

__all__ = [
    "restart_gateway",
    "stop_gateway",
    "is_gateway_loaded",
    "GatewayServiceInfo",
]
