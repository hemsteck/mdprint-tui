"""Command line interface: `python -m mdprint <command> …`."""
from __future__ import annotations

import argparse
import sys

from . import cache as cachelib
from .cli_commands import (
    cmd_ai_style,
    cmd_audit,
    cmd_build,
    cmd_cache,
    cmd_check,
    cmd_diff,
    cmd_doctor,
    cmd_explain,
    cmd_fonts,
    cmd_github,
    cmd_lint,
    cmd_locks,
    cmd_plan,
    cmd_preflight,
    cmd_preset_delete,
    cmd_preset_diff,
    cmd_preset_export,
    cmd_preset_import,
    cmd_preset_save,
    cmd_presets,
    cmd_print,
    cmd_printlog,
    cmd_serve,
    cmd_settings,
    cmd_styles,
    cmd_swatch,
    cmd_watch,
)
from .cli_diagnostics import add_diagnostics_command
from .cli_gallery import add_gallery_command
from .cli_inventory import add_inventory_command
from .cli_schema import (
    add_schema_commands,
    cmd_schema,
    cmd_settings_export,
    cmd_settings_import,
)
from .cli_style import add_css_commands
from .cli_support import (
    _explain_layer,
    _explain_value,
    _first_face_name,
    _health_line,
    _input_state,
    _preset_near_miss,
    _print_diff_report,
    _setting_value_text,
    _write_proof_sheets,
    _write_settings_docs,
    apply_job_overrides,
    apply_sets,
    job_from_args,
    set_value,
)
from .cli_templates import add_template_commands
from .overlay import OVERLAY_CHOICES
from .paper import PAPERS
from .preset_scope import STYLE_MODULES
from .printout import _print_report, print_job_results
from .spec import MODES

__all__ = [
    "main",
    "build_parser",
    "apply_job_overrides",
    "apply_sets",
    "job_from_args",
    "print_job_results",
    "set_value",
    "cmd_audit",
    "cmd_build",
    "cmd_cache",
    "cmd_check",
    "cmd_diff",
    "cmd_doctor",
    "cmd_explain",
    "cmd_fonts",
    "cmd_gui",
    "cmd_lint",
    "cmd_locks",
    "cmd_plan",
    "cmd_preflight",
    "cmd_preset_delete",
    "cmd_preset_diff",
    "cmd_preset_export",
    "cmd_preset_import",
    "cmd_preset_save",
    "cmd_presets",
    "cmd_print",
    "cmd_printlog",
    "cmd_serve",
    "cmd_settings",
    "cmd_schema",
    "cmd_settings_export",
    "cmd_settings_import",
    "cmd_styles",
    "cmd_swatch",
    "cmd_watch",
    "_explain_layer",
    "_explain_value",
    "_first_face_name",
    "_health_line",
    "_input_state",
    "_preset_near_miss",
    "_print_diff_report",
    "_print_report",
    "_setting_value_text",
    "_write_proof_sheets",
    "_write_settings_docs",
]


def _preset_flags(p):
    p.add_argument("--imposition", default="", metavar="NAME", help="paper and physical layout")
    p.add_argument("--format-preset", default="", metavar="NAME", help="typography and page style")
    p.add_argument("--style-module", action="append", default=[], metavar="NAME",
                   help="apply a modular style preset after the full style, repeat for more modules")


