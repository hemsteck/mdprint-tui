"""CLI commands for the style doctor (Idea 7)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _load_job(path: str):
    if not path:
        from . import presets

        return presets.default_job()
    from .spec import Job

    return Job.load(Path(path).expanduser())


def _draft_html(job, style, geom, html_path: str = "") -> str | None:
    if html_path:
        return Path(html_path).expanduser().read_text(encoding="utf-8")
    if not job.inputs:
        return None
    path = Path(job.inputs[0]).expanduser()
    if not path.is_file():
        return None
    try:
        from .typesetting import Document

        document = Document(job, path, style, geom)
        html, _stats = document.typeset()
        return html
    except Exception:
        return None


def cmd_css(args) -> int:
    from . import css_doctor, geometry
    from .styles import get_style

    command = getattr(args, "css_command", "") or ""
    if command != "doctor":
        print("mdprint: 'css' needs a subcommand (try `mdprint css --help`)", file=sys.stderr)
        return 2
    try:
        job = _load_job(getattr(args, "job", "") or "")
        for name in getattr(args, "inputs", []) or []:
            job.inputs.append(str(name))
        style = get_style(getattr(args, "style", "") or job.css.style_id or None)
        geom = geometry.resolve(job, style)
        html = _draft_html(job, style, geom, getattr(args, "html", "") or "")
        report = css_doctor.doctor(job, style=style, geom=geom, html=html)
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        summary = report.summary()
        counts = summary["by_severity"]
        print("mdprint css doctor")
        print(f"  {summary['findings']} finding(s) · {counts['error']} error(s) · "
              f"{counts['warning']} warning(s) · {counts['info']} info")
        for item in report.findings:
            fix = f" · fix: {item.fix.get('label') or item.fix.get('action')}" if item.fix else ""
            print(f"  {item.severity:<7} {item.code:<22} {item.layer}:{item.line}:{item.column}  "
                  f"{item.message}{fix}")
        if not report.findings:
            print("  No style findings.")
    return 0 if report.ok else 1


def add_css_commands(sub) -> None:
    """Register the ``mdprint css doctor`` command group."""
    parser = sub.add_parser("css", help="style CSS diagnostics (doctor)")
    inner = parser.add_subparsers(dest="css_command")
    parser.set_defaults(func=cmd_css)

    doctor = inner.add_parser("doctor", help="diagnose style tokens, overrides and CSS layers")
    doctor.add_argument("inputs", nargs="*", help="Markdown input(s) used for selector checks")
    doctor.add_argument("--job", default="", help="job JSON (default: default job)")
    doctor.add_argument("--style", default="", help="style ID or name (default: job style)")
    doctor.add_argument("--html", default="", help="draft HTML file for selector.empty checks")
    doctor.add_argument("--json", action="store_true", help="machine-readable JSON report")
    doctor.set_defaults(func=cmd_css)
