"""
Log inspection and streaming for the OpenClaw gateway.

Provides log tailing, parsing, and formatting for both file-based
logs and real-time gateway log streams.
"""

from src.logs.inspector import tail_logs, stream_logs, LogEntry
from src.logs.parser import parse_log_line

__all__ = ["tail_logs", "stream_logs", "LogEntry", "parse_log_line"]
