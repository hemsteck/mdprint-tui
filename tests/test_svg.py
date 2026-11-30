"""The imposition as SVG geometry (no renderer, no PDF library involved).

The sheet map is pure geometry, so it must be correct on its own: the exact grid, one
rectangle per cell, the page numbers, fold vs cut strokes, and a viewBox in millimetres.
"""
from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from mdprint import geometry, impose, presets, svgexport

SVG = "{http://www.w3.org/2000/svg}"


def _plan(preset: str, pages: int):
    job = presets.get_preset(preset)
    job.inputs = []
    style = __import__("mdprint.styles", fromlist=["get_style"]).get_style(
        job.css.style_id or None)
    geom = geometry.resolve(job, style)
    return impose.build_plan(pages, geom, job), job, geom


def _rects(root, stroke: str | None = None) -> list:
    found = root.findall(f".//{SVG}rect")
    if stroke is None:
        return found
    return [r for r in found if r.get("stroke") == stroke]


def _lines(root, stroke: str | None = None) -> list:
    found = root.findall(f".//{SVG}line")
    if stroke is None:
        return found
    return [line for line in found if line.get("stroke") == stroke]


class BookletSvgTest(unittest.TestCase):
    def setUp(self):
        self.plan, self.job, self.geom = _plan("a7-booklet-a4", 16)
        self.svg = svgexport.plan_svg(self.plan, self.job)
        self.root = ET.fromstring(self.svg)

    def test_it_is_well_formed_and_measured_in_mm(self):
        faces = len(self.plan.sheets[0].faces)
        expect_w = self.geom.sheet_w_mm * faces + svgexport.GUTTER_MM * (faces - 1)
        self.assertEqual(self.root.get("width"), f"{expect_w:g}mm")
        self.assertEqual(self.root.get("viewBox"), f"0 0 {expect_w:g} "
                                                   f"{self.geom.sheet_h_mm + svgexport.LABEL_MM:g}")

    def test_one_cell_rectangle_per_cell(self):
        cells = _rects(self.root, svgexport.COLOURS["edge"])
        expected = sum(len(face) * len(face[0]) for sheet in self.plan.sheets
                       for face in sheet.faces)
        self.assertEqual(len(cells), expected, "one rectangle per printed cell")

    def test_a_blank_cell_is_drawn_as_a_blank(self):
        # 16 pages fill a 16-cell sheet exactly, so force padding with a short document
        plan, job, _geom = _plan("a7-booklet-a4", 14)
        root = ET.fromstring(svgexport.plan_svg(plan, job))
        blanks = [r for r in root.findall(f".//{SVG}rect")
                  if r.get("fill") == svgexport.COLOURS["blank"]]
        self.assertTrue(blanks, "padded pages must be drawn as blank cells")

    def test_page_numbers_are_printed(self):
        texts = {t.text for t in self.root.findall(f".//{SVG}text")}
        self.assertIn("16", texts)          # the outermost leaf carries the last page

    def test_fold_and_cut_strokes_differ(self):
        folds = _lines(self.root, svgexport.COLOURS["fold"])
        cuts = _lines(self.root, svgexport.COLOURS["cut"])
        self.assertTrue(folds, "a booklet has fold creases")
        self.assertTrue(cuts, "a booklet signature is cut into folios")
        self.assertNotEqual(folds[0].get("stroke-dasharray"),
                            cuts[0].get("stroke-dasharray"))

    def test_face_labels_name_the_sheet_side(self):
        texts = " ".join(t.text or "" for t in self.root.findall(f".//{SVG}text"))
        self.assertIn("Sheet 1", texts)
        self.assertIn("Front", texts)
        self.assertIn("Back", texts)

    def test_type_area_is_optional(self):
        plain = len(_rects(ET.fromstring(svgexport.plan_svg(self.plan, self.job))))
        with_area = len(_rects(ET.fromstring(
            svgexport.plan_svg(self.plan, self.job, show_type_area=True))))
        self.assertGreater(with_area, plain, "the overlay must add rectangles")


class FoldModeSvgTest(unittest.TestCase):
    def test_zine_has_one_cut_and_the_pocketfold_has_none(self):
        zine, zjob, _g = _plan("zine-a4", 8)
        zroot = ET.fromstring(svgexport.plan_svg(zine, zjob))
        self.assertEqual(len(_lines(zroot, svgexport.COLOURS["cut"])), 1,
                         "the zine/PocketMod needs exactly one cut")

        fold, fjob, _g = _plan("pocketfold-a4", 8)
        froot = ET.fromstring(svgexport.plan_svg(fold, fjob))
        self.assertEqual(len(_lines(froot, svgexport.COLOURS["cut"])), 0,
                         "a gate fold cuts nothing")

    def test_zine_folds_are_three_creases_plus_the_middle(self):
        plan, job, _g = _plan("zine-a4", 8)
        root = ET.fromstring(svgexport.plan_svg(plan, job))
        self.assertEqual(len(_lines(root, svgexport.COLOURS["fold"])), 4,
                         "three column creases and one row crease")


class ExportTest(unittest.TestCase):
    def test_export_writes_a_parseable_file(self):
        plan, job, _g = _plan("nup-4-handout", 4)
        with tempfile.TemporaryDirectory() as tmp:
            out = svgexport.export_svg(plan, Path(tmp) / "maps" / "nup.svg", job)
            self.assertTrue(out.is_file())
            ET.parse(out)                       # raises on malformed XML
            self.assertIn("<svg", out.read_text(encoding="utf-8"))

    def test_single_sheet_helper(self):
        plan, job, _g = _plan("nup-4-handout", 8)
        root = ET.fromstring(svgexport.sheet_svg(plan, job, sheet_index=0))
        self.assertEqual(len(root.findall(f".//{SVG}g")), len(plan.sheets[0].faces))

    def test_out_of_range_sheet_still_produces_a_document(self):
        plan, job, _g = _plan("nup-4-handout", 4)
        ET.fromstring(svgexport.plan_svg(plan, job, sheets=[99]))


if __name__ == "__main__":
    unittest.main()
