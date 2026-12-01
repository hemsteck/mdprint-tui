"""A slider fills its row without ever sizing itself from that row.

Constructing a `FormGrid` inside a `ScrollFrame` while the settings/font stores are redirected
(as `tests/__init__.py` does) used to make `update_idletasks()` never return: the slider row
bound its scale's `length` to the row's own width, and the row's width is the sum of its
children — so the length grew 1 px per idle pass, forever (docs/TK-IDLE-LOOP.md).  The length
is now taken from the pane's canvas, which does not move when a row's content does.

The first test is the regression guard: if the loop returns, the suite watchdog in
`tests/__init__.py` names this test and stops the run.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tkinter as tk  # noqa: E402

from mdprint import presets  # noqa: E402
from mdprint.gui import theme  # noqa: E402
from mdprint.gui.widgets import FormGrid, ScrollFrame, _pad_values  # noqa: E402


def _have_display() -> bool:
    try:
        root = tk.Tk()
    except tk.TclError:
        return False
    root.destroy()
    return True


class SliderWidthTest(unittest.TestCase):
    """A slider row sizes itself from the pane, never from itself."""

    KEY = "content.body_size_pt"          # a slider field of the "Body text" section

    @classmethod
    def setUpClass(cls):
        if not _have_display():
            raise unittest.SkipTest("no display for Tk")
        cls.root = tk.Tk()                 # one window per process — see tests/test_gui.py

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        # the exact environment that used to hang: both stores redirected to a scratch folder
        self._scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        for key, name in (("MDPRINT_GUI_SETTINGS", "gui.json"),
                          ("MDPRINT_FONTS", "fonts.json")):
            old = os.environ.get(key)
            os.environ[key] = str(Path(self._scratch.name) / name)
            self.addCleanup(self._restore_env, key, old)
        os.environ.pop("MDPRINT_THEME", None)

    @staticmethod
    def _restore_env(key, old):
        if old is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = old

    def build(self, width: int = 900):
        """A FormGrid with sliders, inside a ScrollFrame, in a window of `width` px."""
        self.root.geometry(f"{width}x900")
        theme.apply(self.root, "light")     # the mdprint style is what tips the loop over
        scroll = ScrollFrame(self.root, width=240)
        scroll.pack(fill="both", expand=True)
        self.addCleanup(scroll.destroy)
        form = FormGrid(scroll.inner, "Body text", presets.default_job())
        form.pack(fill="x")
        self.root.update_idletasks()
        return scroll, form

    def chrome(self, holder, scale) -> int:
        """The px the row's *other* controls take: the box, the ↺ button and the readout."""
        total = 0
        for child in holder.pack_slaves():
            if child is scale:
                continue
            total += sum(_pad_values(child.pack_info().get("padx", 0)))
            total += child.winfo_reqwidth()
        return total

    def test_update_idletasks_returns_with_the_stores_redirected(self):
        """The regression guard: this method used to spin forever."""
        _scroll, _form = self.build()
        for _ in range(5):
            self.root.update_idletasks()    # never returned before the fix

    def test_the_scale_length_settles_and_does_not_ratchet(self):
        _scroll, form = self.build(width=900)
        scale = form.scales[self.KEY]
        lengths = []
        for _ in range(6):
            self.root.update_idletasks()
            lengths.append(int(scale.cget("length")))
        self.assertEqual(len(set(lengths)), 1,
                         f"the slider length must settle, not ratchet: {lengths}")

    def test_the_scale_fills_the_row_once_the_window_is_wider(self):
        scroll, form = self.build(width=900)
        scale = form.scales[self.KEY]
        holder = form.widgets[self.KEY]
        born = int(scale.cget("length"))
        root = self.root

        # a wider window gives the pane — and so the slider — more room
        root.geometry("1500x900")
        for _ in range(3):
            root.update()
            root.update_idletasks()
        # Read the row only once its grid has been laid out for the wider pane.  The pane's
        # canvas reports the new width one grid pass *before* Tk re-runs the row's grid, so a
        # measurement taken straight after the resize catches the row up to 5 px narrow: while
        # the slider — sized from the pane (widgets._slider_length) — keeps its new length, the
        # row it sits in is still the old width, and the trailing "→ value" readout is the child
        # the pack clips by exactly that 5 px.  `grid_bbox` forces the pending grid pass; it is
        # the same pass `_slider_room` relies on, so the row measured here is the row the slider
        # really lives in.  This is not a wider tolerance — once the row is laid out the fill is
        # exact (row == room − the holder's grid padx); the 5 px was a measurement one pass early.
        form.grid_bbox(0, 0)

        row = holder.winfo_width()
        width = scale.winfo_width()
        chrome = self.chrome(holder, scale)
        self.assertGreater(row, 0)
        self.assertGreater(width, born, "the scale must be wider than it was born")
        # roughly row_width - chrome: the scale gets the room the row has left
        self.assertAlmostEqual(width, row - chrome, delta=4)
        # and it really is the slider's drawn width, not just its frame
        self.assertGreaterEqual(width, 120, f"a {width} px slider does not fill its row")

    def test_the_scale_follows_a_resize_and_keeps_filling(self):
        _scroll, form = self.build(width=1500)
        scale = form.scales[self.KEY]
        holder = form.widgets[self.KEY]
        root = self.root
        root.update()
        root.update_idletasks()
        wide = scale.winfo_width()
        root.geometry("800x900")
        for _ in range(3):
            root.update()
            root.update_idletasks()
        narrow = scale.winfo_width()
        self.assertLess(narrow, wide, "a narrower pane must give the slider less room")
        self.assertAlmostEqual(narrow, holder.winfo_width() - self.chrome(holder, scale), delta=4)


if __name__ == "__main__":
    unittest.main()
