"""Auto-rotate (N-up): keep a portrait logical page and turn it 90° on a landscape cell.

The engine normally avoids rotation by choosing a sheet orientation/grid whose cells are
portrait.  `auto_rotate` is the escape hatch for when the layout is forced (fixed sheet
orientation or an explicit grid) into landscape cells: the logical page stays portrait
and `impose` turns it 90° instead of reshaping it.  Default **off** — turning it on
changes the page shape (the point of the feature).
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import pipeline
from mdprint.geometry import resolve
from mdprint.spec import ContentSpec, Job, SheetSpec
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIXTURES / "sample.md"
STYLE = "09-swiss-minimal"


def have_renderer() -> bool:
    from mdprint import render
    try:
        return bool(render.find_browser())
    except Exception:
        return False


def job(auto_rotate, **sheet):
    spec = dict(paper="A4", orientation="portrait", pages_per_sheet=2, duplex=False,
                cols=1, rows=2, auto_rotate=auto_rotate)
    spec.update(sheet)
    return Job(mode="nup", style_id=STYLE, content=ContentSpec(columns=1),
               sheet=SheetSpec(**spec))


class GeometryTest(unittest.TestCase):
    def render(self, auto_rotate, **kw):
        return resolve(job(auto_rotate, **kw), get_style(STYLE, None))

    def test_a_forced_landscape_grid_rotates_only_when_asked(self):
        plain = self.render(False)
        self.assertFalse(plain.rotate_page)
        self.assertEqual((round(plain.page_w_mm), round(plain.page_h_mm)), (210, 148),
                         "without auto-rotate the page is shaped to the landscape cell")
        self.assertEqual((round(plain.cell_w_mm), round(plain.cell_h_mm)), (210, 148))
        rotated = self.render(True)
        self.assertTrue(rotated.rotate_page)
        self.assertEqual((round(rotated.page_w_mm), round(rotated.page_h_mm)), (148, 210),
                         "auto-rotate keeps the logical page portrait")
        # the sheet and the cell are unchanged — only the page turns
        self.assertEqual((round(rotated.cell_w_mm), round(rotated.cell_h_mm)), (210, 148))

    def test_other_modes_ignore_auto_rotate(self):
        style = get_style(STYLE, None)
        for mode, sheet in (("pages", {"auto_rotate": True}),
                            ("booklet", {"auto_rotate": True, "pages_per_sheet": 8,
                                         "cols": None, "rows": None}),
                            ("zine", {"auto_rotate": True})):
            s = SheetSpec(**(dict(paper="A4") | {k: v for k, v in sheet.items()}))
            from mdprint.spec import ORIENTATIONS
            job_ = Job(mode=mode, style_id=STYLE, sheet=s)
            g = resolve(job_, style)
            self.assertFalse(g.rotate_page, mode)
            self.assertGreater(g.sheet_w_mm, 0)

    def test_an_explicit_grid_with_portrait_cells_needs_no_rotation(self):
        g = self.render(True, orientation="landscape", cols=2, rows=1)
        self.assertFalse(g.rotate_page, f"cell {g.cell_w_mm:.1f}x{g.cell_h_mm:.1f}")

    def test_natural_two_up_is_already_a_portrait_pair(self):
        # auto explanation: 2-up on A4 landscape gives two portrait cells already
        style = get_style(STYLE, None)
        j = Job(mode="nup", style_id=STYLE, sheet=SheetSpec(
            paper="A4", pages_per_sheet=2, duplex=False))
        g = resolve(j, style)
        self.assertFalse(g.rotate_page)
        self.assertTrue(g.cell_h_mm > g.cell_w_mm,
                        "the search prefers portrait cells (landscape A4 sheet)")


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class RenderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def measure(self, auto_rotate):
        import pymupdf
        job_ = job(auto_rotate)
        result = pipeline.build_file(job_, SAMPLE, style=get_style(STYLE, None))
        doc = pymupdf.open(result.print_pdf)
        sheet = doc[0].rect
        doc.close()
        reader = pymupdf.open(result.reader_pdf)
        page = reader[0].rect
        reader.close()
        return sheet, page

    def test_the_print_sheet_is_a4_and_the_reader_is_portrait(self):
        sheet, page = self.measure(True)
        self.assertAlmostEqual(sheet.width / 72 * 25.4, 210, delta=1)
        self.assertAlmostEqual(sheet.height / 72 * 25.4, 297, delta=1)
        self.assertAlmostEqual(page.width / 72 * 25.4, 148, delta=1)
        self.assertAlmostEqual(page.height / 72 * 25.4, 210, delta=1,
                               msg="the reading page stays portrait while the cells are landscape")


if __name__ == "__main__":
    unittest.main()
