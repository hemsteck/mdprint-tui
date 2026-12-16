"""Multi-signature booklets.

A signature is one folded unit: printing, folding and stapling each group on its own is how
a thicker booklet is bound.  With `signature_pages` unset the behaviour must be exactly what
it always was (one nested signature), so the first test is a regression guard.
"""
from __future__ import annotations

import unittest

from mdprint import geometry, impose, presets
from mdprint.styles import get_style


def _plan(pages: int, preset: str = "a7-booklet-a4", **sheet):
    job = presets.get_preset(preset)
    job.inputs = []
    for key, value in sheet.items():
        setattr(job.sheet, key, value)
    geom = geometry.resolve(job, get_style(job.css.style_id or None))
    return impose.build_plan(pages, geom, job)


def _face(plan, sheet_index: int, face_index: int) -> list[list[int | None]]:
    return [list(row) for row in plan.sheets[sheet_index].faces[face_index]]


class SingleSignatureRegressionTest(unittest.TestCase):
    def test_the_default_is_still_one_nested_signature(self):
        plan = _plan(16)
        self.assertEqual(plan.sheet_count, 1)
        self.assertEqual(plan.signature_pages, 0)
        # classic saddle stitch: the outermost leaf carries the first and the last page
        self.assertEqual(_face(plan, 0, 0)[0][:2], [16, 1])

    def test_a_thirty_two_page_document_is_one_signature_of_two_sheets(self):
        plan = _plan(32)
        self.assertEqual(plan.sheet_count, 2)
        self.assertEqual(plan.signature_pages, 0)
        # the second sheet nests inside the first, so it starts four leaves in
        self.assertEqual(_face(plan, 1, 0)[0][:2], [24, 9])

    def test_an_option_hint_is_recorded_only_when_splitting(self):
        self.assertFalse([n for n in _plan(32).notes if "signature" in n])


class SignatureSplitTest(unittest.TestCase):
    def setUp(self):
        self.plan = _plan(32, signature_pages=16)

    def test_the_document_is_cut_into_signatures(self):
        self.assertEqual(self.plan.signature_pages, 16)
        self.assertEqual(self.plan.sheet_count, 2)
        self.assertTrue([n for n in self.plan.notes if "signatures" in n])

    def test_every_signature_numbers_its_own_pages(self):
        """Signature 2 repeats signature 1's layout with the page offset added."""
        first = _face(self.plan, 0, 0)
        second = _face(self.plan, 1, 0)
        self.assertEqual([[None if n is None else n + 16 for n in row] for row in first],
                         second)
        # each signature's outer leaf carries its own first and last page
        self.assertEqual(first[0][:2], [16, 1])
        self.assertEqual(second[0][:2], [32, 17])

    def test_backs_follow_the_same_rule(self):
        first = _face(self.plan, 0, 1)
        second = _face(self.plan, 1, 1)
        self.assertEqual([[None if n is None else n + 16 for n in row] for row in first],
                         second)

    def test_a_signature_is_rounded_up_to_whole_sheets(self):
        # a 16-cell sheet cannot hold a 12-page signature
        plan = _plan(20, signature_pages=12)
        self.assertEqual(plan.signature_pages, 16)

    def test_the_last_signature_is_padded_with_blanks(self):
        plan = _plan(20, signature_pages=16)
        self.assertEqual(plan.padded, 32)          # the document pads to whole signatures
        self.assertEqual(plan.sheet_count, 2)
        front = _face(plan, 1, 0)
        back = _face(plan, 1, 1)
        self.assertEqual(sorted(n for row in front for n in row if n), [17, 19])
        self.assertEqual(sorted(n for row in back for n in row if n), [18, 20])
        self.assertEqual(sorted(n for row in front + back for n in row if n),
                         [17, 18, 19, 20], "the second signature holds exactly the rest")
        self.assertEqual(sum(1 for row in front + back for n in row if n is None), 12,
                         "every unused cell stays blank — no invented pages")

    def test_settings_larger_than_the_document_keep_one_signature(self):
        plan = _plan(16, signature_pages=64)
        self.assertEqual(plan.sheet_count, 1)
        self.assertEqual(plan.signature_pages, 0)

    def test_partial_signature_keeps_every_page_and_can_pad_to_equal_size(self):
        for pages in (20, 33):
            with self.subTest(pages=pages):
                settings = dict(pages_per_sheet=4, signature_pages=8)
                plan = _plan(pages, **settings)
                equal = _plan(pages, equal_signatures=True, **settings)
                for proof in (plan, equal):
                    placed = sorted(number for sheet in proof.sheets for number in sheet.page_numbers())
                    self.assertEqual(placed, list(range(1, pages + 1)))
                self.assertEqual(plan.signature_sizes[-1], 4)
                self.assertEqual(equal.signature_sizes[-1], 8)
                self.assertEqual(equal.sheet_count, plan.sheet_count + 1)

    def test_a_sixty_four_page_book_is_four_signatures(self):
        plan = _plan(64, signature_pages=16)
        self.assertEqual(plan.sheet_count, 4)
        self.assertEqual(plan.signature_pages, 16)
        self.assertEqual(_face(plan, 3, 0)[0][:2], [64, 49])

    def test_the_mode_is_left_alone_in_other_modes(self):
        plan = _plan(8, preset="nup-4-handout", signature_pages=16)
        self.assertEqual(plan.mode, "nup")
        self.assertEqual(plan.signature_pages, 0)


class SignatureCreepTest(unittest.TestCase):
    def test_each_cut_leaf_shifts_toward_its_own_fold(self):
        plan = _plan(40, creep_mm=0.4)
        for side in (0, 1):
            shifts = [plan.creep[(1, side, 0, col)] for col in range(4)]
            self.assertGreater(shifts[0], 0)
            self.assertLess(shifts[1], 0)
            self.assertGreater(shifts[2], 0)
            self.assertLess(shifts[3], 0)

    def test_every_signature_compensates_from_its_own_outermost_sheet(self):
        plan = _plan(32, signature_pages=16, creep_mm=2.0)
        first_sheet = {k: v for k, v in plan.creep.items() if k[0] == 0}
        second_sheet = {k: v for k, v in plan.creep.items() if k[0] == 1}
        self.assertEqual({k[1:]: v for k, v in first_sheet.items()},
                         {k[1:]: v for k, v in second_sheet.items()},
                         "a signature must not inherit the creep depth of the one before")

    def test_the_spine_is_reported_for_the_signature_and_the_book(self):
        plan = _plan(32, signature_pages=16, paper_thickness_mm=0.13)
        self.assertAlmostEqual(plan.signature_spine_mm, 4 * 0.13, places=6)
        self.assertAlmostEqual(plan.spine_mm, 8 * 0.13, places=6)


class SignatureInstructionsTest(unittest.TestCase):
    def test_the_instructions_explain_the_split(self):
        plan = _plan(32, signature_pages=16, paper_thickness_mm=0.13)
        text = impose.assembly_instructions(plan, presets.get_preset("a7-booklet-a4"))
        self.assertIn("signatures", text)
        self.assertIn("16 pages", text)


if __name__ == "__main__":
    unittest.main()
