# OpenClaw Gateway Operations and Diagnostics

> A Python toolkit for monitoring, diagnosing, updating, and maintaining running OpenClaw gateways.

## Overview

### What is this?

This repository implements the **Gateway Operations and Diagnostics** workflow for [OpenClaw](https://github.com/openclaw/openclaw) — an open-source AI agent platform that connects to messaging channels (Telegram, Discord, Slack, WhatsApp, etc.). After the gateway is installed and running, this toolkit provides the operational tools needed to keep it healthy: health checks, log inspection, configuration auditing, version updates, and service restarts.

### Why use this?

Running an always-on gateway that bridges multiple messaging channels to AI agents requires ongoing operational care. Without structured tooling, operators must manually SSH into machines, parse raw logs, guess at configuration problems, and juggle platform-specific service commands. This toolkit codifies OpenClaw's operational patterns into reusable, scriptable Python modules that work across macOS, Linux, and Windows.

### When to use this?

- **Routine monitoring**: Verify gateway health and channel connectivity
- **Troubleshooting**: Inspect logs, run diagnostics when messages stop flowing
- **Maintenance**: Update to new versions, restart after config changes
- **Automation**: Integrate health checks into monitoring pipelines or cron jobs

**Example use cases:**
- Check if all messaging channels are connected after a network change
- Stream gateway logs in real-time to debug a routing issue
- Run the doctor to audit configuration after upgrading to a new version
- Update from stable to beta channel and restart the gateway

---

## Quick Start

### Prerequisites

- Python 3.10+
- A running OpenClaw gateway (local or remote)
- `pip` for dependency installation
- Optional: `websocket-client` for full RPC support (falls back to HTTP otherwise)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-openclaw-openclaw-gateway-operations-and-diagnostics.git
cd workflow-openclaw-openclaw-gateway-operations-and-diagnostics
pip install -r requirements.txt
```

### Basic Usage

```bash
# Check gateway health
python scripts/check_health.py

# Inspect recent logs
python scripts/inspect_logs.py --limit 50

# Run diagnostics
python scripts/run_doctor.py

# Update to latest stable version
python scripts/update_gateway.py --channel stable

# Restart the gateway
python scripts/restart_gateway.py
```

---

## Project Structure

```
workflow-openclaw-openclaw-gateway-operations-and-diagnostics/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   └── default.yaml               # Default configuration values
├── src/
│   ├── __init__.py
│   ├── health/                     # Step 1: Health checking
│   │   ├── __init__.py
│   │   ├── checker.py              # Health snapshot collection
│   │   └── probe.py                # Low-level gateway probing
│   ├── logs/                       # Step 2: Log inspection
│   │   ├── __init__.py
│   │   ├── inspector.py            # Log tailing and streaming
│   │   └── parser.py               # Log line parsing (pino JSON + text)
│   ├── doctor/                     # Step 3: Diagnostics
│   │   ├── __init__.py
│   │   └── diagnostics.py          # Config audit and auto-fix
│   ├── update/                     # Step 4: Version updates
│   │   ├── __init__.py
│   │   └── updater.py              # Update orchestration
│   ├── restart/                    # Step 5: Service lifecycle
│   │   ├── __init__.py
│   │   └── lifecycle.py            # Start/stop/restart across platforms
│   ├── gateway/                    # Gateway status and discovery
│   │   ├── __init__.py
│   │   └── status.py               # Multi-target discovery and probing
│   └── utils/                      # Shared utilities
│       ├── __init__.py
│       ├── rpc.py                  # WebSocket RPC client
│       ├── platform.py             # Platform and init system detection
│       └── formatting.py           # Terminal output formatting
├── scripts/                        # CLI entry points
│   ├── check_health.py             # Step 1 entry point
│   ├── inspect_logs.py             # Step 2 entry point
│   ├── run_doctor.py               # Step 3 entry point
│   ├── update_gateway.py           # Step 4 entry point
│   └── restart_gateway.py          # Step 5 entry point
└── tests/
    ├── __init__.py
    ├── test_health.py
    ├── test_logs.py
    ├── test_doctor.py
    ├── test_formatting.py
    └── test_platform.py
```

**Why this structure?** The workflow has five distinct operational steps (health, logs, doctor, update, restart) that map directly to `src/` subdirectories. Each step is self-contained with its own data types and logic, while `src/utils/` provides shared infrastructure (RPC client, platform detection, formatting). The `scripts/` directory provides one entry point per step, each with `--help` and `--json` flags for both interactive and automated use.

---

## Configuration

All scripts use sensible defaults that match OpenClaw's own defaults. Override via command-line flags or by editing `config/default.yaml`.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `--host` | Gateway hostname or IP | `127.0.0.1` |
| `--port` | Gateway port | `18789` |
| `--token` | Gateway auth token | None (env: `OPENCLAW_GATEWAY_TOKEN`) |
| `--json` | JSON output mode | `false` |
| `--timeout` | Health check timeout (ms) | `10000` |

### Environment Variables

| Variable | Description |
|----------|-------------|
| `OPENCLAW_GATEWAY_TOKEN` | Authentication token for gateway RPC |
| `OPENCLAW_CONFIG_DIR` | Override config directory (default: `~/.openclaw`) |

---

## Detailed Usage

### Step 1: Check Health

Query the gateway health endpoint and channel status:

```bash
# Basic health check
python scripts/check_health.py

# Check a remote gateway
python scripts/check_health.py --host 192.168.1.10 --port 18789

# JSON output for monitoring pipelines
python scripts/check_health.py --json

# Skip channel probing (faster but less detail)
python scripts/check_health.py --no-probe
```

**Programmatic usage:**

```python
from src.health import check_health

summary = check_health(host="127.0.0.1", port=18789)
print(f"OK: {summary.ok}")
print(f"Channels: {summary.connected_channels}/{summary.total_channels}")
for ch in summary.channels:
    for acc in ch.accounts:
        print(f"  {ch.label}/{acc.account_id}: linked={acc.linked}")
```

### Step 2: Inspect Logs

View recent logs or stream in real-time:

```bash
# Tail last 200 log entries
python scripts/inspect_logs.py

# Follow mode (stream continuously)
python scripts/inspect_logs.py --follow

# Filter by level
python scripts/inspect_logs.py --level warn

# Read from a specific file
python scripts/inspect_logs.py --file /tmp/openclaw/openclaw-2026-02-06.log

# JSON output
python scripts/inspect_logs.py --json
```

### Step 3: Run Doctor

Audit configuration and gateway health:

```bash
# Run all diagnostic checks
python scripts/run_doctor.py

# Auto-fix safe issues
python scripts/run_doctor.py --fix

# JSON output
python scripts/run_doctor.py --json

# Specify config path
python scripts/run_doctor.py --config /path/to/openclaw.json
```

**Checks performed:**
- Configuration file exists and is valid JSON
- Gateway mode is set (local/remote)
- Authentication is configured
- Security policies (flags risky "open" DM policies)
- Gateway service is installed
- Gateway is reachable and healthy
- State and log directories exist

### Step 4: Update Gateway

Upgrade OpenClaw to a new version:

```bash
# Check for updates only
python scripts/update_gateway.py --check-only

# Update to latest stable
python scripts/update_gateway.py --channel stable

# Update to beta channel
python scripts/update_gateway.py --channel beta

# Install a specific version
python scripts/update_gateway.py --tag v2025.2.1

# Update and restart
python scripts/update_gateway.py --restart --yes
```

**Update channels:**
- `stable`: Tagged releases only (npm dist-tag `latest`)
- `beta`: Prerelease versions (npm dist-tag `beta`)
- `dev`: Latest `main` branch (git-based installs)

### Step 5: Restart Gateway

Manage the gateway service lifecycle:

```bash
# Restart the gateway
python scripts/restart_gateway.py

# Stop the gateway
python scripts/restart_gateway.py --stop

# Check service status
python scripts/restart_gateway.py --status

# JSON output
python scripts/restart_gateway.py --status --json
```

**Platform support:**
- macOS: launchd (LaunchAgent)
- Linux: systemd (user service)
- Windows: schtasks (Scheduled Task)

---

## Development

### Running Tests

```bash
# Install test dependencies
pip install -r requirements.txt

# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=term-missing

# Run specific test file
pytest tests/test_logs.py -v
```

### Code Style

- Type hints on all function signatures
- Docstrings with Args/Returns/Examples on public functions
- `logging` module for operational output (not `print`)

---

## Workflow Execution Diagram

```
Check Health ──> Issues Found? ──Yes──> Inspect Logs ──> Run Doctor
     │                                                       │
     │ No                                               Update Needed?
     │                                                   │         │
     v                                                  Yes        No
System Healthy                                           │         │
                                                         v         v
                                                  Update Version   │
                                                         │         │
                                                         v         │
                                                  Restart Gateway <─┘
                                                         │
                                                         └──> Check Health (loop)
```

---

## References

- [OpenClaw Repository](https://github.com/openclaw/openclaw)
- [Gateway Documentation](https://docs.openclaw.ai/gateway)
- [Doctor Documentation](https://docs.openclaw.ai/gateway/doctor)
- [Health Check Documentation](https://docs.openclaw.ai/gateway/health)
- [Logging Documentation](https://docs.openclaw.ai/gateway/logging)
- [Troubleshooting Guide](https://docs.openclaw.ai/gateway/troubleshooting)

---

## License

MIT
