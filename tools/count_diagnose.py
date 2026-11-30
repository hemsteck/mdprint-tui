"""Why did the GUI count 8 pages where a direct count says 3?

Run: ./.venv/Scripts/python.exe tools/count_diagnose.py [markdown]
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf                                              # noqa: E402

from mdprint import geometry, pipeline, presets, render      # noqa: E402
from mdprint.styles import get_style                         # noqa: E402

SOURCE = sys.argv[1] if len(sys.argv) > 1 else "examples/demo_long.md"


def describe(job, style, tag: str) -> int:
    geom = geometry.resolve(job, style)
    print(f"{tag:22} mode={job.mode} {job.sheet.paper}/{job.sheet.orientation} "
          f"cols={job.content.columns} duplex={job.sheet.duplex} "
          f"pps={job.sheet.pages_per_sheet} body={job.content.body_size_pt}")
    print(f"{'':22} logical page {geom.page_w_mm:.1f} x {geom.page_h_mm:.1f} mm")
    pages, how = pipeline.count_logical_pages(job, SOURCE, style=style)
    print(f"{'':22} counted {pages} pages ({how})")
    return pages


def main() -> int:
    job = presets.default_job()
    job.inputs = [SOURCE]
    style = get_style(job.css.style_id or None, None)
    print(f"source: {SOURCE} ({Path(SOURCE).stat().st_size} bytes)")
    counted = describe(job, style, "default job:")

    # the same document, rendered fresh and counted from the PDF
    work = Path(tempfile.mkdtemp(prefix="mdprint_count_diag_"))
    html, _geom = pipeline._typeset_html(job, Path(SOURCE), style, None)
    html_path, pdf_path = work / "doc.html", work / "doc.pdf"
    html_path.write_text(html, encoding="utf-8")
    render.render_html_to_pdf(html_path, pdf_path)
    doc = pymupdf.open(str(pdf_path))
    try:
        fresh = doc.page_count
        print(f"fresh full render: {fresh} pages, "
              f"{doc[0].rect.width / 72 * 25.4:.1f} x {doc[0].rect.height / 72 * 25.4:.1f} mm")
    finally:
        doc.close()
    print(f"agree: {counted == fresh}")

    # and what a *captured* job (what the GUI's worker gets) counts to
    snapshot = presets.capture(job)
    describe(snapshot, style, "captured snapshot:")
    render.stop_warm()
    return 0


if __name__ == "__main__":
    sys.exit(main())
