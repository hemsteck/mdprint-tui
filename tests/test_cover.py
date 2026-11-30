"""A blank cover page is inserted first and stays unnumbered.

``sheet.cover_page`` used to be a declared-but-unused option; it is now wired into the
build.  The insertion happens *after* the page numbers are stamped, so the cover keeps
no number and the first content page is still "1".
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import pdfops
from mdprint.geometry import Geometry
from mdprint.paper import PT_PER_MM


def _geom() -> Geometry:
    return Geometry(mode="pages", page_w_mm=210.0, page_h_mm=297.0,
                    sheet_w_mm=210.0, sheet_h_mm=297.0, orientation="portrait")


def _two_page_pdf(path: Path, marked: bool = True) -> Path:
    doc = fitz.open()
    for number in range(1, 3):
        page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM)
        page.insert_text((60, 80), "1" if (marked and number == 1) else f"page {number}")
        page.insert_text((60, 100), f"body {number}")
    doc.save(path)
    doc.close()
    return path


class BlankCoverTest(unittest.TestCase):
    def test_blank_page_is_inserted_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _two_page_pdf(Path(tmp) / "in.pdf")
            out = Path(tmp) / "out.pdf"
            n = pdfops.add_blank_first(src, out, _geom())
            self.assertEqual(n, 3)
            doc = fitz.open(out)
            try:
                self.assertEqual(doc.page_count, 3)
                self.assertFalse(doc[0].get_text().strip(), "the cover must be blank")
                self.assertIn("body 1", doc[1].get_text())
                self.assertIn("body 2", doc[2].get_text())
            finally:
                doc.close()

    def test_cover_matches_the_page_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _two_page_pdf(Path(tmp) / "in.pdf")
            out = Path(tmp) / "out.pdf"
            pdfops.add_blank_first(src, out, _geom())
            doc = fitz.open(out)
            try:
                w, h = doc[0].rect.width / PT_PER_MM, doc[0].rect.height / PT_PER_MM
                self.assertAlmostEqual(w, 210.0, delta=0.6)
                self.assertAlmostEqual(h, 297.0, delta=0.6)
            finally:
                doc.close()

    def test_geometry_is_optional(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _two_page_pdf(Path(tmp) / "in.pdf")
            out = Path(tmp) / "out.pdf"
            self.assertEqual(pdfops.add_blank_first(src, out), 3)


if __name__ == "__main__":
    unittest.main()
