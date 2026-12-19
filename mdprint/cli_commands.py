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

from . import cache as cachelib
from . import pipeline, planinfo, printout
from .cli_support import (
    _explain_value,
    _health_line,
    _input_state,
    _preset_near_miss,
    _print_diff_report,
    _setting_value_text,
    _write_proof_sheets,
    _write_settings_docs,
    job_from_args,
)
from .geometry import resolve as resolve_geometry
from .impose import plan_text
from .styles import get_style, load_styles, style_table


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
    """Rebuild whenever an input file changes — the edit loop.

    A bounded run (`--iterations N`) returns the status of the **last attempt**: 0 when the
    final build succeeded, non-zero when it failed (an exception, a `SystemExit`, or a build
    that returned non-zero).  An unbounded run keeps watching after a failed build and returns
    0 on Ctrl+C.  The errors of earlier attempts never decide the exit code.
    """
    import time

    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")
    paths = [Path(p) for p in job.inputs]
    for path in paths:
        if not path.exists():
            print(f"  ! {path} does not exist yet — waiting for it", file=sys.stderr)
    interval = max(0.2, float(args.interval))
    limit = max(0, int(args.iterations or 0))
    print(f"Watching {len(paths)} file(s) every {interval:g}s"
          + (f", stopping after {limit} build(s)" if limit else " — Ctrl+C to stop"))
    seen: dict[str, tuple[int, int] | None] = {}
    builds = 0
    last_status = 0
    try:
        while True:
            state = _input_state(paths)
            if state != seen:
                seen = state
                builds += 1
                print(f"\n--- build {builds} — {time.strftime('%H:%M:%S')} ---")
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


def cmd_styles(args) -> int:
    if args.json:
        print(json.dumps([s.as_dict() for s in load_styles(args.style_dir)],
                         indent=2, ensure_ascii=False))
    else:
        print(style_table(args.style_dir))
    return 0


def cmd_fonts(args) -> int:
    """Search the installed fonts and manage favourites."""
    from . import fonts
    changed = False
    for name in args.fav or []:
        print(("added to favourites: " if fonts.add_favourite(name)
               else "already a favourite: ") + name)
        changed = True
    for name in args.unfav or []:
        print(("removed from favourites: " if fonts.remove_favourite(name)
               else "not a favourite: ") + name)
        changed = True
    if changed and not (args.query or args.mono or args.kind or args.favourites):
        return 0
    pool = fonts.installed() + fonts.folder_families(args.font_dir)
    rows = fonts.search(" ".join(args.query), families=pool, kind=args.kind,
                        mono=True if args.mono else None,
                        favourites_only=args.favourites)
    if args.favourites:                       # keep favourites that are no longer installed
        have = {r.name.lower() for r in rows}
        rows += [f for f in fonts.favourite_families()
                 if f.name.lower() not in have and not args.query]
    stars = {n.lower() for n in fonts.favourite_names()}
    if args.json:
        print(json.dumps([{"family": f.name, "kind": f.kind, "monospace": f.mono,
                           "source": f.source, "favourite": f.name.lower() in stars,
                           "css": f.stack} for f in rows], indent=2, ensure_ascii=False))
        return 0
    for fam in rows:
        mark = "*" if fam.name.lower() in stars else " "
        note = {"folder": "  (font folder)", "missing": "  (not installed)"}.get(fam.source, "")
        print(f"{mark} {fam.name:<34} {fam.kind:<11}{note}")
    print(f"{len(rows)} font(s)" + ("" if not args.query else f" matching '{' '.join(args.query)}'")
          + f" · {len(stars)} favourite(s) · * = favourite")
    return 0


def cmd_presets(args) -> int:
    """List every preset (built-ins plus your own) with its effective geometry."""
    from . import presets as store
    names = store.all_presets()
    if getattr(args, "json", False):
        print(json.dumps({n: store.as_blob(j) for n, j in names.items()},
                         indent=2, ensure_ascii=False))
        return 0
    print(f"Preset file: {store.store_path()}\n")
    for name, job in sorted(names.items()):
        print(f"{name:20} {store.describe(name, job)}")
    print("\nApply presets:  mdprint build FILE.md --imposition NAME --format-preset NAME --style-module NAME")
    print("Own presets:    mdprint preset-save NAME … · preset-delete NAME")
    return 0


