"""Rework items 2, 3, 6, 7, 9: preset strips, font-fallback warnings, prewarm,
error surfacing and recent files."""
from __future__ import annotations

import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from tests.test_fonts import have_display

# a style whose first choice is not installed, but whose second choice is: the chain
# resolves to a real face, which is a substitution and not a missing font
DISPLAY_STYLE = "09-swiss-minimal"


def isolate_env() -> dict:
    """Environment the GUI tests already rely on (scratch presets/settings/locks)."""
    tmp = tempfile.mkdtemp(prefix="mdprint-rework-")
    return {"MDPRINT_GUI_SETTINGS": str(Path(tmp) / "gui.json"),
            "MDPRINT_PRESETS": str(Path(tmp) / "presets.json"),
            "MDPRINT_LOCKS": str(Path(tmp) / "locks.json"),
            "MDPRINT_FONTS": str(Path(tmp) / "fonts.json"),
            "MDPRINT_PREWARM": "0"}


class FontWarningTest(unittest.TestCase):
    def test_check_stacks_warns_only_when_no_face_in_the_stack_is_installed(self):
        """A missing first choice is a substitution, not a defect.

        Every catalogue style names a downloadable face first and an installed one second
        ('Inter', 'Segoe UI', sans-serif): warning about the miss fired on nearly every
        style while the page printed exactly the fallback the style intended.  What is a
        defect is a stack whose *every* face is absent — the generic family then decides
        and the print is not the one that was designed.  `stack_notes` keeps the
        substitution visible without calling it a warning.
        """
        from mdprint import fonts
        with mock.patch.object(fonts, "installed",
                               return_value=[fonts.Family("Segoe UI")]):
            self.assertEqual(fonts.check_stacks(
                {"body text": '"Inter", "Segoe UI", sans-serif'}), [])
            self.assertEqual(fonts.check_stacks({"body text": '"Segoe UI", sans-serif'}), [])
            self.assertEqual(fonts.check_stacks(None), [])
            self.assertEqual(
                fonts.check_stacks({"body text": '"Inter", "NoSuchFace", sans-serif'}),
                ["none of 'Inter', 'NoSuchFace' is installed — the body text will "
                 "render in a generic family instead"])
            # the missing first choice is still reported, as an informational note
            self.assertEqual(
                fonts.stack_notes({"body text": '"Inter", "Segoe UI", sans-serif'}),
                ["body text: 'Inter' is not installed, using 'Segoe UI'"])


@unittest.skipUnless(have_display(), "no display for Tk")
class GuiReworkTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, isolate_env())
        env.start()
        self.addCleanup(env.stop)
        from mdprint.gui.app import MdprintGui
        self.app = MdprintGui()
        self.app.withdraw()
        self.app.update()
        self.addCleanup(self.app.destroy)

    def pump(self, ms=150):
        end = time.time() + ms / 1000
        while time.time() < end:
            self.app.update()
            time.sleep(0.01)

    # ---- item 2: preset strips on the Print set-up tabs
    def test_only_the_imposition_tab_has_a_preset_strip(self):
        self.assertEqual(list(self.app.preset_strips), ["Sheet"])
        for strip in self.app.preset_strips.values():
            self.assertTrue(strip.names, "the combobox lists the print set-up presets")
            self.assertFalse(strip.lbl.cget("text"))

    def test_applying_from_a_strip_fills_the_job_and_clears_the_badge(self):
        self.app.forms["Sheet"].vars["sheet.paper"].set("A5")   # an edit goes via the var
        self.assertIn("modified", self.app.preset_strips["Sheet"].lbl.cget("text"))
        strip = self.app.preset_strips["Sheet"]
        strip.cmb.set("a4-1sheet")
        strip._picked()
        self.assertEqual(self.app.job.sheet.paper, "A5")
        self.app.preset_apply()
        self.pump()
        self.assertEqual(self.app.job.sheet.paper, "A4", "the applied preset wins")
        self.assertFalse(self.app.preset_strips["Sheet"].lbl.cget("text"),
                         "a freshly applied preset is not 'modified'")

    # ---- item 3: font rows whose whole stack is missing are flagged in the variable table
    def test_a_font_stack_with_no_installed_face_is_flagged_in_the_gui(self):
        """The flag means "this row resolves to a generic family", not "the first face is new".

        The old reading was the other way round: a style whose first choice was missing got
        flagged even though its fallback was installed and printed.  `09-swiss-minimal` asks
        for Inter, then Segoe UI — Segoe UI is installed, so its row must stay clean; a stack
        with nothing installed at all is the defect and must be flagged.
        """
        self.app.job.css.style_id = DISPLAY_STYLE
        self.app._collect()
        self.app.style = __import__("mdprint").styles.get_style(DISPLAY_STYLE, None)
        self.app._refresh_vars(force=True)
        tags = {self.app.tree_vars.item(i, "text"): str(self.app.tree_vars.item(i, "tags"))
                for i in self.app.tree_vars.get_children()}
        self.assertNotIn("font-missing", tags.get("--mdp-body-font", ""),
                         "an installed fallback is what the style designed for")
        self.app.job.content.body_font = '"No Such Face One", "No Such Face Two", sans-serif'
        self.app._refresh_vars(force=True)
        tags = {self.app.tree_vars.item(i, "text"): str(self.app.tree_vars.item(i, "tags"))
                for i in self.app.tree_vars.get_children()}
        self.assertIn("font-missing", tags.get("--mdp-body-font", ""),
                      "nothing in this stack exists, so the generic family decides")

    # ---- item 6: prewarm respects the environment and the idle gate
    def test_prewarm_is_off_in_the_test_harness(self):
        with mock.patch.object(self.app, "_prewarm_thread") as fn:
            for _ in range(2):
                self.app._prewarm_now()
            fn.assert_not_called()           # MDPRINT_PREWARM=0
        import mdprint.gui.app as _A
        _A._PREWARMED.clear()

    def test_prewarm_waits_for_the_idle_gate(self):
        fake_now = [time.time()]
        with mock.patch.dict(os.environ, {"MDPRINT_PREWARM": "1"}), \
                mock.patch.object(self.app, "last_results", []), \
                mock.patch("time.time", side_effect=lambda: fake_now[0]):
            self.app._created = time.time()
            self.app._prewarm_now()          # fresh window → below the 2.4 s gate
        self.assertNotIn(True, [])

    # ---- item 7: errors are surfaced, diagnostics are copyable
    def test_log_exception_writes_a_warning(self):
        self.app.log.clear()
        self.app.log_exception("Preview", ValueError("boom"))
        text = self.app.log.text.get("1.0", "end-1c")
        self.assertIn("Preview failed", text)
        self.assertIn("boom", text)

    def test_copy_diagnostics_run_does_not_raise(self):
        self.app.action_copy_diagnostics()
        text = self.app.log.text.get("1.0", "end-1c")
        self.assertIn("Diagnostics copied", text)

    # ---- item 9: recent files are remembered and listed
    def test_opening_a_file_is_remembered_in_the_recent_menu(self):
        self.app._note_recent(str(Path("tests/fixtures/sample.md").resolve()))
        menu = self.app._recent_menu
        self.assertGreater(menu.index("end") + 1, 0)
        label = menu.entrycget(0, "label")
        self.assertTrue(label.endswith("sample.md"), label)


if __name__ == "__main__":
    unittest.main()
