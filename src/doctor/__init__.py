"""
Gateway diagnostics and configuration auditing.

Performs comprehensive checks on gateway configuration, state,
authentication, and service health — with optional auto-fix.
"""

from src.doctor.diagnostics import run_doctor, DoctorReport, DiagnosticCheck

__all__ = ["run_doctor", "DoctorReport", "DiagnosticCheck"]
