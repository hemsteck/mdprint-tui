"""Command line interface: `python -m mdprint <command> …`."""
from __future__ import annotations

import sys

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
from .cli_schema import (
    cmd_schema,
    cmd_settings_export,
    cmd_settings_import,
)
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
from .printout import _print_report, print_job_results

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

from .cli_parser import build_parser as build_parser
