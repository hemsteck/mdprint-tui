"""Redacted, shareable diagnostics for bug reports and support (M01/M12).

The report collects versions, renderer availability, job summary and structured
validation/audit failures without credentials.  Absolute filesystem paths, the user
home directory, temp directory and caller-supplied terms (for example printer names)
are replaced so the report can be pasted into an issue while still carrying useful
failure fingerprints.
"""
from __future__ import annotations

import os
import platform
import re
import sys
from pathlib import Path

_DRIVE_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s\"'<>|,;]*")
_UNC_PATH = re.compile(r"\\\\[^\\\s]+\\[^\s\"'<>|,;]*")


def _basename(text: str) -> str:
    cleaned = text.strip().rstrip(".,;:)]}")
    base = cleaned.replace("\\", "/").rsplit("/", 1)[-1]
    return base or "<path>"


def redact_text(text, *, redact: bool = True, extra_terms=(), home: str | None = None) -> str:
    """Return *text* with absolute paths and sensitive terms removed."""
    value = "" if text is None else str(text)
    if not redact:
        return value
    home = home or str(Path.home())
    if home:
        value = re.sub(re.escape(home), "<home>", value, flags=re.IGNORECASE)
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or ""
    if temp:
        value = re.sub(re.escape(temp), "<temp>", value, flags=re.IGNORECASE)

    def replace_drive(match):
        return "<path>/" + _basename(match.group(0))

    value = _DRIVE_PATH.sub(replace_drive, value)
    value = _UNC_PATH.sub(lambda m: "<path>/" + _basename(m.group(0)), value)
    for term in extra_terms or ():
        term = str(term or "").strip()
        if term:
            value = re.sub(re.escape(term), "<redacted>", value, flags=re.IGNORECASE)
    return value


def _redact_tree(value, *, redact: bool, extra_terms=(), home=None):
    if isinstance(value, str):
        return redact_text(value, redact=redact, extra_terms=extra_terms, home=home)
    if isinstance(value, dict):
        return {key: _redact_tree(item, redact=redact, extra_terms=extra_terms, home=home)
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_tree(item, redact=redact, extra_terms=extra_terms, home=home)
                for item in value]
    return value


def _renderer_info(redact: bool, extra_terms, home):
    from . import pipeline
    try:
        info = pipeline.doctor(with_cache=False)
    except Exception as error:  # diagnostics must still work on a broken install
        info = {"error": f"{type(error).__name__}: {error}"}
    browser = info.get("browser")
    summary = {
        "python": info.get("python"),
        "styles": info.get("styles"),
        "folds": info.get("folds"),
        "weasyprint": bool(info.get("weasyprint")),
        "warm_renderer": bool(info.get("warm_renderer")),
        "browser": _basename(browser) if browser else None,
    }
    if redact:
        summary["browser"] = redact_text(summary["browser"], extra_terms=extra_terms, home=home)
    else:
        summary["browser_path"] = str(browser) if browser else None
    try:
        from . import vivliostyle
        command, _cwd = vivliostyle.runtime()
        summary["vivliostyle"] = bool(command) and Path(command[0]).exists()
    except Exception:
        summary["vivliostyle"] = False
    return summary


def build_report(job=None, *, redact: bool = True, extra_terms=(), with_cache: bool = False) -> dict:
    """Build a JSON-serialisable diagnostics report; never includes credentials."""
    import mdprint

    from . import settings_schema, tokens
    from .spec import JOB_SCHEMA_VERSION

    home = str(Path.home())
    meta = {
        "mdprint": getattr(mdprint, "__version__", "unknown"),
        "python": sys.version.split()[0],
        "platform": {"system": platform.system(), "release": platform.release(),
                     "machine": platform.machine()},
        "frozen": bool(getattr(sys, "frozen", False)),
        "schema_version": JOB_SCHEMA_VERSION,
        "token_version": getattr(tokens, "TOKEN_VERSION", None),
        "token_count": len(settings_schema.fields.REGISTRY.all()),
        "registry_hash": settings_schema.registry_hash(),
    }
    renderers = _renderer_info(redact, extra_terms, home)
    report = {"diagnostics_version": 1, **meta, "renderers": renderers}
    if with_cache:
        try:
            from . import cache
            stats = cache.stats()
            report["cache"] = {"mb": stats.get("mb"), "files": stats.get("files"),
                               "kinds": sorted((stats.get("kinds") or {}).keys())}
        except Exception as error:
            report["cache"] = {"error": f"{type(error).__name__}"}

    if job is not None:
        issues = []
        try:
            from .validation import validation_issues
            for issue in validation_issues(job):
                issues.append({"code": issue.code, "severity": issue.severity,
                               "key": issue.key, "message": issue.message})
        except Exception as error:
            issues.append({"code": "diagnostics.validation", "severity": "warning",
                           "message": f"{type(error).__name__}: {error}"})
        report["job"] = {
            "mode": getattr(job, "mode", None),
            "paper": getattr(getattr(job, "sheet", None), "paper", None),
            "renderer": getattr(job, "renderer", None),
            "inputs": len(getattr(job, "inputs", []) or []),
            "issues": issues,
        }

    try:
        from . import audit
        audit_data = audit.run()
        failures = audit_data.get("failures")
        report["audit"] = {
            "ok": bool(audit_data.get("ok")),
            "failures": (list(failures) if isinstance(failures, (list, tuple)) else
                         ([] if failures is None else [str(failures)])),
        }
    except Exception as error:
        report["audit"] = {"ok": False, "failures": [f"{type(error).__name__}: {error}"]}

    return _redact_tree(report, redact=redact, extra_terms=extra_terms, home=home)


def format_report(report: dict) -> str:
    """Human-readable companion to the JSON report (also shareable)."""
    lines = ["mdprint diagnostics"]
    for key in ("mdprint", "python", "platform", "schema_version", "token_version",
                "token_count", "registry_hash", "frozen"):
        value = report.get(key)
        if isinstance(value, dict):
            value = " ".join(f"{k}={v}" for k, v in value.items() if v not in (None, ""))
        lines.append(f"  {key:16} {value}")
    renderers = report.get("renderers") or {}
    lines.append("  renderers")
    for key in ("python", "styles", "folds", "weasyprint", "warm_renderer", "browser",
                "browser_path", "vivliostyle"):
        if key in renderers:
            lines.append(f"    {key:14} {renderers.get(key)}")
    job = report.get("job")
    if isinstance(job, dict):
        lines.append("  job")
        for key in ("mode", "paper", "renderer", "inputs"):
            lines.append(f"    {key:14} {job.get(key)}")
        for issue in job.get("issues") or []:
            lines.append(f"    ! {issue.get('severity')} {issue.get('code')} "
                         f"{issue.get('key') or ''}: {issue.get('message')}")
    audit = report.get("audit") or {}
    lines.append(f"  audit ok         {audit.get('ok')}")
    for failure in audit.get("failures") or []:
        lines.append(f"    ! {failure}")
    return "\n".join(lines)
