"""
Platform detection for service management.

Determines the init system (launchd, systemd, schtasks) and
platform-specific paths for the OpenClaw gateway daemon.
"""

import os
import platform
import shutil
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional


class InitSystem(str, Enum):
    """Supported init systems for gateway daemon management."""

    LAUNCHD = "launchd"
    SYSTEMD = "systemd"
    SCHTASKS = "schtasks"
    UNKNOWN = "unknown"


@dataclass
class PlatformInfo:
    """Detected platform characteristics."""

    os_name: str  # "darwin", "linux", "win32"
    init_system: InitSystem
    home_dir: Path
    config_dir: Path
    log_dir: Path
    service_label: str
    service_file: Optional[Path]

    @property
    def is_macos(self) -> bool:
        return self.os_name == "darwin"

    @property
    def is_linux(self) -> bool:
        return self.os_name == "linux"

    @property
    def is_windows(self) -> bool:
        return self.os_name == "win32"

    @property
    def loaded_text(self) -> str:
        """Human-readable text for 'service loaded' state."""
        mapping = {
            InitSystem.LAUNCHD: "loaded",
            InitSystem.SYSTEMD: "enabled",
            InitSystem.SCHTASKS: "registered",
        }
        return mapping.get(self.init_system, "installed")

    @property
    def not_loaded_text(self) -> str:
        """Human-readable text for 'service not loaded' state."""
        mapping = {
            InitSystem.LAUNCHD: "not loaded",
            InitSystem.SYSTEMD: "disabled",
            InitSystem.SCHTASKS: "missing",
        }
        return mapping.get(self.init_system, "not installed")


def detect_platform() -> PlatformInfo:
    """
    Detect the current platform and resolve service paths.

    Returns:
        PlatformInfo with OS, init system, and path details.
    """
    system = platform.system().lower()
    home = Path.home()

    # Resolve config directory
    config_dir = Path(
        os.environ.get("OPENCLAW_CONFIG_DIR", str(home / ".openclaw"))
    )

    if system == "darwin":
        return PlatformInfo(
            os_name="darwin",
            init_system=InitSystem.LAUNCHD,
            home_dir=home,
            config_dir=config_dir,
            log_dir=Path("/tmp/openclaw"),
            service_label="ai.openclaw.gateway",
            service_file=home / "Library" / "LaunchAgents" / "ai.openclaw.gateway.plist",
        )

    if system == "linux":
        init = _detect_linux_init()
        return PlatformInfo(
            os_name="linux",
            init_system=init,
            home_dir=home,
            config_dir=config_dir,
            log_dir=Path("/tmp/openclaw"),
            service_label="openclaw-gateway",
            service_file=(
                home / ".config" / "systemd" / "user" / "openclaw-gateway.service"
                if init == InitSystem.SYSTEMD
                else None
            ),
        )

    if system == "windows":
        return PlatformInfo(
            os_name="win32",
            init_system=InitSystem.SCHTASKS,
            home_dir=home,
            config_dir=config_dir,
            log_dir=Path(os.environ.get("TEMP", "C:\\Temp")) / "openclaw",
            service_label="OpenClawGateway",
            service_file=None,
        )

    return PlatformInfo(
        os_name=system,
        init_system=InitSystem.UNKNOWN,
        home_dir=home,
        config_dir=config_dir,
        log_dir=Path("/tmp/openclaw"),
        service_label="openclaw-gateway",
        service_file=None,
    )


def _detect_linux_init() -> InitSystem:
    """Detect whether systemd is available on Linux."""
    if shutil.which("systemctl"):
        return InitSystem.SYSTEMD
    return InitSystem.UNKNOWN
