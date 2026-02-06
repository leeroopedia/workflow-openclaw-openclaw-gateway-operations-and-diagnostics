"""
Gateway daemon lifecycle management.

Handles start, stop, and restart of the OpenClaw gateway service
across platforms (macOS launchd, Linux systemd, Windows schtasks).
Mirrors the behavior of `runDaemonRestart` in OpenClaw.
"""

import logging
import subprocess
from dataclasses import dataclass
from typing import Optional

from src.utils.platform import detect_platform, InitSystem, PlatformInfo

logger = logging.getLogger(__name__)


@dataclass
class GatewayServiceInfo:
    """Information about the gateway service."""

    label: str
    loaded: bool
    platform: str
    service_file: Optional[str] = None

    @property
    def loaded_text(self) -> str:
        return "loaded" if self.loaded else "not loaded"


def restart_gateway(json_output: bool = False) -> bool:
    """
    Restart the OpenClaw gateway service.

    Delegates to the platform-specific init system (launchd, systemd,
    or schtasks) to perform a clean restart.

    Args:
        json_output: If True, print JSON result to stdout.

    Returns:
        True if restart succeeded, False if the service is not loaded.

    Raises:
        RuntimeError: If the restart command fails.

    Example:
        >>> if restart_gateway():
        ...     print("Gateway restarted successfully")
        ... else:
        ...     print("Gateway service is not loaded")
    """
    platform_info = detect_platform()

    if not is_gateway_loaded(platform_info):
        logger.warning(
            "Gateway service is not %s", platform_info.loaded_text
        )
        _print_start_hints(platform_info)
        return False

    try:
        _platform_restart(platform_info)
        logger.info("Gateway service restarted successfully")
        return True
    except Exception as exc:
        logger.error("Gateway restart failed: %s", exc)
        raise RuntimeError(f"Gateway restart failed: {exc}") from exc


def stop_gateway() -> bool:
    """
    Stop the OpenClaw gateway service.

    Returns:
        True if the service was stopped, False if not loaded.
    """
    platform_info = detect_platform()

    if not is_gateway_loaded(platform_info):
        logger.info("Gateway service is not loaded; nothing to stop")
        return False

    try:
        _platform_stop(platform_info)
        logger.info("Gateway service stopped")
        return True
    except Exception as exc:
        logger.error("Gateway stop failed: %s", exc)
        raise RuntimeError(f"Gateway stop failed: {exc}") from exc


def is_gateway_loaded(platform_info: Optional[PlatformInfo] = None) -> bool:
    """
    Check if the gateway service is currently loaded/enabled.

    Args:
        platform_info: Platform info (auto-detected if not provided).

    Returns:
        True if the service is loaded and manageable.
    """
    if platform_info is None:
        platform_info = detect_platform()

    if platform_info.init_system == InitSystem.LAUNCHD:
        return _launchd_is_loaded(platform_info)
    elif platform_info.init_system == InitSystem.SYSTEMD:
        return _systemd_is_loaded(platform_info)
    elif platform_info.init_system == InitSystem.SCHTASKS:
        return _schtasks_is_loaded(platform_info)

    return False


def get_service_info(
    platform_info: Optional[PlatformInfo] = None,
) -> GatewayServiceInfo:
    """
    Get current gateway service information.

    Args:
        platform_info: Platform info (auto-detected if not provided).

    Returns:
        GatewayServiceInfo with label, loaded status, and platform.
    """
    if platform_info is None:
        platform_info = detect_platform()

    loaded = is_gateway_loaded(platform_info)

    return GatewayServiceInfo(
        label=platform_info.service_label,
        loaded=loaded,
        platform=platform_info.os_name,
        service_file=(
            str(platform_info.service_file)
            if platform_info.service_file
            else None
        ),
    )


# --- Platform-Specific Implementations ---


