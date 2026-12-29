"""Backward-compatible wrapper: `mdprint docs` is the canonical generator."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mdprint.docbuild import write_complete  # noqa: E402

if __name__ == "__main__":
    out = write_complete(ROOT)
    print(f"Wrote {out}")
