"""Public facade for the Qt-free style doctor (Idea 7).

Core implementation lives in the small :mod:`mdprint.cssdoctor` package; this
facade keeps the documented ``mdprint.css_doctor`` import path stable.
"""
from __future__ import annotations

from . import geometry
from .cssdoctor import (
    CONTRAST_PAIRS,
    FIX_ACTIONS,
    LENGTH_PROPERTIES,
    SEVERITIES,
    Finding,
    Report,
    Surface,
    apply_fix,
    checked_fix,
    doctor_report,
    dry_run_fix,
    make_finding,
    proof_digest,
    validate_fix,
)
from .styles import get_style


def doctor(job=None, *, style=None, geom=None, html: str | None = None) -> Report:
    """Diagnose *job* (default: fresh default job); Qt-free entry point."""
    if job is None:
        from . import presets

        job = presets.default_job()
    if style is None:
        style = get_style(job.css.style_id or None)
    if geom is None:
        geom = geometry.resolve(job, style)
    return doctor_report(job, style, geom, html=html)


__all__ = [
    "CONTRAST_PAIRS", "FIX_ACTIONS", "Finding", "LENGTH_PROPERTIES", "Report",
    "SEVERITIES", "Surface", "apply_fix", "checked_fix", "doctor",
    "doctor_report", "dry_run_fix", "make_finding", "proof_digest", "validate_fix",
]
