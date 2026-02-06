#!/usr/bin/env python3
"""
Check the health of a running OpenClaw gateway.

Queries the gateway health endpoint and channel status to confirm
the system is operational. Returns channel connection state, agent
count, session count, and latency.

Usage:
    python scripts/check_health.py
    python scripts/check_health.py --host 192.168.1.10 --port 18789
    python scripts/check_health.py --json
    python scripts/check_health.py --no-probe --verbose
"""

import argparse
import logging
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
        help="Gateway hostname or IP (default: 127.0.0.1)",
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
        "--timeout",
        type=int,
        default=10000,
        help="Timeout in milliseconds (default: 10000)",
    )
    parser.add_argument(
        "--no-probe",
        action="store_true",
        help="Skip channel probing (faster, less detail)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output as JSON",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Include extra detail",
    )

    args = parser.parse_args()

    from src.health.checker import check_health, format_health_report

    logger.info("Checking gateway health at %s:%d...", args.host, args.port)

    summary = check_health(
        host=args.host,
        port=args.port,
        token=args.token,
        timeout_ms=args.timeout,
        probe=not args.no_probe,
        verbose=args.verbose,
    )

    print(format_health_report(summary, json_output=args.json_output))

    if not summary.ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
