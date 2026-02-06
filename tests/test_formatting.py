"""Tests for formatting utilities."""

import pytest

from src.utils.formatting import (
    format_duration,
    format_timestamp,
    format_age,
    colorize,
    Colors,
    set_color_enabled,
)


class TestFormatDuration:
    """Tests for duration formatting."""

    def test_milliseconds(self):
        assert format_duration(450) == "450ms"

    def test_seconds(self):
        assert format_duration(1200) == "1.2s"

    def test_minutes_and_seconds(self):
        assert format_duration(135000) == "2m 15s"

    def test_exact_minutes(self):
        assert format_duration(120000) == "2m"

    def test_zero(self):
        assert format_duration(0) == "0ms"

    def test_sub_second(self):
        assert format_duration(999) == "999ms"


class TestFormatAge:
    """Tests for age formatting."""

    def test_seconds(self):
        assert format_age(5000) == "5s ago"

    def test_minutes(self):
        assert format_age(120000) == "2m ago"

    def test_hours(self):
        assert format_age(7200000) == "2h ago"

    def test_days(self):
        assert format_age(172800000) == "2d ago"


class TestColorize:
    """Tests for color output."""

    def test_color_disabled(self):
        set_color_enabled(False)
        result = colorize("test", Colors.RED)
        assert result == "test"

    def test_color_enabled(self):
        set_color_enabled(True)
        result = colorize("test", Colors.RED)
        assert "\033[31m" in result
        assert "test" in result
        assert "\033[0m" in result

    def test_reset_color_state(self):
        # Reset to default
        set_color_enabled(False)