def _add_build_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("inputs", nargs="*", help="Markdown file(s)")
    # Absent flags must leave a loaded job or either preset untouched. In particular
    # --columns 0, --paper A4 and --single-sided are meaningful explicit overrides.
    def option(*names, **kwargs):
        p.add_argument(*names, default=argparse.SUPPRESS, **kwargs)

    option("--mode", choices=MODES,
                   help="Default: pages on A4 (1 page per sheet)")
    option("--style", help="style ID, number or name (empty = catalogue default)")
    option("--style-dir", help="alternative styles/ directory")
    option("--paper", help=f"paper size: {', '.join(sorted(PAPERS))}")
    option("--orientation", choices=("auto", "portrait", "landscape"))
    option("--pages-per-sheet", type=int,
                   help="logical pages per sheet (booklet: 4/8/16, nup: 2/4/6/8/9/16)")
    option("--rows", type=int, help="grid rows per printed page")
    option("--cols", type=int, help="grid columns per printed page")
    option("--duplex", dest="duplex", action="store_true")
    option("--auto-rotate", dest="auto_rotate", action="store_true",
                   help="nup: rotate the portrait logical page 90° to fit a landscape cell")
    option("--single-sided", dest="duplex", action="store_false")
    option("--flip", choices=("short", "long"))
    option("--gap-mm", type=float, help="gap between the pages")
    option("--paper-thickness", type=float, metavar="MM",
                   help="one sheet, in mm (0.10 for 100 g/m²) — gives the booklet spine "
                        "estimate and, with --creep left empty, the creep compensation")
    option("--creep", type=float, metavar="MM",
                   help="booklet creep: shift the innermost leaf this far toward the spine "
                        "so a folded, untrimmed booklet lines up")
    option("--signature", type=int, metavar="PAGES",
                   help="booklet: split into folded signatures of this many pages "
                        "(0 = one signature)")
    option("--guides", choices=("style", "none", "fold", "fold+cut", "crop", "frame"),
                   )
    option("--marks", choices=("none", "corners", "crosses"))
    option("--guides-overlay", nargs="?", const="area+columns+cells",
                   choices=("off", "area", "area+columns", "area+columns+cells", "all"),

                   help="print type-area guides into the PDF: area (margin), "
                        "+columns, +cells (cells), all (+mm rulers); no value = "
                        "area+columns+cells")
    option("--page-numbers",
                   choices=("off", "footer-center", "footer-outer", "header-outer"),
                   )
    option("--page-offset", type=int)
    option("--watermark")
    option("--cover-page", action="store_true",
                   help="insert a blank cover page as the first logical page")
    option("--no-reader-pdf", dest="reader_pdf", action="store_false")
    option("--combine", action="store_true",
                   help="build all input files as ONE document (each file starts "
                        "on a new page)")
    option("--combine-no-page-break", dest="combine_page_break", action="store_false",
                   help="with --combine: join the files as one continuous scroll "
                        "instead of starting each on a new page")

    option("--columns", type=int, help="text columns (default 4; 0 = style default)")
    option("--set", dest="sets", action="append",
                   metavar="KEY=VALUE",
                   help="set any setting by the name the field table uses, e.g. "
                        "--set content.table_rules=cols or --set content.code_line_numbers=1 "
                        "(mdprint settings lists them all); named flags win on replay")
    option("--column-gap", type=float, help="column gap in mm")
    option("--column-rule", choices=("style", "none", "hairline", "solid", "dashed"),
                   )
    option("--body-size", type=float, help="body size in pt")
    option("--leading", type=float, help="leading (factor)")
    option("--weight", type=int, help="font weight 300..900")
    option("--font", help="CSS font-family Stack")
    option("--mono-font")
    option("--lang",
                   help="document language for hyphenation/metadata (e.g. en, de) — "
                        "empty = the front matter's lang:, else en")
    option("--flavor", "--flavour", dest="flavor",
                   choices=("auto", "commonmark", "gfm", "obsidian", "both"),
                   help="Markdown dialect: auto (default) follows the document — GitHub "
                        "alerts/tasks/strike/autolinks and Obsidian "
                        "highlights/callouts/tags/wikilinks/embeds/comments; commonmark "
                        "turns both off")
    option("--vault", dest="vault_dir",
                   help="folder where [[Note]] and ![[Note]] embeds are looked for")
    option("--font-dir", help="folder with local .ttf/.otf")
    option("--margin", type=float, help="page margin in mm")
    option("--margins", help="four values: top,right,bottom,left")
    option("--scale", type=float,
                   help="force type scaling (1.0 = none)")
    option("--no-auto-scale", action="store_true",
                   help="no automatic font fitting to the page size")
    option("--scale-exponent", type=float)
    option("--heading-scale", type=float, help="headings relative")
    option("--code-scale", type=float)
    option("--inline-code-scale", type=float)
    option("--table-scale", type=float)
    option("--list-scale", type=float)
    option("--quote-scale", type=float)
    option("--image-scale", type=float, help="max. image width (factor)")
    option("--para-gap", type=float, help="paragraph spacing in mm")
    option("--heading-gap", type=float)
    option("--list-indent", type=float)
    option("--first-indent", type=float, help="first-line indent in mm")
    option("--justify", action="store_true", help="justified")
    option("--no-hyphenate", dest="hyphenate", action="store_false")
    option("--no-code-autofit", dest="code_autofit", action="store_false")
    option("--code-wrap", action="store_true", help="wrap code instead of shrinking it")
    option("--no-highlight", dest="highlight", action="store_false",
                   help="print fenced code as plain text (no syntax colour)")
    option("--highlight-theme", metavar="NAME",
                   help="Pygments palette for code (default: auto — follows the code "
                        "background; try tango, friendly, bw, github-dark, monokai)")
    option("--tab-size", type=int)
    option("--heading-decoration", choices=("style", "plain", "none"))
    option("--toc", action="store_true", help="table of contents (h1-h3)")
    option("--toc-pages", action="store_true",
                   help="table of contents with the page each heading lands on (implies "
                        "--toc; costs two extra renders)")
    option("--no-footnotes", dest="footnotes", action="store_false",
                   help="[^1] footnotes and Term/: definition lists are not evaluated")
    option("--numbering", action="store_true", help="number sections")
    option("--drop-caps", action="store_true",
                   help="large decorated initial on the paragraph after a heading")
    option("--no-figure-captions", dest="figure_captions", action="store_false",
                    help="![alt](url) stays a bare image, no caption")
    option("--widows", type=int, help="min lines a paragraph leaves on a page")
    option("--orphans", type=int, help="min lines a paragraph keeps on a page")
    option("--small-caps", action="store_true")
    option("--letter-spacing", help="extra tracking, e.g. 0.02em")
    option("--table-banding", choices=("off", "shade", "accent"),
                   help="zebra rows on tables")
    option("--table-spacing",
                   help="extra margin around tables, e.g. 1.5mm")
    option("--table-wrap", choices=("off", "left", "right"),
                   help="text flows around the table (left/right float)")
    option("--no-title-block", dest="title_block", action="store_false")
    option("--frontmatter", choices=("title-block", "verbatim", "both", "hide"),
                   )
    option("--no-boxes", dest="boxes", action="store_false")
    option("--css-var", action="append", metavar="NAME=VALUE",
                   help="set an arbitrary CSS variable (repeatable)")
    option("--css", help="additional CSS (text)")
    option("--css-file", help="additional CSS file (wins last)")
    option("--no-style-css", action="store_true", help="use only 00_base.css")
    option("--no-base-css", action="store_true")
    option("--renderer", choices=("vivliostyle", "auto", "chromium", "weasyprint"))
    p.add_argument("--browser", help="path to msedge/chrome")
    option("--out", help="output folder")
    option("--suffix", help="name suffix")
    option("--open", dest="open_after", action="store_true")
    option("--keep-html", action="store_true")
    p.add_argument("--proof", action="store_true",
                   help="also write a proof sheet (inks, a 100 mm ruler, trim marks and the "
                        "settings digest) next to the imposed PDF")
    p.add_argument("--job", default="", help="load a complete job before applying preset groups and flags")
    _preset_flags(p)
    p.add_argument("--save-job", default="", help="write job JSON")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    p.add_argument("--quiet", action="store_true")


