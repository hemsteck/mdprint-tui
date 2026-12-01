"""Command line interface: `python -m mdprint <command> …`."""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path

from . import cache as cachelib
from . import pipeline, planinfo
from .geometry import resolve as resolve_geometry
from .impose import plan_text
from .overlay import OVERLAY_CHOICES
from .paper import PAPERS
from .spec import MODES, ContentSpec, CssSpec, Job, SheetSpec
from .styles import get_style, load_styles, style_table


def _add_build_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("inputs", nargs="*", help="Markdown file(s)")
    p.add_argument("--mode", choices=MODES, default=None,
                   help="Default: pages on A4 (1 page per sheet)")
    p.add_argument("--style", default="", help="style ID, number or name (empty = catalogue default)")
    p.add_argument("--style-dir", default=None, help="alternative styles/ directory")
    p.add_argument("--paper", default="A4", help=f"paper size: {', '.join(sorted(PAPERS))}")
    p.add_argument("--orientation", choices=("auto", "portrait", "landscape"), default="auto")
    p.add_argument("--pages-per-sheet", type=int, default=None,
                   help="logical pages per sheet (booklet: 4/8/16, nup: 2/4/6/8/9/16)")
    p.add_argument("--rows", type=int, default=None, help="grid rows per printed page")
    p.add_argument("--cols", type=int, default=None, help="grid columns per printed page")
    p.add_argument("--duplex", dest="duplex", action="store_true", default=None)
    p.add_argument("--auto-rotate", dest="auto_rotate", action="store_true", default=False,
                   help="nup: rotate the portrait logical page 90° to fit a landscape cell")
    p.add_argument("--single-sided", dest="duplex", action="store_false")
    p.add_argument("--flip", choices=("short", "long"), default="short")
    p.add_argument("--gap-mm", type=float, default=0.0, help="gap between the pages")
    p.add_argument("--paper-thickness", type=float, default=0.0, metavar="MM",
                   help="one sheet, in mm (0.10 for 100 g/m²) — gives the booklet spine "
                        "estimate and, with --creep left empty, the creep compensation")
    p.add_argument("--creep", type=float, default=0.0, metavar="MM",
                   help="booklet creep: shift the innermost leaf this far toward the spine "
                        "so a folded, untrimmed booklet lines up")
    p.add_argument("--signature", type=int, default=0, metavar="PAGES",
                   help="booklet: split into folded signatures of this many pages "
                        "(0 = one signature)")
    p.add_argument("--guides", choices=("style", "none", "fold", "fold+cut", "crop", "frame"),
                   default="style")
    p.add_argument("--marks", choices=("none", "corners", "crosses"), default="none")
    p.add_argument("--guides-overlay", nargs="?", const="area+columns+cells",
                   choices=("off", "area", "area+columns", "area+columns+cells", "all"),
                   default="off",
                   help="print type-area guides into the PDF: area (margin), "
                        "+columns, +cells (cells), all (+mm rulers); no value = "
                        "area+columns+cells")
    p.add_argument("--page-numbers",
                   choices=("off", "footer-center", "footer-outer", "header-outer"),
                   default="footer-center")
    p.add_argument("--page-offset", type=int, default=1)
    p.add_argument("--watermark", default="")
    p.add_argument("--cover-page", action="store_true",
                   help="insert a blank cover page as the first logical page")
    p.add_argument("--no-reader-pdf", dest="reader_pdf", action="store_false", default=True)
    p.add_argument("--combine", action="store_true",
                   help="build all input files as ONE document (each file starts "
                        "on a new page)")

    p.add_argument("--columns", type=int, default=0, help="text columns (0 = style default)")
    p.add_argument("--set", dest="sets", action="append", default=None,
                   metavar="KEY=VALUE",
                   help="set any setting by the name the field table uses, e.g. "
                        "--set content.table_rules=cols or --set content.code_line_numbers=1 "
                        "(mdprint settings lists them all); applied after the named flags")
    p.add_argument("--column-gap", type=float, default=None, help="column gap in mm")
    p.add_argument("--column-rule", choices=("style", "none", "hairline", "solid", "dashed"),
                   default="style")
    p.add_argument("--body-size", type=float, default=None, help="body size in pt")
    p.add_argument("--leading", type=float, default=None, help="leading (factor)")
    p.add_argument("--weight", type=int, default=None, help="font weight 300..900")
    p.add_argument("--font", default=None, help="CSS font-family Stack")
    p.add_argument("--mono-font", default=None)
    p.add_argument("--lang", default="",
                   help="document language for hyphenation/metadata (e.g. en, de) — "
                        "empty = the front matter's lang:, else en")
    p.add_argument("--flavor", "--flavour", dest="flavor", default=None,
                   choices=("auto", "commonmark", "gfm", "obsidian", "both"),
                   help="Markdown dialect: auto (default) follows the document — GitHub "
                        "alerts/tasks/strike/autolinks and Obsidian "
                        "highlights/callouts/tags/wikilinks/embeds/comments; commonmark "
                        "turns both off")
    p.add_argument("--vault", dest="vault_dir", default=None,
                   help="folder where [[Note]] and ![[Note]] embeds are looked for")
    p.add_argument("--font-dir", default=None, help="folder with local .ttf/.otf")
    p.add_argument("--margin", type=float, default=None, help="page margin in mm")
    p.add_argument("--margins", default=None, help="four values: top,right,bottom,left")
    p.add_argument("--scale", type=float, default=None,
                   help="force type scaling (1.0 = none)")
    p.add_argument("--no-auto-scale", action="store_true",
                   help="no automatic font fitting to the page size")
    p.add_argument("--scale-exponent", type=float, default=0.25)
    p.add_argument("--heading-scale", type=float, default=1.0, help="headings relative")
    p.add_argument("--code-scale", type=float, default=1.0)
    p.add_argument("--inline-code-scale", type=float, default=1.0)
    p.add_argument("--table-scale", type=float, default=1.0)
    p.add_argument("--list-scale", type=float, default=1.0)
    p.add_argument("--quote-scale", type=float, default=1.0)
    p.add_argument("--image-scale", type=float, default=1.0, help="max. image width (factor)")
    p.add_argument("--para-gap", type=float, default=None, help="paragraph spacing in mm")
    p.add_argument("--heading-gap", type=float, default=None)
    p.add_argument("--list-indent", type=float, default=None)
    p.add_argument("--first-indent", type=float, default=0.0, help="first-line indent in mm")
    p.add_argument("--justify", action="store_true", help="justified")
    p.add_argument("--no-hyphenate", dest="hyphenate", action="store_false", default=True)
    p.add_argument("--no-code-autofit", dest="code_autofit", action="store_false", default=True)
    p.add_argument("--code-wrap", action="store_true", help="wrap code instead of shrinking it")
    p.add_argument("--no-highlight", dest="highlight", action="store_false", default=True,
                   help="print fenced code as plain text (no syntax colour)")
    p.add_argument("--highlight-theme", default="auto", metavar="NAME",
                   help="Pygments palette for code (default: auto — follows the code "
                        "background; try tango, friendly, bw, github-dark, monokai)")
    p.add_argument("--tab-size", type=int, default=4)
    p.add_argument("--heading-decoration", choices=("style", "plain", "none"), default="style")
    p.add_argument("--toc", action="store_true", help="table of contents (h1-h3)")
    p.add_argument("--toc-pages", action="store_true",
                   help="table of contents with the page each heading lands on (implies "
                        "--toc; costs two extra renders)")
    p.add_argument("--no-footnotes", dest="footnotes", action="store_false", default=True,
                   help="[^1] footnotes and Term/: definition lists are not evaluated")
    p.add_argument("--numbering", action="store_true", help="number sections")
    p.add_argument("--drop-caps", action="store_true",
                   help="large decorated initial on the paragraph after a heading")
    p.add_argument("--no-figure-captions", dest="figure_captions", action="store_false",
                   default=True, help="![alt](url) stays a bare image, no caption")
    p.add_argument("--widows", type=int, default=2, help="min lines a paragraph leaves on a page")
    p.add_argument("--orphans", type=int, default=2, help="min lines a paragraph keeps on a page")
    p.add_argument("--small-caps", action="store_true")
    p.add_argument("--letter-spacing", default="", help="extra tracking, e.g. 0.02em")
    p.add_argument("--table-banding", choices=("off", "shade", "accent"), default="off",
                   help="zebra rows on tables")
    p.add_argument("--table-spacing", default="",
                   help="extra margin around tables, e.g. 1.5mm")
    p.add_argument("--table-wrap", choices=("off", "left", "right"), default="off",
                   help="text flows around the table (left/right float)")
    p.add_argument("--no-title-block", dest="title_block", action="store_false", default=True)
    p.add_argument("--frontmatter", choices=("title-block", "verbatim", "both", "hide"),
                   default="title-block")
    p.add_argument("--no-boxes", dest="boxes", action="store_false", default=True)
    p.add_argument("--css-var", action="append", default=[], metavar="NAME=VALUE",
                   help="set an arbitrary CSS variable (repeatable)")
    p.add_argument("--css", default="", help="additional CSS (text)")
    p.add_argument("--css-file", default="", help="additional CSS file (wins last)")
    p.add_argument("--no-style-css", action="store_true", help="use only 00_base.css")
    p.add_argument("--no-base-css", action="store_true")
    p.add_argument("--renderer", choices=("auto", "chromium", "weasyprint"), default="auto")
    p.add_argument("--browser", default=None, help="path to msedge/chrome")
    p.add_argument("--out", default="", help="output folder")
    p.add_argument("--suffix", default="", help="name suffix")
    p.add_argument("--open", dest="open_after", action="store_true", default=False)
    p.add_argument("--keep-html", action="store_true")
    p.add_argument("--proof", action="store_true",
                   help="also write a proof sheet (inks, a 100 mm ruler, trim marks and the "
                        "settings digest) next to the imposed PDF")
    p.add_argument("--job", default="", help="load job JSON (overrides options)")
    p.add_argument("--preset", default="",
                   help="preset as a starting point (see: mdprint presets); "
                        "fine-tuning with --body-size/--scale/--columns/--css-var …")
    p.add_argument("--save-job", default="", help="write job JSON")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    p.add_argument("--quiet", action="store_true")


