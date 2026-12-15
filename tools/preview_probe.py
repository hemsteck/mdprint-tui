"""Measure the preview pipeline unit by unit, on a small and a 40-page fixture.

Run: ./.venv/Scripts/python.exe tools/preview_probe.py [--runs N] [--json]

What it times (best of N, milliseconds unless noted):
  * typeset at the auto-preview budget (9 000 chars) and of the whole document,
    plus the CSS build and Markdown→HTML pass separately
  * `render_first_sheet` and `render_first_page` with a cold cache (browser kept warm
    by a warm-up render first) and again as a cache hit
  * `count_logical_pages` cold and cached, with the page count it returned
  * rasterising one page at 96 / 300 dpi, saving the PNG, decoding it into Tk, and
    rasterising all pages of the 40-page document at 96 dpi
  * extracting page 1 from the sheet render's raw PDF (the no-second-render candidate)

The numbers decide which optimisation is worth its risk; nothing here changes the app.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import cssbuild, mdrender, pipeline, presets, warmbrowser  # noqa: E402
from mdprint.gui import const as gui_const  # noqa: E402
from mdprint.styles import get_style  # noqa: E402

PAGEBREAK = "\n\n```pagebreak\n```\n\n"


def make_small(path: Path) -> Path:
    body = ("# Small document\n\n"
            + "\n\n".join(f"Paragraph {n}: a line of ordinary body text for the preview."
                          for n in range(1, 13)))
    path.write_text(body + "\n", encoding="utf-8")
    return path


def make_pages(path: Path, pages: int) -> Path:
    chunks = []
    for number in range(1, pages + 1):
        chunks.append(f"# Chapter {number}\n\n" + "\n\n".join(
            f"Page {number}, paragraph {n}: body text for the raster and render probe, "
            "long enough to wrap across a line or two." for n in range(1, 6)))
    path.write_text(PAGEBREAK.join(chunks) + "\n", encoding="utf-8")
    return path


def _best(times: list[float]) -> float:
    return min(times)                       # callers pass milliseconds


def _time(fn, runs: int = 1) -> tuple[float, object]:
    times: list[float] = []
    result = None
    for _ in range(runs):
        started = time.perf_counter()
        result = fn()
        times.append((time.perf_counter() - started) * 1000.0)
    return _best(times), result


def probe_fixture(md: Path, tmp: Path, runs: int) -> dict:
    job = presets.default_job()
    job.inputs = [str(md)]
    style = get_style(job.css.style_id or None)
    out: dict = {"file": md.name, "bytes": md.stat().st_size, "style": style.id}

    # ---- typeset: CSS alone, Markdown→HTML alone, the whole helper at both budgets
    geom = pipeline.geometry.resolve(job, style)
    source = md.read_text(encoding="utf-8-sig")
    override = cssbuild.override_vars(job, style, geom)
    code_pt = float(str(override["--mdp-code-size"]).removesuffix("pt") or 3.5)
    out["css_build_ms"] = _time(lambda: cssbuild.build_css(job, style, geom), runs)[0]
    out["markdown_html_ms"] = _time(
        lambda: mdrender.build_html(source, geom, style, job, code_pt), runs)[0]
    out["typeset_9000_ms"] = _time(
        lambda: pipeline._typeset_html(job, md, style, gui_const.AUTO_PREVIEW_CHARS), runs)[0]
    out["typeset_full_ms"] = _time(
        lambda: pipeline._typeset_html(job, md, style, None), runs)[0]

    # ---- renders: a warm-up call starts the browser, then cold-cache renders are timed
    warm_dir = tmp / f"warm-{md.stem}"
    pipeline.render_first_page(job, md, style=style, char_limit=500, pages=1,
                               cache_dir=warm_dir)

    def fresh(name: str) -> Path:
        path = tmp / f"{name}-{md.stem}-{time.perf_counter_ns()}"
        path.mkdir(parents=True, exist_ok=True)
        return path

    cold_sheet, sheet_ms, last_sheet_dir = None, [], None
    cold_page, page_ms, last_page_dir = None, [], None
    count_ms, last_count_dir, counts_result = [], None, None
    for _ in range(runs):
        sheet_dir = fresh("sheet")
        started = time.perf_counter()
        cold_sheet = pipeline.render_first_sheet(
            job, md, style=style, char_limit=gui_const.AUTO_PREVIEW_CHARS,
            cache_dir=sheet_dir)
        sheet_ms.append((time.perf_counter() - started) * 1000.0)
        last_sheet_dir = sheet_dir

        page_dir = fresh("page")
        started = time.perf_counter()
        cold_page = pipeline.render_first_page(
            job, md, style=style, char_limit=gui_const.SAMPLE_CHARS, pages=1,
            cache_dir=page_dir)
        page_ms.append((time.perf_counter() - started) * 1000.0)
        last_page_dir = page_dir

        count_dir = fresh("count")
        started = time.perf_counter()
        counts_result = pipeline.count_logical_pages(
            job, md, style=style, cache_dir=count_dir, max_chars=0)
        count_ms.append((time.perf_counter() - started) * 1000.0)
        last_count_dir = count_dir

    out["sheet_render_ms"] = _best(sheet_ms)
    out["sheet_cache_hit_ms"] = _measure(lambda: pipeline.render_first_sheet(
        job, md, style=style, char_limit=gui_const.AUTO_PREVIEW_CHARS,
        cache_dir=last_sheet_dir))
    out["page_render_ms"] = _best(page_ms)
    out["page_cache_hit_ms"] = _measure(lambda: pipeline.render_first_page(
        job, md, style=style, char_limit=gui_const.SAMPLE_CHARS, pages=1,
        cache_dir=last_page_dir))
    out["count_render_ms"] = min(count_ms)
    out["count_cache_hit_ms"] = _measure(lambda: pipeline.count_logical_pages(
        job, md, style=style, cache_dir=last_count_dir, max_chars=0))
    out["counted_pages"], out["count_how"] = counts_result
    cold_count = last_count_dir

    # ---- candidate A: page 1 out of the sheet render's raw PDF, no second render
    raws = sorted(Path(cold_sheet).parent.glob("sheet_*_raw.pdf"))
    if raws:
        raw = raws[0]
        target = tmp / f"fromraw-{md.stem}.pdf"
        out["page_from_sheet_raw_ms"] = _measure(
            lambda: _first_page(raw, target))
        out["page_from_sheet_raw_bytes"] = target.stat().st_size if target.exists() else 0

    # ---- rasters and PNG decode, on the 40-page logical count PDF where available
    logical = None
    if cold_count is not None:
        candidates = sorted(Path(cold_count).glob("count_*.pdf"))
        logical = candidates[0] if candidates else None
    raster_pdf = logical or Path(cold_page)
    if logical is not None:
        # candidate A marginal cost: page 1 out of an already-rendered logical PDF
        target = tmp / f"first-{md.stem}.pdf"
        out["page_first_from_pdf_ms"] = _measure(lambda: _first_page(logical, target))
    out.update(probe_rasters(raster_pdf, tmp, runs))
    out.update(probe_pane_photo(raster_pdf, runs))

    out["browser"] = warmbrowser.stats()
    return out


def probe_pane_photo(pdf: Path, runs: int) -> dict:
    """After F: the pane's own in-memory PPM raster (cold photo, then cached photo)."""
    try:
        import tkinter as tk

        import pymupdf as fitz

        from mdprint.gui.preview import PdfPreview
    except Exception:
        return {}
    values: dict = {}
    try:
        root = tk.Tk()
        root.withdraw()
    except Exception:
        return {}
    try:
        pane = PdfPreview(root, pdf.parent)
        pane.pack()
        root.update_idletasks()
        pane.set_sources(pdf, None)
        for dpi in (96, 300):
            cold = []
            for _ in range(runs):
                pane._images.clear()
                doc = fitz.open(str(pdf))
                try:
                    started = time.perf_counter()
                    pane._page_photo(doc, 0, dpi)
                    cold.append((time.perf_counter() - started) * 1000.0)
                finally:
                    doc.close()
            values[f"pane_photo_{dpi}_cold_ms"] = min(cold)
            doc = fitz.open(str(pdf))
            try:
                values[f"pane_photo_{dpi}_cached_ms"] = _measure(
                    lambda: pane._page_photo(doc, 0, dpi))
            finally:
                doc.close()
        values["pane_photo_cache_entries"] = len(pane._images)
    except Exception as exc:                      # report, never fail the probe
        values["pane_photo_error"] = f"{type(exc).__name__}: {exc}"
    finally:
        root.destroy()
    return values


