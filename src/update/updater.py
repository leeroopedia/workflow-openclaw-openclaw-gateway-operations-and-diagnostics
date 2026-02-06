"""
Gateway version update orchestration.

Handles version detection, update channel resolution, package manager
detection, and the multi-step update process. Mirrors the behavior
of `openclaw update` and `runGatewayUpdate`.
"""

import json
import logging
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# Step execution timeout (20 minutes, matches OpenClaw)
STEP_TIMEOUT_S = 20 * 60


class UpdateChannel(str, Enum):
    """Available update channels."""

    STABLE = "stable"
    BETA = "beta"
    DEV = "dev"


class InstallKind(str, Enum):
    """How OpenClaw was installed."""

    GIT = "git"
    NPM = "npm"
    PNPM = "pnpm"
    BUN = "bun"
    UNKNOWN = "unknown"


@dataclass
class UpdateStepResult:
    """Result of a single update step."""

    name: str
    command: str
    cwd: str
    duration_ms: float
    exit_code: Optional[int] = None
    stdout_tail: Optional[str] = None
    stderr_tail: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


@dataclass
class VersionInfo:
    """Version information before/after update."""

    version: Optional[str] = None
    sha: Optional[str] = None


@dataclass
class UpdateResult:
    """
    Result of an update operation.

    Contains the outcome, version changes, and details of
    each step executed during the update.
    """

    status: str  # "ok", "error", "skipped", "no-update"
    mode: str  # install kind used
    reason: Optional[str] = None
    before: VersionInfo = field(default_factory=VersionInfo)
    after: VersionInfo = field(default_factory=VersionInfo)
    steps: list[UpdateStepResult] = field(default_factory=list)
    duration_ms: float = 0.0