def _platform_restart(info: PlatformInfo) -> None:
    """Restart using the platform's init system."""
    if info.init_system == InitSystem.LAUNCHD:
        _launchd_restart(info)
    elif info.init_system == InitSystem.SYSTEMD:
        _systemd_restart(info)
    elif info.init_system == InitSystem.SCHTASKS:
        _schtasks_restart(info)
    else:
        raise RuntimeError(f"Unsupported init system: {info.init_system}")


def _platform_stop(info: PlatformInfo) -> None:
    """Stop using the platform's init system."""
    if info.init_system == InitSystem.LAUNCHD:
        _run_cmd(["launchctl", "stop", info.service_label])
    elif info.init_system == InitSystem.SYSTEMD:
        _run_cmd(["systemctl", "--user", "stop", info.service_label])
    elif info.init_system == InitSystem.SCHTASKS:
        _run_cmd(["schtasks", "/End", "/TN", info.service_label])
    else:
        raise RuntimeError(f"Unsupported init system: {info.init_system}")


# --- launchd (macOS) ---


def _launchd_is_loaded(info: PlatformInfo) -> bool:
    """Check if the LaunchAgent is loaded."""
    try:
        result = subprocess.run(
            ["launchctl", "list", info.service_label],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def _launchd_restart(info: PlatformInfo) -> None:
    """Restart via launchd kickstart."""
    try:
        # Use kickstart -k for force restart
        _run_cmd([
            "launchctl", "kickstart", "-k",
            f"gui/{_get_uid()}/{info.service_label}",
        ])
    except RuntimeError:
        # Fallback: stop then start
        try:
            _run_cmd(["launchctl", "stop", info.service_label])
        except RuntimeError:
            pass
        _run_cmd(["launchctl", "start", info.service_label])


# --- systemd (Linux) ---


def _systemd_is_loaded(info: PlatformInfo) -> bool:
    """Check if the systemd user service is enabled."""
    try:
        result = subprocess.run(
            ["systemctl", "--user", "is-enabled", info.service_label],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def _systemd_restart(info: PlatformInfo) -> None:
    """Restart via systemctl."""
    _run_cmd(["systemctl", "--user", "restart", info.service_label])


# --- schtasks (Windows) ---


def _schtasks_is_loaded(info: PlatformInfo) -> bool:
    """Check if the Windows scheduled task exists."""
    try:
        result = subprocess.run(
            ["schtasks", "/Query", "/TN", info.service_label],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def _schtasks_restart(info: PlatformInfo) -> None:
    """Restart via schtasks (end then run)."""
    try:
        _run_cmd(["schtasks", "/End", "/TN", info.service_label])
    except RuntimeError:
        pass
    _run_cmd(["schtasks", "/Run", "/TN", info.service_label])


# --- Helpers ---


def _run_cmd(command: list[str], timeout: int = 15) -> subprocess.CompletedProcess:
    """Run a command and raise on failure."""
    logger.debug("Running: %s", " ".join(command))
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=timeout
    )
    if result.returncode != 0:
        stderr = result.stderr.strip()
        raise RuntimeError(
            f"Command failed (exit {result.returncode}): {' '.join(command)}"
            + (f"\n{stderr}" if stderr else "")
        )
    return result


def _get_uid() -> int:
    """Get current user ID (Unix only)."""
    import os
    return os.getuid()


def _print_start_hints(info: PlatformInfo) -> None:
    """Print helpful hints for starting the gateway service."""
    hints = {
        InitSystem.LAUNCHD: [
            "The gateway LaunchAgent is not loaded.",
            "Start it via the OpenClaw Mac app, or run:",
            "  openclaw gateway install && openclaw gateway restart",
        ],
        InitSystem.SYSTEMD: [
            "The gateway systemd user service is not enabled.",
            "Install and start it with:",
            "  openclaw gateway install",
            "  systemctl --user enable --now openclaw-gateway",
        ],
        InitSystem.SCHTASKS: [
            "The gateway scheduled task is not registered.",
            "Install it with:",
            "  openclaw gateway install",
        ],
    }
    for line in hints.get(info.init_system, ["Gateway service not found."]):
        logger.info(line)
