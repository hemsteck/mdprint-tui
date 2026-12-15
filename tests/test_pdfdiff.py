"""`mdprint diff` and the pdfdiff module: two finished PDFs, compared.

The PDFs are made with PyMuPDF directly (no browser, no build), so the test drives the real
reader and the real comparison without depending on a renderer.  The three exit codes are the
contract: 0 identical, 1 differ, 2 a file cannot be read.
"""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from mdprint import pdfdiff
from mdprint.cli import main


def run_cli(*argv: str) -> tuple[int, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = main(list(argv))
    return code, buffer.getvalue()


def make_pdf(path: Path, *, pages: int = 1, text: str = "Page text", draw: bool = False) -> Path:
    """A minimal PDF: A4 pages with the same words, optionally one vector line on page 1."""
    import pymupdf

    doc = pymupdf.open()
    for index in range(pages):
        page = doc.new_page(width=595.28, height=841.89)
        page.insert_text((72, 72), f"{text} {index + 1}")
        if draw:
            page.draw_line(pymupdf.Point(72, 120), pymupdf.Point(300, 120))
    doc.save(str(path))
    doc.close()
    return path


class PdfDiffModuleTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_collapse_and_size_summary(self):
        self.assertEqual(pdfdiff.collapse("a\n b\t\tc "), "a b c")
        self.assertEqual(pdfdiff.size_summary([]), "(no pages)")
        self.assertEqual(pdfdiff.size_summary([[210.0, 297.0], [210.0, 297.0]]),
                         "210.0\u00d7297.0 mm \u00d72")
        self.assertEqual(pdfdiff.size_summary([[210.0, 297.0], [297.0, 210.0]]),
                         "210.0\u00d7297.0 mm, 297.0\u00d7210.0 mm")

    def test_reading_a_missing_file_is_not_fatal(self):
        info = pdfdiff.read_pdf(self.dir / "nope.pdf")
        self.assertFalse(info.ok)
        self.assertIn("file not found", info.error)

    def test_a_non_pdf_is_reported_as_unreadable(self):
        junk = self.dir / "junk.pdf"
        junk.write_bytes(b"this is not a pdf at all")
        info = pdfdiff.read_pdf(junk)
        self.assertFalse(info.ok)
        self.assertTrue(info.error)

    def test_identical_summaries_compare_equal(self):
        a = make_pdf(self.dir / "a.pdf", text="Same words here")
        b = make_pdf(self.dir / "b.pdf", text="Same words here")
        result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b))
        self.assertTrue(result["identical"])
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["first_differing_page"], 0)
        # the result is scoped: the JSON names what was checked and what was not
        self.assertIn("page count", result["scope"]["checked"])
        self.assertIn("extracted text", result["scope"]["checked"])
        self.assertTrue(any("colours" in item for item in result["scope"]["not_checked"]))
        self.assertFalse(result["scope"]["raster"])

    def test_a_colour_only_change_is_reported_identical_but_not_visually_equal(self):
        """R8: red → blue on page 2 is outside the structural scope and must say so."""
        import pymupdf
        a = self.dir / "red.pdf"
        b = self.dir / "blue.pdf"
        for path, ink in ((a, (1, 0, 0)), (b, (0, 0, 1))):
            doc = pymupdf.open()
            doc.new_page(width=595.28, height=841.89)
            page = doc.new_page(width=595.28, height=841.89)
            page.insert_text((72, 72), "Page text 2")
            page.draw_rect(pymupdf.Rect(72, 100, 200, 200), color=ink, fill=ink)
            doc.save(str(path))
            doc.close()
        result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b))
        self.assertTrue(result["identical"],
                        "page 2 drawings are outside the checked properties")
        self.assertEqual(result["drawings_page1"], [0, 0])
        self.assertIn("page-1 vector drawing count", result["scope"]["checked"])
        self.assertIn("vector colours/shapes beyond the page-1 drawing count",
                      result["scope"]["not_checked"])
        code, out = run_cli("diff", str(a), str(b))
        self.assertEqual(code, 0)
        self.assertIn("no differences in checked properties", out)
        self.assertNotIn("result: identical", out)

    def test_text_difference_names_the_page_and_shows_a_diff(self):
        a = make_pdf(self.dir / "a.pdf", pages=2, text="Alpha")
        b = make_pdf(self.dir / "b.pdf", pages=2, text="Beta")
        result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b))
        self.assertFalse(result["identical"])
        self.assertEqual(result["first_differing_page"], 1)
        self.assertIn("text differs", result["differences"][0])
        self.assertIn("-Alpha 1", result["diff"])
        self.assertIn("+Beta 1", result["diff"])

    def test_page_count_difference_is_named(self):
        a = make_pdf(self.dir / "a.pdf", pages=1)
        b = make_pdf(self.dir / "b.pdf", pages=3)
        result = pdfdiff.compare(pdfdiff.read_pdf(a), pdfdiff.read_pdf(b))
        self.assertIn("page count: 1 vs 3", result["differences"])

    def test_the_drawings_canary_sees_a_guide(self):
        plain = make_pdf(self.dir / "plain.pdf", text="Identical words", draw=False)
        ruled = make_pdf(self.dir / "ruled.pdf", text="Identical words", draw=True)
        result = pdfdiff.compare(pdfdiff.read_pdf(plain), pdfdiff.read_pdf(ruled))
        self.assertFalse(result["a"]["drawings_page1"] == result["b"]["drawings_page1"])
        self.assertTrue(any("drawings" in d for d in result["differences"]))
        # the text is the same, so no page-level diff — the canary alone is the difference
        self.assertEqual(result["first_differing_page"], 0)


class PdfDiffCliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_exit_zero_when_identical(self):
        a = make_pdf(self.dir / "a.pdf", text="Same words here")
        code, out = run_cli("diff", str(a), str(a))
        self.assertEqual(code, 0)
        self.assertIn("no differences in checked properties", out)
        self.assertIn("not checked", out, "the report must name the limits of the check")

    def test_exit_one_when_they_differ(self):
        a = make_pdf(self.dir / "a.pdf", text="Alpha")
        b = make_pdf(self.dir / "b.pdf", text="Beta")
        code, out = run_cli("diff", str(a), str(b))
        self.assertEqual(code, 1)
        self.assertIn("first differing page", out)
        self.assertIn("result: differ", out)

    def test_exit_two_when_a_file_cannot_be_read(self):
        a = make_pdf(self.dir / "a.pdf")
        code, out = run_cli("diff", str(a), str(self.dir / "nope.pdf"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read", out)

    def test_json_output_is_machine_readable(self):
        a = make_pdf(self.dir / "a.pdf", text="Alpha")
        b = make_pdf(self.dir / "b.pdf", text="Beta")
        code, out = run_cli("diff", str(a), str(b), "--json")
        self.assertEqual(code, 1)
        blob = json.loads(out)
        self.assertFalse(blob["identical"])
        self.assertIn("differences", blob)
        self.assertEqual(blob["pages"], [1, 1])


if __name__ == "__main__":
    unittest.main()
