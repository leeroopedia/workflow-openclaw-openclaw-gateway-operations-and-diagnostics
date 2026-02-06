"""
Log line parser for OpenClaw gateway logs.

Parses structured log lines (pino JSON format) and unstructured
console output into normalized LogEntry objects.
"""

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

# Pattern for structured log level detection
LEVEL_NAMES = {
    10: "trace",
    20: "debug",
    30: "info",
    40: "warn",
    50: "error",
    60: "fatal",
}

# Pattern for subsystem prefix: "subsystem: message"
SUBSYSTEM_PATTERN = re.compile(r"^([a-z][a-z0-9-]{1,20}):\s+(.*)$", re.IGNORECASE)


@dataclass
class LogEntry:
    """A parsed log entry with normalized fields."""

    timestamp: Optional[datetime] = None
    level: str = "info"
    message: str = ""
    subsystem: Optional[str] = None
    raw: str = ""

    @property
    def level_number(self) -> int:
        """Numeric log level for comparison."""
        mapping = {
            "trace": 10,
            "debug": 20,
            "info": 30,
            "warn": 40,
            "error": 50,
            "fatal": 60,
        }
        return mapping.get(self.level, 30)


def parse_log_line(line: str) -> LogEntry:
    """
    Parse a single log line into a LogEntry.

    Handles both pino JSON format and plain text lines.

    Args:
        line: Raw log line string.

    Returns:
        Parsed LogEntry with extracted fields.

    Examples:
        >>> entry = parse_log_line('{"level":30,"time":1706000000000,"msg":"Gateway started"}')
        >>> entry.level
        'info'
        >>> entry.message
        'Gateway started'

        >>> entry = parse_log_line("routing: message routed to agent-1")
        >>> entry.subsystem
        'routing'
    """
    line = line.rstrip()
    if not line:
        return LogEntry(raw=line)

    # Try JSON (pino format)
    if line.startswith("{"):
        try:
            data = json.loads(line)
            return _parse_json_entry(data, line)
        except json.JSONDecodeError:
            pass

    # Plain text with optional subsystem prefix
    return _parse_text_entry(line)


def _parse_json_entry(data: dict, raw: str) -> LogEntry:
    """Parse a pino-formatted JSON log entry."""
    # Extract level
    level_num = data.get("level", 30)
    level = LEVEL_NAMES.get(level_num, "info")

    # Extract timestamp
    ts = data.get("time")
    timestamp = None
    if ts:
        try:
            # pino uses millisecond timestamps
            if isinstance(ts, (int, float)):
                timestamp = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
            elif isinstance(ts, str):
                timestamp = datetime.fromisoformat(ts)
        except (ValueError, OSError):
            pass

    # Extract message
    message = data.get("msg", data.get("message", ""))

    # Extract subsystem
    subsystem = data.get("name") or data.get("subsystem")
    if not subsystem and message:
        match = SUBSYSTEM_PATTERN.match(message)
        if match:
            subsystem = match.group(1)
            message = match.group(2)

    return LogEntry(
        timestamp=timestamp,
        level=level,
        message=message,
        subsystem=subsystem,
        raw=raw,
    )


def _parse_text_entry(line: str) -> LogEntry:
    """Parse a plain text log line."""
    # Detect level from common prefix patterns first (e.g., "ERROR: ...", "WARN: ...")
    level = "info"
    lower = line.lower()
    if lower.startswith(("error:", "error ", "fatal:", "fatal ")):
        level = "error"
    elif lower.startswith(("warn:", "warn ", "warning:", "warning ")):
        level = "warn"
    elif lower.startswith(("debug:", "debug ")):
        level = "debug"
    elif "error" in lower or "fatal" in lower:
        level = "error"
    elif "warn" in lower:
        level = "warn"
    elif "debug" in lower:
        level = "debug"

    # If a level prefix was detected, don't treat it as a subsystem
    if level != "info":
        return LogEntry(level=level, message=line, raw=line)

    # Check for subsystem prefix
    match = SUBSYSTEM_PATTERN.match(line)
    if match:
        return LogEntry(
            level="info",
            message=match.group(2),
            subsystem=match.group(1),
            raw=line,
        )

    return LogEntry(level=level, message=line, raw=line)
