"""The look sidebar shows a whole slider row at the size the window is exercised at.

`test_settings.SliderWidgetTest.test_every_slider_row_is_fully_visible_in_the_sidebar` *skips*
when the sidebar is too narrow, so a pane that quietly collapses to the 60 px scale floor can
slip through unnoticed.  This is the guard that must not skip: it pins the window size and
asserts that every slider row in the look sidebar is mapped, wide enough to aim at, and inside
the pane — so the split cannot regress to the weight-vs-request trap again (see the pane-width
notes in `mdprint/gui/layout.py`).
"""
from __future__ import annotations

import unittest

from mdprint.tui import fields as F
from tests.test_gui import GuiTestCase

#: The window size the GUI is exercised at; the split must hold here.  Asserted explicitly,
#: because the whole test is about the geometry that size produces.
DEFAULT_SIZE = (1600, 950)

#: A scale narrower than this is not a control — the test's own floor.
MIN_SCALE_W = 120

#: Below this the sidebar cannot hold a slider row at all; the sibling test skips here, this
#: one must fail, which is the point of a guard.
MIN_SIDEBAR_W = 280


class PaneWidthTest(GuiTestCase):
    def test_a_slider_row_fits_the_look_sidebar_at_the_default_size(self):
        width, height = DEFAULT_SIZE
        app = self.make_app()
        app.state("normal")             # geometry() is ignored while the window is zoomed
        app.geometry(f"{width}x{height}")
        app.deiconify()
        app.update()
        app.update_idletasks()
        self.assertEqual((app.winfo_width(), app.winfo_height()), DEFAULT_SIZE,
                         "the window is not the default size the split is asserted at")

        # the look pane must be wide enough for a row — never the state that made the sibling
        # test skip instead of fail
        pane = app.sidebar_box
        self.assertGreaterEqual(pane.winfo_width(), MIN_SIDEBAR_W,
                                f"the look sidebar is {pane.winfo_width()} px wide")

        left, right = pane.winfo_rootx(), pane.winfo_rootx() + pane.winfo_width()
        seen = 0
        # the look settings live in lazily built tabs: select each before measuring it
        for tab_name, sections in F.SECTION_TABS:
            app.notebook_format.select(app.sidebars[tab_name])
            app.update()
            for section in sections:
                form = app.forms[section]
                for key, scale in form.scales.items():
                    with self.subTest(key=key, section=section):
                        reset = form.resets[key]
                        self.assertTrue(scale.winfo_ismapped(), f"{key}: no slider on screen")
                        self.assertTrue(reset.winfo_ismapped(), f"{key}: the ↺ button is clipped")
                        self.assertGreaterEqual(scale.winfo_width(), MIN_SCALE_W,
                                                f"{key}: a {scale.winfo_width()} px slider")
                        self.assertGreaterEqual(scale.winfo_rootx(), left, key)
                        self.assertLessEqual(reset.winfo_rootx() + reset.winfo_width(), right,
                                             f"{key}: the row runs past the look pane")
                    seen += 1
        self.assertGreaterEqual(seen, 25, "the sliders should span every element block")


if __name__ == "__main__":
    unittest.main()
