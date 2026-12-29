"""The `cmd_*` command bodies behind `python -m mdprint <command> …`.

`cli.py` owns the argument parser and `main`; every command body lives here and
the parsed-arguments-to-`Job` helpers it shares live in `cli_support`, so no one
module holds both the dispatch table and 640 lines of command bodies.  Every name
is re-exported from `cli.py`, so `from mdprint.cli import cmd_build` keeps working.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from . import pipeline, planinfo, printout
from .cli_integrations import cmd_ai_style as cmd_ai_style
from .cli_integrations import cmd_github as cmd_github
from .cli_support import (
    _write_proof_sheets,
    job_from_args,
)
from .geometry import resolve as resolve_geometry
from .impose import plan_text
from .styles import get_style


def cmd_build(args) -> int:
    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")
    # In JSON mode stdout carries exactly ONE document (the result array); every human
    # line — progress, the summary, warnings, bundle notes — goes to stderr instead.
    human = sys.stderr if args.json else sys.stdout
    if args.save_job:
        job.save(args.save_job)
        print(f"Job saved: {args.save_job}", file=human)

    def progress(stage: str, detail: str = ""):
        if not args.quiet:
            print(f"  [{stage:9}] {detail}", file=human)

    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    results = pipeline.build_job(job, progress=progress, style=style)
    errors = [r for r in results if not r.print_pdf]
    for r in results:
        if r.print_pdf:
            print(f"\n{Path(r.source).name}: {r.summary()}", file=human)
            for w in r.warnings:
                print(f"  ! {w}", file=human)
        else:
            # a failed input is named with its reason, even under --quiet and in JSON mode:
            # a batch that hides its failure reads like a batch that had nothing to do
            reason = "; ".join(str(w) for w in r.warnings if w) or "build failed"
            print(f"\n{Path(r.source).name}: FAILED — {reason}", file=sys.stderr)
    if getattr(args, "proof", False):
        _write_proof_sheets(job, results, style, quiet=args.quiet, stream=human)
    if getattr(args, "bundle", ""):
        from . import bundle as bundle_mod
        info = bundle_mod.build_bundle(args.bundle, job, results, style=style)
        print(f"\nBundle: {info['path']}", file=human)
        print(f"  {info['size']:,} bytes · {len(info['members'])} member(s)", file=human)
        for name in info["members"]:
            print(f"    {name}", file=human)
    if args.json:
        print(json.dumps([r.as_dict() for r in results], indent=2, ensure_ascii=False))
    return 1 if errors else 0


def cmd_watch(args) -> int:
    """Rebuild whenever an input or dependency changes — the edit loop.

    Watches Markdown chapters, local referenced assets/embeds, CSS files and recursive
    local ``@import`` targets, style/font/vault folders and the loaded job file, including
    missing files that later appear.  Generated output in ``--out`` is ignored.  A settle
    window coalesces rapid editor saves.  A bounded run (`--iterations N`) returns the
    status of the **last attempt**: 0 when the final build succeeded, non-zero when it
    failed (an exception, a `SystemExit`, or a build that returned non-zero).  An unbounded
    run keeps watching after a failed build and returns 0 on Ctrl+C.
    """
    import time

    from . import watch as watchlib

    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")
    paths = [Path(p) for p in job.inputs]
    for path in paths:
        if not path.exists():
            print(f"  ! {path} does not exist yet — waiting for it", file=sys.stderr)
    interval = max(0.2, float(args.interval))
    limit = max(0, int(args.iterations or 0))
    settle = max(0.0, float(getattr(args, "settle", 0.2) or 0))
    job_path = getattr(args, "job", "") or ""
    out_dir = getattr(args, "out", "") or getattr(job, "output_dir", "") or ""
    ignored = [getattr(args, "bundle", "") or "", getattr(args, "save_job", "") or ""]

    def entries():
        return watchlib.dependencies(
            job, job_path=job_path or None, style_folder=job.css.style_dir or None,
            out_dir=out_dir or None, ignore_paths=ignored)

    deps = entries()
    print(f"Watching {len(deps)} dependenc{'y' if len(deps) == 1 else 'ies'}"
          f" ({len(paths)} input(s)) every {interval:g}s"
          + (f", stopping after {limit} build(s)" if limit else " — Ctrl+C to stop"))
    seen: dict | None = None
    builds = 0
    last_status = 0
    try:
        while True:
            state = watchlib.snapshot(deps)
            changed = seen is None or state != seen
            if changed and seen is not None and settle:
                # Coalesce rapid editor saves before the rebuild.
                time.sleep(settle)
                deps = entries()
                state = watchlib.snapshot(deps)
                changed = state != seen
            if changed:
                reasons = watchlib.changes(seen, state, deps)
                seen = state
                builds += 1
                trigger = f" — {', '.join(reasons)}" if reasons else ""
                print(f"\n--- build {builds} — {time.strftime('%H:%M:%S')}{trigger} ---")
                try:
                    result = cmd_build(args)
                    last_status = int(result or 0)
                except SystemExit as exc:           # a bad job must not end the watch
                    last_status = 1 if exc.code not in (0, None) else 0
                    if last_status:
                        print(f"  ! build stopped: {exc}", file=sys.stderr)
                except Exception as exc:            # noqa: BLE001 - keep watching
                    last_status = 1
                    print(f"  ! build failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            if limit and builds >= limit:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    return last_status


def cmd_print(args) -> int:
    """Build the job, then send the imposed PDF to a printer at 100 % on the chosen paper."""
    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")

    human = sys.stderr if args.json else sys.stdout

    def progress(stage: str, detail: str = ""):
        if not args.quiet:
            print(f"  [{stage:9}] {detail}", file=human)

    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    results = pipeline.build_job(job, progress=progress, style=style)
    errors = [r for r in results if not r.print_pdf]
    for r in errors:
        reason = "; ".join(str(w) for w in r.warnings if w) or "build failed"
        print(f"\n{Path(r.source).name}: FAILED — {reason}", file=sys.stderr)
    if getattr(args, "proof", False):
        _write_proof_sheets(job, results, style, quiet=args.quiet, stream=human)
    reports: list[dict] = []
    if errors:
        # partial-dispatch policy: nothing is sent when any input failed to build — a print
        # of "the ones that worked" is not something the user asked for
        print(f"\n  ! {len(errors)} of {len(results)} input(s) failed — nothing was sent "
              f"to the printer", file=sys.stderr)
    else:
        reports = printout.print_job_results(job, results, printer=args.printer,
                                             copies=args.copies, dry_run=args.show,
                                             paper=getattr(args, "stock", None))
    for report in reports:
        if not report["ok"]:
            print(f"  ! {report['message']}", file=sys.stderr)
            errors.append(report)
            continue
        if report["dry_run"]:
            print(f"  would print ({report['tool']}): {report['command']}", file=human)
            continue
        if report["tool"] == "shell":
            print(f"  handed to the system print verb: {report['pdf']}", file=human)
            print("  ! the system print verb cannot control printer, copies, paper or scale — "
                  "set the printer to actual size / DIN A4 / no booklet mode", file=sys.stderr)
        else:
            print(f"  sent to the printer ({report['tool']}, paper {report['paper']}, "
                  f"100 %): {report['pdf']}", file=human)
    if args.json:
        # versioned report: builds and dispatch are separate arrays, and `dry_run` is explicit
        payload = {"version": 1, "dry_run": bool(args.show),
                   "builds": [r.as_dict() for r in results], "dispatch": reports}
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 1 if errors else 0


def cmd_check(args) -> int:
    """Build with the type-area overlay, verify the imposition, write the report."""
    from . import check as checkmod
    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")

    human = sys.stderr if args.json else sys.stdout

    def progress(stage: str, detail: str = ""):
        if not args.quiet:
            print(f"  [{stage:9}] {detail}", file=human)

    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    sources = list(job.inputs)
    if job.combine and len(sources) > 1:
        sources = [sources[0]]          # one check over the merged document
    reports = []
    for index, source in enumerate(sources, start=1):
        one = copy.deepcopy(job)
        one.inputs = list(job.inputs) if job.combine else [source]
        report = checkmod.run(one, source, level=args.level, out_dir=job.output_dir or None,
                              report=not args.no_report, style=style, progress=progress,
                              fail_on_warning=bool(getattr(args, "fail_on_warning", False)))
        reports.append(report)
        print(file=human)
        print(checkmod.report_text(report), file=human)
    if args.json:
        payload = reports[0].as_dict() if len(reports) == 1 else [r.as_dict() for r in reports]
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if all(r.passed for r in reports) else 1


def cmd_serve(args) -> int:
    """Serve the plan, the settings and a build over HTTP.

    The one front end a handheld can reach: the plan as text, `/set?key=value` to change a
    setting, `/build` to render and report (page counts, fonts, warnings), `/pdf` for the file.
    """
    from . import serve as servemod

    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")
    servemod.run(job, host=args.host, port=int(args.port), pages=int(args.pages or 0),
                 style_dir=getattr(args, "style_dir", "") or "",
                 printer=getattr(args, "printer", None),
                 copies=max(1, int(getattr(args, "copies", 1) or 1)))
    return 0


def cmd_plan(args) -> int:
    """Show the sheet map without rendering (fast geometry check).

    `--json` prints the same plan `serve`'s `/plan.json` returns, so a script can read the
    sheet count, the blanks and the warnings without a render.
    """
    job = job_from_args(args)
    style = get_style(job.effective_style_id(), job.css.style_dir or None)
    geom = resolve_geometry(job, style)
    pages_source = "specified on the command line"
    if str(args.pages).strip().lower() in ("auto", "gezaehlt", "count"):
        if not job.inputs:
            print("--pages auto needs a Markdown file")
            return 2
        pages, how = pipeline.count_logical_pages(job, job.inputs[0], style=style)
        if how == "zu_gross":
            print(f"document too large for counting (>{pipeline.COUNT_MAX_CHARS} characters); "
                  f"specify --pages N")
            return 2
        pages_source = f"counted from the document ({how})"
        if not args.json:
            print(f"document: {pages} logical pages ({how})")
    else:
        pages = int(args.pages) or 16
    info = planinfo.plan_dict(job, style, geom, pages, pages_source=pages_source)
    if args.json:
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0
    plan = planinfo.build_plan(job, geom, pages)
    print(geom.describe())
    print()
    print(planinfo.summary_line(info))
    if plan is not None:
        print()
        print(plan_text(plan))
        print()
        from .impose import assembly_instructions
        print(assembly_instructions(plan, job))
    if info["warnings"]:
        print()
        print("Warnings")
        for warning in info["warnings"]:
            print(f"  - {warning}")
    if args.svg and plan is not None:
        from . import svgexport
        written = svgexport.export_svg(plan, args.svg, job,
                                       show_type_area=bool(args.svg_type_area))
        print()
        print(f"Sheet map written: {written}")
    return 0




































from .cli_presets import cmd_fonts as cmd_fonts
from .cli_presets import cmd_locks as cmd_locks
from .cli_presets import cmd_preset_delete as cmd_preset_delete
from .cli_presets import cmd_preset_diff as cmd_preset_diff
from .cli_presets import cmd_preset_export as cmd_preset_export
from .cli_presets import cmd_preset_import as cmd_preset_import
from .cli_presets import cmd_preset_save as cmd_preset_save
from .cli_presets import cmd_presets as cmd_presets
from .cli_presets import cmd_styles as cmd_styles
from .cli_presets import cmd_swatch as cmd_swatch
from .cli_reports import cmd_audit as cmd_audit
from .cli_reports import cmd_cache as cmd_cache
from .cli_reports import cmd_diff as cmd_diff
from .cli_reports import cmd_doctor as cmd_doctor
from .cli_reports import cmd_explain as cmd_explain
from .cli_reports import cmd_lint as cmd_lint
from .cli_reports import cmd_preflight as cmd_preflight
from .cli_reports import cmd_printlog as cmd_printlog
from .cli_reports import cmd_settings as cmd_settings