def apply_job_overrides(job: Job, args) -> Job:
    """Apply the 'tweak on replay' flags when --job provided the base job."""
    c = job.content
    if args.body_size:
        c.body_size_pt = float(args.body_size)
    if args.scale:
        c.scale_override = float(args.scale)
    if args.columns:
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
    if args.suffix:
        job.name_suffix = args.suffix
    job.open_after = bool(args.open_after)     # replays stay quiet unless --open
    if getattr(args, "combine", False):
        job.combine = True                     # an explicit flag beats the preset
    return job


def job_from_args(args) -> Job:
    """Build a Job from the CLI arguments, or from --job/--preset plus overrides."""
    if getattr(args, "preset", "") and not args.job:
        from . import presets as store
        job = apply_job_overrides(store.get_preset(args.preset), args)
        job.inputs = [str(x) for x in args.inputs]
        if args.style:                      # empty default → keep the preset style
            job.css.style_id = args.style
        if args.mode:
            job.mode = args.mode
        if args.out:
            job.output_dir = args.out
        return job
    if args.job:
        job = apply_job_overrides(Job.load(args.job), args)
        if args.inputs:
            job.inputs = [str(x) for x in args.inputs]
        if args.style:                      # empty default → keep the saved style
            job.css.style_id = args.style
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


