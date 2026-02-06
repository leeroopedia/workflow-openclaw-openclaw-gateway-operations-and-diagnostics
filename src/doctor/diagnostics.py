"""
Comprehensive gateway diagnostic checks.

Mirrors the behavior of `openclaw doctor` — validates configuration,
checks service health, verifies auth, and optionally auto-fixes issues.
"""

import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from src.health.checker import check_health
from src.utils.platform import detect_platform, PlatformInfo
from src.utils.formatting import colorize, Colors

logger = logging.getLogger(__name__)


class CheckStatus(str, Enum):
    """Status of a diagnostic check."""

    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    FIXED = "fixed"
    SKIPPED = "skipped"


@dataclass
class DiagnosticCheck:
    """Result of a single diagnostic check."""

    name: str
    status: CheckStatus
    message: str
    fix_available: bool = False
    fix_applied: bool = False
    details: Optional[str] = None


@dataclass
class DoctorReport:
    """Complete diagnostic report from a doctor run."""

    checks: list[DiagnosticCheck] = field(default_factory=list)
    config_changed: bool = False
    fixes_applied: int = 0

    @property
    def passed(self) -> int:
        return sum(1 for c in self.checks if c.status == CheckStatus.PASS)

    @property
    def warnings(self) -> int:
        return sum(1 for c in self.checks if c.status == CheckStatus.WARN)

    @property
    def failures(self) -> int:
        return sum(1 for c in self.checks if c.status == CheckStatus.FAIL)

    @property
    def is_healthy(self) -> bool:
        return self.failures == 0


def run_doctor(
    config_path: Optional[Path] = None,
    gateway_host: str = "127.0.0.1",
    gateway_port: int = 18789,
    gateway_token: Optional[str] = None,
    auto_fix: bool = False,
    verbose: bool = False,
) -> DoctorReport:
    """
    Run comprehensive gateway diagnostics.

    Performs a series of checks against the gateway configuration,
    service state, and live connectivity. Optionally applies safe
    auto-fixes for common issues.

    Args:
        config_path: Path to openclaw.json config file.
            If None, auto-detected from ~/.openclaw/openclaw.json.
        gateway_host: Gateway hostname for health checks.
        gateway_port: Gateway port for health checks.
        gateway_token: Authentication token for the gateway.
        auto_fix: If True, apply safe fixes automatically.
        verbose: Include extra detail in the report.

    Returns:
        DoctorReport with all check results.

    Example:
        >>> report = run_doctor(auto_fix=True)
        >>> print(f"Checks: {report.passed} passed, {report.warnings} warnings, {report.failures} failed")
        >>> if not report.is_healthy:
        ...     for check in report.checks:
        ...         if check.status == CheckStatus.FAIL:
        ...             print(f"  FAIL: {check.name}: {check.message}")
    """
    platform_info = detect_platform()
    report = DoctorReport()

    if config_path is None:
        config_path = platform_info.config_dir / "openclaw.json"

    # Run all checks
    report.checks.append(_check_config_exists(config_path))
    report.checks.append(_check_config_valid(config_path))
    report.checks.append(_check_gateway_mode(config_path))
    report.checks.append(_check_auth_configured(config_path))
    report.checks.append(_check_security_policies(config_path))
    report.checks.append(_check_service_installed(platform_info))
    report.checks.append(
        _check_gateway_health(
            gateway_host, gateway_port, gateway_token, verbose
        )
    )
    report.checks.append(_check_state_directory(platform_info))
    report.checks.append(_check_log_directory(platform_info))

    # Apply fixes if requested
    if auto_fix:
        for check in report.checks:
            if check.status == CheckStatus.FAIL and check.fix_available:
                _apply_fix(check, config_path, platform_info)
                if check.fix_applied:
                    check.status = CheckStatus.FIXED
                    report.fixes_applied += 1
                    report.config_changed = True

    return report


