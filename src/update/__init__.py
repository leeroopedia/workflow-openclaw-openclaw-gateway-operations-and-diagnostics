"""
Gateway version update management.

Handles checking for updates, installing new versions, and
managing update channels (stable, beta, dev).
"""

from src.update.updater import (
    check_update_available,
    run_update,
    UpdateResult,
    UpdateChannel,
)

__all__ = [
    "check_update_available",
    "run_update",
    "UpdateResult",
    "UpdateChannel",
]