def cmd_locks(args) -> int:
    """Show or change which fields a preset may not overwrite."""
    from . import fields as F
    from . import presets as store
    locked = store.load_locks()
    for key in args.lock or []:
        if key not in F.FIELDS_BY_KEY:
            print(f"unknown field: {key}")
            return 2
        locked.add(key)
    for key in args.unlock or []:
        locked.discard(key)
    if args.clear:
        locked.clear()
    if args.lock or args.unlock or args.clear:
        store.save_locks(locked)
        print(f"Locks saved: {store.locks_path()}")
    print(f"{len(locked)} field(s) locked:")
    for key in sorted(locked):
        field = F.FIELDS_BY_KEY.get(key)
        label = field.label if field else "?"
        value = ""
        try:
            value = f"  (current: {F.get_value(store.default_job(), key)})"
        except (AttributeError, KeyError, TypeError, ValueError):
            pass                          # a key with no readable value still prints its row
        print(f"  {key:32} {label}{value}")
    if not locked:
        print("  — none: presets overwrite every value again")
    print("\nLocks apply in the GUI (“locked” next to the field). "
          "The CLI stays explicit:\nflags always win, locks are not applied there.")
    return 0


def cmd_swatch(args) -> int:
    """Render style swatches to disk (the GUI does this in the background)."""
    from . import presets as store
    from . import swatch
    job = store.selected(store.default_job(), args.imposition, args.format_preset,
                         getattr(args, "style_module", ()))
    if args.paper:
        job.sheet.paper = args.paper
    if args.columns:
        job.content.columns = args.columns
    cache = (Path(args.out) if args.out
             else cachelib.cache_dir() / "swatches")
    styles = load_styles(args.style_dir or None)
    needle = (args.style or "").strip().lower()
    wanted = [s for s in styles
              if not needle or needle in
              f"{s.id} {s.name} {s.family} {' '.join(s.tags)}".lower()]
    if not wanted:
        print("no matching style found")
        return 2

    def progress(style_id, info):
        if isinstance(info, str):
            print(f"  {style_id:22} {info}")
        else:
            print(f"  {style_id:22} {info * 1000:6.0f} ms")

    swatch.prewarm(job, cache, wanted, progress=progress)
    print(f"\nStyle samples: {cache}")
    print(swatch.sample_path(cache))
    return 0


def cmd_preset_save(args) -> int:
    """Save the job described by the given options as a named preset."""
    from . import presets as store
    args.job = getattr(args, "job", "") or ""
    job = job_from_args(args)
    kind = "output" if args.kind == "imposition" else "format"
    module = getattr(args, "module", "")
    try:
        path = store.save_preset(args.name, job, kind, module=module)
    except (ValueError, OSError) as exc:
        print(f"Could not save preset: {exc}", file=sys.stderr)
        return 2
    print(f"Preset saved: {args.name} → {path}")
    print(f"  {store.describe(args.name, store.get_preset(args.name.strip()))}")
    return 0


def cmd_preset_delete(args) -> int:
    from . import presets as store
    if store.delete_preset(args.name):
        print(f"Preset deleted: {args.name}")
        return 0
    if store.is_builtin(args.name):
        print(f"“{args.name}” is a built-in preset (read-only) – "
              f"nothing deleted.")
        return 1
    print(f"Preset not found: {args.name}")
    return 1


def cmd_preset_import(args) -> int:
    from . import presets as store
    skipped = len(store.LAST_SKIPPED)
    try:
        touched = store.import_presets(args.path, overwrite=not args.keep)
    except (OSError, ValueError, TypeError) as error:
        print(f"Could not import presets · {error}", file=sys.stderr)
        return 2
    for name, reason in store.LAST_SKIPPED[skipped:]:
        print(f"Skipped {name} · {reason}", file=sys.stderr)
    print(f"{len(touched)} preset(s) imported: {', '.join(touched) or '—'}")
    return 0 if touched else 1


def cmd_preset_export(args) -> int:
    from . import presets as store
    out = store.export_presets(args.path, names=args.name or None)
    print(f"Presets exported: {out}")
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
    if args.json:
        print(json.dumps(report.as_dict(), indent=2, ensure_ascii=False))
    elif not report.error:
        print(preflight.report_text(report), end="")
    if report.error:
        print(f"cannot read {args.pdf}: {report.error}", file=sys.stderr)
        return 2
    if report.defects:
        return 1
    if getattr(args, "fail_on_warning", False) and report.warnings:
        return 1
    return 0


