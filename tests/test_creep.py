"""Booklet creep (shingling) compensation and the spine estimate.

A folded signature pushes its inner leaves outward, so their content is moved toward the
spine by an amount that grows with the leaf's depth.  These tests pin the arithmetic *and*
prove the shift reaches the rendered sheet (no browser: the imposition works on a synthetic
PDF).
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint import geometry, impose, presets
from mdprint.paper import PT_PER_MM
from mdprint.styles import get_style


def _job(preset: str, **sheet) -> "object":
    job = presets.get_preset(preset)
    job.inputs = []
    for key, value in sheet.items():
        setattr(job.sheet, key, value)
    return job


def _plan(job, pages: int):
    style = get_style(job.css.style_id or None)
    geom = geometry.resolve(job, style)
    return impose.build_plan(pages, geom, job), geom


def _source(path: Path, geom, pages: int) -> Path:
    """A synthetic A7 document whose page N carries the word PAGE<N> at 10 mm / 10 mm."""
    doc = fitz.open()
    for number in range(1, pages + 1):
        page = doc.new_page(width=geom.page_w_mm * PT_PER_MM,
                            height=geom.page_h_mm * PT_PER_MM)
        page.insert_text((10 * PT_PER_MM, 10 * PT_PER_MM), f"PAGE{number}", fontsize=6)
    doc.save(path)
    doc.close()
    return path


class CreepValueTest(unittest.TestCase):
    def test_zero_disables_it(self):
        self.assertEqual(impose.booklet_creep_mm(_job("a7-booklet-a4"), 4), 0.0)

    def test_an_explicit_value_wins(self):
        job = _job("a7-booklet-a4", creep_mm=1.5, paper_thickness_mm=0.13)
        self.assertEqual(impose.booklet_creep_mm(job, 4), 1.5)

    def test_thickness_derives_it_from_the_leaf_count(self):
        job = _job("a7-booklet-a4", paper_thickness_mm=0.1)
        self.assertAlmostEqual(impose.booklet_creep_mm(job, 4), 0.3, places=6)
        self.assertAlmostEqual(impose.booklet_creep_mm(job, 1), 0.0, places=6)


class CreepPlanTest(unittest.TestCase):
    def setUp(self):
        self.job = _job("a7-booklet-a4", creep_mm=2.0)
        self.plan, self.geom = _plan(self.job, 16)

    def test_the_outermost_leaf_does_not_move(self):
        self.assertNotIn((0, 0, 0, 0), self.plan.creep)
        self.assertNotIn((0, 0, 0, 1), self.plan.creep)

    def test_the_innermost_leaf_moves_the_full_amount(self):
        # 16 pages on one sheet = 4 leaves; leaf 3 is innermost and sits at cols 2 and 3
        self.assertAlmostEqual(self.plan.creep[(0, 0, 1, 2)], -2.0, places=6)
        self.assertAlmostEqual(self.plan.creep[(0, 0, 1, 3)], -2.0, places=6)

    def test_the_shift_points_at_the_spine(self):
        """Cells left of the centre move right, cells right of it move left."""
        for (sheet, face, row, col), dx in self.plan.creep.items():
            with self.subTest(cell=(face, row, col)):
                left_of_centre = col + 0.5 < self.geom.cols / 2
                self.assertEqual(dx > 0, left_of_centre)

    def test_the_back_face_is_compensated_too(self):
        # a leaf's back cells sit mirrored, so they carry the opposite sign
        self.assertAlmostEqual(self.plan.creep[(0, 1, 1, 0)], 2.0, places=6)
        self.assertAlmostEqual(self.plan.creep[(0, 1, 1, 1)], 2.0, places=6)

    def test_depth_grows_monotonically(self):
        # leaf 0 (row 0, cols 0-1) is outermost and must not move at all
        self.assertEqual(self.plan.creep.get((0, 0, 0, 0), 0.0), 0.0)
        self.assertEqual(self.plan.creep.get((0, 0, 0, 1), 0.0), 0.0)
        # leaf 1 (row 0, cols 2-3), leaf 2 (row 1, cols 0-1), leaf 3 (row 1, cols 2-3)
        self.assertAlmostEqual(abs(self.plan.creep[(0, 0, 0, 2)]), 2.0 / 3, places=6)
        self.assertAlmostEqual(abs(self.plan.creep[(0, 0, 1, 0)]), 4.0 / 3, places=6)
        self.assertAlmostEqual(abs(self.plan.creep[(0, 0, 1, 2)]), 2.0, places=6)

    def test_spine_estimate(self):
        job = _job("a7-booklet-a4", paper_thickness_mm=0.13)
        plan, _geom = _plan(job, 16)
        self.assertAlmostEqual(plan.spine_mm, 4 * 0.13, places=6)   # 4 leaves


class CreepRenderTest(unittest.TestCase):
    def test_the_placed_page_moves_toward_the_spine(self):
        plain = _job("a7-booklet-a4")
        creeped = _job("a7-booklet-a4", creep_mm=2.0)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            plan_a, geom = _plan(plain, 16)
            src = _source(tmp / "src.pdf", geom, 16)
            out_a = tmp / "plain.pdf"
            impose.render_plan(plan_a, src, out_a, plain)

            plan_b, _geom = _plan(creeped, 16)
            out_b = tmp / "creep.pdf"
            impose.render_plan(plan_b, src, out_b, creeped)

            x_plain = self._word_x(out_a, "PAGE10")
            x_creep = self._word_x(out_b, "PAGE10")
            self.assertIsNotNone(x_plain)
            self.assertIsNotNone(x_creep)
            # page 10 is the innermost leaf's left-hand cell: it shifts left (toward the
            # spine at the centre of the sheet) by the full creep
            self.assertAlmostEqual(x_plain - x_creep, 2.0 * PT_PER_MM, delta=0.5)

    @staticmethod
    def _word_x(pdf: Path, needle: str) -> float | None:
        doc = fitz.open(pdf)
        try:
            for word in doc[0].get_text("words"):
                if word[4] == needle:
                    return word[0]
        finally:
            doc.close()
        return None


if __name__ == "__main__":
    unittest.main()
