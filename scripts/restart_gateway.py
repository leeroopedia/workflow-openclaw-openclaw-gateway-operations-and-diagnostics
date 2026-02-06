#!/usr/bin/env python3
"""
Restart the OpenClaw gateway service.

Performs a clean restart of the gateway daemon using the platform's
init system (launchd on macOS, systemd on Linux, schtasks on Windows).

Usage:
    python scripts/restart_gateway.py
    python scripts/restart_gateway.py --stop
    python scripts/restart_gateway.py --status
    python scripts/restart_gateway.py --json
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

    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--restart",
        action="store_true",
        default=True,
        help="Restart the gateway (default action)",
    )
    action.add_argument(
        "--stop",
        action="store_true",
        help="Stop the gateway",
    )
    action.add_argument(
        "--status",
        action="store_true",
        help="Show service status only",
    )

    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output as JSON",
    )

    args = parser.parse_args()

    from src.restart.lifecycle import (
        restart_gateway,
        stop_gateway,
        get_service_info,
    )

    if args.status:
        info = get_service_info()
        if args.json_output:
            import json
            print(json.dumps({
                "label": info.label,
                "loaded": info.loaded,
                "platform": info.platform,
                "serviceFile": info.service_file,
            }, indent=2))
        else:
            print(f"Service: {info.label}")
            print(f"Status: {info.loaded_text}")
            print(f"Platform: {info.platform}")
            if info.service_file:
                print(f"File: {info.service_file}")
        return

    if args.stop:
        logger.info("Stopping gateway...")
        ok = stop_gateway()
        if ok:
            logger.info("Gateway stopped.")
        else:
            logger.info("Gateway was not running.")
        sys.exit(0 if ok else 1)

    # Restart (default)
    logger.info("Restarting gateway...")
    try:
        ok = restart_gateway()
        if ok:
            logger.info("Gateway restarted successfully.")
        else:
            logger.warning("Gateway service is not loaded.")
            sys.exit(1)
    except RuntimeError as exc:
        logger.error("Restart failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