def _measure(fn) -> float:
    started = time.perf_counter()
    fn()
    return (time.perf_counter() - started) * 1000.0


def _first_page(raw: Path, target: Path) -> None:
    import pymupdf as fitz

    doc = fitz.open(str(raw))
    try:
        doc.select([0])
        doc.save(str(target))
    finally:
        doc.close()


def probe_rasters(pdf: Path, tmp: Path, runs: int) -> dict:
    import pymupdf as fitz

    values: dict = {"raster_pdf": pdf.name}
    doc = fitz.open(str(pdf))
    try:
        values["raster_pdf_pages"] = doc.page_count
        page = doc[0]
        get96, pix96 = _time(lambda: page.get_pixmap(dpi=96), runs)
        values["raster_1page_96_getpixmap_ms"] = get96
        get300, pix300 = _time(lambda: page.get_pixmap(dpi=300), runs)
        values["raster_1page_300_getpixmap_ms"] = get300
        png96 = tmp / "probe96.png"
        png300 = tmp / "probe300.png"
        values["png_save_96_ms"] = _time(
            lambda: page.get_pixmap(dpi=96).save(str(png96)), runs)[0]
        values["png_save_300_ms"] = _time(
            lambda: page.get_pixmap(dpi=300).save(str(png300)), runs)[0]

        def all_pages():
            for index in range(doc.page_count):
                doc[index].get_pixmap(dpi=96)

        values["raster_all_96_ms"] = _time(all_pages, 1)[0]
        values["raster_all_96_per_page_ms"] = round(
            values["raster_all_96_ms"] / max(1, doc.page_count), 1)

        # candidate F: raw PPM bytes instead of PNG encode + decode
        pix = page.get_pixmap(dpi=96)
        ppm_ms, ppm = _time(lambda: pix.tobytes("ppm"), runs)
        values["ppm_bytes_96_ms"] = ppm_ms
        values["ppm_bytes"] = len(ppm) if isinstance(ppm, (bytes, bytearray)) else 0
        pix300_raw = page.get_pixmap(dpi=300)
        ppm300_ms, ppm300 = _time(lambda: pix300_raw.tobytes("ppm"), runs)
        values["ppm_bytes_300_ms"] = ppm300_ms
        values["ppm_bytes_300"] = len(ppm300) if isinstance(ppm300, (bytes, bytearray)) else 0
    finally:
        doc.close()

    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        try:
            png = tmp / "probe96.png"
            if png.exists():
                values["tk_decode_96_ms"] = _time(
                    lambda: tk.PhotoImage(file=str(png)), runs)[0]
            if values.get("ppm_bytes"):
                try:
                    # Tk reads PPM from raw bytes (base64 data= is PNG/GIF only)
                    ppm_data = ppm if isinstance(ppm, (bytes, bytearray)) else None
                    if ppm_data is not None:
                        values["tk_decode_ppm_96_ms"] = _time(
                            lambda: tk.PhotoImage(data=ppm_data), runs)[0]
                except Exception as exc:          # report, never fail the probe
                    values["tk_decode_ppm_96_ms"] = f"failed ({type(exc).__name__})"
        finally:
            root.destroy()
    except Exception as exc:                      # no display: report, do not fail the probe
        values["tk_decode_96_ms"] = f"skipped ({type(exc).__name__})"
    return values


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:8.1f}"
    return f"{value!s:>8}"


