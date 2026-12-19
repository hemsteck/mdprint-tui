"""Ranked whitespace-band analysis on a reading proof."""
from __future__ import annotations

import unittest

import pymupdf as fitz

from mdprint import gaps, geometry, presets
from mdprint.styles import get_style
from mdprint.units import PT_PER_MM


class GapClassificationTest(unittest.TestCase):
    def test_classify_empty_keep_oversized_and_bottom_gaps(self):
        column = fitz.Rect(0, 50, 150, 750)
        reason, _explanation, suggestion = gaps.classify_gap(
            fitz.Rect(0, 50, 150, 200), column, [], has_content_in_column=False,
            page_has_text=True)
        self.assertEqual(reason, "empty column")
        self.assertTrue(suggestion)

        following = [fitz.Rect(0, 260, 150, 300)]
        reason, _explanation, _suggestion = gaps.classify_gap(
            fitz.Rect(0, 50, 150, 260), column, following, has_content_in_column=True,
            page_has_text=True)
        self.assertEqual(reason, "keep rule")

        oversized = [fitz.Rect(0, 50, 150, 450), fitz.Rect(0, 620, 150, 650)]
        reason, _explanation, suggestion = gaps.classify_gap(
            fitz.Rect(0, 450, 150, 620), column, oversized, has_content_in_column=True,
            page_has_text=True)
        self.assertEqual(reason, "oversized block")
        self.assertIn("wider", suggestion.lower())

        bottom = [fitz.Rect(0, 50, 150, 300)]
        reason, _explanation, _suggestion = gaps.classify_gap(
            fitz.Rect(0, 300, 150, 750), column, bottom, has_content_in_column=True,
            page_has_text=True)
        self.assertEqual(reason, "short continuation / balance")


class GapProofTest(unittest.TestCase):
    def test_analyze_pdf_ranks_bands_largest_first_and_reports_page_column(self):
        job = presets.default_job()
        style = get_style(job.effective_style_id())
        geom = geometry.resolve(job, style)
        document = fitz.open()
        page = document.new_page(width=geom.page_w_mm * PT_PER_MM,
                                 height=geom.page_h_mm * PT_PER_MM)
        left = geom.margins[3] * PT_PER_MM
        top = geom.margins[0] * PT_PER_MM
        bottom = geom.page_h_mm * PT_PER_MM - geom.margins[2] * PT_PER_MM
        page.insert_text((left + 2, top + 18), "Top line of column one", fontsize=9)
        page.insert_text((left + 2, bottom - 4), "Bottom line of column one", fontsize=9)
        findings = gaps.analyze_pdf(document, geom)
        document.close()
        self.assertTrue(findings)
        self.assertEqual([f.area_mm2 for f in findings],
                         sorted((f.area_mm2 for f in findings), reverse=True))
        column_one = [f for f in findings if f.page == 1 and f.column == 1]
        self.assertTrue(column_one)
        self.assertTrue(any(f.reason for f in column_one))
        self.assertTrue(column_one[0].detail().startswith("page 1") is False)
        self.assertIn("page 1", column_one[0].detail())
        self.assertIn("Suggestion:", column_one[0].detail())


if __name__ == "__main__":
    unittest.main()
