"""PyInstaller entry point for the portable mdprint console executable.

``python -m mdprint`` runs ``mdprint/__main__.py``; a frozen exe cannot run a package
module as a script (its relative imports need a package context), so the bundle starts
here and calls the same ``mdprint.cli.main`` the source entry point uses.

One Windows-only chore before the CLI runs: mdprint's help and status text contain
non-ASCII glyphs (``→``, ``—``).  When stdout is a pipe or a redirected file, Python
defaults its encoding to the machine's ANSI code page (cp1252 here) and argparse's
``--help`` then dies with ``UnicodeEncodeError``.  Reconfiguring the standard streams to
UTF-8 (never raising on an unmappable character) keeps ``--help`` and every report
readable whether the output goes to a console, a pipe or a file.  This lives in the
bundle's entry point only, so importing mdprint as a library never touches a caller's
streams.
"""
from __future__ import annotations

import sys


def _force_utf8_streams() -> None:
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):        # detached/closed stream: leave it alone
            pass


_force_utf8_streams()

from mdprint.cli import main  # noqa: E402  (must follow the stream fix)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
