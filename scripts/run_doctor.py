#!/usr/bin/env python3
"""
Run gateway diagnostics and configuration audit.

Performs comprehensive checks on gateway config, auth, services,
and live connectivity. Optionally applies auto-fixes.

Usage:
    python scripts/run_doctor.py
    python scripts/run_doctor.py --fix
    python scripts/run_doctor.py --json --verbose
    python scripts/run_doctor.py --config ~/.openclaw/openclaw.json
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
        "--config",
        default=None,
        help="Path to openclaw.json config file",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Gateway hostname for health checks (default: 127.0.0.1)",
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
        "--fix",
        action="store_true",
        help="Auto-fix issues where possible",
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

    from pathlib import Path
    from src.doctor.diagnostics import run_doctor, format_doctor_report

    config_path = Path(args.config) if args.config else None

    logger.info("Running gateway diagnostics...")

    report = run_doctor(
        config_path=config_path,
        gateway_host=args.host,
        gateway_port=args.port,
        gateway_token=args.token,
        auto_fix=args.fix,
        verbose=args.verbose,
    )

    print(format_doctor_report(report, json_output=args.json_output))

    if not report.is_healthy:
        sys.exit(1)

    logger.info("All checks passed.")


if __name__ == "__main__":
    main()
