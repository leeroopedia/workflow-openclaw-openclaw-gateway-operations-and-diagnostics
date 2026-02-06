"""
Log inspection and streaming for the OpenClaw gateway.

Provides log tailing from file and real-time streaming via gateway
RPC. Mirrors the behavior of `openclaw logs` CLI command.
"""

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

from src.logs.parser import LogEntry, parse_log_line
from src.utils.rpc import GatewayRPCClient, GatewayConnection
from src.utils.formatting import colorize, Colors, format_timestamp
from src.utils.platform import detect_platform

logger = logging.getLogger(__name__)

# Default log tail limits (matches OpenClaw's defaults)
DEFAULT_TAIL_LINES = 200
DEFAULT_MAX_BYTES = 250_000
DEFAULT_FOLLOW_INTERVAL_MS = 1000


@dataclass
class LogStreamOptions:
    """Options for log streaming."""

    limit: int = DEFAULT_TAIL_LINES
    max_bytes: int = DEFAULT_MAX_BYTES
    follow: bool = False
    follow_interval_ms: int = DEFAULT_FOLLOW_INTERVAL_MS
    json_output: bool = False
    plain: bool = False
    min_level: str = "trace"


def tail_logs(
    host: str = "127.0.0.1",
    port: int = 18789,
    token: Optional[str] = None,
    options: Optional[LogStreamOptions] = None,
) -> list[LogEntry]:
    """
    Tail recent logs from the gateway.

    Connects to the gateway via RPC and retrieves the most recent
    log entries.

    Args:
        host: Gateway hostname.
        port: Gateway port.
        token: Authentication token.
        options: Log streaming options.

    Returns:
        List of parsed LogEntry objects.

    Example:
        >>> entries = tail_logs(port=18789)
        >>> for entry in entries[-10:]:
        ...     print(f"[{entry.level}] {entry.message}")
    """
    opts = options or LogStreamOptions()
    conn = GatewayConnection(host=host, port=port, token=token)
    client = GatewayRPCClient(conn)

    resp = client.call(
        "logs.tail",
        {"limit": opts.limit, "maxBytes": opts.max_bytes},
    )

    if not resp.ok:
        logger.warning("Failed to tail logs: %s", resp.error)
        return []

    entries = []
    lines = resp.data if isinstance(resp.data, list) else []
    for line in lines:
        if isinstance(line, str):
            entry = parse_log_line(line)
        elif isinstance(line, dict):
            entry = parse_log_line(str(line))
        else:
            continue

        if entry.level_number >= _level_to_number(opts.min_level):
            entries.append(entry)

    return entries


def tail_log_file(
    log_path: Optional[Path] = None,
    limit: int = DEFAULT_TAIL_LINES,
    min_level: str = "trace",
) -> list[LogEntry]:
    """
    Read and parse log entries from a log file on disk.

    Reads the most recent lines from the gateway log file.

    Args:
        log_path: Path to the log file. If None, auto-detected.
        limit: Maximum number of lines to return.
        min_level: Minimum log level to include.

    Returns:
        List of parsed LogEntry objects.
    """
    if log_path is None:
        log_path = _find_log_file()

    if log_path is None or not log_path.exists():
        logger.warning("Log file not found: %s", log_path)
        return []

    entries = []
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            # Read all lines and take the tail
            all_lines = f.readlines()
            recent = all_lines[-limit:] if len(all_lines) > limit else all_lines

            for line in recent:
                entry = parse_log_line(line)
                if entry.level_number >= _level_to_number(min_level):
                    entries.append(entry)
    except OSError as exc:
        logger.error("Failed to read log file %s: %s", log_path, exc)

    return entries


def stream_logs(
    host: str = "127.0.0.1",
    port: int = 18789,
    token: Optional[str] = None,
    options: Optional[LogStreamOptions] = None,
) -> Iterator[LogEntry]:
    """
    Stream logs from the gateway in follow mode.

    Polls the gateway at regular intervals for new log entries.
    Yields LogEntry objects as they arrive.

    Args:
        host: Gateway hostname.
        port: Gateway port.
        token: Authentication token.
        options: Log streaming options.

    Yields:
        LogEntry objects as new logs arrive.

    Example:
        >>> for entry in stream_logs(port=18789):
        ...     print(format_log_entry(entry))
    """
    opts = options or LogStreamOptions(follow=True)
    conn = GatewayConnection(host=host, port=port, token=token)
    client = GatewayRPCClient(conn)

    cursor = None
    interval_s = opts.follow_interval_ms / 1000

    while True:
        params: dict = {"limit": opts.limit, "maxBytes": opts.max_bytes}
        if cursor is not None:
            params["cursor"] = cursor

        resp = client.call("logs.tail", params)

        if resp.ok and isinstance(resp.data, list):
            for line in resp.data:
                if isinstance(line, str):
                    entry = parse_log_line(line)
                elif isinstance(line, dict):
                    entry = parse_log_line(str(line))
                else:
                    continue

                if entry.level_number >= _level_to_number(opts.min_level):
                    yield entry

            # Update cursor if available
            if resp.data:
                cursor = len(resp.data)

        time.sleep(interval_s)


def format_log_entry(entry: LogEntry, plain: bool = False) -> str:
    """
    Format a log entry for terminal display.

    Args:
        entry: The log entry to format.
        plain: If True, skip color formatting.

    Returns:
        Formatted string for terminal output.
    """
    parts = []

    # Timestamp
    if entry.timestamp:
        ts = format_timestamp(entry.timestamp.timestamp(), pretty=True)
        parts.append(colorize(ts, Colors.DIM) if not plain else ts)

    # Level
    level_colors = {
        "trace": Colors.DIM,
        "debug": Colors.DIM,
        "info": Colors.CYAN,
        "warn": Colors.YELLOW,
        "error": Colors.RED,
        "fatal": Colors.RED,
    }
    color = level_colors.get(entry.level, Colors.RESET)
    level_str = entry.level.upper().ljust(5)
    parts.append(colorize(level_str, color) if not plain else level_str)

    # Subsystem
    if entry.subsystem:
        sub = entry.subsystem
        parts.append(colorize(sub, Colors.MAGENTA) if not plain else sub)

    # Message
    msg_color = color if entry.level in ("error", "fatal", "warn") else Colors.RESET
    parts.append(colorize(entry.message, msg_color) if not plain else entry.message)

    return " | ".join(parts)


def _find_log_file() -> Optional[Path]:
    """Auto-detect the current gateway log file."""
    from datetime import date

    platform_info = detect_platform()
    today = date.today().isoformat()
    log_path = platform_info.log_dir / f"openclaw-{today}.log"

    if log_path.exists():
        return log_path

    # Try finding any recent log file
    if platform_info.log_dir.exists():
        logs = sorted(platform_info.log_dir.glob("openclaw-*.log"), reverse=True)
        if logs:
            return logs[0]

    return None


def _level_to_number(level: str) -> int:
    """Convert level name to numeric value."""
    mapping = {
        "trace": 10,
        "debug": 20,
        "info": 30,
        "warn": 40,
        "error": 50,
        "fatal": 60,
    }
    return mapping.get(level.lower(), 0)
