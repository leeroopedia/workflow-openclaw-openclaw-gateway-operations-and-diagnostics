"""Shared utilities for gateway operations."""

from src.utils.rpc import GatewayRPCClient
from src.utils.platform import detect_platform, PlatformInfo
from src.utils.formatting import format_duration, format_timestamp, colorize

__all__ = [
    "GatewayRPCClient",
    "detect_platform",
    "PlatformInfo",
    "format_duration",
    "format_timestamp",
    "colorize",
]
