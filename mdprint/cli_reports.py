"""CLI report/diagnostic command bodies; re-exported by cli_commands."""
from __future__ import annotations

import json
import sys

from . import cache as cachelib
from . import pipeline
from .cli_integrations import cmd_ai_style as cmd_ai_style
from .cli_integrations import cmd_github as cmd_github
from .cli_support import (
    _explain_value,
    _health_line,
    _print_diff_report,
    _write_settings_docs,
    job_from_args,
)
from .styles import get_style


def cmd_settings(args) -> int:
    """Print the field table: every setting, with the name `--set` takes."""
    from . import fields as F
    if getattr(args, "docs", False):
        path = _write_settings_docs()
        print(f"Wrote {path}")
        return 0
    needle = str(getattr(args, "grep", "") or "").lower()
    tab = str(getattr(args, "tab", "") or "").lower()
    kind = str(getattr(args, "kind", "") or "").lower()
    fields = [f for f in F.FIELDS
              if (not tab or f.tab.lower() == tab)
              and (not kind or f.kind.lower() == kind)
              and (not needle or needle in f"{f.key} {f.label}".lower())]
    if getattr(args, "keys", False):
        for field in fields:
            print(field.key)
        return 0
    if not fields:
        print("no setting matches")
        return 1
    width = max(len(f.key) for f in fields)
    tab_width = max(len(f.tab) for f in fields)
    current = None
    for field in fields:
        if field.tab != current:
            current = field.tab
            print(f"\n# {current}")
        choices = f"  [{' | '.join(field.choices)}]" if field.choices else ""
        print(f"  {field.key:<{width}}  {field.kind:<{tab_width}}  {field.label}{choices}")
    first = fields[0]
    example = first.choices[0] if first.choices else "1"
    print(f"\n{len(fields)} settings — mdprint --set KEY=VALUE, e.g. --set {first.key}={example}")
    return 0


def cmd_explain(args) -> int:
    """Explain one setting: the value in force, the layer that decided it, what every other
    catalogue style would give, and which front ends expose it.

    The value and its ``source`` come from `cssbuild.css_variables` — the same table the GUI
    reads — so this cannot drift from what a build actually uses.  A *virtual* key is honest
    about having no single source.
    """
    from . import fields as F

    key = str(args.key).strip()
    field = F.FIELDS_BY_KEY.get(key)
    if field is None:
        import difflib
        print(f"no such setting: {key}")
        near = difflib.get_close_matches(key, list(F.FIELDS_BY_KEY), n=4, cutoff=0.6)
        if near:
            print("  did you mean " + ", ".join(near) + "?")
        print("  `mdprint settings` lists every setting")
        return 2

    job = job_from_args(args)
    from .setting_info import explain
    preset_name = {"output": args.imposition, "format": args.format_preset}.get(field.group, "")
    value_text, layer, style_id = explain(job, key, preset_name)
    var = field.var
    print(f"{key}  —  {field.label}")
    print(f"  value in force   {value_text}")
    print(f"  decided by       {layer}")
    if var:
        print(f"  css variable     {var}")
    default = F.spec_default(key)
    if default not in ("", None):
        print(f"  spec default     {default}")
    if field.choices:
        print(f"  choices          {' | '.join(field.choices)}")

    if var:
        print(f"\nwhat each catalogue style would give ({var}):")
        from .styles import base_vars, load_styles
        base = base_vars()
        for s in load_styles(job.css.style_dir or None):
            declared = s.var(var)
            shown = declared if declared is not None else base.get(var)
            origin = "style" if declared is not None else "base default"
            mark = "   ← current" if s.id == style_id else ""
            print(f"  {s.id:22} {_explain_value(shown):32} {origin}{mark}")
    else:
        print("\nwhat each catalogue style would give:")
        print("  (no CSS variable — the stylesheets do not set this; it comes from the "
              "job/spec alone)")

    print("\nfront ends that expose it:")
    print(f"  CLI      --set {key}=…" + (f"   [{field.kind}]" if field.kind else ""))
    print(f"  serve    /set?{key}=…")
    print(f"  GUI      a row in the “{field.tab}” section")
    return 0


def cmd_audit(args) -> int:
    """Print the project's own measurements; exit non-zero only when a threshold is exceeded."""
    from . import audit
    data = audit.run()
    if getattr(args, "json", False):
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(audit.text_report(data))
    return 0 if data["ok"] else 1


def cmd_doctor(args) -> int:
    from . import audit
    info = pipeline.doctor()
    try:
        audit_data = audit.run()
    except Exception:
        audit_data = {"failures": None}
    print(_health_line(info, audit_data))
    print()
    for k, v in info.items():
        print(f"{k:12} {v}")
    return 0 if info.get("browser") and info.get("styles") else 2


