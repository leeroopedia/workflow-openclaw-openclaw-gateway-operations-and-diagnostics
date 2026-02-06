"""Tests for the health check module."""

import pytest
from unittest.mock import patch, MagicMock

from src.health.checker import (
    check_health,
    format_health_report,
    HealthSummary,
    ChannelHealth,
    ChannelAccountHealth,
    AgentHealth,
    SessionInfo,
)
from src.health.probe import probe_gateway, probe_http_health, GatewayProbeResult


class TestHealthSummary:
    """Tests for HealthSummary data class."""

    def test_empty_summary(self):
        summary = HealthSummary(ok=True)
        assert summary.connected_channels == 0
        assert summary.total_channels == 0

    def test_channel_counts(self):
        summary = HealthSummary(
            ok=True,
            channels=[
                ChannelHealth(
                    channel="telegram",
                    label="Telegram",
                    accounts=[
                        ChannelAccountHealth(account_id="default", linked=True),
                    ],
                ),
                ChannelHealth(
                    channel="discord",
                    label="Discord",
                    accounts=[
                        ChannelAccountHealth(account_id="default", linked=False),
                    ],
                ),
            ],
        )
        assert summary.total_channels == 2
        assert summary.connected_channels == 1

    def test_all_channels_healthy(self):
        summary = HealthSummary(
            ok=True,
            channels=[
                ChannelHealth(
                    channel="telegram",
                    label="Telegram",
                    accounts=[
                        ChannelAccountHealth(account_id="default", linked=True),
                    ],
                ),
            ],
        )
        assert summary.connected_channels == 1


class TestFormatHealthReport:
    """Tests for health report formatting."""

    def test_json_output(self):
        import json

        summary = HealthSummary(ok=True, gateway_version="2025.2.1")
        output = format_health_report(summary, json_output=True)
        data = json.loads(output)
        assert data["ok"] is True
        assert data["version"] == "2025.2.1"

    def test_text_output_healthy(self):
        summary = HealthSummary(ok=True)
        output = format_health_report(summary, json_output=False)
        assert "healthy" in output.lower() or "Gateway Status" in output

    def test_text_output_unhealthy(self):
        summary = HealthSummary(ok=False)
        output = format_health_report(summary, json_output=False)
        assert "unhealthy" in output.lower() or "Gateway Status" in output


class TestProbeGateway:
    """Tests for gateway probing."""

    def test_probe_result_structure(self):
        result = GatewayProbeResult(
            ok=True,
            url="ws://127.0.0.1:18789",
            connect_latency_ms=42.5,
            health={"ok": True},
        )
        assert result.ok is True
        assert result.connect_latency_ms == 42.5

    def test_probe_failure_result(self):
        result = GatewayProbeResult(
            ok=False,
            url="ws://127.0.0.1:18789",
            error="Connection refused",
        )
        assert result.ok is False
        assert "Connection refused" in result.error
