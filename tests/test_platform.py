"""Tests for platform detection."""

import pytest
from unittest.mock import patch

from src.utils.platform import detect_platform, PlatformInfo, InitSystem


class TestDetectPlatform:
    """Tests for platform detection."""

    def test_returns_platform_info(self):
        info = detect_platform()
        assert isinstance(info, PlatformInfo)
        assert info.os_name in ("darwin", "linux", "win32", "windows")
        assert isinstance(info.init_system, InitSystem)

    def test_home_dir_exists(self):
        info = detect_platform()
        assert info.home_dir.exists()

    def test_loaded_text(self):
        info = PlatformInfo(
            os_name="darwin",
            init_system=InitSystem.LAUNCHD,
            home_dir=detect_platform().home_dir,
            config_dir=detect_platform().config_dir,
            log_dir=detect_platform().log_dir,
            service_label="ai.openclaw.gateway",
            service_file=None,
        )
        assert info.loaded_text == "loaded"
        assert info.not_loaded_text == "not loaded"
        assert info.is_macos

    def test_linux_platform(self):
        info = PlatformInfo(
            os_name="linux",
            init_system=InitSystem.SYSTEMD,
            home_dir=detect_platform().home_dir,
            config_dir=detect_platform().config_dir,
            log_dir=detect_platform().log_dir,
            service_label="openclaw-gateway",
            service_file=None,
        )
        assert info.loaded_text == "enabled"
        assert info.not_loaded_text == "disabled"
        assert info.is_linux