def check_update_available(
    current_version: Optional[str] = None,
    channel: UpdateChannel = UpdateChannel.STABLE,
    package_name: str = "openclaw",
) -> Optional[str]:
    """
    Check if a newer version is available on the given channel.

    Queries the npm registry for the latest version on the specified
    dist-tag.

    Args:
        current_version: Current installed version.
        channel: Update channel (stable, beta, dev).
        package_name: npm package name.

    Returns:
        The latest available version string, or None if no update
        is available or if the check fails.

    Example:
        >>> latest = check_update_available("2025.1.1", UpdateChannel.STABLE)
        >>> if latest:
        ...     print(f"Update available: {latest}")
    """
    dist_tag = "latest" if channel == UpdateChannel.STABLE else channel.value

    try:
        result = subprocess.run(
            ["npm", "view", f"{package_name}@{dist_tag}", "version"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode == 0:
            latest = result.stdout.strip()
            if latest and latest != current_version:
                return latest
            return None
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        logger.debug("Version check failed: %s", exc)

    return None


def run_update(
    channel: UpdateChannel = UpdateChannel.STABLE,
    tag: Optional[str] = None,
    install_root: Optional[Path] = None,
    restart_after: bool = False,
    skip_confirmation: bool = False,
) -> UpdateResult:
    """
    Run the gateway update process.

    Detects the install kind, resolves the target version, executes
    the appropriate update steps, and optionally restarts the gateway.

    Args:
        channel: Update channel (stable, beta, dev).
        tag: Specific version tag to install (overrides channel).
        install_root: Root directory of the installation.
        restart_after: Whether to restart the gateway after updating.
        skip_confirmation: Skip interactive confirmation prompts.

    Returns:
        UpdateResult with status, version changes, and step details.

    Example:
        >>> result = run_update(channel=UpdateChannel.STABLE)
        >>> if result.status == "ok":
        ...     print(f"Updated: {result.before.version} -> {result.after.version}")
    """
    start = time.monotonic()

    # Detect install kind
    kind = _detect_install_kind(install_root)
    logger.info("Detected install kind: %s", kind.value)

    # Get current version
    before = _get_current_version(kind, install_root)

    if kind == InstallKind.GIT:
        result = _update_git(channel, tag, install_root)
    elif kind in (InstallKind.NPM, InstallKind.PNPM, InstallKind.BUN):
        result = _update_package(kind, channel, tag)
    else:
        return UpdateResult(
            status="error",
            mode=kind.value,
            reason="Cannot determine install method. "
            "Install via npm, pnpm, bun, or git.",
            before=before,
            duration_ms=(time.monotonic() - start) * 1000,
        )

    result.before = before
    result.duration_ms = (time.monotonic() - start) * 1000

    # Get version after update
    if result.status == "ok":
        result.after = _get_current_version(kind, install_root)

        if restart_after:
            _restart_gateway(result)

    return result


def format_update_result(result: UpdateResult, json_output: bool = False) -> str:
    """
    Format an update result for terminal display.

    Args:
        result: The update result to format.
        json_output: If True, return JSON format.

    Returns:
        Formatted string for terminal output.
    """
    if json_output:
        return json.dumps(
            {
                "status": result.status,
                "mode": result.mode,
                "reason": result.reason,
                "before": {"version": result.before.version, "sha": result.before.sha},
                "after": {"version": result.after.version, "sha": result.after.sha},
                "steps": [
                    {
                        "name": s.name,
                        "command": s.command,
                        "ok": s.ok,
                        "durationMs": s.duration_ms,
                    }
                    for s in result.steps
                ],
                "durationMs": result.duration_ms,
            },
            indent=2,
        )

    lines = []
    from src.utils.formatting import colorize, Colors, format_duration

    if result.status == "ok":
        lines.append(colorize("Update completed successfully", Colors.GREEN))
        if result.before.version and result.after.version:
            lines.append(
                f"  {result.before.version} -> {result.after.version}"
            )
    elif result.status == "no-update":
        lines.append("Already up to date")
        if result.before.version:
            lines.append(f"  Current version: {result.before.version}")
    elif result.status == "skipped":
        lines.append(colorize("Update skipped", Colors.YELLOW))
        if result.reason:
            lines.append(f"  Reason: {result.reason}")
    else:
        lines.append(colorize("Update failed", Colors.RED))
        if result.reason:
            lines.append(f"  Error: {result.reason}")

    # Step summary
    if result.steps:
        lines.append("")
        lines.append("Steps:")
        for step in result.steps:
            status = colorize("OK", Colors.GREEN) if step.ok else colorize("FAIL", Colors.RED)
            lines.append(
                f"  [{status}] {step.name} ({format_duration(step.duration_ms)})"
            )
            if not step.ok and step.stderr_tail:
                for err_line in step.stderr_tail.strip().split("\n")[-3:]:
                    lines.append(f"       {err_line}")

    lines.append(f"\nTotal: {format_duration(result.duration_ms)}")

    return "\n".join(lines)


# --- Internal Helpers ---


def _detect_install_kind(install_root: Optional[Path] = None) -> InstallKind:
    """Detect how OpenClaw was installed."""
    if install_root and (install_root / ".git").exists():
        return InstallKind.GIT

    # Check for global package manager installs
    for mgr, kind in [
        ("pnpm", InstallKind.PNPM),
        ("bun", InstallKind.BUN),
        ("npm", InstallKind.NPM),
    ]:
        if shutil.which(mgr):
            try:
                result = subprocess.run(
                    [mgr, "list", "-g", "openclaw"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode == 0 and "openclaw" in result.stdout:
                    return kind
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue

    # Fallback: check if npm is available
    if shutil.which("npm"):
        return InstallKind.NPM

    return InstallKind.UNKNOWN


def _get_current_version(
    kind: InstallKind, install_root: Optional[Path] = None
) -> VersionInfo:
    """Get the current installed version."""
    version = None
    sha = None

    # Try git SHA
    if kind == InstallKind.GIT and install_root:
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                cwd=str(install_root),
                timeout=5,
            )
            if result.returncode == 0:
                sha = result.stdout.strip()[:12]
        except (subprocess.TimeoutExpired, FileNotFoundError):
            pass

    # Try package version
    try:
        result = subprocess.run(
            ["openclaw", "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            version = result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    return VersionInfo(version=version, sha=sha)


def _run_step(
    name: str,
    command: list[str],
    cwd: Optional[str] = None,
    timeout: int = STEP_TIMEOUT_S,
) -> UpdateStepResult:
    """Execute a single update step and capture the result."""
    start = time.monotonic()
    cmd_str = " ".join(command)
    logger.info("Running step: %s (%s)", name, cmd_str)

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            cwd=cwd,
            timeout=timeout,
        )
        elapsed = (time.monotonic() - start) * 1000
        return UpdateStepResult(
            name=name,
            command=cmd_str,
            cwd=cwd or ".",
            duration_ms=elapsed,
            exit_code=result.returncode,
            stdout_tail=result.stdout[-8192:] if result.stdout else None,
            stderr_tail=result.stderr[-8192:] if result.stderr else None,
        )
    except subprocess.TimeoutExpired:
        elapsed = (time.monotonic() - start) * 1000
        return UpdateStepResult(
            name=name,
            command=cmd_str,
            cwd=cwd or ".",
            duration_ms=elapsed,
            exit_code=-1,
            stderr_tail=f"Step timed out after {timeout}s",
        )
    except FileNotFoundError as exc:
        elapsed = (time.monotonic() - start) * 1000
        return UpdateStepResult(
            name=name,
            command=cmd_str,
            cwd=cwd or ".",
            duration_ms=elapsed,
            exit_code=-1,
            stderr_tail=str(exc),
        )


def _update_git(
    channel: UpdateChannel,
    tag: Optional[str],
    install_root: Optional[Path],
) -> UpdateResult:
    """Update a git-based installation."""
    root = str(install_root) if install_root else "."
    steps: list[UpdateStepResult] = []

    # Fetch latest
    step = _run_step("Fetch updates", ["git", "fetch", "--all", "--prune", "--tags"], cwd=root)
    steps.append(step)
    if not step.ok:
        return UpdateResult(status="error", mode="git", steps=steps, reason="Git fetch failed")

    # Determine target
    if tag:
        target = tag
    elif channel == UpdateChannel.DEV:
        target = "origin/main"
    elif channel == UpdateChannel.BETA:
        # Find latest beta tag
        target = _resolve_channel_tag("beta", root)
    else:
        target = _resolve_channel_tag("stable", root)

    if not target:
        return UpdateResult(
            status="error", mode="git", steps=steps, reason="Could not resolve target version"
        )

    # Checkout/rebase to target
    if channel == UpdateChannel.DEV:
        step = _run_step("Rebase to main", ["git", "rebase", "origin/main"], cwd=root)
    else:
        step = _run_step("Checkout target", ["git", "checkout", target, "--detach"], cwd=root)
    steps.append(step)
    if not step.ok:
        return UpdateResult(status="error", mode="git", steps=steps, reason="Checkout failed")

    # Install dependencies
    for mgr in ["pnpm", "bun", "npm"]:
        if shutil.which(mgr):
            step = _run_step("Install dependencies", [mgr, "install"], cwd=root)
            steps.append(step)
            break

    # Build
    for mgr in ["pnpm", "npm"]:
        if shutil.which(mgr):
            step = _run_step("Build", [mgr, "run", "build"], cwd=root)
            steps.append(step)
            if not step.ok:
                return UpdateResult(status="error", mode="git", steps=steps, reason="Build failed")
            break

    return UpdateResult(status="ok", mode="git", steps=steps)


def _update_package(
    kind: InstallKind,
    channel: UpdateChannel,
    tag: Optional[str],
) -> UpdateResult:
    """Update a package-manager-based installation."""
    mgr = kind.value  # "npm", "pnpm", "bun"
    steps: list[UpdateStepResult] = []

    # Determine package spec
    if tag:
        spec = f"openclaw@{tag}"
    elif channel == UpdateChannel.BETA:
        spec = "openclaw@beta"
    else:
        spec = "openclaw@latest"

    # Run global install/update
    if kind == InstallKind.PNPM:
        cmd = ["pnpm", "add", "-g", spec]
    elif kind == InstallKind.BUN:
        cmd = ["bun", "add", "-g", spec]
    else:
        cmd = ["npm", "install", "-g", spec]

    step = _run_step("Install update", cmd)
    steps.append(step)

    if not step.ok:
        return UpdateResult(
            status="error",
            mode=mgr,
            steps=steps,
            reason=f"Package install failed: {step.stderr_tail}",
        )

    return UpdateResult(status="ok", mode=mgr, steps=steps)


def _resolve_channel_tag(channel: str, cwd: str) -> Optional[str]:
    """Resolve the latest git tag for a release channel."""
    try:
        if channel == "stable":
            # Latest non-prerelease tag matching vYYYY.M.D
            result = subprocess.run(
                ["git", "tag", "--sort=-version:refname", "-l", "v*"],
                capture_output=True,
                text=True,
                cwd=cwd,
                timeout=10,
            )
            if result.returncode == 0:
                for tag in result.stdout.strip().split("\n"):
                    tag = tag.strip()
                    if tag and "-" not in tag:
                        return tag
        elif channel == "beta":
            result = subprocess.run(
                ["git", "tag", "--sort=-version:refname", "-l", "v*-beta*"],
                capture_output=True,
                text=True,
                cwd=cwd,
                timeout=10,
            )
            if result.returncode == 0:
                tags = result.stdout.strip().split("\n")
                if tags and tags[0].strip():
                    return tags[0].strip()
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    return None


def _restart_gateway(result: UpdateResult) -> None:
    """Attempt to restart the gateway after update."""
    from src.restart.lifecycle import restart_gateway

    try:
        restart_ok = restart_gateway()
        if restart_ok:
            result.steps.append(
                UpdateStepResult(
                    name="Restart gateway",
                    command="daemon restart",
                    cwd=".",
                    duration_ms=0,
                    exit_code=0,
                )
            )
    except Exception as exc:
        logger.warning("Gateway restart failed: %s", exc)