def _write_proof_sheets(job, results, style, *, quiet: bool = False) -> list[Path]:
    """Write a proof sheet per built document (the sheet a print shop asks for)."""
    from . import proof as proof_mod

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
                print(f"  proof sheet: {path.name}")
        except Exception as exc:                      # never fail a build over the proof
            if not quiet:
                print(f"  proof sheet failed: {exc}")
    return written


def cmd_settings(args) -> int:
    """Print the field table: every setting, with the name `--set` takes."""
    from .tui import fields as F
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


def cmd_explain(args) -> int:
    """Explain one setting: the value in force, the layer that decided it, what every other
    catalogue style would give, and which front ends expose it.

    The value and its ``source`` come from `cssbuild.css_variables` — the same table the GUI
    reads — so this cannot drift from what a build actually uses.  A *virtual* key is honest
    about having no single source.
    """
    from . import cssbuild
    from . import presets as store
    from .tui import fields as F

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
    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    geom = resolve_geometry(job, style)
    virtual = key in F.VIRTUAL_KEYS
    var = field.var or ""
    table = {name: (value, source)
             for name, value, source in cssbuild.css_variables(job, style, geom)}

    try:
        job_value = F.get_value(job, key)
    except (AttributeError, KeyError, TypeError, ValueError):
        job_value = None

    preset_name = str(getattr(args, "preset", "") or "")
    preset_sets_it = False
    if preset_name:
        try:
            preset_job = store.get_preset(preset_name)
            pv = F.get_value(preset_job, key)
            default = F.spec_default(key)
            preset_sets_it = (str(pv) not in ("", "None")
                              and str(pv) != str(default)
                              and str(pv) == str(job_value))
        except (KeyError, AttributeError, TypeError, ValueError):
            preset_sets_it = False

    css_value, css_source = table.get(var, (None, "")) if var else (None, "")
    if virtual:
        value_text = _explain_value(job_value)
    elif var and css_source:
        value_text = css_value
    else:
        value_text = _explain_value(job_value)
        css_source = css_source or ""

    layer = _explain_layer(css_source=css_source, job_value=job_value,
                           spec_default=F.spec_default(key), preset_name=preset_name,
                           preset_sets_it=preset_sets_it, style_id=style.id, virtual=virtual)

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
            mark = "   ← current" if s.id == style.id else ""
            print(f"  {s.id:22} {_explain_value(shown):32} {origin}{mark}")
    else:
        print("\nwhat each catalogue style would give:")
        print("  (no CSS variable — the stylesheets do not set this; it comes from the "
              "job/spec alone)")

    print("\nfront ends that expose it:")
    print(f"  CLI      --set {key}=…" + (f"   [{field.kind}]" if field.kind else ""))
    print(f"  serve    /set?{key}=…")
    print(f"  TUI      a row in the “{field.tab}” tab")
    print(f"  GUI      a row in the “{field.tab}” section")
    return 0