def cmd_cache(args) -> int:
    """Show and shrink the scratch cache (previews, style samples, browser profiles)."""
    root = cachelib.cache_dir(args.dir or None)
    before = cachelib.stats(root)
    report = None
    if args.clear:
        report = cachelib.clear(root)
    elif args.prune:
        report = cachelib.prune(root, budget_mb=args.max_mb)
    after = cachelib.stats(root)
    if args.json:
        print(json.dumps({"before": before, "after": after, "report": report},
                         ensure_ascii=False, indent=2))
        return 0
    print(f"Cache: {root}")
    print(f"  {after['mb']:.1f} MB in {after['files']} files")
    for kind, bucket in sorted(after["kinds"].items()):
        print(f"    {kind:9} {bucket['mb']:7.1f} MB  {bucket['files']:5} files")
    if report is not None:
        print("  " + cachelib.describe(report))
    elif before["mb"] > args.max_mb:
        print(f"  over budget ({args.max_mb:.0f} MB) – `mdprint cache --prune` cleans up")
    if not args.stats:
        print("  Actions: --prune (delete the oldest) · --clear (delete everything)")
    return 0


def cmd_diff(args) -> int:
    """Compare two finished PDFs: exit 0 identical, 1 differ, 2 a file cannot be read."""
    from . import pdfdiff
    infos = [pdfdiff.read_pdf(p) for p in args.pdfs]
    broken = [info for info in infos if not info.ok]
    if broken:
        for info in broken:
            print(f"cannot read {info.path}: {info.error}", file=sys.stderr)
        if args.json:
            print(json.dumps({"error": "unreadable",
                              "files": [info.as_dict() for info in infos]},
                             indent=2, ensure_ascii=False))
        return 2
    result = pdfdiff.compare(infos[0], infos[1])
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        _print_diff_report(result)
    return 0 if result["identical"] else 1


def cmd_preflight(args) -> int:
    """Read a finished PDF and report what a print shop would reject it for.

    Exit 0 when the file has no hard defect, 1 when it has one (an image below 100 dpi, a font
    with no program at all), 2 when the PDF cannot be read at all — the same ladder `diff`
    uses, so a script can tell "fine" from "rejected" from "not a PDF".
    """
    from . import preflight
    report = preflight.read(args.pdf)
    profile_name = getattr(args, "profile", "office") or "office"
    verdict = preflight.evaluate(report, profile_name)
    if args.json:
        data = report.as_dict()
        data["profile"] = verdict.as_dict()
        data["ok"] = verdict.ok
        print(json.dumps(data, indent=2, ensure_ascii=False))
    elif report.error:
        pass
    elif verdict.profile.name == "office":
        print(preflight.report_text(report), end="")
    else:
        print(preflight.profile_text(verdict), end="")
    if report.error:
        print(f"cannot read {args.pdf}: {report.error}", file=sys.stderr)
        return 2
    if verdict.blocked:
        return 1
    if getattr(args, "fail_on_warning", False) and verdict.warnings:
        return 1
    return 0


def cmd_printlog(args) -> int:
    """Read the print-run log back: the builds and the actual prints, oldest first."""
    from . import printlog
    path = printlog.log_path()
    tail = int(getattr(args, "tail", 20) or 0)
    records = printlog.read(tail=tail)
    for pair in (getattr(args, "note", None) or []):
        index = int(pair[0])
        if not 1 <= index <= len(records):
            print(f"History entry {index} is out of range (1-{len(records)}).", file=sys.stderr)
            return 2
        try:
            printlog.set_note(records[index - 1], str(pair[1] or ""))
        except OSError as error:
            print(f"Could not save note: {error}", file=sys.stderr)
            return 2
        print(f"Note {'saved' if str(pair[1] or '').strip() else 'cleared'} for history entry {index}.")
    records = printlog.read_with_notes(tail=tail)
    if args.json:
        print(json.dumps({"path": str(path), "notes_path": str(printlog.notes_path()),
                          "records": records}, indent=2, ensure_ascii=False))
        return 0
    print(f"Print log: {path}")
    if not records:
        print("  no entries yet \u2014 build or print once to start the log")
        return 0
    target = None
    if getattr(args, "latest", False):
        target = records[-1]
    elif getattr(args, "open", None) is not None:
        index = int(args.open)
        if not 1 <= index <= len(records):
            print(f"History entry {index} is out of range (1-{len(records)}).", file=sys.stderr)
            return 2
        target = records[index - 1]
    for number, record in enumerate(records, start=1):
        print(f"  {number}. " + printlog.describe(record))
    print(f"  {len(records)} entr{'y' if len(records) == 1 else 'ies'}"
          + (f" (last {tail})" if tail and len(records) == tail else ""))
    if target is not None:
        try:
            opened = printlog.open_record(target)
        except (OSError, FileNotFoundError) as error:
            print(f"Could not open proof PDF: {error}", file=sys.stderr)
            return 2
        print(f"Opened proof PDF: {opened}")
    return 0


def cmd_lint(args) -> int:
    """Flag structure problems a reader will hit; exit non-zero on an error-class finding."""
    from . import lint as lintlib
    job = job_from_args(args)
    paths = list(job.inputs)
    if not paths:
        raise SystemExit("Please specify at least one Markdown file.")
    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    findings = lintlib.lint_files(paths, job=job, style=style)
    if args.json:
        print(json.dumps([f.as_dict() for f in findings], indent=2, ensure_ascii=False))
    else:
        print(lintlib.report_text(findings, paths=paths))
    return 1 if lintlib.has_errors(findings) else 0