def cmd_gui(args) -> int:
    """Load Qt only for desktop launches."""
    import os

    if sys.platform.startswith("linux") and not any(os.environ.get(key) for key in
                                                   ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")):
        print("mdprint: no display available. Open a graphical session or use mdprint --help.",
              file=sys.stderr)
        return 1
    try:
        from .qt_gui.app import run
    except ImportError as exc:
        print(f"mdprint: could not load Qt ({exc}). Install with pip install 'mdprint[qt]'.",
              file=sys.stderr)
        return 1
    try:
        return run(inputs=args.inputs, job_path=args.job or None,
                   style_dir=args.style_dir or None, theme_name=args.theme)
    except (OSError, ValueError, TypeError) as exc:
        print(f"mdprint: could not open the Qt workspace ({exc}).", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    """The whole command line interface.

    Kept apart from `main` so tests (and the docs) can build an argument namespace without
    running anything; `main` only parses and dispatches.
    """
    parser = argparse.ArgumentParser(
        prog="mdprint", description="Markdown → print-ready PDFs (booklet, A4 columns, "
                                    "zine, PocketMod) with a desktop GUI and CLI. Run without arguments to open the GUI.")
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
    p_print.add_argument("--stock", metavar="PAPER",
                         help="physical printer stock, independently of the PDF's trim paper")
    p_print.add_argument("--show", action="store_true",
                         help="show the print command without printing")
    p_print.set_defaults(func=cmd_print)

    p_printlog = sub.add_parser("printlog", help="show the print-run log "
                                                 "(builds and actual prints)")
    p_printlog.add_argument("--tail", type=int, default=20,
                            help="show only the last N entries (0 = all; default %(default)s)")
    p_printlog.add_argument("--json", action="store_true", help="machine-readable output")
    p_printlog.add_argument("--open", type=int, metavar="N",
                            help="open the proof PDF of displayed history entry N (1-based)")
    p_printlog.add_argument("--latest", action="store_true",
                            help="open the proof PDF of the newest history entry")
    p_printlog.add_argument("--note", nargs=2, action="append", metavar=("N", "TEXT"),
                            help="attach a note to history entry N (empty TEXT clears it); "
                                 "repeatable")
    p_printlog.set_defaults(func=cmd_printlog)

    p_watch = sub.add_parser("watch", help="rebuild whenever inputs or dependencies change "
                                           "(edit loop; Ctrl+C to stop)")
    _add_build_options(p_watch)
    p_watch.add_argument("--interval", default="1.0",
                         help="how often to look for changes, in seconds (minimum 0.2)")
    p_watch.add_argument("--iterations", default="0",
                         help="stop after this many builds (0 = run until Ctrl+C; useful "
                              "for scripts and tests)")
    p_watch.add_argument("--settle", default="0.2",
                         help="wait this many seconds after a change to coalesce editor saves "
                              "(default 0.2; 0 = rebuild immediately)")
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

    p_pre = sub.add_parser("preflight", help="check a finished PDF before it goes to the "
                                            "printer: are the fonts embedded, are the images "
                                            "sharp enough (exit 1 on a hard defect)")
    p_pre.add_argument("pdf", help="the finished PDF (the file you would send to the printer)")
    p_pre.add_argument("--json", action="store_true", help="machine-readable output")
    p_pre.add_argument("--profile", choices=("office", "proof", "print-shop", "large-format"),
                       default="office",
                       help="named preflight policy (default: office)")
    p_pre.add_argument("--fail-on-warning", action="store_true",
                       help="exit code 1 on warnings too (a soft image, a PDF standard face)")
    p_pre.set_defaults(func=cmd_preflight)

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
    p_psave.add_argument("--kind", choices=("imposition", "style"), required=True)
    p_psave.add_argument("--module", choices=STYLE_MODULES,
                         help="save just this scope of a style preset")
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
    _preset_flags(p_sw)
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

    p_gh = sub.add_parser(
        "github", help="search GitHub or fetch a repository's Markdown files")
    p_gh.add_argument("repo", nargs="*", metavar="REPO",
                      help="one or more repository links/owner/repo (combine multiple)")
    p_gh.add_argument("--search", default="", metavar="QUERY",
                      help="search GitHub repositories instead of fetching one")
    p_gh.add_argument("--all", action="store_true",
                      help="fetch every Markdown file (default: README only)")
    p_gh.add_argument("--branch", default="", help="branch or tag to fetch")
    p_gh.add_argument("--subdir", default="", help="only Markdown under this folder")
    p_gh.add_argument("--filter", default="", metavar="PATTERN",
                      help="match path/filename text or globs (whitespace-separated, all must match)")
    p_gh.add_argument("--exclude", default=None, metavar="PATTERNS",
                      help="comma-separated exclude patterns (default: safe repo folders; empty clears)")
    p_gh.add_argument("--no-recursive", action="store_true",
                      help="only files directly inside --subdir, not its subfolders")
    p_gh.add_argument("--include-text", action="store_true",
                      help="also match text files (.txt, .rst, .adoc, .org) besides Markdown")
    p_gh.add_argument("--max-size-kb", type=float, default=None,
                      help="skip files larger than this size (when GitHub reports a size)")
    p_gh.add_argument("--min-size-kb", type=float, default=None,
                      help="skip files smaller than this size (when GitHub reports a size)")
    p_gh.add_argument("--sort", choices=("path", "name", "size", "size_desc"), default="path",
                      help="order of fetched files (default: path)")
    p_gh.add_argument("--preview", action="store_true",
                      help="list the filtered repository files with size and word count and "
                           "exit without downloading")
    p_gh.add_argument("--select", default=None, metavar="PATH[,PATH...]",
                      help="download only these filtered file paths (comma-separated), "
                           "e.g. README.md,docs/guide.md")
    p_gh.add_argument("--dest", default=None,
                      help="destination folder for fetched files (default: cache)")
    p_gh.add_argument("--branches", action="store_true",
                      help="list the repository's branches and exit")
    p_gh.add_argument("--refresh", action="store_true",
                      help="ignore cached downloads and fetch from GitHub again")
    p_gh.add_argument("--build", default="", metavar="OUTDIR",
                      help="build the fetched Markdown as ONE combined document into OUTDIR")
    p_gh.add_argument("--style", default="", metavar="STYLE",
                      help="style id for --build (default: engine default)")
    p_gh.add_argument("--json", action="store_true", help="machine-readable output")
    p_gh.set_defaults(func=cmd_github)

    p_ai = sub.add_parser(
        "ai-style", help="generate a style preset from a description with AI")
    p_ai.add_argument("description", nargs="*",
                      help="plain-language description of the look")
    p_ai.add_argument("--list-prompts", action="store_true",
                      help="list built-in prompt presets and exit")
    p_ai.add_argument("--prompt-preset", default="", metavar="NAME",
                      help="start from a built-in or saved prompt preset (id or name)")
    p_ai.add_argument("--save-prompt", default="", metavar="NAME",
                      help="save the current brief as a custom prompt preset and exit")
    p_ai.add_argument("--delete-prompt", default="", metavar="ID",
                      help="delete a saved custom prompt preset and exit")
    p_ai.add_argument("--history", action="store_true",
                      help="list saved AI style generations and exit")
    p_ai.add_argument("--restore", type=int, default=0, metavar="N",
                      help="restore generation N from history instead of calling AI")
    p_ai.add_argument("--base-preset", default="", metavar="NAME",
                      help="start from this existing preset instead of the defaults")
    p_ai.add_argument("--base-job", default="", metavar="PATH",
                      help="start from this saved job JSON (takes precedence over --base-preset)")
    p_ai.add_argument("--module", default="", choices=("tables", "code", "blocks", "type", "page"),
                      help="generate a scoped style module (tables/code/blocks/type/page) "
                           "instead of a full style preset")
    p_ai.add_argument("--provider", default="", metavar="NAME",
                      help="use a saved provider profile")
    p_ai.add_argument("--save-provider", default="", metavar="NAME",
                      help="save the current endpoint/model/key as a named provider")
    p_ai.add_argument("--delete-provider", default="", metavar="NAME",
                      help="delete a saved provider profile and exit")
    p_ai.add_argument("--list-providers", action="store_true",
                      help="list saved providers (keys are never printed) and exit")
    p_ai.add_argument("--list-models", action="store_true",
                      help="fetch and list model ids from the endpoint and exit")
    p_ai.add_argument("--api-key", default=None,
                      help="API key for this call/saving (prefer MDPRINT_AI_API_KEY)")
    p_ai.add_argument("--base-url", default="", help="OpenAI-compatible API base URL")
    p_ai.add_argument("--model", default="", help="model name")
    p_ai.add_argument("--name", default="", help="preset name to save (default: AI suggestion)")
    p_ai.add_argument("--refine", default="", metavar="FEEDBACK",
                      help="after generating, refine the proposal with this feedback")
    p_ai.add_argument("--candidates", type=int, default=3, metavar="N",
                      help="generate N (3-4) style versions and compare them (default 3)")
    p_ai.add_argument("--pick", type=int, default=1, metavar="N",
                      help="with --candidates, use candidate N (1-based; default 1)")
    p_ai.add_argument("--save", action="store_true", help="save the generated style preset")
    p_ai.add_argument("--force", action="store_true", help="overwrite an existing preset with --save")
    p_ai.add_argument("--json", action="store_true", help="machine-readable output")
    p_ai.set_defaults(func=cmd_ai_style)

    p_gui = sub.add_parser("gui", aliases=["gui-qt"], help="open the Qt desktop (default)")
    p_gui.add_argument("inputs", nargs="*")
    p_gui.add_argument("--job", default="")
    p_gui.add_argument("--style-dir", default=None)
    p_gui.add_argument("--theme", default=None, choices=("light", "dark"),
                       help="window theme (remembered; overrides the saved choice "
                            "for this start)")
    p_gui.set_defaults(func=cmd_gui)

    add_schema_commands(sub)
    add_template_commands(sub)
    add_css_commands(sub)
    add_gallery_command(sub)
    add_diagnostics_command(sub)
    add_inventory_command(sub)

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
    arguments = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(arguments or ["gui"])
    if args.version:
        from . import __version__
        print(f"mdprint {__version__}")
        return 0
    if getattr(args, "func", None) is None:
        print(f"mdprint: '{args.command}' needs a subcommand "
              f"(try `mdprint {args.command} --help`)", file=sys.stderr)
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