def cmd_build(args) -> int:
    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")
    if args.save_job:
        job.save(args.save_job)
        print(f"Job saved: {args.save_job}")

    def progress(stage: str, detail: str = ""):
        if not args.quiet:
            print(f"  [{stage:9}] {detail}")

    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    results = pipeline.build_job(job, progress=progress, style=style)
    errors = [r for r in results if not r.print_pdf]
    for r in results:
        if r.print_pdf:
            print(f"\n{Path(r.source).name}: {r.summary()}")
            for w in r.warnings:
                print(f"  ! {w}")
    if getattr(args, "proof", False):
        _write_proof_sheets(job, results, style, quiet=args.quiet)
    if getattr(args, "bundle", ""):
        from . import bundle as bundle_mod
        info = bundle_mod.build_bundle(args.bundle, job, results, style=style)
        print(f"\nBundle: {info['path']}")
        print(f"  {info['size']:,} bytes · {len(info['members'])} member(s)")
        for name in info["members"]:
            print(f"    {name}")
    if args.json:
        print(json.dumps([r.as_dict() for r in results], indent=2, ensure_ascii=False))
    return 1 if errors else 0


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


def cmd_watch(args) -> int:
    """Rebuild whenever an input file changes — the edit loop."""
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
    try:
        while True:
            state = _input_state(paths)
            if state != seen:
                seen = state
                builds += 1
                print(f"\n--- build {builds} — {time.strftime('%H:%M:%S')} ---")
                try:
                    cmd_build(args)
                except SystemExit as exc:           # a bad job must not end the watch
                    if exc.code not in (0, None):
                        print(f"  ! build stopped: {exc}", file=sys.stderr)
                except Exception as exc:            # noqa: BLE001 - keep watching
                    print(f"  ! build failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            if limit and builds >= limit:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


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
        message = (f"sent to the printer ({tool}, paper {info.get('paper', paper)}, 100 %): "
                   f"{name}")
    return {"ok": True, "pdf": name, "tool": tool,
            "printer": info.get("printer") or (printer or ""),
            "paper": info.get("paper", paper), "command": command,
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


def cmd_print(args) -> int:
    """Build the job, then send the imposed PDF to a printer at 100 % on the chosen paper."""
    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")

    def progress(stage: str, detail: str = ""):
        if not args.quiet:
            print(f"  [{stage:9}] {detail}")

    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    results = pipeline.build_job(job, progress=progress, style=style)
    errors = [r for r in results if not r.print_pdf]
    if getattr(args, "proof", False):
        _write_proof_sheets(job, results, style, quiet=args.quiet)
    reports = print_job_results(job, results, printer=args.printer,
                                copies=args.copies, dry_run=args.show)
    for report in reports:
        if not report["ok"]:
            print(f"  ! {report['message']}")
            errors.append(report)
            continue
        if report["dry_run"]:
            print(f"  would print ({report['tool']}): {report['command']}")
            continue
        print(f"  sent to the printer ({report['tool']}, paper {report['paper']}, 100 %): "
              f"{report['pdf']}")
        if report["tool"] == "shell":
            print("  ! the system print verb cannot fix scale/paper — set the printer to "
                  "actual size / DIN A4 / no booklet mode")
    if args.json:
        print(json.dumps([r.as_dict() for r in results], indent=2, ensure_ascii=False))
    return 1 if errors else 0


def cmd_check(args) -> int:
    """Build with the type-area overlay, verify the imposition, write the report."""
    from . import check as checkmod
    job = job_from_args(args)
    if not job.inputs:
        raise SystemExit("Please specify at least one Markdown file.")

    def progress(stage: str, detail: str = ""):
        if not args.quiet:
            print(f"  [{stage:9}] {detail}")

    style = get_style(job.css.style_id or job.style_id, job.css.style_dir or None)
    sources = list(job.inputs)
    if job.combine and len(sources) > 1:
        sources = [sources[0]]          # one check over the merged document
    reports = []
    for index, source in enumerate(sources, start=1):
        one = copy.deepcopy(job)
        one.inputs = list(job.inputs) if job.combine else [source]
        report = checkmod.run(one, source, level=args.level, out_dir=args.out or None,
                              report=not args.no_report, style=style, progress=progress,
                              fail_on_warning=bool(getattr(args, "fail_on_warning", False)))
        reports.append(report)
        print()
        print(checkmod.report_text(report))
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
    style = get_style(job.css.style_id, args.style_dir)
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
        kind = "built-in" if store.is_builtin(name) else "own"
        try:
            g = resolve_geometry(job, get_style(job.css.style_id or None,
                                                job.css.style_dir or None))
            geom = (f"{g.sheet_paper} {g.cols}x{g.rows} "
                    f"{g.page_w_mm:.1f}x{g.page_h_mm:.1f}mm  "
                    f"{store.columns_text(g.content_columns)}"
                    f"{' duplex' if g.duplex else ''}")
        except Exception as exc:
            geom = f"(geometry not resolvable: {exc})"
        print(f"{name:20} {kind} {job.mode:10} {geom}")
    print("\nApply presets:  mdprint build FILE.md --preset NAME [--columns 3 …]")
    print("Own presets:    mdprint preset-save NAME … · preset-delete NAME")
    return 0


def cmd_locks(args) -> int:
    """Show or change which fields a preset may not overwrite."""
    from . import presets as store
    from .tui import fields as F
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
    print("\nLocks apply in the GUI and TUI (“locked” next to the field). "
          "The CLI stays explicit:\nflags always win, locks are not applied there.")
    return 0


def cmd_swatch(args) -> int:
    """Render style swatches to disk (the GUI does this in the background)."""
    from . import presets as store
    from . import swatch
    job = store.get_preset(args.preset) if args.preset else store.default_job()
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
    job.inputs = []                      # a preset never carries the file list
    path = store.save_preset(args.name, job)
    print(f"Preset saved: {args.name} → {path}")
    print(f"  {store.describe(args.name, store.capture(job))}")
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
    touched = store.import_presets(args.path, overwrite=not args.keep)
    print(f"{len(touched)} preset(s) imported: {', '.join(touched) or '—'}")
    return 0 if touched else 1


def cmd_preset_export(args) -> int:
    from . import presets as store
    out = store.export_presets(args.path, names=args.name or None)
    print(f"Presets exported: {out}")
    return 0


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

    if result["identical"]:
        print("  result: identical")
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
    for record in records:
        print("  " + printlog.describe(record))
    print(f"  {len(records)} entr{'y' if len(records) == 1 else 'ies'}"
          + (f" (last {tail})" if tail and len(records) == tail else ""))
    return 0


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


def cmd_preset_diff(args) -> int:
    """Which settings two presets disagree about — both values shown.

    Driven entirely off the field table (`mdprint/tui/fields.py`), the one list all four front
    ends read, so a new setting shows up here without a second list to keep in step.  A value is
    read through `fields.get_value`, so a virtual row (a view over two spec fields) compares too.
    """
    from . import presets as store
    from .tui import fields as F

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


def build_parser() -> argparse.ArgumentParser:
    """The whole command line interface.

    Kept apart from `main` so tests (and the docs) can build an argument namespace without
    running anything; `main` only parses and dispatches.
    """
    parser = argparse.ArgumentParser(
        prog="mdprint", description="Markdown → print-ready PDFs (booklet, A4 columns, "
                                    "zine, PocketMod) with TUI and CLI.")
    parser.add_argument("--version", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p_build = sub.add_parser("build", help="generate PDF(s)")
    _add_build_options(p_build)
    p_build.add_argument("--bundle", default="", metavar="ZIP",
                         help="also write one zip with the input(s), the images they "
                              "reference, the style CSS the build used, the job JSON and a "
                              "README that says how to rebuild it")
    p_build.set_defaults(func=cmd_build)

    p_print = sub.add_parser("print", help="build, then send the print PDF to a printer "
                                           "(100 percent, chosen paper, no scaling)")
    _add_build_options(p_print)
    p_print.add_argument("--printer", default=None,
                         help="printer name (default: the system default printer)")
    p_print.add_argument("--copies", type=int, default=1)
    p_print.add_argument("--show", action="store_true",
                         help="show the print command without printing")
    p_print.set_defaults(func=cmd_print)

    p_printlog = sub.add_parser("printlog", help="show the print-run log "
                                                 "(builds and actual prints)")
    p_printlog.add_argument("--tail", type=int, default=20,
                            help="show only the last N entries (0 = all; default %(default)s)")
    p_printlog.add_argument("--json", action="store_true", help="machine-readable output")
    p_printlog.set_defaults(func=cmd_printlog)

    p_watch = sub.add_parser("watch", help="rebuild whenever an input file changes "
                                           "(edit loop; Ctrl+C to stop)")
    _add_build_options(p_watch)
    p_watch.add_argument("--interval", default="1.0",
                         help="how often to look for changes, in seconds (minimum 0.2)")
    p_watch.add_argument("--iterations", default="0",
                         help="stop after this many builds (0 = run until Ctrl+C; useful "
                              "for scripts and tests)")
    p_watch.set_defaults(func=cmd_watch)

    p_plan = sub.add_parser("plan", help="show the imposition plan (without rendering)")
    _add_build_options(p_plan)
    p_plan.add_argument("--pages", default="16",
                        help="test page count or 'auto' (count the document – renders once)")
    p_plan.add_argument("--svg", default="",
                        help="also write the sheet map as SVG (viewBox in mm, so it can be "
                             "plotted or printed 1:1)")
    p_plan.add_argument("--svg-type-area", action="store_true",
                        help="include the type area and column rules in the SVG")
    p_plan.set_defaults(func=cmd_plan)

    p_check = sub.add_parser("check", help="control sheet: overlay PDF, imposition "
                                           "check and one-sided report")
    _add_build_options(p_check)
    p_check.add_argument("--level", choices=OVERLAY_CHOICES, default=None,
                         help="scope of the guides (default: as in the job, otherwise all)")
    p_check.add_argument("--no-report", action="store_true",
                         help="no report PDF (the text report is still printed)")
    p_check.add_argument("--fail-on-warning", action="store_true",
                         help="exit code 1 on warnings too (own "
                              "type-area notes do not count)")
    p_check.set_defaults(func=cmd_check)

    p_diff = sub.add_parser("diff", help="compare two finished PDFs "
                                         "(exit 0 identical, 1 differ, 2 unreadable)")
    p_diff.add_argument("pdfs", nargs=2, metavar=("A", "B"), help="the two PDFs to compare")
    p_diff.add_argument("--json", action="store_true", help="machine-readable output")
    p_diff.set_defaults(func=cmd_diff)

    p_lint = sub.add_parser("lint", help="flag structure problems a reader will hit "
                                         "(exit non-zero on an error-class finding)")
    _add_build_options(p_lint)
    p_lint.set_defaults(func=cmd_lint)

    p_styles = sub.add_parser("styles", help="show the style catalogue")
    p_styles.add_argument("--json", action="store_true")
    p_styles.add_argument("--style-dir", default=None)
    p_styles.set_defaults(func=cmd_styles)

    p_fonts = sub.add_parser("fonts", help="search installed fonts, manage favourites")
    p_fonts.add_argument("query", nargs="*", help="words that must all appear in the name")
    p_fonts.add_argument("--mono", action="store_true", help="monospace families only")
    p_fonts.add_argument("--kind", choices=("serif", "sans-serif", "monospace", "cursive",
                                            "fantasy"), default=None)
    p_fonts.add_argument("--favourites", "--favorites", action="store_true",
                         help="only your favourites")
    p_fonts.add_argument("--fav", action="append", metavar="NAME", help="add a favourite")
    p_fonts.add_argument("--unfav", action="append", metavar="NAME",
                         help="remove a favourite")
    p_fonts.add_argument("--font-dir", default=None,
                         help="also list the families a font folder provides")
    p_fonts.add_argument("--json", action="store_true")
    p_fonts.set_defaults(func=cmd_fonts)

    p_presets = sub.add_parser("presets", help="show presets "
                                                "(built-in + own)")
    p_presets.add_argument("--json", action="store_true")
    p_presets.set_defaults(func=cmd_presets)

    p_psave = sub.add_parser("preset-save", help="save the current options as a preset")
    _add_build_options(p_psave)
    p_psave.add_argument("name", help="name of the preset")
    p_psave.set_defaults(func=cmd_preset_save)

    p_pdel = sub.add_parser("preset-delete", help="delete a custom preset")
    p_pdel.add_argument("name")
    p_pdel.set_defaults(func=cmd_preset_delete)

    p_pimp = sub.add_parser("preset-import", help="import presets from JSON")
    p_pimp.add_argument("path")
    p_pimp.add_argument("--keep", action="store_true",
                        help="do not overwrite existing presets")
    p_pimp.set_defaults(func=cmd_preset_import)

    p_pexp = sub.add_parser("preset-export", help="export presets as JSON")
    p_pexp.add_argument("path")
    p_pexp.add_argument("--name", action="append", default=None,
                        help="only this preset (repeatable)")
    p_pexp.set_defaults(func=cmd_preset_export)

    p_preset = sub.add_parser("preset", help="preset questions (currently: diff)")
    preset_sub = p_preset.add_subparsers(dest="preset_command")
    p_pdiff = preset_sub.add_parser("diff", help="which settings two presets disagree about")
    p_pdiff.add_argument("a", metavar="A", help="the first preset (built-in or your own)")
    p_pdiff.add_argument("b", metavar="B", help="the second preset")
    p_pdiff.add_argument("--json", action="store_true", help="machine-readable output")
    p_pdiff.set_defaults(func=cmd_preset_diff)
    p_preset.set_defaults(func=None)

    p_locks = sub.add_parser("locks", help="show/change locked fields "
                                           "(presets may not overwrite them)")
    p_locks.add_argument("--lock", action="append", default=None, metavar="FIELD",
                         help="lock a field, e.g. content.columns")
    p_locks.add_argument("--unlock", action="append", default=None, metavar="FIELD")
    p_locks.add_argument("--clear", action="store_true", help="clear all locks")
    p_locks.set_defaults(func=cmd_locks)

    p_set = sub.add_parser("settings", help="list every setting (the names --set accepts)")
    p_set.add_argument("--tab", default="", help="only this settings tab, e.g. Tables")
    p_set.add_argument("--grep", default="", help="only settings whose key or label matches")
    p_set.add_argument("--kind", default="", help="only this kind, e.g. enum or bool")
    p_set.add_argument("--keys", action="store_true", help="print the keys only")
    p_set.add_argument("--docs", action="store_true",
                       help="write docs/SETTINGS.md generated from the field table")
    p_set.set_defaults(func=cmd_settings)

    p_explain = sub.add_parser("explain", help="explain one setting: its value, the layer "
                                               "that decided it, what each style would give "
                                               "and which front ends expose it")
    _add_build_options(p_explain)
    p_explain.add_argument("key", help="a setting key, e.g. content.columns "
                                       "(mdprint settings lists them all)")
    p_explain.set_defaults(func=cmd_explain)

    p_sw = sub.add_parser("swatch", help="render style samples (like in the GUI)")
    p_sw.add_argument("--style", default="", help="only this style (ID or name)")
    p_sw.add_argument("--style-dir", default=None)
    p_sw.add_argument("--preset", default="", help="starting preset (default: A4/1 page)")
    p_sw.add_argument("--paper", default="", help="override the paper size")
    p_sw.add_argument("--columns", type=int, default=0)
    p_sw.add_argument("--out", default="", help="output folder (default: ./.cache/swatches)")
    p_sw.set_defaults(func=cmd_swatch)

    p_doctor = sub.add_parser("doctor", help="check the environment")
    p_doctor.set_defaults(func=cmd_doctor)

    p_audit = sub.add_parser("audit", help="print the project's own measurements "
                                           "(exit non-zero when a threshold is exceeded)")
    p_audit.add_argument("--json", action="store_true", help="machine-readable output")
    p_audit.set_defaults(func=cmd_audit)

    p_cache = sub.add_parser("cache", help="inspect and clean the cache "
                                           "(previews, style samples)")
    p_cache.add_argument("--stats", action="store_true", help="show the size only")
    p_cache.add_argument("--prune", action="store_true",
                         help="delete the oldest entries until the budget fits")
    p_cache.add_argument("--clear", action="store_true", help="delete the entire cache")
    p_cache.add_argument("--max-mb", type=float, default=cachelib.DEFAULT_BUDGET_MB,
                         help="budget in MB (default: %(default)s)")
    p_cache.add_argument("--json", action="store_true", help="machine-readable output")
    p_cache.add_argument("--dir", default="", help="a different cache folder")
    p_cache.set_defaults(func=cmd_cache)

    p_serve = sub.add_parser("serve", help="serve the plan, the settings and the built PDF "
                                           "over HTTP (for a phone or a small screen)")
    _add_build_options(p_serve)
    p_serve.add_argument("--host", default="127.0.0.1",
                         help="address to bind to (default 127.0.0.1 — this machine only; "
                              "anything else is reachable from the whole network)")
    p_serve.add_argument("--port", default="8765", help="port (0 = pick a free one)")
    p_serve.add_argument("--pages", default="0",
                         help="assume this many pages until the first build (the plan is an "
                              "estimate until then; the build replaces it with the real count)")
    p_serve.add_argument("--printer", default=None,
                         help="printer for GET /print (default: the system default printer)")
    p_serve.add_argument("--copies", type=int, default=1,
                         help="copies GET /print sends (default: 1)")
    p_serve.set_defaults(func=cmd_serve)

    p_tui = sub.add_parser("tui", help="start the terminal UI (slower, remote-friendly)")
    p_tui.add_argument("inputs", nargs="*")
    p_tui.add_argument("--job", default="")
    p_tui.set_defaults(func=None)

    p_gui = sub.add_parser("gui", help="start the graphical UI (Tkinter, fast)")
    p_gui.add_argument("inputs", nargs="*")
    p_gui.add_argument("--job", default="")
    p_gui.add_argument("--style-dir", default=None)
    p_gui.add_argument("--theme", default=None, choices=("light", "dark"),
                       help="window theme (remembered; overrides the saved choice "
                            "for this start)")
    p_gui.set_defaults(func=None)

    return parser


def _utf8_streams() -> None:
    """Make the CLI's own output UTF-8 and lossy.

    The progress lines contain characters the console code page may not have — an arrow is
    enough — and a cp1252 console then raises UnicodeEncodeError *inside* the build, which kills
    it outright.  A packaged exe meets such a console far more often than a developer's UTF-8
    terminal does; this was found exactly there.  The stream is fixed, not the copy: the arrow is
    part of the output.  Guarded, because a test's StringIO has no `reconfigure`.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # no reconfigure (a StringIO in a test, a closed stream): nothing to fix


def main(argv=None) -> int:
    _utf8_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version or args.command is None:
        from . import __version__
        print(f"mdprint {__version__}")
        if args.command is None and not args.version:
            parser.print_help()
        return 0
    if args.command == "tui":
        from .tui.app import run
        return run(inputs=args.inputs, job_path=args.job or None)
    if args.command == "gui":
        from .gui.app import run
        return run(inputs=args.inputs, job_path=args.job or None,
                   style_dir=args.style_dir or None, theme_name=args.theme)
    if getattr(args, "func", None) is None:
        print(f"mdprint: '{args.command}' needs a subcommand "
              f"(try `mdprint {args.command} --help`)", file=sys.stderr)
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
