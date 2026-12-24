"""Style doctor package: stable findings and safe fixes for CSS/variable hygiene."""
from .fixes import (
    FIX_ACTIONS,
    apply_fix,
    checked_fix,
    dry_run_fix,
    proof_digest,
    validate_fix,
)
from .report import SEVERITIES, Finding, Report, make_finding
from .rules import CONTRAST_PAIRS, LENGTH_PROPERTIES, Surface, doctor_report

__all__ = [
    "CONTRAST_PAIRS", "FIX_ACTIONS", "Finding", "LENGTH_PROPERTIES", "Report",
    "SEVERITIES", "Surface", "apply_fix", "checked_fix", "doctor_report",
    "dry_run_fix", "make_finding", "proof_digest", "validate_fix",
]
