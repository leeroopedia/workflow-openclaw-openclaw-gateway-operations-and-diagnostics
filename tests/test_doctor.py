"""Tests for the doctor diagnostics module."""

import json
import pytest
from pathlib import Path
from unittest.mock import patch

from src.doctor.diagnostics import (
    run_doctor,
    format_doctor_report,
    DoctorReport,
    DiagnosticCheck,
    CheckStatus,
)


class TestDoctorReport:
    """Tests for DoctorReport data class."""

    def test_empty_report(self):
        report = DoctorReport()
        assert report.is_healthy
        assert report.passed == 0
        assert report.warnings == 0
        assert report.failures == 0

    def test_report_with_checks(self):
        report = DoctorReport(
            checks=[
                DiagnosticCheck(name="Check 1", status=CheckStatus.PASS, message="OK"),
                DiagnosticCheck(name="Check 2", status=CheckStatus.WARN, message="Warning"),
                DiagnosticCheck(name="Check 3", status=CheckStatus.FAIL, message="Failed"),
            ]
        )
        assert report.passed == 1
        assert report.warnings == 1
        assert report.failures == 1
        assert not report.is_healthy

    def test_all_passing(self):
        report = DoctorReport(
            checks=[
                DiagnosticCheck(name="Check 1", status=CheckStatus.PASS, message="OK"),
                DiagnosticCheck(name="Check 2", status=CheckStatus.PASS, message="OK"),
            ]
        )
        assert report.is_healthy
        assert report.passed == 2


class TestFormatDoctorReport:
    """Tests for doctor report formatting."""

    def test_json_output(self):
        report = DoctorReport(
            checks=[
                DiagnosticCheck(name="Test", status=CheckStatus.PASS, message="OK"),
            ]
        )
        output = format_doctor_report(report, json_output=True)
        data = json.loads(output)
        assert data["healthy"] is True
        assert len(data["checks"]) == 1
        assert data["checks"][0]["status"] == "pass"

    def test_text_output(self):
        report = DoctorReport(
            checks=[
                DiagnosticCheck(name="Test", status=CheckStatus.PASS, message="OK"),
            ]
        )
        output = format_doctor_report(report, json_output=False)
        assert "Doctor Report" in output
        assert "Test" in output


class TestRunDoctor:
    """Tests for the run_doctor function."""

    def test_run_with_missing_config(self, tmp_path):
        config_path = tmp_path / "nonexistent.json"
        report = run_doctor(
            config_path=config_path,
            gateway_host="127.0.0.1",
            gateway_port=19999,  # unlikely to be running
        )
        assert isinstance(report, DoctorReport)
        assert len(report.checks) > 0

        # Config check should fail
        config_check = next(
            (c for c in report.checks if "Config file" in c.name), None
        )
        assert config_check is not None
        assert config_check.status == CheckStatus.FAIL

    def test_run_with_valid_config(self, tmp_path):
        config_path = tmp_path / "openclaw.json"
        config_path.write_text(json.dumps({
            "gateway": {"mode": "local"},
            "auth": {"mode": "api-key", "apiKey": "test-key"},
        }))

        report = run_doctor(
            config_path=config_path,
            gateway_host="127.0.0.1",
            gateway_port=19999,
        )

        # Config and auth checks should pass
        config_check = next(
            (c for c in report.checks if "Config file" in c.name), None
        )
        assert config_check is not None
        assert config_check.status == CheckStatus.PASS

        auth_check = next(
            (c for c in report.checks if "Authentication" in c.name), None
        )
        assert auth_check is not None
        assert auth_check.status == CheckStatus.PASS
