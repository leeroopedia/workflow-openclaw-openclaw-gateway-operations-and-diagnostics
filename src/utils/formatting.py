"""
Output formatting utilities for terminal display.

Provides colored output, duration formatting, timestamp rendering,
and table-like alignment helpers.
"""

import sys
from datetime import datetime, timezone
from typing import Optional


# ANSI color codes
class Colors:
    """ANSI escape codes for terminal colors."""

    RESET = "\033[0m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    DIM = "\033[2m"
    BOLD = "\033[1m"


# Whether color output is supported
_color_enabled: Optional[bool] = None


def is_color_enabled() -> bool:
    """Check if color output should be used."""
    global _color_enabled
    if _color_enabled is not None:
        return _color_enabled
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def set_color_enabled(enabled: bool) -> None:
    """Override color detection."""
    global _color_enabled
    _color_enabled = enabled


def colorize(text: str, color: str) -> str:
    """
    Apply ANSI color to text if color output is enabled.

    Args:
        text: The text to colorize.
        color: ANSI color code (use Colors constants).

    Returns:
        Colored text or plain text if color is disabled.
    """
    if not is_color_enabled():
        return text
    return f"{color}{text}{Colors.RESET}"


def format_duration(ms: float) -> str:
    """
    Format a duration in milliseconds to a human-readable string.

    Args:
        ms: Duration in milliseconds.

    Returns:
        Formatted string like "1.2s", "450ms", "2m 15s".

    Examples:
        >>> format_duration(450)
        '450ms'
        >>> format_duration(1200)
        '1.2s'
        >>> format_duration(135000)
        '2m 15s'
    """
    if ms < 1000:
        return f"{int(ms)}ms"
    seconds = ms / 1000
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    remaining = int(seconds % 60)
    if remaining == 0:
        return f"{minutes}m"
    return f"{minutes}m {remaining}s"


def format_timestamp(ts: float, pretty: bool = True) -> str:
    """
    Format a Unix timestamp for display.

    Args:
        ts: Unix timestamp in seconds (or milliseconds if > 1e12).
        pretty: If True, show HH:MM:SS; otherwise ISO 8601.

    Returns:
        Formatted timestamp string.
    """
    # Auto-detect milliseconds vs seconds
    if ts > 1e12:
        ts = ts / 1000

    dt = datetime.fromtimestamp(ts, tz=timezone.utc).astimezone()

    if pretty:
        return dt.strftime("%H:%M:%S")
    return dt.isoformat()


def format_age(ms: float) -> str:
    """
    Format an age in milliseconds to a concise human-readable string.

    Args:
        ms: Age in milliseconds.

    Returns:
        Formatted string like "5s ago", "2m ago", "3h ago", "1d ago".
    """
    seconds = ms / 1000
    if seconds < 60:
        return f"{int(seconds)}s ago"
    minutes = seconds / 60
    if minutes < 60:
        return f"{int(minutes)}m ago"
    hours = minutes / 60
    if hours < 24:
        return f"{int(hours)}h ago"
    days = hours / 24
    return f"{int(days)}d ago"


def print_table(headers: list[str], rows: list[list[str]], indent: int = 2) -> None:
    """
    Print a simple aligned table to stdout.

    Args:
        headers: Column header strings.
        rows: List of row data (each row is a list of strings).
        indent: Left indent in spaces.
    """
    if not rows:
        return

    # Calculate column widths
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))

    prefix = " " * indent

    # Print header
    header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(f"{prefix}{colorize(header_line, Colors.BOLD)}")
    print(f"{prefix}{'  '.join('-' * w for w in widths)}")

    # Print rows
    for row in rows:
        cells = []
        for i, cell in enumerate(row):
            w = widths[i] if i < len(widths) else len(cell)
            cells.append(cell.ljust(w))
        print(f"{prefix}{'  '.join(cells)}")
