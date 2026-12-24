"""Convert parsed CLI arguments to jobs and format command reports."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import overrides
from .geometry import resolve as resolve_geometry
from .printout import print_job_results as print_job_results
from .setting_info import _explain_layer as _explain_layer
from .setting_info import _explain_value as _explain_value
from .spec import Job, SheetSpec

# Most command names match a dataclass attribute. The exceptions live here, once
# for plain builds, saved jobs, preset combinations and every other CLI command.
_ALIASES = {
    "column_gap": "column_gap_mm", "body_size": "body_size_pt", "font": "body_font",
    "lang": "doc_lang", "flavor": "markdown_flavor", "scale": "scale_override",
    "heading_scale": "headings_scale", "para_gap": "para_gap_mm", "heading_gap": "heading_gap_mm",
    "list_indent": "list_indent_mm", "first_indent": "first_line_indent_mm",
    "numbering": "section_numbering", "frontmatter": "frontmatter_mode",
    "paper_thickness": "paper_thickness_mm", "creep": "creep_mm", "signature": "signature_pages",
    "css": "extra_css", "css_file": "extra_css_file", "suffix": "name_suffix",
    "no_auto_scale": "auto_scale", "no_style_css": "disable_style_css",
    "no_base_css": "disable_base_css",
}

OVERRIDES: frozenset[str] = frozenset({
    "mode", "style", "style_dir", "paper", "orientation",
    "pages_per_sheet", "rows", "cols", "duplex", "auto_rotate",
    "flip", "gap_mm", "paper_thickness", "creep", "signature",
    "guides", "marks", "guides_overlay", "page_numbers", "page_offset",
    "watermark", "cover_page", "reader_pdf", "combine", "combine_page_break",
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
def supplied(args, dest: str) -> bool:
    """Optional job flags are present only when explicitly supplied."""
    return dest in vars(args)


def apply_job_overrides(job: Job, args) -> Job:
    """Overlay explicit options only. Never copy a subcommand's positional name."""
    if args.inputs:
        job.inputs = list(map(str, args.inputs))
    if supplied(args, "out"):
        job.output_dir = args.out
    job.open_after = getattr(args, "open_after", False)
    for name, value in vars(args).items():
        if name not in OVERRIDES:
            continue
        key = _ALIASES.get(name, name)
        if name == "style":
            job.css.style_id = job.style_id = value
        elif name == "no_auto_scale":
            job.content.auto_scale = False
        elif name == "toc_pages":
            job.content.toc = job.content.toc_page_numbers = True
        elif name == "margin":
            job.content.margins_mm = [value] * 4
        elif name == "margins":
            job.content.margins_mm = [float(x) for x in value.replace(";", ",").split(",")]
        elif name == "css_var":
            for item in value:
                if "=" not in item:
                    raise SystemExit(f"--css-var expects NAME=VALUE, got {item!r}")
                k, v = item.split("=", 1)
                name = k.strip()
                job.content.variables[name if name.startswith("--") else f"--mdp-{name}"] = v.strip()
        elif key in ("mode", "name_suffix", "combine", "combine_page_break",
                     "keep_html", "renderer"):
            setattr(job, key, value)
        else:
            for target in (job.content, job.sheet, job.css):
                if key in target.__dataclass_fields__:
                    setattr(target, key, value)
                    break
    return job


def job_from_args(args) -> Job:
    """Apply selected groups over a complete job. Explicit flags win over --set for all jobs."""
    from . import presets
    job = Job.load(args.job) if args.job else presets.default_job()
    mode = getattr(args, "mode", None)
    if mode and mode != "pages" and not args.job and not args.imposition:
        job.mode = mode
        job.sheet = SheetSpec()
    try:
        job = presets.selected(job, args.imposition, args.format_preset, getattr(args, "style_module", ()))
    except (ValueError, KeyError) as exc:
        raise SystemExit(str(exc)) from None
    apply_sets(job, getattr(args, "sets", None))
    apply_job_overrides(job, args)
    return job


def set_value(field, raw: str, item: str):
    """Preserve the CLI error contract for callers parsing one override."""
    try:
        return overrides.parse_value(field, raw, item)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


def apply_sets(job, pairs, session=None) -> None:
    try:
        overrides.apply_sets(job, pairs, session)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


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
    from . import fields as F
    from . import tokens as T
    root = Path(__file__).resolve().parents[1]
    registry = T.REGISTRY

    def cell(text) -> str:
        return str(text).replace("|", "\\|").replace("\n", " ").strip()

    lines = [
        "# Settings",
        "",
        "Generated by `mdprint settings --docs` from the canonical token registry "
        "(`mdprint/tokens.py`, populated by `mdprint/fields.py`) — shared by the GUI, "
        "CLI and HTTP service. Do not edit by hand.",
        "",
    ]
    for section in F.SECTIONS:
        fields = registry.by_section(section)
        if not fields:
            continue
        lines += [f"## {section}", "",
                  "Generated groups come from the semantic style registry; `—` means the "
                  "token is not a CSS-variable style token.", "",
                  "| Key | Label | Group | Kind | Default | Help |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for field in fields:
            lines.append(
                f"| `{cell(field.key)}` | {cell(field.label)} | "
                f"{cell(field.style_group_label or '—')} | {cell(field.kind)} | "
                f"{cell(registry.default(field.key))} | {cell(field.help)} |")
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
