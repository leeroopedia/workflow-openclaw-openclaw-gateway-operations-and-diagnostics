#!/usr/bin/env python3
"""
Update the OpenClaw gateway to a new version.

Detects the installation method, resolves the target version,
runs the update steps, and optionally restarts the gateway.

Usage:
    python scripts/update_gateway.py
    python scripts/update_gateway.py --channel stable
    python scripts/update_gateway.py --channel beta --restart
    python scripts/update_gateway.py --tag v2025.2.1
    python scripts/update_gateway.py --json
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
        "--channel",
        default="stable",
        choices=["stable", "beta", "dev"],
        help="Update channel (default: stable)",
    )
    parser.add_argument(
        "--tag",
        default=None,
        help="Specific version tag to install (overrides channel)",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Installation root directory (for git installs)",
    )
    parser.add_argument(
        "--restart",
        action="store_true",
        help="Restart the gateway after updating",
    )
    parser.add_argument(
        "--yes", "-y",
        action="store_true",
        help="Skip confirmation prompts",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only check for updates, don't install",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output as JSON",
    )

    args = parser.parse_args()

    from pathlib import Path
    from src.update.updater import (
        check_update_available,
        run_update,
        format_update_result,
        UpdateChannel,
    )

    channel = UpdateChannel(args.channel)

    if args.check_only:
        logger.info("Checking for updates on channel '%s'...", channel.value)
        latest = check_update_available(channel=channel)
        if latest:
            print(f"Update available: {latest}")
        else:
            print("Already up to date.")
        return

    logger.info("Starting update (channel: %s)...", channel.value)

    install_root = Path(args.root) if args.root else None

    result = run_update(
        channel=channel,
        tag=args.tag,
        install_root=install_root,
        restart_after=args.restart,
        skip_confirmation=args.yes,
    )

    print(format_update_result(result, json_output=args.json_output))

    if result.status not in ("ok", "no-update"):
        sys.exit(1)


if __name__ == "__main__":
    main()
