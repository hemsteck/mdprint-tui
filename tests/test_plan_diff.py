"""The GUI plan summary as a decision tool: a before/after diff against the last settled plan.

Changing a setting must show its effect on the sheet *before* anything renders — the one line
under the map goes from `2 sheets · 8 pages · …` to `since last build: sheets 2 → 4`, and
nothing pays for a Chromium render to say so.  These tests build the window under
`MDPRINT_TEST_MODE=1` (which suppresses the renderer probe and the auto-preview), drive a real
print-set-up change through the widgets, and count calls to the render path to prove the diff
is geometry only — a rendered pixel would be a failure, not a detail.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import planinfo
from mdprint.gui import app as gui_app
from mdprint.gui.app import MdprintGui

SUMMARY_RE = r"\d+ sheets? · \d+ pages? · \d+ blanks? · \d+ warnings?"


def _have_display() -> bool:
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except Exception:
        return False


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
@unittest.skipUnless(_have_display(), "no display for Tk")
class PlanDiffGuiTest(unittest.TestCase):
    """One window, one setting change, and a count of everything the renderer did (nothing)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="mdp-plandiff-")
        self._old = {key: os.environ.get(key)
                     for key in ("MDPRINT_PRESETS", "MDPRINT_LOCKS")}
        os.environ["MDPRINT_PRESETS"] = str(Path(self._tmp.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._tmp.name) / "locks.json")
        self.app = MdprintGui()
        # Auto-update is ON in the product; leave it ON here so the auto-preview the plan
        # refresh leans on is *armed* — and prove that even armed it never renders.
        self.app.var_auto.set(True)
        self.app.withdraw()
        self.app.update()
        self.addCleanup(self._teardown)

    def _teardown(self):
        try:
            if self.app.winfo_exists():
                self.app.destroy()
        except Exception:
            pass
        for key, old in self._old.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._tmp.cleanup()

    def _set_output(self, mode: str, pages_per_sheet: int) -> None:
        """Drive a print-set-up change through the real widgets, as a user would."""
        self.app.var_mode.set(mode)
        self.app.forms["Sheet"].vars["sheet.pages_per_sheet"].set(str(pages_per_sheet))

    def test_the_label_diffs_then_settles_and_never_renders(self):
        app = self.app

        # -- settle a known baseline: an N-up job at 4 pages/sheet -------------------------
        self._set_output("nup", 4)
        app.refresh_plan()
        app.accept_plan()                     # the 4-up plan is now the reference
        self.assertIsNotNone(app.plan)
        settled = app.var_plan_summary.get()
        self.assertEqual(settled, planinfo.summary_line(app._plan_info),
                         "a settled plan shows exactly the plain summary line")
        self.assertRegex(settled, f"^{SUMMARY_RE}$")
        self.assertNotIn("→", settled)

        before_source = app.preview.var_source.get()
        before_count = app.preview.page_count
        calls = {"sheet": 0, "page": 0, "build": 0}

        def wrap(name: str, bucket: str):
            real = getattr(gui_app.pipeline, name)     # captured before the patch lands

            def wrapper(*args, **kwargs):
                calls[bucket] += 1
                return real(*args, **kwargs)

            return wrapper

        # -- change 4 → 2 pages per sheet, with the render path under a counter ------------
        with mock.patch.object(gui_app.pipeline, "render_first_sheet",
                               wrap("render_first_sheet", "sheet")), \
                mock.patch.object(gui_app.pipeline, "render_first_page",
                                  wrap("render_first_page", "page")), \
                mock.patch.object(gui_app.pipeline, "build_file",
                                  wrap("build_file", "build")):
            self._set_output("nup", 2)
            app.refresh_plan()

        # (a) the label is the arrow form, both numbers, new value last
        label = app.var_plan_summary.get()
        was = app._plan_baseline["sheets"]
        now = app._plan_info["sheets"]
        self.assertNotEqual(was, now, "the change must actually move the sheet count")
        self.assertTrue(label.startswith("since last build:"), label)
        self.assertIn(f"sheets {was} → {now}", label)
        self.assertRegex(label, r"sheets \d+ → \d+")
        self.assertNotIn("\n", label, "the diff stays one line; the map must not reflow")

        # (b) no render was triggered — by the edit or by the diff
        self.assertEqual(calls, {"sheet": 0, "page": 0, "build": 0},
                         "the plan diff must never reach the renderer")
        self.assertEqual(app.preview.page_count, before_count,
                         "the preview PDF page count is unchanged: nothing re-rendered")
        self.assertEqual(app.preview.var_source.get(), before_source)

        # (c) settling the baseline clears the arrow
        app.accept_plan()
        self.assertEqual(app.var_plan_summary.get(), planinfo.summary_line(app._plan_info))
        self.assertNotIn("→", app.var_plan_summary.get())

    def test_a_change_that_moves_nothing_keeps_the_plain_line(self):
        app = self.app
        self._set_output("nup", 4)
        app.refresh_plan()
        app.accept_plan()
        plain = app.var_plan_summary.get()
        self.assertNotIn("→", plain)

        # re-set the *same* value: the plan is identical, so the line must not grow arrows
        self._set_output("nup", 4)
        app.refresh_plan()
        self.assertEqual(app.var_plan_summary.get(), plain)
        self.assertNotIn("→", app.var_plan_summary.get())


if __name__ == "__main__":
    unittest.main()
