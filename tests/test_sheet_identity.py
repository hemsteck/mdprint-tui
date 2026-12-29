"""Sheet identification overlay: formatting, placement, PDF stamp and preview."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import sheet_identity

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "styles"


def build_plan(mode="pages", pages=1, *, sheet_identify="verbose", **sheet):
    from mdprint import impose
    from mdprint.geometry import resolve
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    from mdprint.styles import get_style

    style = get_style("t-plain", FIXTURES)
    job = Job(mode=mode, style_id=style.id, inputs=["Sample.md"],
              content=ContentSpec(columns=1),
              css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
              sheet=SheetSpec(paper="A4", duplex=False,
                              sheet_identify=sheet_identify, **sheet))
    geom = resolve(job, style)
    return job, impose.build_plan(pages, geom, job), geom


class SheetIdentityFormatTest(unittest.TestCase):
    def test_default_is_verbose_for_new_jobs(self):
        from mdprint.spec import SheetSpec
        self.assertEqual(SheetSpec().sheet_identify, "verbose")
        job, plan, _geom = build_plan()
        self.assertEqual(sheet_identity.choice(job), "verbose")
        self.assertTrue(sheet_identity.enabled(job))

    def test_compact_and_verbose_forms(self):
        job, plan, _geom = build_plan(sheet_identify="compact")
        lines = sheet_identity.format_lines(job, plan, 0, 0, stamp="2026-12-29 14:05",
                                            title="Sample")
        self.assertEqual(lines, ["2026-12-29 14:05 · sheet 1/1 · pages 1"])
        job, plan, _geom = build_plan(sheet_identify="verbose")
        lines = sheet_identity.format_lines(job, plan, 0, 0, stamp="2026-12-29 14:05",
                                            title="Sample", renderer="vivliostyle")
        self.assertEqual(lines[0], "2026-12-29 14:05 · Sample")
        self.assertIn("Sheet 1/1", lines[1])
        self.assertIn("pages 1", lines[1])
        self.assertIn("pages", lines[1])
        self.assertIn("t-plain", lines[1])
        self.assertIn("vivliostyle", lines[1])
        self.assertIn("single-sided", lines[1])

    def test_off_has_no_lines_or_layout(self):
        job, plan, _geom = build_plan(sheet_identify="off")
        self.assertFalse(sheet_identity.enabled(job))
        self.assertEqual(sheet_identity.format_lines(job, plan, 0, 0), [])
        self.assertEqual(sheet_identity.layout(job, plan, 0, 0), [])

    def test_reproducible_stamp_is_fixed(self):
        with patch.dict(os.environ, {"MDPRINT_REPRODUCIBLE": "1"}):
            self.assertEqual(sheet_identity.build_stamp(), "2000-01-01 00:00")
        with patch.dict(os.environ, {"SOURCE_DATE_EPOCH": "0",
                                     "MDPRINT_REPRODUCIBLE": ""}, clear=False):
            self.assertEqual(sheet_identity.build_stamp(), "1970-01-01 00:00")

    def test_layout_stays_inside_the_printable_bottom_margin(self):
        job, plan, geom = build_plan(sheet_identify="verbose", sheet_margin_mm=8.0)
        entries = sheet_identity.layout(job, plan, 0, 0, stamp="2026-12-29 14:05",
                                        title="Sample")
        self.assertEqual(len(entries), 2)
        for entry in entries:
            self.assertGreaterEqual(entry["x_mm"], 8.0)
            self.assertLess(entry["baseline_mm"], geom.sheet_h_mm - 8.0)
            self.assertGreater(entry["baseline_mm"], 8.0)
            self.assertLessEqual(entry["x_mm"], geom.sheet_w_mm / 2)
        self.assertLess(entries[0]["baseline_mm"], entries[1]["baseline_mm"])

    def test_pages_format_collapses_ranges(self):
        self.assertEqual(sheet_identity.format_pages([1, 2, 3, 6, 8, 9]), "1–3, 6, 8–9")
        self.assertEqual(sheet_identity.format_pages([4, 2, 3, 2]), "2–4")
        self.assertEqual(sheet_identity.format_pages([]), "—")


class SheetIdentityPreviewTest(unittest.TestCase):
    def test_svg_preview_contains_the_same_identification_lines(self):
        from mdprint import svgexport
        job, plan, _geom = build_plan(sheet_identify="verbose")
        with patch.object(sheet_identity, "build_stamp", return_value="2026-12-29 14:05"):
            svg = svgexport.sheet_svg(plan, job, sheet_index=0)
            lines = sheet_identity.format_lines(job, plan, 0, 0, stamp="2026-12-29 14:05",
                                                title=sheet_identity.job_title(job))
        self.assertIn('class="mdp-sheet-id"', svg)
        self.assertIn("2026-12-29 14:05", svg)
        for line in lines:
            self.assertIn(line.split(" · ")[0], svg)
        self.assertIn("Sheet 1/1", svg)
        self.assertIn("pages 1", svg)

    def test_compact_and_off_preview_modes(self):
        from mdprint import svgexport
        job, plan, _geom = build_plan(sheet_identify="compact")
        with patch.object(sheet_identity, "build_stamp", return_value="2026-12-29 14:05"):
            compact = svgexport.sheet_svg(plan, job, sheet_index=0)
        self.assertIn("2026-12-29 14:05 · sheet 1/1 · pages 1", compact)
        job, plan, _geom = build_plan(sheet_identify="off")
        off = svgexport.sheet_svg(plan, job, sheet_index=0)
        self.assertNotIn("mdp-sheet-id", off)
        self.assertNotIn("2026-12-29 14:05", off)

    def test_validation_rejects_unknown_sheet_identify(self):
        from mdprint.validation import validation_issues
        job, _plan, _geom = build_plan()
        job.sheet.sheet_identify = "loud"
        codes = {issue.code for issue in validation_issues(job)}
        self.assertIn("sheet.sheet_identify.invalid", codes)


def have_renderer() -> bool:
    from mdprint import render
    try:
        return bool(render.find_browser())
    except Exception:
        return False


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class SheetIdentityPdfTest(unittest.TestCase):
    @staticmethod
    def build(source_text, *, identify, margin=0.0, name="sample.md"):
        from mdprint import pipeline
        from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
        from mdprint.styles import get_style
        from mdprint.warmbrowser import DocumentLoadError

        style = get_style("01-ieee-compact")
        job = Job(mode="pages", style_id=style.id, renderer="chromium",
                  content=ContentSpec(columns=1),
                  css=CssSpec(style_id=style.id),
                  sheet=SheetSpec(paper="A4", duplex=False, sheet_margin_mm=margin,
                                  sheet_identify=identify, running_head="",
                                  page_numbers="off"))
        tmp = tempfile.TemporaryDirectory()
        source = Path(tmp.name) / name
        source.write_text(source_text, encoding="utf-8")
        job.inputs = [str(source)]
        try:
            result = pipeline.build_file(job, source, style=style)
        except DocumentLoadError as error:
            if "ERR_BLOCKED_BY_ADMINISTRATOR" in str(error):
                tmp.cleanup()
                raise unittest.SkipTest("Chromium policy blocks local print documents")
            tmp.cleanup()
            raise
        return tmp, result

    def extract(self, path):
        import pymupdf as fitz
        doc = fitz.open(path)
        try:
            return "\n".join(page.get_text() for page in doc), doc
        finally:
            doc.close()

    def test_verbose_pdf_stamp_fields_and_no_content_overlap(self):
        import pymupdf as fitz
        with patch.dict(os.environ, {"MDPRINT_REPRODUCIBLE": "1",
                                     "SOURCE_DATE_EPOCH": ""}, clear=False):
            tmp, result = self.build("# Overlay test\n\nHello body text.\n",
                                     identify="verbose", margin=9.0)
        self.addCleanup(tmp.cleanup)
        doc = fitz.open(result.print_pdf)
        try:
            text = "\n".join(page.get_text() for page in doc)
            self.assertIn("2000-01-01 00:00", text)
            self.assertIn("Sheet 1/1", text)
            self.assertIn("pages 1", text)
            self.assertIn("sample", text)
            self.assertIn("pages", text)
            self.assertIn("01-ieee-compact", text)
            self.assertIn("chromium", text)
            self.assertIn("single-sided", text)
            page = doc[0]
            words = page.get_text("words")
            stamp_words = [w for w in words if w[4] in {"2000-01-01", "00:00",
                                                         "Sheet", "1/1"} or "t-plain" == w[4]]
            body_words = [w for w in words if w[4] in {"Overlay", "test", "Hello", "body", "text."}]
            self.assertTrue(stamp_words)
            self.assertTrue(body_words)
            # The stamp sits below the body, inside the printable bottom margin.
            self.assertGreater(min(w[1] for w in stamp_words),
                               max(w[3] for w in body_words))
            safe_bottom = (297.0 - 9.0) * 72.0 / 25.4
            self.assertLess(max(w[3] for w in stamp_words), safe_bottom + 0.5)
        finally:
            doc.close()

    def test_compact_copy_path_and_off_have_expected_stamps(self):
        with patch.dict(os.environ, {"MDPRINT_REPRODUCIBLE": "1",
                                     "SOURCE_DATE_EPOCH": ""}, clear=False):
            tmp_compact, compact = self.build("# Compact test\n\nBody here.\n",
                                              identify="compact", margin=0.0)
            tmp_off, off = self.build("# Overlay test\n\nBody here.\n",
                                      identify="off", margin=0.0)
        self.addCleanup(tmp_compact.cleanup)
        self.addCleanup(tmp_off.cleanup)
        compact_text, _ = self.extract(compact.print_pdf)
        off_text, _ = self.extract(off.print_pdf)
        self.assertIn("2000-01-01 00:00 · sheet 1/1 · pages 1", compact_text)
        self.assertNotIn("sample", compact_text)
        self.assertIn("Body here.", compact_text)
        self.assertNotIn("Sheet 1/1", off_text)
        self.assertNotIn("2000-01-01 00:00", off_text)
        self.assertIn("Body here.", off_text)

    def test_reproducible_stamp_text_stays_the_same(self):
        env = {"MDPRINT_REPRODUCIBLE": "1", "SOURCE_DATE_EPOCH": "0"}
        with patch.dict(os.environ, env, clear=False):
            tmp1, first = self.build("# Repeat\n\nHello.\n", identify="verbose", margin=0.0)
            tmp2, second = self.build("# Repeat\n\nHello.\n", identify="verbose", margin=0.0)
        self.addCleanup(tmp1.cleanup)
        self.addCleanup(tmp2.cleanup)
        text1, _ = self.extract(first.print_pdf)
        text2, _ = self.extract(second.print_pdf)
        self.assertIn("1970-01-01 00:00", text1)
        self.assertEqual(text1, text2)


if __name__ == "__main__":
    unittest.main()
