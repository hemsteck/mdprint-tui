"""`Guides=style` — the plan decides the cuts, the mode does not.

A DIN A7 booklet printed on A5 is 4-up: the sheet is folded once and then **cut apart** into the
four panels.  A rule that drew only folds printed sheets nobody could separate, which `mdprint
audit` reported as "4 cut line(s) but style gives 'fold'".  So the rule is: whatever the plan says
to cut, gets drawn.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import geometry, impose, presets  # noqa: E402
from mdprint.styles import get_style  # noqa: E402


def plan_for(mode, pages=8, **sheet):
    job = presets.default_job()
    job.mode = mode
    if sheet.get("pages_per_sheet"):
        job.sheet.pages_per_sheet = sheet["pages_per_sheet"]
    style = get_style(None)
    geom = geometry.resolve(job, style)
    return impose.build_plan(pages, geom, job), geom


class StyleGuidesTest(unittest.TestCase):
    def test_a_booklet_that_has_to_be_cut_draws_its_cuts(self):
        # 4 pages a side is the 4-up case: two leaves, folded once, then cut apart
        plan, geom = plan_for("booklet", pages=16, pages_per_sheet=4)
        self.assertTrue(plan.cut_lines, "a 4-up booklet sheet is cut apart")
        self.assertEqual(impose.resolve_style_guides(plan, geom), "fold+cut")

    def test_the_a7_on_a5_case_the_user_named(self):
        # 8 pages of A7 on A5 in landscape: 4 panels a side, folded once and cut apart
        job = presets.default_job()
        job.mode = "booklet"
        job.sheet.pages_per_sheet = 8
        style = get_style(None)
        geom = geometry.resolve(job, style)
        plan = impose.build_plan(8, geom, job)
        self.assertEqual(impose.resolve_style_guides(plan, geom), "fold+cut")
        vertical = [c for c in plan.cut_lines if c["orientation"] == "v"]
        horizontal = [c for c in plan.cut_lines if c["orientation"] == "h"]
        self.assertTrue(vertical or horizontal, plan.cut_lines)

    def test_a_plan_with_nothing_to_cut_is_left_alone(self):
        # pages mode: one page a side, nothing to fold and nothing to cut
        plan, geom = plan_for("pages", pages=3)
        self.assertFalse(plan.cut_lines)
        self.assertEqual(impose.resolve_style_guides(plan, geom), "none")

    def test_labels_still_draw_their_cut_grid(self):
        plan, geom = plan_for("labels", pages=1, pages_per_sheet=8)
        self.assertTrue(plan.cut_lines)
        self.assertEqual(impose.resolve_style_guides(plan, geom), "fold+cut")


if __name__ == "__main__":
    unittest.main()
