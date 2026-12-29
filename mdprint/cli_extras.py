"""Parser registration for the renewal CLI commands (tidy/health/find/samples).

Kept out of cli_parser.py so the parser module stays under the 600-line cap.
"""
from __future__ import annotations

import argparse

from .docbuild import cmd_docs
from .find import cmd_find
from .health import cmd_health
from .samples import cmd_samples
from .tidy import cmd_tidy


def add_renewal_commands(sub: argparse._SubParsersAction) -> None:
    """Attach tidy, health, find and samples to the main subparser group."""
    p_tidy = sub.add_parser("tidy", help="review or remove known generated workspace "
                                         "clutter (dry-run by default)")
    p_tidy.add_argument("--apply", action="store_true",
                        help="delete the recognised generated items")
    p_tidy.add_argument("--json", action="store_true", help="machine-readable output")
    p_tidy.add_argument("--root", default=".",
                        help="workspace root to inspect (default: current directory)")
    p_tidy.add_argument("--include-exports", action="store_true",
                        help="also include generated root-level print/export artefacts")
    p_tidy.set_defaults(func=cmd_tidy)

    p_health = sub.add_parser("health", help="check renderer, fonts, settings store, "
                                               "audit, cache and styles in one report")
    p_health.add_argument("--job", metavar="FILE", help="also validate this job JSON")
    p_health.add_argument("--json", action="store_true", help="machine-readable output")
    p_health.add_argument("--strict", action="store_true",
                          help="exit non-zero on warnings or unknown checks too")
    p_health.set_defaults(func=cmd_health)

    p_find = sub.add_parser("find", help="search commands, settings, styles, presets and docs")
    p_find.add_argument("query", nargs="+", help="words to search for (case-insensitive AND)")
    p_find.add_argument("--kind", choices=("all", "command", "setting", "style", "preset", "doc"),
                        default="all", help="restrict to one result kind")
    p_find.add_argument("--limit", type=int, default=50, help="maximum number of results")
    p_find.add_argument("--json", action="store_true", help="machine-readable output")
    p_find.set_defaults(func=cmd_find)

    p_samples = sub.add_parser("samples", help="list, validate or build the bundled examples")
    p_samples.add_argument("--json", action="store_true", default=False,
                           help="machine-readable output")
    sample_sub = p_samples.add_subparsers(dest="samples_action", required=False)
    p_list = sample_sub.add_parser("list", help="list sample files and budget")
    p_list.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="machine-readable output")
    p_validate = sample_sub.add_parser("validate", help="check samples, budgets and specimen")
    p_validate.add_argument("ids", nargs="*", help="sample ids (default: all)")
    p_validate.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                            help="machine-readable output")
    p_build = sample_sub.add_parser("build", help="build sample PDFs (default: all)")
    p_build.add_argument("ids", nargs="*", help="sample ids (default: all)")
    p_build.add_argument("--outdir", default="out/samples", help="output directory")
    p_build.add_argument("--renderer", default="sample",
                         choices=("sample", "auto", "vivliostyle", "weasyprint"),
                         help="override the sample renderer")
    p_build.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                         help="machine-readable output")
    p_samples.set_defaults(func=cmd_samples, samples_action="list")

    p_docs = sub.add_parser("docs", help="regenerate docs/MDPRINT-COMPLETE.md or verify docs/TOC")
    p_docs.add_argument("--check", action="store_true",
                        help="verify docs, TOC anchors and Markdown budget (no write)")
    p_docs.add_argument("--json", action="store_true", help="machine-readable output")
    p_docs.add_argument("--root", default=None, help="repository root (default: package root)")
    p_docs.set_defaults(func=cmd_docs)
