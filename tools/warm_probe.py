"""Compare the warm CDP renderer with the one-shot --print-to-pdf path.

Run: ./.venv/Scripts/python.exe tools/warm_probe.py [html-file]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf as fitz                                       # noqa: E402

from mdprint import render, warmbrowser                      # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def sample_html() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    cached = sorted((ROOT / ".cache").glob("preview_*.html"))
    if not cached:
        raise SystemExit("no cached preview HTML found; build a preview first")
    return max(cached, key=lambda p: p.stat().st_mtime)


def describe(pdf: Path) -> str:
    doc = fitz.open(str(pdf))
    try:
        first = doc[0]
        mm = (round(first.rect.width / 72 * 25.4, 1), round(first.rect.height / 72 * 25.4, 1))
        text = " ".join(first.get_text().split())[:60]
        return f"{doc.page_count} page(s), {mm} mm, {pdf.stat().st_size} B, text={text!r}"
    finally:
        doc.close()


def main() -> int:
    html = sample_html()
    print(f"html: {html}  ({html.stat().st_size} bytes)")
    out = ROOT / "out" / "warm-probe"
    out.mkdir(parents=True, exist_ok=True)

    cold = out / "cold.pdf"
    t0 = time.perf_counter()
    render.render_pdf(html, cold)
    cold_s = time.perf_counter() - t0
    print(f"cold (one-shot) : {cold_s * 1000:7.0f} ms   {describe(cold)}")

    warm = out / "warm.pdf"
    browser = warmbrowser.get_warm()
    t0 = time.perf_counter()
    browser.start()
    first_s = time.perf_counter() - t0
    print(f"first start     : {first_s * 1000:7.0f} ms   (includes browser launch)")
    for i in range(3):
        t0 = time.perf_counter()
        browser.print_pdf(html, warm)
        took = time.perf_counter() - t0
        print(f"warm render {i + 1}   : {took * 1000:7.0f} ms   {describe(warm)}")
    print("stats:", warmbrowser.stats())
    warmbrowser.stop_warm()
    print("stopped:", warmbrowser.stats())
    return 0


if __name__ == "__main__":
    sys.exit(main())
