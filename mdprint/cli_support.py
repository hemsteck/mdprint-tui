"""Helpers shared by the `cmd_*` command bodies: args → `Job`, and the reports.

`job_from_args`/`apply_job_overrides`/`apply_sets` turn a parsed `argparse`
namespace into a `Job`; the rest print the reports (`print_job_results`,
`_health_line`, `_write_settings_docs`) the commands and the GUI both use.  They
live here rather than in `cli.py` so neither the command bodies nor the parser
module carries them, and both can import them without a cycle.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .geometry import resolve as resolve_geometry
from .spec import ContentSpec, CssSpec, Job, SheetSpec

OVERRIDES: frozenset[str] = frozenset({
    "mode", "style", "style_dir", "paper", "orientation",
    "pages_per_sheet", "rows", "cols", "duplex", "auto_rotate",
    "flip", "gap_mm", "paper_thickness", "creep", "signature",
    "guides", "marks", "guides_overlay", "page_numbers", "page_offset",
    "watermark", "cover_page", "reader_pdf", "combine",
    "columns", "column_gap", "column_rule", "body_size", "leading",
    "weight", "font", "mono_font", "lang", "flavor", "vault_dir",
    "font_dir", "margin", "margins", "scale", "no_auto_scale",
    "scale_exponent", "heading_scale", "code_scale", "inline_code_scale",
    "table_scale", "list_scale", "quote_scale", "image_scale",
    "para_gap", "heading_gap", "list_indent", "first_indent",
    "justify", "hyphenate", "code_autofit", "code_wrap", "highlight",
    "highlight_theme", "tab_size", "heading_decoration", "toc",
    "toc_pages", "footnotes", "numbering", "drop_caps", "figure_captions",
    "widows", "orphans", "small_caps", "letter_spacing", "table_banding",
    "table_spacing", "table_wrap", "title_block", "frontmatter", "boxes",
    "css_var", "css", "css_file", "no_style_css", "no_base_css",
    "renderer", "out", "suffix", "keep_html",
})
_supplied_dests: set[str] = set()


def _reset_supplied() -> None:
    """Clear the presence-tracking set before each parse."""
    _supplied_dests.clear()


def supplied(args, dest: str) -> bool:
    """Return True if *dest* was explicitly supplied on the command line."""
    return dest in _supplied_dests


def apply_job_overrides(job: Job, args) -> Job:
    """Apply the 'tweak on replay' flags when --job provided the base job."""
    c = job.content
    if args.body_size:
        c.body_size_pt = float(args.body_size)
    if args.scale:
        c.scale_override = float(args.scale)
    if supplied(args, "columns"):
        c.columns = int(args.columns)
    if args.column_gap is not None:
        c.column_gap_mm = float(args.column_gap)
    if args.leading:
        c.leading = float(args.leading)
    if args.font:
        c.body_font = args.font
    if getattr(args, "drop_caps", False):
        c.drop_caps = True
    if getattr(args, "figure_captions", True) is False:
        c.figure_captions = False
    if getattr(args, "widows", 2) != 2:
        c.widows = int(args.widows)
    if getattr(args, "orphans", 2) != 2:
        c.orphans = int(args.orphans)
    if getattr(args, "small_caps", False):
        c.small_caps = True
    if getattr(args, "letter_spacing", ""):
        c.letter_spacing = args.letter_spacing
    if getattr(args, "table_banding", "off") != "off":
        c.table_banding = args.table_banding
    if getattr(args, "table_spacing", ""):
        c.table_spacing = args.table_spacing
    if getattr(args, "table_wrap", "off") != "off":
        c.table_wrap = args.table_wrap
    if args.css_var:
        for item in args.css_var:
            if "=" in item:
                k, v = item.split("=", 1)
                c.variables[k.strip() if k.startswith("--") else f"--mdp-{k.strip()}"] = v.strip()
    if args.css:
        job.css.extra_css = args.css
    if args.css_file:
        job.css.extra_css_file = args.css_file
    if args.font_dir:
        job.css.font_dir = args.font_dir
    if args.style_dir:
        job.css.style_dir = args.style_dir
    if args.auto_rotate:
        job.sheet.auto_rotate = True
    if getattr(args, "cover_page", False):
        job.sheet.cover_page = True
    if getattr(args, "lang", ""):
        c.doc_lang = args.lang
    if args.guides != "style":
        job.sheet.guides = args.guides
    if args.marks != "none":
        job.sheet.marks = args.marks
    if args.guides_overlay != "off":
        job.sheet.guides_overlay = args.guides_overlay
    if getattr(args, "toc_pages", False):
        c.toc = True
        c.toc_page_numbers = True
    if getattr(args, "paper_thickness", 0.0):
        job.sheet.paper_thickness_mm = float(args.paper_thickness)
    if getattr(args, "creep", 0.0):
        job.sheet.creep_mm = float(args.creep)
    if getattr(args, "signature", 0):
        job.sheet.signature_pages = int(args.signature)
    if args.page_numbers != "footer-center":
        job.sheet.page_numbers = args.page_numbers
    if args.watermark:
        job.sheet.watermark = args.watermark
    if supplied(args, "paper"):
        job.sheet.paper = args.paper
    if supplied(args, "orientation") and args.orientation != "auto":
        job.sheet.orientation = args.orientation
    if supplied(args, "renderer") and args.renderer != "auto":
        job.renderer = args.renderer
    if args.suffix:
        job.name_suffix = args.suffix
    job.open_after = bool(args.open_after)     # replays stay quiet unless --open
    if getattr(args, "combine", False):
        job.combine = True                     # an explicit flag beats the preset
    return job


def job_from_args(args) -> Job:
    """Build a Job from the CLI arguments, or from --job/--preset plus overrides.

    The layers, lowest first: defaults < a --preset < a --job file < ``--set`` < an
    explicit flag.  With a preset or a job file the sets are applied to that base before the
    'replay' flags are, so a ``--set`` overrides what the recipe said while a flag on the same
    key still wins.  the job file wins over a simultaneous preset.  (Without either, the flags
    build the job and ``--set`` is applied last.)
    """
    if getattr(args, "preset", "") and not args.job:
        from . import presets as store
        # a preset is either a print set-up or a look: apply it by its kind onto the
        # default job so the other half (the default 4-column look, or the default A4
        # sheet) is never touched by picking one
        chosen = store.get_preset(args.preset)
        job = store.apply_to_job(store.default_job(), chosen)
        apply_sets(job, getattr(args, "sets", None))   # --set beats what the preset says
        apply_job_overrides(job, args)      # …and an explicit flag beats --set
        job.inputs = [str(x) for x in args.inputs]
        if args.style:                      # empty default → keep the preset style
            job.css.style_id = args.style
            job.style_id = args.style
        if args.mode:
            job.mode = args.mode
        if args.out:
            job.output_dir = args.out
        return job
    if args.job:
        job = Job.load(args.job)
        apply_sets(job, getattr(args, "sets", None))   # --set beats what the job file says
        apply_job_overrides(job, args)      # …and an explicit flag beats --set
        if args.inputs:
            job.inputs = [str(x) for x in args.inputs]
        if args.style:                      # empty default → keep the saved style
            job.css.style_id = args.style
            job.style_id = args.style
        if args.mode:                       # None = keep the saved mode
            job.mode = args.mode
        if args.out:
            job.output_dir = args.out
        if args.open_after:
            job.open_after = True
        return job
    variables = {}
    for item in args.css_var:
        if "=" not in item:
            raise SystemExit(f"--css-var expects NAME=VALUE, got {item!r}")
        k, v = item.split("=", 1)
        variables[k.strip()] = v.strip()
    content = ContentSpec(
        columns=args.columns, column_gap_mm=args.column_gap,
        column_rule=args.column_rule, body_size_pt=args.body_size, leading=args.leading,
        weight=args.weight, body_font=args.font, mono_font=args.mono_font,
        headings_scale=args.heading_scale, code_scale=args.code_scale,
        inline_code_scale=args.inline_code_scale, table_scale=args.table_scale,
        list_scale=args.list_scale, quote_scale=args.quote_scale,
        image_scale=args.image_scale, para_gap_mm=args.para_gap,
        heading_gap_mm=args.heading_gap, list_indent_mm=args.list_indent,
        first_line_indent_mm=args.first_indent, justify=args.justify,
        hyphenate=args.hyphenate, code_autofit=args.code_autofit, code_wrap=args.code_wrap,
        highlight=args.highlight, highlight_theme=args.highlight_theme,
        tab_size=args.tab_size, auto_scale=not args.no_auto_scale,
        scale_exponent=args.scale_exponent, scale_override=args.scale,
        heading_decoration=args.heading_decoration,
        toc=args.toc or bool(getattr(args, "toc_pages", False)),
        toc_page_numbers=bool(getattr(args, "toc_pages", False)),
        footnotes=args.footnotes,
        section_numbering=args.numbering, title_block=args.title_block,
        frontmatter_mode=args.frontmatter, boxes=args.boxes,
        doc_lang=getattr(args, "lang", "") or "",
        markdown_flavor=getattr(args, "flavor", None) or "auto",
        vault_dir=getattr(args, "vault_dir", None) or "",
        margins_mm=([args.margin] * 4 if args.margin is not None else None),
        variables=variables,
    )
    if args.margins:
        content.margins_mm = [float(x) for x in args.margins.replace(";", ",").split(",")]
    sheet = SheetSpec(
        paper=args.paper, orientation=args.orientation,
        duplex=(args.duplex if args.duplex is not None else (args.mode or "pages") != "pages"),
        flip=args.flip,
        pages_per_sheet=(args.pages_per_sheet if args.pages_per_sheet is not None
                         else (1 if (args.mode or "pages") == "pages" else None)),
        rows=args.rows, cols=args.cols,
        gap_mm=args.gap_mm, guides=args.guides,
        paper_thickness_mm=float(getattr(args, "paper_thickness", 0.0) or 0.0),
        creep_mm=float(getattr(args, "creep", 0.0) or 0.0),
        signature_pages=int(getattr(args, "signature", 0) or 0),
        marks=args.marks, page_numbers=args.page_numbers, page_offset=args.page_offset,
        watermark=args.watermark, reader_pdf=args.reader_pdf,
        cover_page=bool(getattr(args, "cover_page", False)),
        guides_overlay=args.guides_overlay,
    )
    css = CssSpec(style_id=args.style, style_dir=args.style_dir or "",
                  font_dir=args.font_dir or "",
                  extra_css=args.css, extra_css_file=args.css_file,
                  disable_style_css=args.no_style_css,
                  disable_base_css=args.no_base_css)
    job = Job(inputs=[str(x) for x in args.inputs], mode=args.mode or "pages",
               style_id=args.style,
               content=content, sheet=sheet, css=css, output_dir=args.out,
               name_suffix=args.suffix, open_after=args.open_after,
               combine=bool(getattr(args, "combine", False)),
               keep_html=args.keep_html, renderer=args.renderer)
    apply_sets(job, getattr(args, "sets", None))
    apply_job_overrides(job, args)
    return job


def set_value(field, raw: str, item: str):
    """One `--set` value, coerced by the field's own declared kind.

    The field table is the single source of truth for what a setting accepts, so the CLI
    cannot drift away from the GUI: an enum is checked against its choices, a number is
    parsed as a number, and an empty value clears a nullable numeric field (which is how
    "let the stylesheet decide" is spelled).
    """
    kind = str(field.kind)
    text = raw.strip()
    if kind == "bool":
        return text.lower() not in ("0", "false", "no", "off", "")
    if text == "" and kind in ("int", "float", "slider"):
        return None
    if kind == "int":
        try:
            return int(float(text))
        except ValueError:
            raise SystemExit(f"--set {item}: a whole number was expected, got '{raw}'") from None
    if kind in ("float", "slider"):
        try:
            value = float(text)
        except ValueError:
            raise SystemExit(f"--set {item}: a number was expected, got '{raw}'") from None
        # a slider can declare that it writes an integer (`columns`, `tab_size`, …); the
        # slider widget honours it, so the command line has to as well or the two disagree
        return int(value) if getattr(field, "integral", False) else value
    if kind == "enum" and field.choices and text not in field.choices:
        raise SystemExit(f"--set {item}: '{raw}' is not one of {' | '.join(field.choices)}")
    return raw


def apply_sets(job, pairs, session=None) -> None:
    """Apply `--set KEY=VALUE` pairs to the job, by dotted path into the field table.

    The write goes through `fields.set_value`, the same conversion the GUI and the TUI use, so
    a *virtual* row (a key that is a view over two spec fields, like `content.scale_mode`)
    works from the command line too — writing the attribute directly raised AttributeError
    instead, which is exactly what a second conversion implementation buys you.
    """
    from .tui import fields as F
    for item in pairs or []:
        if "=" not in str(item):
            raise SystemExit(f"--set {item}: expected KEY=VALUE, e.g. content.columns=2")
        key, raw = str(item).split("=", 1)
        key = key.strip()
        field = F.FIELDS_BY_KEY.get(key)
        if field is None:
            near = [name for name in F.FIELDS_BY_KEY if key.lower() in name.lower()][:4]
            if not near:
                # a substring match misses a transposed typo ("table_rulez"), which is exactly
                # the kind that a suggestion is worth having for
                import difflib
                near = difflib.get_close_matches(key, list(F.FIELDS_BY_KEY), n=4, cutoff=0.65)
            hint = f" — did you mean {', '.join(near)}?" if near else \
                " (mdprint settings lists every setting)"
            raise SystemExit(f"--set {item}: no such setting{hint}")
        checked = set_value(field, raw.strip(), item)
        if key in F.VIRTUAL_KEYS:
            F.set_value(job, key, checked, session)
            continue
        owner, _, leaf = key.rpartition(".")
        if not owner:                 # a top-level key: `output_dir`, `renderer`, `combine`
            setattr(job, leaf, checked)
            continue
        target = job
        for part in owner.split("."):
            target = getattr(target, part)
        setattr(target, leaf, checked)


def _write_proof_sheets(job, results, style, *, quiet: bool = False,
                        stream=None) -> list[Path]:
    """Write a proof sheet per built document (the sheet a print shop asks for)."""
    from . import proof as proof_mod

    human = stream if stream is not None else sys.stdout
    written: list[Path] = []
    for result in results:
        if not result.print_pdf:
            continue
        try:
            geom = resolve_geometry(job, style)
            out = Path(result.print_pdf).with_name(
                Path(result.print_pdf).stem + "_proof.pdf")
            path = proof_mod.build_proof_sheet(
                job, style, geom, out_pdf=out, print_pdf=result.print_pdf,
                logical_pages=int(getattr(result, "logical_pages", 0) or 0),
                sheets=int(getattr(result, "sheets", 0) or 0))
            written.append(path)
            if not quiet:
                print(f"  proof sheet: {path.name}", file=human)
        except Exception as exc:                      # never fail a build over the proof
            if not quiet:
                print(f"  proof sheet failed: {exc}", file=human)
    return written


def _input_state(paths: list[Path]) -> dict[str, tuple[int, int] | None]:
    """(mtime_ns, size) per input, or None for a path that is not there (yet).

    The watcher compares these snapshots: a missing file is a legitimate state (it may be
    written by whatever generates the Markdown), so it must not raise.
    """
    state: dict[str, tuple[int, int] | None] = {}
    for path in paths:
        try:
            st = path.stat()
            state[str(path)] = (st.st_mtime_ns, st.st_size)
        except OSError:
            state[str(path)] = None
    return state


def _print_report(name: str, info: dict, printer: str | None, paper: str) -> dict:
    """One printed (or dry-run) PDF, as data a caller can print or turn into a status."""
    tool = str(info.get("tool", ""))
    command = " ".join(str(x) for x in (info.get("command") or []))
    if info.get("dry_run"):
        status = "dry run (not sent to a printer)"
        message = f"would print ({tool}): {command}"
    else:
        if "exit" in info:
            status = f"exit {info['exit']}"
        elif tool in ("sumatrapdf", "lp"):
            status = "exit 0"                      # those backends raise on a non-zero exit
        elif tool == "shell":
            status = "handed to the system print verb"
        else:
            status = "sent"
        if tool == "shell":
            # honest: the shell verb cannot keep paper, scale, copies or a chosen printer
            message = (f"handed to the system print verb (default printer, the printer's own "
                       f"scale — set actual size / no booklet mode): {name}")
        else:
            message = (f"sent to the printer ({tool}, paper {info.get('paper', paper)}, 100 %): "
                       f"{name}")
    return {"ok": True, "pdf": name, "tool": tool,
            "printer": info.get("printer") or (printer or ""),
            "paper": info.get("paper", paper), "command": command,
            "capabilities": dict(info.get("capabilities") or {}),
            "dry_run": bool(info.get("dry_run")), "status": status, "message": message}


def print_job_results(job, results, *, printer: str | None = None, copies: int = 1,
                      dry_run: bool = False) -> list[dict]:
    """Send each built PDF to a printer — the ONE print path.

    `mdprint print` and `serve`'s ``GET /print`` both come here, so the backend choice, the
    paper and the 100 % scale all live in `printout` and neither front end re-implements them.
    One report per PDF (`{ok, pdf, tool, printer, paper, status, dry_run, command, message}`);
    a failure is a report with ``ok=False`` rather than an exception, so a caller can turn it
    into an exit code or an honest HTTP status and never a traceback.
    """
    from . import printout
    reports: list[dict] = []
    for r in results or []:
        if not getattr(r, "print_pdf", ""):
            continue
        name = Path(r.print_pdf).name
        mismatch = printout.stock_mismatch(r.print_pdf, job.sheet.paper)
        if mismatch is not None:
            # decided here, before the backend — a dry run and a real print agree
            reports.append({"ok": False, "pdf": name, "tool": "", "printer": printer or "",
                            "paper": job.sheet.paper, "command": "",
                            "capabilities": {}, "dry_run": bool(dry_run),
                            "status": "refused: media does not fit the stock",
                            "message": f"print refused for {name}: {mismatch}"})
            continue
        try:
            info = printout.print_pdf(r.print_pdf, paper=job.sheet.paper,
                                      copies=max(1, int(copies or 1)),
                                      printer=printer, dry_run=dry_run)
        except Exception as exc:                # noqa: BLE001 — the failure *is* the report
            reports.append({"ok": False, "pdf": name, "tool": "", "printer": printer or "",
                            "paper": job.sheet.paper, "command": "", "dry_run": bool(dry_run),
                            "status": f"failed: {exc}",
                            "message": f"print failed for {name}: {exc}"})
            continue
        report = _print_report(name, info, printer, job.sheet.paper)
        reports.append(report)
        if report["ok"] and not report["dry_run"]:
            # one record per actual print.  The log must never break a print: a write failure is
            # a warning, and the print has already happened.
            from . import printlog
            try:
                printlog.record_print(report, job)
            except OSError as exc:
                print(f"mdprint: warning: print-run log not written ({exc})", file=sys.stderr)
    return reports


def _explain_layer(*, css_source: str, job_value, spec_default: str, preset_name: str,
                   preset_sets_it: bool, style_id: str, virtual: bool) -> str:
    """Which layer decided a setting: a preset, the style, the job, or the base default.

    The CSS-variable table answers ``setting`` / ``style`` / ``default``; ``setting`` is split
    into *preset* (a named preset set this value and the job still matches it) and *the job*
    (a flag, ``--set``, the job JSON, or a value the geometry computes, like the scaled body
    size).  A virtual row has no single attribute behind it, and says so.
    """
    if virtual:
        return "no single source — a virtual row (a view over more than one field)"
    if preset_name and preset_sets_it:
        return f"preset {preset_name}"
    if css_source == "style":
        return f"the style ({style_id})"
    if css_source == "default":
        return "the base default (00_base.css)"
    if css_source == "setting":
        return "the job (a flag, --set, or a value the geometry computes)"
    if str(job_value) not in ("", "None") and str(job_value) != str(spec_default):
        return "the job (a flag, --set, or the job JSON)"
    return "the spec default"


def _explain_value(value) -> str:
    return "(unset — the style decides)" if value in (None, "") else str(value)


def _health_line(info: dict, audit_data: dict) -> str:
    """One screen of the checks a user actually needs: renderer, fonts, store, audit.

    Each check answers itself or prints ``unknown`` — never a guess.  The audit's hard
    failures come from `audit.hard_failures`, not a second copy of the rules.
    """
    from pathlib import Path as _Path

    browser = info.get("browser")
    if browser:
        renderer = f"yes (chromium: {_Path(str(browser)).name})"
    elif info.get("weasyprint"):
        renderer = "yes (weasyprint)"
    else:
        renderer = "no — no Edge/Chrome and no WeasyPrint"

    try:
        from . import fonts
        from .styles import get_style
        style = get_style(None)
        stack = style.var("--mdp-body-font") or ""
        warn = fonts.missing_installed(stack, label="body text")
        notes = fonts.stack_notes({"body text": stack})
        if warn:
            fonts_line = warn
        elif notes:
            fonts_line = notes[0]
        else:
            fonts_line = f"ok — '{_first_face_name(stack)}' is installed"
    except Exception:
        fonts_line = "unknown"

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
            store_line = f"writable — {target}"
        except OSError as exc:
            store_line = f"not writable — {exc}"
    except Exception:
        store_line = "unknown"

    failures = audit_data.get("failures")
    if failures is None:
        audit_line = "unknown"
    elif not failures:
        audit_line = "clean"
    else:
        audit_line = f"{len(failures)} hard failure(s): " + "; ".join(failures)

    return "\n".join([
        "health:",
        f"  renderer        {renderer}",
        f"  fonts           {fonts_line}",
        f"  settings store  {store_line}",
        f"  audit           {audit_line}",
    ])


def _first_face_name(stack: str) -> str:
    return (stack or "").split(",")[0].strip().strip("\"'")


def _write_settings_docs() -> Path:
    """Generate docs/SETTINGS.md from the field table — never hand-written.

    One row per setting (key, label, kind, default, help), grouped by its section.  The
    default comes from `fields.spec_default`, the same answer the front ends rest a slider
    on, so the table cannot drift from the widgets.
    """
    from .tui import fields as F
    root = Path(__file__).resolve().parents[1]

    def cell(text) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ").strip()

    lines = [
        "# Settings",
        "",
        "Generated by `mdprint settings --docs` from the field table "
        "(`mdprint/tui/fields.py`) — the single source of truth all four front ends read. "
        "Do not edit by hand.",
        "",
    ]
    for section in F.SECTIONS:
        fields = F.fields_of_section(section)
        if not fields:
            continue
        lines += [f"## {section}", "",
                  "| Key | Label | Kind | Default | Help |",
                  "| --- | --- | --- | --- | --- |"]
        for field in fields:
            lines.append(
                f"| `{cell(field.key)}` | {cell(field.label)} | {cell(field.kind)} | "
                f"{cell(F.spec_default(field.key))} | {cell(field.help)} |")
        lines.append("")
    path = root / "docs" / "SETTINGS.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return path


def _print_diff_report(result: dict) -> None:
    """The human `mdprint diff` report: the two summaries, then the first differing page."""
    a, b = result["a"], result["b"]

    def fonts_text(names: list[str]) -> str:
        return ", ".join(names) if names else "(none embedded)"

    print("mdprint diff")
    print(f"  A: {Path(a['path']).name}  {a['pages']} page(s)  "
          f"{a['page_sizes'][0] if a['page_sizes'] else '(unreadable)'}")
    print(f"  B: {Path(b['path']).name}  {b['pages']} page(s)  "
          f"{b['page_sizes'][0] if b['page_sizes'] else '(unreadable)'}")
    print()

    def row(label: str, a_text: str, b_text: str, same: bool) -> None:
        mark = "identical" if same else "differ"
        print(f"  {label:<18} {a_text}  |  {b_text}   [{mark}]")

    row("page count", str(a["pages"]), str(b["pages"]), a["pages"] == b["pages"])
    row("page size(s)", a["page_sizes"][0] if a["page_sizes"] else "-",
        b["page_sizes"][0] if b["page_sizes"] else "-",
        a["page_sizes"] == b["page_sizes"])
    row("embedded fonts", fonts_text(a["fonts"]), fonts_text(b["fonts"]),
        a["fonts"] == b["fonts"])
    row("page-1 drawings", str(a["drawings_page1"]), str(b["drawings_page1"]),
        a["drawings_page1"] == b["drawings_page1"])
    print()
    scope = result.get("scope") or {}
    if scope.get("checked"):
        print(f"  checked: {', '.join(scope['checked'])}")
    if scope.get("not_checked"):
        print(f"  not checked: {', '.join(scope['not_checked'])}")
    print()

    if result["identical"]:
        print("  result: no differences in checked properties")
        print("  (this is a structural check, not a visual one — a colour or image change "
              "can still be there)")
        return
    page = result["first_differing_page"]
    if page:
        print(f"  first differing page: {page}"
              + (f" (word {result['first_differing_line']} of the page text)"
                 if result["first_differing_line"] else ""))
        if result["diff"]:
            print(f"  --- unified diff (page {page}) ---")
            for line in result["diff"].splitlines():
                print("  " + line)
    else:
        print("  text is identical; only the metadata above differs")
    print(f"  result: differ ({len(result['differences'])} change(s))")


def _preset_near_miss(name: str) -> list[str]:
    """Names close to a mistyped preset — the same near-miss help `mdprint explain` offers."""
    import difflib

    from . import presets as store
    names = list(store.all_presets())
    near = [candidate for candidate in names if name.lower() in candidate.lower()][:4]
    if not near:
        near = difflib.get_close_matches(name, names, n=4, cutoff=0.6)
    return near


def _setting_value_text(value) -> str:
    return "(unset)" if value in (None, "") else str(value)
