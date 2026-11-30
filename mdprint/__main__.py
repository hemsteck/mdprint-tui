"""`python -m mdprint` entry point (defaults to the TUI when called bare)."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