def cmd_printlog(args) -> int:
    """Read the print-run log back: the builds and the actual prints, oldest first."""
    from . import printlog
    path = printlog.log_path()
    tail = int(getattr(args, "tail", 20) or 0)
    records = printlog.read(tail=tail)
    if args.json:
        print(json.dumps({"path": str(path), "records": records},
                         indent=2, ensure_ascii=False))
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


def cmd_github(args) -> int:
    """Search GitHub or fetch a repository's README/all Markdown files."""
    from . import github_import

    if args.search:
        try:
            results = github_import.search_repositories(args.search, limit=10)
        except (github_import.GitHubError, OSError) as error:
            print(f"GitHub search failed: {error}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
            return 0
        if not results:
            print("No repositories found.")
            return 0
        for number, item in enumerate(results, start=1):
            full = str(item.get("full_name") or item.get("name") or "?")
            description = str(item.get("description") or "").strip()
            stars = item.get("stargazers_count")
            suffix = f"  ({stars} stars)" if stars is not None else ""
            print(f"  {number}. {full}{suffix}")
            if description:
                print(f"     {description}")
        return 0
    repos = list(args.repo or [])
    if not repos:
        print("Give a repository link or owner/repo, or use --search QUERY.",
              file=sys.stderr)
        return 2
    if getattr(args, "branches", False):
        all_branches = {}
        try:
            for reference in repos:
                ref = github_import.parse_repo_reference(reference)
                key = f"{ref['owner']}/{ref['repo']}"
                all_branches[key] = github_import.list_branches(ref["owner"], ref["repo"])
        except (github_import.GitHubError, OSError, ValueError) as error:
            print(f"Branch lookup failed: {error}", file=sys.stderr)
            return 2
        if args.json:
            payload = next(iter(all_branches.values())) if len(all_branches) == 1 else all_branches
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            for repo_name, branches in all_branches.items():
                if len(all_branches) > 1:
                    print(f"{repo_name}:")
                for number, name in enumerate(branches, start=1):
                    print(f"  {number}. {name}")
                if not branches:
                    print("No branches returned.")
        return 0
    mode = "all" if args.all else "readme"
    try:
        refresh = bool(getattr(args, "refresh", False))
        if len(repos) == 1:
            fetched = github_import.fetch_repository(
                repos[0], mode, destination=args.dest, branch=args.branch,
                subdir=args.subdir, refresh=refresh)
        else:
            fetched = github_import.fetch_repositories(
                repos, mode, destination=args.dest, branch=args.branch,
                subdir=args.subdir, refresh=refresh)
    except (github_import.GitHubError, OSError, ValueError) as error:
        print(f"GitHub import failed: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(fetched, indent=2, ensure_ascii=False))
        return 0
    if github_import.auth_source():
        print(f"Authenticated with token from {github_import.auth_source()}.")
    if fetched.get("cached"):
        print("Using cached download (use --refresh to fetch from GitHub again).")
    if "repositories" in fetched:
        for repo in fetched["repositories"]:
            print(f"{repo['owner']}/{repo['repo']} @ {repo['branch']} "
                  f"({repo['commit'][:8]}) → {repo['root']}")
        print(f"Fetched {len(fetched['files'])} Markdown file(s) from "
              f"{len(fetched['repositories'])} repositories"
              + (f", {len(fetched['assets'])} image(s)" if fetched.get("assets") else ""))
        for path in fetched.get("files", []):
            print(f"  {path}")
    else:
        print(f"{fetched['owner']}/{fetched['repo']} @ {fetched['branch']} "
              f"({fetched['commit'][:8]}) → {fetched['root']}")
        print(f"Fetched {len(fetched['files'])} Markdown file(s)"
              + (f", {len(fetched['assets'])} image(s)" if fetched.get("assets") else ""))
        for path in fetched.get("files", []):
            print(f"  {path}")
    if getattr(args, "build", ""):
        from . import pipeline, presets
        from .styles import get_style

        job = presets.default_job()
        github_import.add_to_job(job, fetched)
        job.output_dir = str(Path(args.build).expanduser())
        if getattr(args, "style", ""):
            job.css.style_id = args.style
            job.style_id = args.style
        style = get_style(job.css.style_id or job.style_id,
                          job.css.style_dir or None)
        results = pipeline.build_job(job, style=style)
        failed = [result for result in results if not result.print_pdf]
        for result in results:
            if result.print_pdf:
                print("\n" + f"{Path(result.source).name}: {result.summary()}")
            else:
                reason = "; ".join(str(item) for item in result.warnings if item) or "build failed"
                print("\n" + f"{Path(result.source).name}: FAILED — {reason}",
                      file=sys.stderr)
        return 1 if failed else 0
    return 0


def cmd_ai_style(args) -> int:
    """Ask the configured AI endpoint for style presets; preview or save one."""
    from . import ai_providers, ai_styles, presets

    if getattr(args, "list_providers", False):
        items = ai_providers.list_providers()
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
        elif not items:
            print("No saved AI providers yet.")
        else:
            for item in items:
                status = "API key saved" if item.get("has_key") else "no key saved"
                print(f"  {item['name']} · {item['base_url']} · {item['model']} · {status}")
        return 0
    if getattr(args, "delete_provider", ""):
        if ai_providers.delete_provider(args.delete_provider):
            print(f"Deleted provider: {args.delete_provider}")
            return 0
        print(f"Unknown provider: {args.delete_provider}", file=sys.stderr)
        return 2
    if getattr(args, "list_prompts", False):
        presets_list = ai_styles.prompt_presets()
        if args.json:
            print(json.dumps(presets_list, indent=2, ensure_ascii=False))
        else:
            for item in presets_list:
                print(f"  {item['id']}: {item['name']}")
                print(f"     {item['description']}")
        return 0
    if getattr(args, "history", False):
        entries = ai_styles.load_history()
        if args.json:
            print(json.dumps(entries, indent=2, ensure_ascii=False))
        elif not entries:
            print("AI style history is empty.")
        else:
            for number, entry in enumerate(entries, start=1):
                count = len(entry.get("settings") or {})
                print(f"  {number}. {entry.get('timestamp', '')} · {entry.get('name', '')} "
                      f"· {count} setting(s) · {entry.get('model', '')}")
                request = entry.get("request") or entry.get("description") or ""
                if request:
                    print(f"     {request}")
        return 0
    description = " ".join(args.description).strip()
    provider_base_url = ""
    provider_model = ""
    provider_api_key = ""
    if getattr(args, "provider", ""):
        profile = ai_providers.get_provider(args.provider)
        if profile is None:
            print(f"Unknown provider: {args.provider}", file=sys.stderr)
            return 2
        provider_base_url = profile.get("base_url", "")
        provider_model = profile.get("model", "")
        provider_api_key = profile.get("api_key", "")
    base_url = args.base_url or provider_base_url
    model = args.model or provider_model
    api_key = args.api_key if getattr(args, "api_key", None) is not None else provider_api_key
    if getattr(args, "save_provider", ""):
        config = ai_styles.ai_config(base_url=base_url, model=model, api_key=api_key)
        try:
            path = ai_providers.save_provider(
                args.save_provider, config["base_url"], config["model"], config["api_key"])
        except (OSError, ValueError) as error:
            print(f"Could not save provider: {error}", file=sys.stderr)
            return 2
        if not args.json:
            print(f"Saved provider: {args.save_provider} ({path})")
        if (not description and not getattr(args, "restore", 0)
                and not getattr(args, "list_models", False)):
            if args.json:
                print(json.dumps({"saved_provider": args.save_provider,
                                  "base_url": config["base_url"],
                                  "model": config["model"]}, indent=2))
            return 0
    if getattr(args, "list_models", False):
        try:
            models = ai_styles.list_models(base_url=base_url, model=model, api_key=api_key)
        except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
            print(f"Could not fetch models: {error}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(models, indent=2, ensure_ascii=False))
        else:
            for number, name in enumerate(models, start=1):
                print(f"  {number}. {name}")
        return 0
    base_job = None
    if args.base_preset:
        try:
            base_job = presets.get_preset(args.base_preset)
        except KeyError:
            print(f"Unknown base preset: {args.base_preset}", file=sys.stderr)
            return 2
    if getattr(args, "prompt_preset", "") and not description:
        preset = ai_styles.prompt_preset(args.prompt_preset)
        if preset is None:
            print(f"Unknown prompt preset: {args.prompt_preset}", file=sys.stderr)
            return 2
        description = preset["description"]
    candidates_count = max(ai_styles.CANDIDATE_COUNT,
                           min(int(getattr(args, "candidates", 3) or 3),
                               ai_styles.MAX_CANDIDATES))
    candidates = []
    try:
        if getattr(args, "restore", 0):
            entries = ai_styles.load_history()
            restore_index = int(args.restore)
            if not 1 <= restore_index <= len(entries):
                print(f"History entry {restore_index} is out of range "
                      f"(1-{len(entries)}).", file=sys.stderr)
                return 2
            result = ai_styles.restore_history_entry(entries[restore_index - 1])
        else:
            if not description:
                print("Describe the look you want, or use --prompt-preset/--restore.",
                      file=sys.stderr)
                return 2
            candidates = ai_styles.generate_style_candidates(
                description, count=candidates_count, base_job=base_job,
                base_url=base_url, model=model, api_key=api_key)
            pick = int(getattr(args, "pick", 1) or 1)
            if not 1 <= pick <= len(candidates):
                print(f"Candidate {pick} is out of range (1-{len(candidates)}).",
                      file=sys.stderr)
                return 2
            if not args.json:
                print(ai_styles.describe_candidates(candidates))
                print()
            result = candidates[pick - 1]
        if getattr(args, "refine", ""):
            result = ai_styles.refine_style_preset(
                result, args.refine, base_job=base_job,
                base_url=base_url, model=model, api_key=api_key)
        if not getattr(args, "restore", 0):
            try:
                ai_styles.record_history(result)
            except OSError:
                pass
    except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
        print(f"AI style failed: {error}", file=sys.stderr)
        return 2
    saved_name = ""
    saved_path = ""
    if args.save:
        name = (args.name or result.get("name") or "AI style").strip()
        if name in presets.all_presets() and not args.force:
            print(f"Preset already exists: {name} (use --force to replace it)",
                  file=sys.stderr)
            return 2
        try:
            path = presets.save_preset(name, result["job"], kind="format")
        except (OSError, ValueError, KeyError) as error:
            print(f"Could not save preset: {error}", file=sys.stderr)
            return 2
        saved_name = name
        saved_path = str(path)
    if args.json:
        payload = {key: value for key, value in result.items() if key != "job"}
        payload["saved_name"] = saved_name
        payload["saved_path"] = saved_path
        if candidates:
            payload["candidates"] = [
                {key: item.get(key) for key in ("candidate", "name", "description", "settings")}
                for item in candidates]
            payload["picked"] = int(getattr(args, "pick", 1) or 1)
        print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))
        return 0
    print(ai_styles.describe_result(result))
    if saved_name:
        print(f"\nSaved style preset: {saved_name} ({saved_path})")
    else:
        print("\nNothing saved yet — rerun with --save to store this preset.")
    return 0


def cmd_preset_diff(args) -> int:
    """Which settings two presets disagree about — both values shown.

    Driven entirely off the field table (`mdprint/fields.py`), shared by the GUI, CLI and
    HTTP service, so a new setting shows up here without a second list to keep in step.  A value is
    read through `fields.get_value`, so a virtual row (a view over two spec fields) compares too.
    """
    from . import fields as F
    from . import presets as store

    jobs: dict[str, object] = {}
    for raw in (args.a, args.b):
        try:
            jobs[raw] = store.get_preset(raw)
        except KeyError:
            near = _preset_near_miss(raw)
            print(f"no such preset: {raw}")
            if near:
                print("  did you mean " + ", ".join(near) + "?")
            print("  `mdprint presets` lists every preset")
            return 2
    job_a, job_b = jobs[args.a], jobs[args.b]

    differences: list[dict] = []
    for field in F.FIELDS:
        try:
            value_a = F.get_value(job_a, field.key)
            value_b = F.get_value(job_b, field.key)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue                      # a row with no readable value simply cannot disagree
        if _setting_value_text(value_a) != _setting_value_text(value_b):
            differences.append({"key": field.key, "label": field.label, "kind": field.kind,
                                "a": _setting_value_text(value_a),
                                "b": _setting_value_text(value_b)})

    def label(name, job) -> str:
        kind = store.kind_of(job=job, name=name)
        origin = "built-in" if store.is_builtin(name) else "own"
        return f"{name} ({origin}, {store.kind_text(kind)})"

    if args.json:
        print(json.dumps({"a": args.a, "b": args.b,
                          "kinds": [store.kind_of(job=job_a, name=args.a),
                                    store.kind_of(job=job_b, name=args.b)],
                          "differences": differences, "count": len(differences)},
                         indent=2, ensure_ascii=False))
        return 0

    print("mdprint preset diff")
    print(f"  A: {label(args.a, job_a)}")
    print(f"  B: {label(args.b, job_b)}")
    print()
    if not differences:
        print("  no setting differs \u2014 the two presets agree on every field")
        return 0
    for item in differences:
        print(f"  {item['key']:<32} ({item['label']}): {item['a']}  vs  {item['b']}")
    print(f"\n  {len(differences)} setting(s) differ")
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
