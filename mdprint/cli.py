"""Command line interface: `python -m mdprint <command> …`."""
from __future__ import annotations

import argparse
import sys

from . import cache as cachelib
from . import cli_support
from .cli_commands import (
    cmd_audit,
    cmd_build,
    cmd_cache,
    cmd_check,
    cmd_diff,
    cmd_doctor,
    cmd_explain,
    cmd_fonts,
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
from .cli_support import (
    _explain_layer,
    _explain_value,
    _first_face_name,
    _health_line,
    _input_state,
    _preset_near_miss,
    _print_diff_report,
    _print_report,
    _setting_value_text,
    _write_proof_sheets,
    _write_settings_docs,
    apply_job_overrides,
    apply_sets,
    job_from_args,
    print_job_results,
    set_value,
)
from .overlay import OVERLAY_CHOICES
from .paper import PAPERS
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


class _RecordSuppliedBase(argparse.Action):
    """Action mixin that records its dest as 'supplied' on every parse."""

    def __call__(self, parser, namespace, values, option_string=None):
        super().__call__(parser, namespace, values, option_string)
        cli_support._supplied_dests.add(self.dest)


class _RecordStoreTrue(_RecordSuppliedBase, argparse._StoreTrueAction):
    pass


class _RecordStoreFalse(_RecordSuppliedBase, argparse._StoreFalseAction):
    pass


class _RecordStore(_RecordSuppliedBase, argparse._StoreAction):
    pass


class _RecordAppend(_RecordSuppliedBase, argparse._AppendAction):
    pass


def _add_build_options(p: argparse.ArgumentParser) -> None:
    _orig_add_argument = p.add_argument

    def _add_argument(*args, **kwargs):
        if "action" not in kwargs:
            kwargs["action"] = _RecordStore
        return _orig_add_argument(*args, **kwargs)

    p.add_argument = _add_argument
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
    p.add_argument("--duplex", dest="duplex", action=_RecordStoreTrue, default=None)
    p.add_argument("--auto-rotate", dest="auto_rotate", action=_RecordStoreTrue, default=False,
                   help="nup: rotate the portrait logical page 90° to fit a landscape cell")
    p.add_argument("--single-sided", dest="duplex", action=_RecordStoreFalse)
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
    p.add_argument("--cover-page", action=_RecordStoreTrue,
                   help="insert a blank cover page as the first logical page")
    p.add_argument("--no-reader-pdf", dest="reader_pdf", action=_RecordStoreFalse, default=True)
    p.add_argument("--combine", action=_RecordStoreTrue,
                   help="build all input files as ONE document (each file starts "
                        "on a new page)")

    p.add_argument("--columns", type=int, default=4,
                   help="text columns (default 4; 0 = style default)")
    p.add_argument("--set", dest="sets", action=_RecordAppend, default=None,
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
    p.add_argument("--no-auto-scale", action=_RecordStoreTrue,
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
    p.add_argument("--justify", action=_RecordStoreTrue, help="justified")
    p.add_argument("--no-hyphenate", dest="hyphenate", action=_RecordStoreFalse, default=True)
    p.add_argument("--no-code-autofit", dest="code_autofit", action=_RecordStoreFalse, default=True)
    p.add_argument("--code-wrap", action=_RecordStoreTrue, help="wrap code instead of shrinking it")
    p.add_argument("--no-highlight", dest="highlight", action=_RecordStoreFalse, default=True,
                   help="print fenced code as plain text (no syntax colour)")
    p.add_argument("--highlight-theme", default="auto", metavar="NAME",
                   help="Pygments palette for code (default: auto — follows the code "
                        "background; try tango, friendly, bw, github-dark, monokai)")
    p.add_argument("--tab-size", type=int, default=4)
    p.add_argument("--heading-decoration", choices=("style", "plain", "none"), default="style")
    p.add_argument("--toc", action=_RecordStoreTrue, help="table of contents (h1-h3)")
    p.add_argument("--toc-pages", action=_RecordStoreTrue,
                   help="table of contents with the page each heading lands on (implies "
                        "--toc; costs two extra renders)")
    p.add_argument("--no-footnotes", dest="footnotes", action=_RecordStoreFalse, default=True,
                   help="[^1] footnotes and Term/: definition lists are not evaluated")
    p.add_argument("--numbering", action=_RecordStoreTrue, help="number sections")
    p.add_argument("--drop-caps", action=_RecordStoreTrue,
                   help="large decorated initial on the paragraph after a heading")
    p.add_argument("--no-figure-captions", dest="figure_captions", action=_RecordStoreFalse,
                   default=True, help="![alt](url) stays a bare image, no caption")
    p.add_argument("--widows", type=int, default=2, help="min lines a paragraph leaves on a page")
    p.add_argument("--orphans", type=int, default=2, help="min lines a paragraph keeps on a page")
    p.add_argument("--small-caps", action=_RecordStoreTrue)
    p.add_argument("--letter-spacing", default="", help="extra tracking, e.g. 0.02em")
    p.add_argument("--table-banding", choices=("off", "shade", "accent"), default="off",
                   help="zebra rows on tables")
    p.add_argument("--table-spacing", default="",
                   help="extra margin around tables, e.g. 1.5mm")
    p.add_argument("--table-wrap", choices=("off", "left", "right"), default="off",
                   help="text flows around the table (left/right float)")
    p.add_argument("--no-title-block", dest="title_block", action=_RecordStoreFalse, default=True)
    p.add_argument("--frontmatter", choices=("title-block", "verbatim", "both", "hide"),
                   default="title-block")
    p.add_argument("--no-boxes", dest="boxes", action=_RecordStoreFalse, default=True)
    p.add_argument("--css-var", action=_RecordAppend, default=[], metavar="NAME=VALUE",
                   help="set an arbitrary CSS variable (repeatable)")
    p.add_argument("--css", default="", help="additional CSS (text)")
    p.add_argument("--css-file", default="", help="additional CSS file (wins last)")
    p.add_argument("--no-style-css", action=_RecordStoreTrue, help="use only 00_base.css")
    p.add_argument("--no-base-css", action=_RecordStoreTrue)
    p.add_argument("--renderer", choices=("auto", "chromium", "weasyprint"), default="auto")
    p.add_argument("--browser", default=None, help="path to msedge/chrome")
    p.add_argument("--out", default="", help="output folder")
    p.add_argument("--suffix", default="", help="name suffix")
    p.add_argument("--open", dest="open_after", action=_RecordStoreTrue, default=False)
    p.add_argument("--keep-html", action=_RecordStoreTrue)
    p.add_argument("--proof", action=_RecordStoreTrue,
                   help="also write a proof sheet (inks, a 100 mm ruler, trim marks and the "
                        "settings digest) next to the imposed PDF")
    p.add_argument("--job", default="", help="load job JSON (overrides options); "
                 "preset is ignored when --job is given")
    p.add_argument("--preset", default="",
                   help="preset as a starting point (see: mdprint presets); "
                        "fine-tuning with --body-size/--scale/--columns/--css-var …")
    p.add_argument("--save-job", default="", help="write job JSON")
    p.add_argument("--json", action=_RecordStoreTrue, help="print the result as JSON")
    p.add_argument("--quiet", action=_RecordStoreTrue)


def build_parser() -> argparse.ArgumentParser:
    """The whole command line interface.

    Kept apart from `main` so tests (and the docs) can build an argument namespace without
    running anything; `main` only parses and dispatches.
    """
    cli_support._reset_supplied()
    parser = argparse.ArgumentParser(
        prog="mdprint", description="Markdown → print-ready PDFs (booklet, A4 columns, "
                                    "zine, PocketMod) with TUI and CLI.")
    parser.add_argument("--version", action=_RecordStoreTrue)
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
    p_print.add_argument("--show", action=_RecordStoreTrue,
                         help="show the print command without printing")
    p_print.set_defaults(func=cmd_print)

    p_printlog = sub.add_parser("printlog", help="show the print-run log "
                                                 "(builds and actual prints)")
    p_printlog.add_argument("--tail", type=int, default=20,
                            help="show only the last N entries (0 = all; default %(default)s)")
    p_printlog.add_argument("--json", action=_RecordStoreTrue, help="machine-readable output")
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
    p_plan.add_argument("--svg-type-area", action=_RecordStoreTrue,
                        help="include the type area and column rules in the SVG")
    p_plan.set_defaults(func=cmd_plan)

    p_check = sub.add_parser("check", help="control sheet: overlay PDF, imposition "
                                           "check and one-sided report")
    _add_build_options(p_check)
    p_check.add_argument("--level", choices=OVERLAY_CHOICES, default=None,
                         help="scope of the guides (default: as in the job, otherwise all)")
    p_check.add_argument("--no-report", action=_RecordStoreTrue,
                         help="no report PDF (the text report is still printed)")
    p_check.add_argument("--fail-on-warning", action=_RecordStoreTrue,
                         help="exit code 1 on warnings too (own "
                              "type-area notes do not count)")
    p_check.set_defaults(func=cmd_check)

    p_diff = sub.add_parser("diff", help="compare two finished PDFs "
                                         "(exit 0 identical, 1 differ, 2 unreadable)")
    p_diff.add_argument("pdfs", nargs=2, metavar=("A", "B"), help="the two PDFs to compare")
    p_diff.add_argument("--json", action=_RecordStoreTrue, help="machine-readable output")
    p_diff.set_defaults(func=cmd_diff)

    p_pre = sub.add_parser("preflight", help="check a finished PDF before it goes to the "
                                            "printer: are the fonts embedded, are the images "
                                            "sharp enough (exit 1 on a hard defect)")
    p_pre.add_argument("pdf", help="the finished PDF (the file you would send to the printer)")
    p_pre.add_argument("--json", action=_RecordStoreTrue, help="machine-readable output")
    p_pre.add_argument("--fail-on-warning", action=_RecordStoreTrue,
                       help="exit code 1 on warnings too (a soft image, a PDF standard face)")
    p_pre.set_defaults(func=cmd_preflight)

    p_lint = sub.add_parser("lint", help="flag structure problems a reader will hit "
                                         "(exit non-zero on an error-class finding)")
    _add_build_options(p_lint)
    p_lint.set_defaults(func=cmd_lint)

    p_styles = sub.add_parser("styles", help="show the style catalogue")
    p_styles.add_argument("--json", action=_RecordStoreTrue)
    p_styles.add_argument("--style-dir", default=None)
    p_styles.set_defaults(func=cmd_styles)

    p_fonts = sub.add_parser("fonts", help="search installed fonts, manage favourites")
    p_fonts.add_argument("query", nargs="*", help="words that must all appear in the name")
    p_fonts.add_argument("--mono", action=_RecordStoreTrue, help="monospace families only")
    p_fonts.add_argument("--kind", choices=("serif", "sans-serif", "monospace", "cursive",
                                            "fantasy"), default=None)
    p_fonts.add_argument("--favourites", "--favorites", action=_RecordStoreTrue,
                         help="only your favourites")
    p_fonts.add_argument("--fav", action=_RecordAppend, metavar="NAME", help="add a favourite")
    p_fonts.add_argument("--unfav", action=_RecordAppend, metavar="NAME",
                         help="remove a favourite")
    p_fonts.add_argument("--font-dir", default=None,
                         help="also list the families a font folder provides")
    p_fonts.add_argument("--json", action=_RecordStoreTrue)
    p_fonts.set_defaults(func=cmd_fonts)

    p_presets = sub.add_parser("presets", help="show presets "
                                                "(built-in + own)")
    p_presets.add_argument("--json", action=_RecordStoreTrue)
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
    p_pimp.add_argument("--keep", action=_RecordStoreTrue,
                        help="do not overwrite existing presets")
    p_pimp.set_defaults(func=cmd_preset_import)

    p_pexp = sub.add_parser("preset-export", help="export presets as JSON")
    p_pexp.add_argument("path")
    p_pexp.add_argument("--name", action=_RecordAppend, default=None,
                        help="only this preset (repeatable)")
    p_pexp.set_defaults(func=cmd_preset_export)

    p_preset = sub.add_parser("preset", help="preset questions (currently: diff)")
    preset_sub = p_preset.add_subparsers(dest="preset_command")
    p_pdiff = preset_sub.add_parser("diff", help="which settings two presets disagree about")
    p_pdiff.add_argument("a", metavar="A", help="the first preset (built-in or your own)")
    p_pdiff.add_argument("b", metavar="B", help="the second preset")
    p_pdiff.add_argument("--json", action=_RecordStoreTrue, help="machine-readable output")
    p_pdiff.set_defaults(func=cmd_preset_diff)
    p_preset.set_defaults(func=None)

    p_locks = sub.add_parser("locks", help="show/change locked fields "
                                           "(presets may not overwrite them)")
    p_locks.add_argument("--lock", action=_RecordAppend, default=None, metavar="FIELD",
                         help="lock a field, e.g. content.columns")
    p_locks.add_argument("--unlock", action=_RecordAppend, default=None, metavar="FIELD")
    p_locks.add_argument("--clear", action=_RecordStoreTrue, help="clear all locks")
    p_locks.set_defaults(func=cmd_locks)

    p_set = sub.add_parser("settings", help="list every setting (the names --set accepts)")
    p_set.add_argument("--tab", default="", help="only this settings tab, e.g. Tables")
    p_set.add_argument("--grep", default="", help="only settings whose key or label matches")
    p_set.add_argument("--kind", default="", help="only this kind, e.g. enum or bool")
    p_set.add_argument("--keys", action=_RecordStoreTrue, help="print the keys only")
    p_set.add_argument("--docs", action=_RecordStoreTrue,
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
    p_audit.add_argument("--json", action=_RecordStoreTrue, help="machine-readable output")
    p_audit.set_defaults(func=cmd_audit)

    p_cache = sub.add_parser("cache", help="inspect and clean the cache "
                                           "(previews, style samples)")
    p_cache.add_argument("--stats", action=_RecordStoreTrue, help="show the size only")
    p_cache.add_argument("--prune", action=_RecordStoreTrue,
                         help="delete the oldest entries until the budget fits")
    p_cache.add_argument("--clear", action=_RecordStoreTrue, help="delete the entire cache")
    p_cache.add_argument("--max-mb", type=float, default=cachelib.DEFAULT_BUDGET_MB,
                         help="budget in MB (default: %(default)s)")
    p_cache.add_argument("--json", action=_RecordStoreTrue, help="machine-readable output")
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