def format_doctor_report(
    report: DoctorReport, json_output: bool = False
) -> str:
    """
    Format a doctor report for terminal display.

    Args:
        report: The diagnostic report to format.
        json_output: If True, return JSON format.

    Returns:
        Formatted string for terminal output.
    """
    if json_output:
        return json.dumps(
            {
                "healthy": report.is_healthy,
                "passed": report.passed,
                "warnings": report.warnings,
                "failures": report.failures,
                "fixesApplied": report.fixes_applied,
                "checks": [
                    {
                        "name": c.name,
                        "status": c.status.value,
                        "message": c.message,
                        "fixAvailable": c.fix_available,
                        "fixApplied": c.fix_applied,
                    }
                    for c in report.checks
                ],
            },
            indent=2,
        )

    lines: list[str] = []
    lines.append("Gateway Doctor Report")
    lines.append("=" * 40)
    lines.append("")

    status_icons = {
        CheckStatus.PASS: colorize("PASS", Colors.GREEN),
        CheckStatus.WARN: colorize("WARN", Colors.YELLOW),
        CheckStatus.FAIL: colorize("FAIL", Colors.RED),
        CheckStatus.FIXED: colorize("FIXED", Colors.CYAN),
        CheckStatus.SKIPPED: colorize("SKIP", Colors.DIM),
    }

    for check in report.checks:
        icon = status_icons.get(check.status, "????")
        lines.append(f"  [{icon}] {check.name}")
        lines.append(f"         {check.message}")
        if check.details:
            for detail_line in check.details.split("\n"):
                lines.append(f"         {colorize(detail_line, Colors.DIM)}")
        if check.fix_available and not check.fix_applied:
            lines.append(
                f"         {colorize('Fix available: rerun with --fix', Colors.YELLOW)}"
            )
        lines.append("")

    # Summary
    lines.append("-" * 40)
    summary_parts = [f"{report.passed} passed"]
    if report.warnings > 0:
        summary_parts.append(f"{report.warnings} warnings")
    if report.failures > 0:
        summary_parts.append(f"{report.failures} failed")
    if report.fixes_applied > 0:
        summary_parts.append(f"{report.fixes_applied} fixed")

    lines.append(f"Summary: {', '.join(summary_parts)}")

    return "\n".join(lines)


# --- Individual Checks ---


def _check_config_exists(config_path: Path) -> DiagnosticCheck:
    """Check that the configuration file exists."""
    if config_path.exists():
        return DiagnosticCheck(
            name="Config file exists",
            status=CheckStatus.PASS,
            message=f"Found at {config_path}",
        )
    return DiagnosticCheck(
        name="Config file exists",
        status=CheckStatus.FAIL,
        message=f"Not found at {config_path}",
        details="Run 'openclaw onboard' to create initial configuration.",
    )


def _check_config_valid(config_path: Path) -> DiagnosticCheck:
    """Validate the configuration file is parseable JSON."""
    if not config_path.exists():
        return DiagnosticCheck(
            name="Config valid JSON",
            status=CheckStatus.SKIPPED,
            message="Config file not found",
        )

    try:
        with open(config_path, "r") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return DiagnosticCheck(
                name="Config valid JSON",
                status=CheckStatus.FAIL,
                message="Config is not a JSON object",
            )
        return DiagnosticCheck(
            name="Config valid JSON",
            status=CheckStatus.PASS,
            message="Configuration is valid JSON",
        )
    except json.JSONDecodeError as exc:
        return DiagnosticCheck(
            name="Config valid JSON",
            status=CheckStatus.FAIL,
            message=f"JSON parse error: {exc}",
        )
    except OSError as exc:
        return DiagnosticCheck(
            name="Config valid JSON",
            status=CheckStatus.FAIL,
            message=f"Read error: {exc}",
        )


def _check_gateway_mode(config_path: Path) -> DiagnosticCheck:
    """Check that gateway.mode is set (local or remote)."""
    config = _load_config(config_path)
    if config is None:
        return DiagnosticCheck(
            name="Gateway mode",
            status=CheckStatus.SKIPPED,
            message="Config not available",
        )

    gateway = config.get("gateway", {})
    mode = gateway.get("mode")
    if mode in ("local", "remote"):
        return DiagnosticCheck(
            name="Gateway mode",
            status=CheckStatus.PASS,
            message=f"Mode is '{mode}'",
        )

    return DiagnosticCheck(
        name="Gateway mode",
        status=CheckStatus.WARN,
        message=f"Gateway mode is '{mode}' (expected 'local' or 'remote')",
        fix_available=True,
        details="Set via: openclaw config set gateway.mode local",
    )


def _check_auth_configured(config_path: Path) -> DiagnosticCheck:
    """Check that authentication is configured."""
    config = _load_config(config_path)
    if config is None:
        return DiagnosticCheck(
            name="Authentication",
            status=CheckStatus.SKIPPED,
            message="Config not available",
        )

    auth = config.get("auth", {})
    if auth.get("mode") or auth.get("apiKey") or auth.get("profiles"):
        return DiagnosticCheck(
            name="Authentication",
            status=CheckStatus.PASS,
            message="Auth is configured",
        )

    return DiagnosticCheck(
        name="Authentication",
        status=CheckStatus.WARN,
        message="No authentication configured",
        details="Run 'openclaw onboard' or set auth.apiKey in config.",
    )


