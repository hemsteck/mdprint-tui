"""Inspect every PDF in a folder: page sizes, text sizes, page counts.

Usage:  python tools/verify_outputs.py out-demo

Uses `mdprint.check.analyse_pdf`, the same measurement `mdprint check` reports.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint.check import analyse_pdf                     # noqa: E402


def main(folder: str) -> int:
    root = Path(folder)
    pdfs = sorted(root.rglob("*.pdf"))
    if not pdfs:
        print(f"no PDFs in {folder}")
        return 1
    header = ("file", "pages", "page size", "uniform", "spans", "pt min", "pt med", "pt max")
    rows = []
    for pdf in pdfs:
        info = analyse_pdf(pdf)
        rows.append((info["file"][:46], str(info["pages"]), info["size"],
                     "yes" if info["uniform"] else "NO", str(info["spans"]),
                     f"{info['pt_min']:.2f}", f"{info['pt_median']:.2f}",
                     f"{info['pt_max']:.2f}"))
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    print("  ".join(c.ljust(widths[i]) for i, c in enumerate(header)))
    print("  ".join("-" * w for w in widths))
    bad = False
    for row in rows:
        print("  ".join(c.ljust(widths[i]) for i, c in enumerate(row)))
        if row[3] == "NO":
            bad = True
    if bad:
        print("\n! at least one PDF mixes page sizes")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "out-demo"))
