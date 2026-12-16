"""Compare plan dimensions and counts without rendering a document."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import planinfo

SUMMARY_RE = r"\d+ sheets? · \d+ pages? · \d+ blanks? · \d+ warnings?"


def _plan(sheets=2, pages=8, blanks=0, warnings=0) -> dict:
    """A plan dict the way `planinfo.plan_dict` would produce the fields a diff reads."""
    return {"sheets": sheets, "logical_pages": pages, "blank_slots": blanks,
            "warnings": [f"warning {i}" for i in range(warnings)]}


# ------------------------------------------------------------------------- the pure diff
class PlanDiffUnitTest(unittest.TestCase):
    """The geometry of the diff — no window, no render."""

    def test_identical_plans_are_no_diff(self):
        plan = _plan(sheets=2, blanks=1, warnings=1)
        self.assertEqual(planinfo.plan_changes(_plan(sheets=2, blanks=1, warnings=1), plan), [])
        self.assertEqual(planinfo.summary_with_diff(plan, _plan(sheets=2, blanks=1, warnings=1)),
                         planinfo.summary_line(plan))

    def test_no_baseline_is_no_diff(self):
        plan = _plan()
        line = planinfo.summary_with_diff(plan, None)
        self.assertEqual(line, planinfo.summary_line(plan))
        self.assertRegex(line, f"^{SUMMARY_RE}$")
        self.assertNotIn("→", line)

    def test_only_the_fields_that_moved_appear_with_the_new_value_last(self):
        # plan sheets=2, baseline sheets=4 → the sheet went 4 → 2, new value last
        line = planinfo.summary_with_diff(_plan(sheets=2), _plan(sheets=4))
        self.assertEqual(line, "since last build: sheets 4 → 2")
        # an unchanged field is not restated
        self.assertNotIn("blanks", line)
        self.assertNotIn("warnings", line)

    def test_several_moved_fields_are_joined_on_one_line(self):
        line = planinfo.summary_with_diff(_plan(sheets=3, blanks=2, warnings=1),
                                          _plan(sheets=1, blanks=0, warnings=0))
        self.assertEqual(line, "since last build: sheets 1 → 3 · blanks 0 → 2 · warnings 0 → 1")
        self.assertNotIn("\n", line)

    def test_the_marker_can_be_renamed(self):
        line = planinfo.summary_with_diff(_plan(sheets=2), _plan(sheets=4),
                                          marker="seit dem Bau")
        self.assertEqual(line, "seit dem Bau: sheets 4 → 2")


# --------------------------------------------------------------------------- the window
if __name__ == "__main__":
    unittest.main()
