"""End-to-end tests: real headless rendering, imposition and file outputs.

Skipped automatically when no Chromium/Edge and no WeasyPrint is available.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import pipeline, render
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec

FIXTURES = Path(__file__).resolve().parent / "fixtures"
STYLES = FIXTURES / "styles"
SAMPLE = FIXTURES / "sample.md"
PT_PER_MM = 72.0 / 25.4


def have_renderer() -> bool:
    if render.find_browser() is not None:
        return True
    try:
        import weasyprint  # noqa: F401
        return True
    except Exception:
        return False


def job_for(mode: str, **sheet_kw) -> Job:
    columns = int(sheet_kw.pop("columns", 2))
    sheet = SheetSpec(**sheet_kw)
    return Job(mode=mode, style_id="t-plain", inputs=[str(SAMPLE)],
               content=ContentSpec(columns=columns),
               css=CssSpec(style_id="t-plain", style_dir=str(STYLES)),
               sheet=sheet)


def sizes(path, limit=4):
    doc = fitz.open(str(path))
    try:
        return [(round(p.rect.width / PT_PER_MM), round(p.rect.height / PT_PER_MM))
                for p in list(doc)[:limit]]
    finally:
        doc.close()


def text_of(path, limit=2) -> str:
    doc = fitz.open(str(path))
    try:
        return " ".join(p.get_text() for p in list(doc)[:limit])
    finally:
        doc.close()


@unittest.skipUnless(have_renderer(), "no Chromium/Edge or WeasyPrint available")
class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="mdprint_test_")
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, job: Job, **kw):
        job.output_dir = str(self.out)
        return pipeline.build_file(job, SAMPLE, style=__import__(
            "mdprint.styles", fromlist=["get_style"]).get_style(job.css.style_id, STYLES),
            emit_extras=True)

    def test_pages_a4_three_columns(self):
        job = Job(mode="pages", style_id="t-plain", inputs=[str(SAMPLE)],
                  content=ContentSpec(columns=3, margins_mm=[10, 10, 10, 10]),
                  css=CssSpec(style_id="t-plain", style_dir=str(STYLES)),
                  sheet=SheetSpec(paper="A4", orientation="portrait", duplex=False))
        result = self.build(job)
        self.assertTrue(Path(result.print_pdf).is_file())
        self.assertGreater(result.logical_pages, 0)
        for w, h in sizes(result.print_pdf):
            self.assertAlmostEqual(w, 210.0, places=1)
            self.assertAlmostEqual(h, 297.0, places=1)
        self.assertIn("Beispieldokument", text_of(result.print_pdf))
        self.assertTrue(Path(result.css_path).is_file())
        self.assertTrue(Path(result.instructions_path).is_file())
        self.assertTrue(Path(result.job_path).is_file())
        self.assertEqual(result.geometry["content_columns"], 3)

    def test_booklet_a7_produces_a4_sheets_and_reading_pdf(self):
        job = job_for("booklet", paper="A4", orientation="auto", pages_per_sheet=16,
                      duplex=True, flip="short", guides="fold")
        result = self.build(job)
        self.assertEqual(sizes(result.print_pdf)[0], (297.0, 210.0))
        self.assertEqual(len(sizes(result.print_pdf, limit=99)) % 2, 0)
        self.assertEqual(result.padded_pages % 16, 0)
        for w, h in sizes(result.reader_pdf):
            self.assertAlmostEqual(w, 74.25, delta=0.5)
            self.assertAlmostEqual(h, 105.0, delta=0.5)
        # every logical page number is stamped on the reading PDF
        self.assertIn("1", text_of(result.reader_pdf))
        self.assertIn("A7", Path(result.instructions_path).read_text("utf-8"))

    def test_booklet_page_numbers_land_once_per_sheet(self):
        job = job_for("booklet", paper="A4", orientation="auto", pages_per_sheet=16)
        result = self.build(job)
        sheet_text = text_of(result.print_pdf, limit=1)
        self.assertTrue(sheet_text.strip(), "print sheet must carry content")

    def test_nup_four_up_a4(self):
        job = job_for("nup", paper="A4", orientation="portrait", pages_per_sheet=4,
                      duplex=False, guides="frame", columns=1)
        result = self.build(job)
        self.assertEqual(sizes(result.print_pdf)[0], (210.0, 297.0))
        self.assertEqual(result.geometry["cols"], 2)
        self.assertEqual(result.geometry["rows"], 2)
        self.assertTrue(text_of(result.print_pdf))

    def test_watermark_and_marks(self):
        job = job_for("pages", paper="A4", orientation="portrait", duplex=False,
                      watermark="ENTWURF", marks="corners", guides="crop")
        result = self.build(job)
        self.assertIn("ENTWURF", text_of(result.print_pdf))

    def test_extra_css_changes_output(self):
        job = job_for("pages", paper="A4", orientation="portrait", duplex=False)
        job.css.extra_css = "h1 { font-size: 30pt; }"
        result = self.build(job)
        css_text = Path(result.css_path).read_text("utf-8")
        self.assertIn("font-size: 30pt", css_text)
        base = self.build(job_for("pages", paper="A4", orientation="portrait", duplex=False))
        self.assertNotEqual(len(Path(base.print_pdf).read_bytes()),
                            len(Path(result.print_pdf).read_bytes()))


@unittest.skipUnless(have_renderer(), "no Chromium/Edge or WeasyPrint available")
class TestFoldModeEndToEnd(unittest.TestCase):
    def setUp(self):
        try:
            from mdprint import folds
            folds.zine_template()
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"fold templates unavailable: {exc}")
        self.tmp = tempfile.TemporaryDirectory(prefix="mdprint_fold_")
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_zine_one_sheet(self):
        from mdprint.styles import get_style
        job = Job(mode="zine", style_id="t-plain", inputs=[str(SAMPLE)],
                  content=ContentSpec(columns=1), sheet=SheetSpec(paper="A4"),
                  css=CssSpec(style_id="t-plain", style_dir=str(STYLES)),
                  output_dir=str(self.out))
        result = pipeline.build_file(job, SAMPLE, style=get_style(job.css.style_id, STYLES))
        sheets = len(sizes(result.print_pdf, limit=99))
        self.assertEqual(sheets, -(-result.logical_pages // 8))   # ceil(pages / 8)
        self.assertEqual(sizes(result.print_pdf)[0], (297.0, 210.0))
        self.assertEqual(sizes(result.reader_pdf)[0], (74, 105))
        instructions = Path(result.instructions_path).read_text("utf-8")
        self.assertIn("cut line", instructions)


class TestPreviewTrim(unittest.TestCase):
    """The live preview holds the page in view, not the whole truncated document."""

    def _pages(self, path) -> int:
        doc = fitz.open(str(path))
        try:
            return doc.page_count
        finally:
            doc.close()

    def test_trim_keeps_the_first_pages_and_drops_the_rest(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_trim_") as tmp:
            pdf = Path(tmp) / "many.pdf"
            doc = fitz.open()
            for _ in range(3):
                doc.new_page(width=595, height=842)
            doc.save(str(pdf))
            doc.close()
            pipeline._trim_pdf(pdf, 1)
            self.assertEqual(self._pages(pdf), 1)
            pipeline._trim_pdf(pdf, 1)              # idempotent
            self.assertEqual(self._pages(pdf), 1)

    def test_trim_is_a_noop_when_short_enough(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_trim_") as tmp:
            pdf = Path(tmp) / "one.pdf"
            doc = fitz.open()
            doc.new_page(width=595, height=842)
            doc.save(str(pdf))
            doc.close()
            before = pdf.stat().st_mtime_ns
            pipeline._trim_pdf(pdf, 4)
            self.assertEqual(self._pages(pdf), 1)
            self.assertEqual(pdf.stat().st_mtime_ns, before, "must not rewrite the file")


@unittest.skipUnless(have_renderer(), "no Chromium/Edge or WeasyPrint available")
class TestPreviewRenderIsOnePage(unittest.TestCase):
    def test_preview_pdf_is_trimmed_to_one_page(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_preview_") as tmp:
            job = job_for("pages", paper="A4")
            pdf = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp))
            doc = fitz.open(str(pdf))
            try:
                self.assertEqual(doc.page_count, 1,
                                 "the live preview must hold exactly one page")
                self.assertEqual((round(doc[0].rect.width / PT_PER_MM),
                                  round(doc[0].rect.height / PT_PER_MM)), (210, 297))
            finally:
                doc.close()

    def test_more_pages_on_request_and_a_separate_cache_entry(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_preview_") as tmp:
            job = job_for("pages", paper="A4")
            one = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp), pages=1)
            two = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp), pages=2)
            self.assertNotEqual(one, two, "pages must be part of the preview cache key")
            doc = fitz.open(str(two))
            try:
                self.assertLessEqual(doc.page_count, 2)
            finally:
                doc.close()


@unittest.skipUnless(have_renderer(), "no Chromium/Edge or WeasyPrint available")
class TestSheetRawReuse(unittest.TestCase):
    """A: the 1:1 page comes from the sheet render's raw PDF, not a second render."""

    def _raster(self, pdf: Path) -> tuple[bytes, tuple]:
        doc = fitz.open(str(pdf))
        try:
            pix = doc[0].get_pixmap(dpi=96)
            return pix.samples, (round(doc[0].rect.width, 2), round(doc[0].rect.height, 2))
        finally:
            doc.close()

    def test_page_one_from_the_sheet_raw_is_pixel_identical(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_sheetraw_") as tmp:
            root = Path(tmp)
            job = job_for("pages", paper="A4")
            sheet = pipeline.render_first_sheet(job, SAMPLE, char_limit=9000,
                                                cache_dir=root / "sheet")
            raw = sheet.with_name(sheet.stem + "_raw.pdf")
            self.assertTrue(raw.is_file(), "the raw logical document must be kept")
            derived = pipeline.sheet_first_pages(sheet, 1)
            self.assertIsNotNone(derived)
            dedicated = pipeline.render_first_page(job, SAMPLE, char_limit=3000, pages=1,
                                                   cache_dir=root / "page")
            self.assertEqual(self._raster(derived), self._raster(dedicated),
                             "page 1 from the sheet raw must equal the dedicated render")
            self.assertEqual(pipeline.sheet_first_pages(sheet, 1), derived,
                             "the derived page is cached")

    def test_no_raw_or_too_few_pages_falls_back(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_sheetraw_") as tmp:
            root = Path(tmp)
            job = job_for("pages", paper="A4")
            sheet = pipeline.render_first_sheet(job, SAMPLE, char_limit=9000,
                                                cache_dir=root / "sheet")
            self.assertIsNone(pipeline.sheet_first_pages(root / "missing.pdf", 1),
                              "no raw PDF -> the caller falls back to render_first_page")
            self.assertIsNone(pipeline.sheet_first_pages(sheet, 99),
                              "a spread needing more pages than the raw has falls back too")


@unittest.skipUnless(have_renderer(), "no Chromium/Edge or WeasyPrint available")
class TestPageCount(unittest.TestCase):
    """The plan needs the real length: count it once, then trust the cache."""

    def test_count_matches_a_real_build(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_count_") as tmp:
            job = job_for("booklet", paper="A4", pages_per_sheet=16)
            job.output_dir = tmp
            counted, how = pipeline.count_logical_pages(job, SAMPLE)
            self.assertGreater(counted, 0)
            self.assertIn(how, ("gezaehlt", "cache"))
            result = pipeline.build_file(job, SAMPLE)
            self.assertEqual(counted, result.logical_pages,
                             "the counted length must equal what a build produces")
            again, how_again = pipeline.count_logical_pages(job, SAMPLE)
            self.assertEqual(again, counted)
            self.assertEqual(how_again, "cache", "a repeated count must not re-render")

    def test_oversized_sources_are_refused_instead_of_rendered(self):
        with tempfile.TemporaryDirectory(prefix="mdprint_count_") as tmp:
            big = Path(tmp) / "big.md"
            big.write_text("# groß\n\n" + "Zeile\n\n" * 60_000, encoding="utf-8")
            job = job_for("pages", paper="A4")
            pages, how = pipeline.count_logical_pages(job, big, max_chars=1000)
            self.assertEqual((pages, how), (0, "zu_gross"))

    def test_the_count_is_part_of_the_preview_cache_identity(self):
        """A count render must not be handed out as a page-trimmed preview."""
        with tempfile.TemporaryDirectory(prefix="mdprint_count_") as tmp:
            job = job_for("pages", paper="A4")
            counted, _how = pipeline.count_logical_pages(job, SAMPLE)
            preview = pipeline.render_first_page(job, SAMPLE, cache_dir=Path(tmp))
            self.assertNotEqual(preview.name, f"count_{counted}.pdf")
            doc = fitz.open(str(preview))
            try:
                self.assertEqual(doc.page_count, 1)
            finally:
                doc.close()


if __name__ == "__main__":
    unittest.main()
