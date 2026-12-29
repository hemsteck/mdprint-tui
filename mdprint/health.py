"""Unified Qt-free health report for `mdprint health`.

Reuses the existing diagnostics/audit/cache/font/store probes instead of
duplicating their rules.  The report is plain JSON-serialisable data; text and
JSON output share exactly the same checks and exit policy.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import diagnostics

STATUS_ICON = {"ok": "ok", "warn": "warn", "fail": "FAIL", "unknown": "unknown"}


def _check(check_id: str, status: str, summary: str, *, action: str = "",
           detail: dict | None = None) -> dict:
    return {"id": check_id, "status": status, "summary": summary,
            "action": action, "detail": detail or {}}


def _renderer_check(report: dict) -> dict:
    renderers = report.get("renderers") or {}
    browser = renderers.get("browser")
    weasy = bool(renderers.get("weasyprint"))
    if browser:
        return _check("renderer", "ok", f"chromium found ({browser})",
                      detail={"browser": browser, "weasyprint": weasy,
                              "vivliostyle": bool(renderers.get("vivliostyle"))})
    if weasy:
        return _check("renderer", "ok", "weasyprint found",
                      detail={"browser": None, "weasyprint": True,
                              "vivliostyle": bool(renderers.get("vivliostyle"))})
    return _check("renderer", "fail", "no Chromium/Edge and no WeasyPrint",
                  action="install Chrome/Edge or the optional WeasyPrint package")


def _fonts_check() -> dict:
    try:
        from . import fonts
        from .styles import get_style
        style = get_style(None)
        stack = style.var("--mdp-body-font") or ""
        warn = fonts.missing_installed(stack, label="body text")
        notes = fonts.stack_notes({"body text": stack})
        face = (stack or "").split(",")[0].strip().strip("\"'")
        if warn:
            return _check("fonts", "warn", warn,
                          action="install the body font or choose another style",
                          detail={"body_font": stack})
        if notes:
            return _check("fonts", "warn", notes[0], detail={"body_font": stack})
        return _check("fonts", "ok", f"'{face}' is installed",
                      detail={"body_font": stack})
    except Exception as error:                       # probe must never crash health
        return _check("fonts", "unknown", f"could not inspect fonts: {type(error).__name__}")


def _settings_store_check() -> dict:
    try:
        from . import presets
        target = presets.store_path()
        probe_dir = target.parent
        while not probe_dir.exists() and probe_dir != probe_dir.parent:
            probe_dir = probe_dir.parent
        probe = probe_dir / f".mdprint-write-probe-{os.getpid()}"
        try:
            probe.write_text("", encoding="utf-8")
            probe.unlink()
            return _check("settings_store", "ok", f"writable — {target}",
                          detail={"store": str(target)})
        except OSError as error:
            return _check("settings_store", "fail", f"not writable — {error}",
                          action="check permissions/free space for the settings store",
                          detail={"store": str(target)})
    except Exception as error:
        return _check("settings_store", "unknown",
                      f"could not inspect settings store: {type(error).__name__}")


def _audit_check(report: dict) -> dict:
    audit_data = report.get("audit") or {}
    failures = audit_data.get("failures") or []
    if audit_data.get("ok") and not failures:
        return _check("audit", "ok", "clean", detail={"failures": []})
    detail = {"failures": list(failures)}
    if failures:
        return _check("audit", "fail", f"{len(failures)} hard failure(s): " + "; ".join(
            str(f) for f in failures[:3]), action="run `mdprint audit` for details",
            detail=detail)
    return _check("audit", "fail", "audit reported a failure",
                  action="run `mdprint audit` for details", detail=detail)


def _cache_check(report: dict) -> dict:
    from .cache import DEFAULT_BUDGET_MB
    cache = report.get("cache") or {}
    if cache.get("error"):
        return _check("cache", "unknown", f"cache size unavailable ({cache['error']})")
    mb = cache.get("mb")
    if mb is None:
        return _check("cache", "unknown", "cache size unavailable")
    detail = {"mb": mb, "files": cache.get("files"),
              "kinds": list(cache.get("kinds") or [])}
    if float(mb) > DEFAULT_BUDGET_MB:
        return _check("cache", "warn",
                      f"{mb} MB in {cache.get('files', 0)} files over the "
                      f"{DEFAULT_BUDGET_MB:g} MB budget",
                      action="run `mdprint tidy --apply` (or `mdprint cache --prune`)",
                      detail=detail)
    return _check("cache", "ok", f"{mb} MB in {cache.get('files', 0)} files",
                  detail=detail)


def _styles_check(report: dict) -> dict:
    count = (report.get("renderers") or {}).get("styles")
    if count is None:
        return _check("styles", "unknown", "style count unavailable")
    if count <= 0:
        return _check("styles", "fail", "no styles found",
                      action="check the styles directory / `mdprint styles`")
    folds = bool((report.get("renderers") or {}).get("folds"))
    return _check("styles", "ok", f"{count} style(s) loaded",
                  detail={"styles": count, "folds": folds})


def _job_check(job_path: str | Path | None) -> tuple[dict | None, object | None]:
    if not job_path:
        return None, None
    try:
        from .spec import Job
        job = Job.load(job_path)
    except Exception as error:
        return _check("job", "fail", f"cannot load job {job_path}: {error}",
                      action="fix the job JSON or path",
                      detail={"path": str(job_path)}), None
    try:
        from .validation import validation_issues
        issues = list(validation_issues(job))
    except Exception as error:
        return _check("job", "unknown",
                      f"could not validate job: {type(error).__name__}",
                      detail={"path": str(job_path)}), job
    errors = [i for i in issues if getattr(i, "severity", "") == "error"]
    warnings = [i for i in issues if getattr(i, "severity", "") != "error"]
    detail = {"path": str(job_path), "issues": [
        {"code": i.code, "severity": i.severity, "message": i.message} for i in issues]}
    if errors:
        return _check("job", "fail", f"{len(errors)} error(s) in job",
                      action="run `mdprint validate` or fix the reported fields",
                      detail=detail), job
    if warnings:
        return _check("job", "warn", f"{len(warnings)} warning(s) in job",
                      action="review the reported job fields", detail=detail), job
    return _check("job", "ok", "job loads and validates", detail=detail), job


def build_health(job_path: str | Path | None = None,
                 *, report: dict | None = None) -> dict:
    """Build the unified health report (Qt-free)."""
    if report is None:
        report = diagnostics.build_report(redact=False, with_cache=True)
    checks = [
        _renderer_check(report),
        _fonts_check(),
        _settings_store_check(),
        _audit_check(report),
        _cache_check(report),
        _styles_check(report),
    ]
    job_check, job = _job_check(job_path)
    if job_check is not None:
        checks.append(job_check)
    ok = not any(c["status"] == "fail" for c in checks)
    return {
        "health_version": 1,
        "ok": ok,
        "mdprint": report.get("mdprint"),
        "python": report.get("python"),
        "schema_version": report.get("schema_version"),
        "frozen": report.get("frozen"),
        "checks": checks,
        "job": ({ "mode": job.mode, "paper": job.sheet.paper,
                  "renderer": job.renderer, "inputs": len(job.inputs)}
                if job is not None else None),
    }


def exit_code(report: dict, *, strict: bool = False) -> int:
    if not report.get("ok"):
        return 1
    if strict and any(c["status"] in ("warn", "unknown") for c in report.get("checks", [])):
        return 1
    return 0


def format_health(report: dict) -> str:
    """Human-readable health summary."""
    checks = report.get("checks") or []
    counts = {key: sum(1 for c in checks if c["status"] == key)
              for key in ("ok", "warn", "fail", "unknown")}
    head = "OK" if report.get("ok") else "ATTENTION"
    lines = [f"mdprint health — {head} (mdprint {report.get('mdprint')}, "
             f"python {report.get('python')}, schema {report.get('schema_version')})"]
    for check in checks:
        icon = STATUS_ICON.get(check["status"], check["status"])
        lines.append(f"  {icon:<7} {check['id']:<15} {check['summary']}")
        if check.get("action"):
            lines.append(f"          -> {check['action']}")
    lines.append(f"  {counts['ok']} ok · {counts['warn']} warn · "
                 f"{counts['fail']} fail · {counts['unknown']} unknown")
    return "\n".join(lines)


def cmd_health(args) -> int:
    """CLI entry point for `mdprint health`."""
    job_path = getattr(args, "job", None)
    try:
        report = build_health(job_path)
    except Exception as error:
        print(f"mdprint health: {error}")
        return 2
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_health(report))
    return exit_code(report, strict=bool(getattr(args, "strict", False)))


__all__ = ["build_health", "cmd_health", "exit_code", "format_health"]
