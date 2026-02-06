"""Tests for the log parsing module."""

import pytest

from src.logs.parser import parse_log_line, LogEntry


class TestParseLogLine:
    """Tests for log line parsing."""

    def test_empty_line(self):
        entry = parse_log_line("")
        assert entry.message == ""

    def test_json_log_line(self):
        line = '{"level":30,"time":1706000000000,"msg":"Gateway started"}'
        entry = parse_log_line(line)
        assert entry.level == "info"
        assert entry.message == "Gateway started"
        assert entry.timestamp is not None

    def test_json_error_level(self):
        line = '{"level":50,"time":1706000000000,"msg":"Connection failed"}'
        entry = parse_log_line(line)
        assert entry.level == "error"
        assert entry.message == "Connection failed"

    def test_json_warn_level(self):
        line = '{"level":40,"time":1706000000000,"msg":"Slow response"}'
        entry = parse_log_line(line)
        assert entry.level == "warn"

    def test_json_debug_level(self):
        line = '{"level":20,"time":1706000000000,"msg":"Debug info"}'
        entry = parse_log_line(line)
        assert entry.level == "debug"

    def test_json_with_subsystem(self):
        line = '{"level":30,"time":1706000000000,"msg":"routing: message sent","name":"routing"}'
        entry = parse_log_line(line)
        assert entry.subsystem == "routing"

    def test_plain_text_with_subsystem(self):
        entry = parse_log_line("routing: message routed to agent-1")
        assert entry.subsystem == "routing"
        assert entry.message == "message routed to agent-1"

    def test_plain_text_error_detection(self):
        entry = parse_log_line("ERROR: something went wrong")
        assert entry.level == "error"

    def test_plain_text_warn_detection(self):
        entry = parse_log_line("WARN: disk space low")
        assert entry.level == "warn"

    def test_plain_text_normal(self):
        entry = parse_log_line("Everything is fine")
        assert entry.level == "info"
        assert entry.message == "Everything is fine"

    def test_invalid_json(self):
        entry = parse_log_line("{invalid json")
        assert entry.message == "{invalid json"

    def test_log_entry_level_number(self):
        entry = LogEntry(level="error")
        assert entry.level_number == 50

        entry = LogEntry(level="info")
        assert entry.level_number == 30

        entry = LogEntry(level="unknown")
        assert entry.level_number == 30  # defaults to info
