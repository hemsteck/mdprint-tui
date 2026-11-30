"""Geometry resolution tests: page sizes, grids, columns, auto-scaling."""
from __future__ import annotations

import math
import unittest
from pathlib import Path

from mdprint.geometry import A_ASPECT, resolve, split_grid
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "styles"


def geom_for(mode: str = "booklet", **kw):
    """Resolve geometry from keyword overrides (paper=, pages_per_sheet=, content=…)."""
    style = get_style(kw.pop("style", "t-plain"), FIXTURES)
    sheet = kw.pop("sheet", SheetSpec())
    content = kw.pop("content", ContentSpec())
    for k, v in kw.items():
        if not hasattr(sheet, k):
            raise TypeError(f"SheetSpec has no field {k}")
        setattr(sheet, k, v)
    job = Job(mode=mode, style_id=style.id, content=content,
              css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
              sheet=sheet)
    return job, style, resolve(job, style)


class TestGeometry(unittest.TestCase):
    def test_a7_booklet_on_a4_landscape(self):
        job, style, g = geom_for(mode="booklet", pages_per_sheet=16, paper="A4")
        self.assertEqual(g.orientation, "landscape")
        self.assertEqual((g.cols, g.rows), (4, 2))
        self.assertAlmostEqual(g.page_w_mm, 74.25, places=2)
        self.assertAlmostEqual(g.page_h_mm, 105.0, places=2)
        self.assertEqual((g.pages_per_face, g.pages_per_sheet), (8, 16))

    def test_a6_booklet_on_a4_portrait(self):
        job, style, g = geom_for(mode="booklet", pages_per_sheet=8, paper="A4")
        self.assertEqual(g.orientation, "portrait")
        self.assertEqual((g.cols, g.rows), (2, 2))
        self.assertAlmostEqual(g.page_w_mm, 105.0, places=2)
        self.assertAlmostEqual(g.page_h_mm, 148.5, places=2)

    def test_a5_booklet_on_a4(self):
        job, style, g = geom_for(mode="booklet", pages_per_sheet=4, paper="A4")
        self.assertEqual((g.cols, g.rows), (2, 1))
        self.assertAlmostEqual(g.page_w_mm, 148.5, places=2)
        self.assertAlmostEqual(g.page_h_mm, 210.0, places=2)

    def test_booklet_columns_are_even(self):
        for n in (4, 8, 16, 32):
            job, style, g = geom_for(mode="booklet", pages_per_sheet=n, paper="A4")
            self.assertEqual(g.cols % 2, 0, f"grid {g.cols}x{g.rows} for {n} pages")
            self.assertEqual(g.cols * g.rows * 2, n)

    def test_plain_a4_three_columns(self):
        from mdprint.spec import ContentSpec
        job, style, g = geom_for(mode="pages", paper="A4", orientation="portrait",
                                 content=ContentSpec(columns=3, column_gap_mm=4.0,
                                                     margins_mm=[10, 10, 10, 10]))
        self.assertEqual((g.page_w_mm, g.page_h_mm), (210.0, 297.0))
        self.assertEqual((g.cols, g.rows), (1, 1))
        self.assertEqual(g.content_columns, 3)
        self.assertAlmostEqual(g.usable_w_mm, 190.0, places=6)
        self.assertAlmostEqual(g.column_w_mm, (190.0 - 2 * 4.0) / 3, places=6)

    def test_nup_four_up(self):
        job, style, g = geom_for(mode="nup", paper="A4", pages_per_sheet=4,
                                 orientation="portrait", duplex=False)
        self.assertEqual((g.cols, g.rows), (2, 2))
        self.assertAlmostEqual(g.page_w_mm, 105.0, places=2)
        self.assertAlmostEqual(g.page_h_mm, 148.5, places=2)

    def test_auto_scale_matches_area_exponent(self):
        s7 = get_style("t-plain", FIXTURES)
        job, style, g_a7 = geom_for(mode="pages", paper="A7", orientation="portrait")
        self.assertAlmostEqual(g_a7.scale, 1.0, places=6)
        job, style, g_a4 = geom_for(mode="pages", paper="A4", orientation="portrait")
        expected = ((210.0 * 297.0) / (74.25 * 105.0)) ** 0.25
        self.assertAlmostEqual(g_a4.scale, expected, places=6)
        self.assertAlmostEqual(g_a4.scale, 1.6818, places=3)

    def test_columns_are_clamped_on_narrow_pages(self):
        from mdprint.spec import ContentSpec
        job, style, g = geom_for(mode="pages", paper="A7", orientation="portrait",
                                 content=ContentSpec(columns=8))
        self.assertLess(g.content_columns, 8)
        self.assertTrue(any("columns" in n for n in g.notes))

    def test_margins_from_spec(self):
        from mdprint.spec import ContentSpec
        job, style, g = geom_for(mode="pages", paper="A4", orientation="portrait",
                                 content=ContentSpec(margins_mm=[12, 8, 12, 8]))
        self.assertEqual(g.margins, (12.0, 8.0, 12.0, 8.0))

    def test_split_grid_prefers_portrait_cells(self):
        cols, rows, _ = split_grid(8, 297.0, 210.0, even_cols=True)
        self.assertEqual((cols, rows), (4, 2))
        self.assertAlmostEqual((297.0 / cols) / (210.0 / rows), A_ASPECT, places=3)
        cols, rows, _ = split_grid(8, 210.0, 297.0, even_cols=True)
        # a portrait sheet must not produce landscape cells when a portrait split exists
        self.assertLess((210.0 / cols) / (297.0 / rows), 1.0)

    def test_letter_booklet(self):
        job, style, g = geom_for(mode="booklet", pages_per_sheet=16, paper="LETTER")
        self.assertEqual(g.cols * g.rows * 2, 16)
        self.assertAlmostEqual(g.page_h_mm / g.page_w_mm,
                               g.sheet_h_mm / g.sheet_w_mm * g.cols / g.rows, places=2)
        self.assertGreater(g.page_w_mm, 60)
        self.assertLess(g.page_w_mm, 110)


if __name__ == "__main__":
    unittest.main()