def _check_security_policies(config_path: Path) -> DiagnosticCheck:
    """Check for risky DM/group policies."""
    config = _load_config(config_path)
    if config is None:
        return DiagnosticCheck(
            name="Security policies",
            status=CheckStatus.SKIPPED,
            message="Config not available",
        )

    channels = config.get("channels", {})
    warnings = []

    for channel_id, channel_cfg in channels.items():
        if isinstance(channel_cfg, dict):
            accounts = channel_cfg.get("accounts", {})
            for acc_id, acc_cfg in accounts.items():
                if isinstance(acc_cfg, dict):
                    dm_policy = acc_cfg.get("dmPolicy")
                    if dm_policy == "open":
                        warnings.append(
                            f"{channel_id}/{acc_id}: dmPolicy is 'open'"
                        )

    if warnings:
        return DiagnosticCheck(
            name="Security policies",
            status=CheckStatus.WARN,
            message=f"{len(warnings)} risky policy setting(s) found",
            details="\n".join(warnings),
        )

    return DiagnosticCheck(
        name="Security policies",
        status=CheckStatus.PASS,
        message="No risky policies detected",
    )


def _check_service_installed(platform_info: PlatformInfo) -> DiagnosticCheck:
    """Check that the gateway service/daemon is installed."""
    if platform_info.service_file is None:
        return DiagnosticCheck(
            name="Gateway service",
            status=CheckStatus.SKIPPED,
            message=f"Service management not supported on {platform_info.os_name}",
        )

    if platform_info.service_file.exists():
        return DiagnosticCheck(
            name="Gateway service",
            status=CheckStatus.PASS,
            message=f"Service file found: {platform_info.service_file}",
        )

    return DiagnosticCheck(
        name="Gateway service",
        status=CheckStatus.WARN,
        message=f"Service file not found: {platform_info.service_file}",
        fix_available=True,
        details="Run 'openclaw gateway install' to install the daemon.",
    )


def _check_gateway_health(
    host: str, port: int, token: Optional[str], verbose: bool
) -> DiagnosticCheck:
    """Check live gateway health."""
    try:
        summary = check_health(
            host=host,
            port=port,
            token=token,
            timeout_ms=5000,
            probe=True,
            verbose=verbose,
        )

        if summary.ok:
            channel_info = (
                f"{summary.connected_channels}/{summary.total_channels} channels"
            )
            return DiagnosticCheck(
                name="Gateway health",
                status=CheckStatus.PASS,
                message=f"Gateway is healthy ({channel_info} connected)",
            )
        else:
            return DiagnosticCheck(
                name="Gateway health",
                status=CheckStatus.FAIL,
                message="Gateway health check failed",
                details=str(summary.raw_data) if summary.raw_data else None,
            )
    except Exception as exc:
        return DiagnosticCheck(
            name="Gateway health",
            status=CheckStatus.FAIL,
            message=f"Cannot reach gateway at {host}:{port}",
            details=str(exc),
        )


def _check_state_directory(platform_info: PlatformInfo) -> DiagnosticCheck:
    """Check that the state directory exists and is writable."""
    state_dir = platform_info.config_dir
    if state_dir.exists() and state_dir.is_dir():
        return DiagnosticCheck(
            name="State directory",
            status=CheckStatus.PASS,
            message=f"State directory exists: {state_dir}",
        )

    return DiagnosticCheck(
        name="State directory",
        status=CheckStatus.WARN,
        message=f"State directory missing: {state_dir}",
        fix_available=True,
    )


def _check_log_directory(platform_info: PlatformInfo) -> DiagnosticCheck:
    """Check that the log directory exists."""
    log_dir = platform_info.log_dir
    if log_dir.exists():
        return DiagnosticCheck(
            name="Log directory",
            status=CheckStatus.PASS,
            message=f"Log directory exists: {log_dir}",
        )

    return DiagnosticCheck(
        name="Log directory",
        status=CheckStatus.WARN,
        message=f"Log directory missing: {log_dir}",
        fix_available=True,
    )


# --- Fix Helpers ---


def _apply_fix(
    check: DiagnosticCheck, config_path: Path, platform_info: PlatformInfo
) -> None:
    """Attempt to apply a fix for a failed check."""
    if check.name == "State directory":
        try:
            platform_info.config_dir.mkdir(parents=True, exist_ok=True)
            check.fix_applied = True
            check.message = f"Created state directory: {platform_info.config_dir}"
        except OSError as exc:
            check.details = f"Fix failed: {exc}"

    elif check.name == "Log directory":
        try:
            platform_info.log_dir.mkdir(parents=True, exist_ok=True)
            check.fix_applied = True
            check.message = f"Created log directory: {platform_info.log_dir}"
        except OSError as exc:
            check.details = f"Fix failed: {exc}"


def _load_config(config_path: Path) -> Optional[dict]:
    """Load and return the config file as a dict, or None."""
    if not config_path.exists():
        return None
    try:
        with open(config_path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