def print_report(results: list[dict]) -> None:
    rows = [
        ("css_build_ms", "css build"),
        ("markdown_html_ms", "markdown -> html"),
        ("typeset_9000_ms", "typeset 9 000 chars"),
        ("typeset_full_ms", "typeset whole document"),
        ("sheet_render_ms", "sheet render (cold cache)"),
        ("sheet_cache_hit_ms", "sheet render (cache hit)"),
        ("page_render_ms", "page render (cold cache)"),
        ("page_cache_hit_ms", "page render (cache hit)"),
        ("count_render_ms", "count render (cold cache)"),
        ("count_cache_hit_ms", "count render (cache hit)"),
        ("page_from_sheet_raw_ms", "page 1 from sheet raw PDF"),
        ("page_first_from_pdf_ms", "page 1 from logical PDF"),
        ("raster_1page_96_getpixmap_ms", "raster 1 page @96 dpi"),
        ("raster_1page_300_getpixmap_ms", "raster 1 page @300 dpi"),
        ("png_save_96_ms", "png save @96 dpi"),
        ("png_save_300_ms", "png save @300 dpi"),
        ("tk_decode_96_ms", "tk PhotoImage decode @96"),
        ("ppm_bytes_96_ms", "ppm bytes @96 dpi"),
        ("ppm_bytes", "ppm byte count @96"),
        ("ppm_bytes_300_ms", "ppm bytes @300 dpi"),
        ("ppm_bytes_300", "ppm byte count @300"),
        ("tk_decode_ppm_96_ms", "tk PhotoImage decode PPM"),
        ("raster_all_96_ms", "raster all pages @96"),
        ("raster_all_96_per_page_ms", "  per page @96"),
        ("pane_photo_96_cold_ms", "pane photo @96 (cold)"),
        ("pane_photo_96_cached_ms", "pane photo @96 (cached)"),
        ("pane_photo_300_cold_ms", "pane photo @300 (cold)"),
        ("pane_photo_300_cached_ms", "pane photo @300 (cached)"),
        ("pane_photo_error", "pane photo error"),
    ]
    for result in results:
        print(f"\n=== {result['file']} · {result['bytes']:,} bytes · style {result['style']}")
        print(f"    counted pages: {result.get('counted_pages')} "
              f"({result.get('count_how')}) · raster PDF: {result.get('raster_pdf')} "
              f"({result.get('raster_pdf_pages')} pages)")
        for key, label in rows:
            if key in result:
                print(f"  {label:<28} {_fmt(result[key])}  ms")
        browser = result.get("browser") or {}
        print(f"  browser                     renders={browser.get('renders')} "
              f"starts={browser.get('starts')}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=2,
                        help="repetitions per cold-cache measurement (best is reported)")
    parser.add_argument("--json", action="store_true", help="print JSON only")
    args = parser.parse_args(argv)
    runs = max(1, int(args.runs))

    tmp = Path(tempfile.mkdtemp(prefix="mdprint-probe-"))
    try:
        small = make_small(tmp / "small.md")
        big = make_pages(tmp / "pages40.md", 40)
        results = [probe_fixture(small, tmp, runs), probe_fixture(big, tmp, runs)]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print_report(results)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        try:
            warmbrowser.stop_all()
        except Exception:
            pass
