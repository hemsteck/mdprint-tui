"""Verify an imposed PDF against its job: does every cell hold the page it should?

Usage:
    python tools/check_imposition.py out-demo/demo_booklet_09-swiss-minimal.job.json \
                                     out-demo/demo_booklet_09-swiss-minimal.pdf \
                                     out-demo/demo_booklet_09-swiss-minimal_Leseseiten.pdf

Thin wrapper around `mdprint.check.verify_cells` (the same proof `mdprint check`
runs), so the tool and the app cannot disagree.  Prints a per-cell table and a
PASS/FAIL summary; exit code 1 on any deviation.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint import check, geometry, impose, pipeline     # noqa: E402
from mdprint.spec import Job                             # noqa: E402
from mdprint.styles import get_style                     # noqa: E402


def main(job_path: str, print_pdf: str, reader_pdf: str) -> int:
    job = Job.load(job_path)
    style = get_style(job.css.style_id or job.style_id or None,
                      job.css.style_dir or None)
    job.sheet.pages_per_sheet = pipeline.default_pages_per_sheet(job)
    geom = geometry.resolve(job, style)
    pages = check.analyse_pdf(reader_pdf)["pages"]
    plan = impose.build_plan(pages, geom, job)
    rows = check.verify_cells(job, geom, print_pdf, reader_pdf, plan)
    for cell in rows:
        print(f"Sheet {cell.sheet} page {cell.face} cell {cell.row},{cell.col}  "
              f"plan={cell.planned:>4}  found={cell.found:<24} {cell.verdict}")
    ok = sum(1 for c in rows if c.verdict.startswith("match"))
    empty = sum(1 for c in rows if c.verdict == "empty")
    bad = sum(1 for c in rows if c.verdict == "FAIL")
    print(f"\n{ok} cells correct, {empty} blank by design, {bad} deviating")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
