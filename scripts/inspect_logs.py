#!/usr/bin/env python3
"""
Inspect OpenClaw gateway logs.

View recent log entries or stream logs in follow mode from the
running gateway or from log files on disk.

Usage:
    python scripts/inspect_logs.py
    python scripts/inspect_logs.py --follow
    python scripts/inspect_logs.py --limit 50 --level warn
    python scripts/inspect_logs.py --file /tmp/openclaw/openclaw-2026-02-06.log
    python scripts/inspect_logs.py --json
"""

import argparse
import logging
import signal
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Gateway hostname (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=18789,
        help="Gateway port (default: 18789)",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Gateway authentication token",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=200,
        help="Number of recent lines to show (default: 200)",
    )
    parser.add_argument(
        "--follow", "-f",
        action="store_true",
        help="Stream logs continuously",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=1000,
        help="Poll interval in ms for follow mode (default: 1000)",
    )
    parser.add_argument(
        "--level",
        default="trace",
        choices=["trace", "debug", "info", "warn", "error", "fatal"],
        help="Minimum log level to show (default: trace)",
    )
    parser.add_argument(
        "--file",
        default=None,
        help="Read from a specific log file instead of the gateway",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output as JSON lines",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Disable color output",
    )

    args = parser.parse_args()

    from src.logs.inspector import (
        tail_logs,
        tail_log_file,
        stream_logs,
        format_log_entry,
        LogStreamOptions,
    )

    if args.plain:
        from src.utils.formatting import set_color_enabled
        set_color_enabled(False)

    # Handle Ctrl+C gracefully
    signal.signal(signal.SIGINT, lambda *_: sys.exit(0))

    if args.file:
        from pathlib import Path
        logger.info("Reading logs from %s...", args.file)
        entries = tail_log_file(
            log_path=Path(args.file),
            limit=args.limit,
            min_level=args.level,
        )
        for entry in entries:
            if args.json_output:
                import json
                print(json.dumps({"level": entry.level, "message": entry.message}))
            else:
                print(format_log_entry(entry, plain=args.plain))
        return

    if args.follow:
        logger.info("Streaming logs from %s:%d (Ctrl+C to stop)...", args.host, args.port)
        opts = LogStreamOptions(
            limit=args.limit,
            follow=True,
            follow_interval_ms=args.interval,
            min_level=args.level,
        )
        try:
            for entry in stream_logs(
                host=args.host,
                port=args.port,
                token=args.token,
                options=opts,
            ):
                print(format_log_entry(entry, plain=args.plain))
        except BrokenPipeError:
            pass
        return

    # Tail mode (default)
    logger.info("Tailing %d log entries from %s:%d...", args.limit, args.host, args.port)
    opts = LogStreamOptions(limit=args.limit, min_level=args.level)
    entries = tail_logs(
        host=args.host,
        port=args.port,
        token=args.token,
        options=opts,
    )

    for entry in entries:
        if args.json_output:
            import json
            print(json.dumps({"level": entry.level, "message": entry.message}))
        else:
            print(format_log_entry(entry, plain=args.plain))


if __name__ == "__main__":
    main()
