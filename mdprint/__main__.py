"""`python -m mdprint` entry point (opens the desktop GUI by default)."""
from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
