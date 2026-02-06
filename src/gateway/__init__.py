"""
Gateway connection and status discovery.

Provides gateway target resolution, multi-gateway detection,
and comprehensive status probing.
"""

from src.gateway.status import get_gateway_status, GatewayStatus

__all__ = ["get_gateway_status", "GatewayStatus"]
