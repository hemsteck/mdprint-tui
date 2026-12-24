"""CLI command for redacted shareable diagnostics."""
from __future__ import annotations

import json
from pathlib import Path


def _diagnostics_job(path: str):
    if not path:
        return None
    from .spec import Job
    return Job.load(Path(path).expanduser())


def cmd_diagnostics(args) -> int:
    from .diagnostics import build_report, format_report

    try:
        job = _diagnostics_job(getattr(args, "job", "") or "")
    except (OSError, ValueError, KeyError) as error:
        print(f"error: could not load job: {error}", file=__import__("sys").stderr)
        return 2
    terms = [term.strip() for term in
             str(getattr(args, "redact_terms", "") or "").split(",") if term.strip()]
    report = build_report(job, redact=not getattr(args, "no_redact", False),
                          extra_terms=terms, with_cache=bool(getattr(args, "cache", False)))
    text = (json.dumps(report, indent=2, ensure_ascii=False)
            if getattr(args, "json", False) else format_report(report))
    if getattr(args, "output", ""):
        target = Path(args.output).expanduser()
        target.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {target}")
        if not getattr(args, "quiet", False):
            print(text)
        return 0
    print(text)
    return 0


def add_diagnostics_command(sub) -> None:
    parser = sub.add_parser(
        "diagnostics", help="print a redacted diagnostic report for sharing/support")
    parser.add_argument("--job", default="", help="include a job summary and validation findings")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON")
    parser.add_argument("--cache", action="store_true", help="include cache size summary")
    parser.add_argument("--no-redact", action="store_true",
                        help="keep absolute paths (local use only)")
    parser.add_argument("--redact-terms", default="",
                        help="comma-separated extra terms to replace (e.g. printer names)")
    parser.add_argument("-o", "--output", default="", help="write report to this file")
    parser.add_argument("--quiet", action="store_true", help="with -o, do not also print")
    parser.set_defaults(func=cmd_diagnostics)
