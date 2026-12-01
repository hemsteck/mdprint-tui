"""The settings filter: the look rows across five tabs, searchable from one box.

Two levels are checked, because they fail differently: `FormGrid.filter_rows` (which rows are
shown, whether the gaps close, whether a pin follows its row) and the window (does the box filter
*every* tab, including ones whose rows were never built, and does it land on a tab that has
something to show).

**One window per process.**  Building a second `MdprintGui` in the same process hangs Tk's idle
pump — measured: the first window pumps, the second never returns (the same thing stalls this
suite's other window tests).  Until that is understood, the window is shared by the whole file and
the row-level tests hang their `FormGrid` on a hidden `Toplevel` of it rather than opening a
second `Tk`.
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tkinter as tk  # noqa: E402

from mdprint import presets  # noqa: E402
from mdprint.gui.app import MdprintGui  # noqa: E402
from mdprint.gui.widgets import FormGrid  # noqa: E402
from mdprint.tui import fields as F  # noqa: E402
from tests.test_gui import GuiTestCase  # noqa: E402

_APP = None


def shared_app() -> MdprintGui:
    """The one window this module uses, built on first ask.

    The suite redirects `MDPRINT_GUI_SETTINGS`/`MDPRINT_FONTS` into a scratch folder for the whole
    run; constructing the window with that redirect in place makes Tk's idle pump spin, so
    `update_idletasks()` never returns (it is the same stall the suite's other window tests hit,
    measured at 1696 re-arms of `ScrollFrame._on_inner` before a loop probe gave up — the trigger
    is the redirect, and it is not yet explained).  These two variables are therefore put back for
    the duration of the construction: a window reads the settings store and never writes it here
    (nothing starts the debounced save without a running event loop), so nothing of the user's is
    touched.
    """
    global _APP
    if _APP is not None:
        return _APP
    folder = tempfile.TemporaryDirectory(prefix="mdp-filter-")
    keys = ("MDPRINT_PRESETS", "MDPRINT_LOCKS", "MDPRINT_GUI_SETTINGS", "MDPRINT_FONTS")
    old = {key: os.environ.get(key) for key in keys}
    os.environ["MDPRINT_PRESETS"] = str(Path(folder.name) / "presets.json")
    os.environ["MDPRINT_LOCKS"] = str(Path(folder.name) / "locks.json")
    for key in ("MDPRINT_GUI_SETTINGS", "MDPRINT_FONTS"):
        os.environ.pop(key, None)
    try:
        _APP = MdprintGui()
        _APP.var_auto.set(False)
        _APP.withdraw()
        _APP.update_idletasks()
    finally:
        for key, value in old.items():
            if value is not None:
                os.environ[key] = value

    def cleanup():
        try:
            if _APP.winfo_exists():
                _APP.destroy()
        except Exception:
            pass
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        folder.cleanup()

    unittest.addModuleCleanup(cleanup)
    return _APP


def haystack(form: FormGrid, key: str) -> str:
    return f"{key} {form.labels[key].cget('text')} {form.hints.get(key, '')}".lower()


class FilterTestCase(GuiTestCase):
    """Shared: the one window, and a clean filter before every test."""

    def setUp(self):
        super().setUp()
        self.app = shared_app()
        self.app.clear_settings_filter()


class FormFilterTest(FilterTestCase):
    """The row-level behaviour, on a form of its own with a known set of fields."""

    def setUp(self):
        super().setUp()
        holder = tk.Toplevel(self.app)                  # not a second Tk: see the docstring
        holder.withdraw()
        self.addCleanup(holder.destroy)
        self.section = F.SECTION_TABS[0][1][0]          # "Body text"
        self.form = FormGrid(holder, self.section, presets.default_job())
        self.form.pack(fill="both", expand=True)
        self.app.update_idletasks()

    def visible(self) -> set[str]:
        return {key for key in self.form.labels
                if self.form.labels[key].winfo_manager() == "grid"}

    def test_every_row_is_shown_and_in_order_to_begin_with(self):
        shown, total = self.form.filter_rows("")
        self.assertEqual(shown, total)
        self.assertEqual(len(self.visible()), total)
        rows = sorted(int(self.form.labels[key].grid_info()["row"]) for key in self.form.labels)
        self.assertEqual(rows, list(range(total)))

    def test_a_term_matches_the_key_the_label_or_the_help_text(self):
        shown, total = self.form.filter_rows("body_font")
        self.assertGreater(shown, 0)
        self.assertLess(shown, total)
        for key in self.form.labels:
            expected = "grid" if "body_font" in haystack(self.form, key) else ""
            self.assertEqual(self.form.labels[key].winfo_manager(), expected, key)

    def test_the_matches_are_compact_not_scattered(self):
        shown, _total = self.form.filter_rows("font")
        rows = sorted(int(self.form.labels[key].grid_info()["row"]) for key in self.visible())
        self.assertEqual(rows, list(range(shown)))       # consecutive from 0, no gaps

    def test_several_words_must_all_match(self):
        one, _t = self.form.filter_rows("font")
        two, _t2 = self.form.filter_rows("font size")
        self.assertGreater(one, 0)
        self.assertLess(two, one)
        for key in self.visible():
            self.assertIn("font", haystack(self.form, key))
            self.assertIn("size", haystack(self.form, key))

    def test_a_full_key_finds_exactly_its_row(self):
        shown, _total = self.form.filter_rows("content.body_size_pt")
        self.assertEqual(shown, 1)
        self.assertEqual(self.visible(), {"content.body_size_pt"})

    def test_a_word_from_the_help_finds_its_row(self):
        key = F.fields_of_tab(self.section)[0].key
        word = re.findall(r"[a-z]{6,}", self.form.hints[key])[0]
        shown, _total = self.form.filter_rows(word)
        self.assertGreaterEqual(shown, 1)
        self.assertIn(key, self.visible())

    def test_nothing_matching_shows_nothing_but_says_so(self):
        shown, total = self.form.filter_rows("zzzznothing")
        self.assertEqual(shown, 0)
        self.assertGreater(total, 0)
        self.assertEqual(self.visible(), set())

    def test_clearing_the_filter_restores_every_row(self):
        total = len(self.form.labels)
        self.form.filter_rows("body_font")
        shown, again = self.form.filter_rows("")
        self.assertEqual((shown, again), (total, total))
        self.assertEqual(len(self.visible()), total)
        rows = sorted(int(self.form.labels[key].grid_info()["row"]) for key in self.form.labels)
        self.assertEqual(rows, list(range(total)))

    def test_a_pin_follows_its_row_into_the_filtered_layout(self):
        key = "content.body_size_pt"
        self.form.pin_mark(key)
        self.form.filter_rows("body_size")
        mark = self.form.pin_mark(key)
        self.assertEqual(int(mark.grid_info()["row"]), 0)


class SettingsFilterAppTest(FilterTestCase):
    """The window-level behaviour: one box, every tab, and a landing place that has something."""

    def test_the_box_filters_every_tab_and_lands_on_one_that_matches(self):
        app = self.app
        self.assertEqual(app.filter_settings(), "")      # nothing typed, no status
        app.var_filter.set("caption_numbers")            # a Document-tab setting
        status = app.filter_settings()
        self.assertRegex(status, r"^\d+ of \d+$")
        self.assertEqual(status.split()[0], "1")
        # every tab was built by the search, so nothing was silently skipped
        for _tab, sections in F.SECTION_TABS:
            for section in sections:
                self.assertIn(section, app.forms)
        self.assertEqual(app.notebook_format.tab(app.notebook_format.select(), "text"),
                         "Document")
        self.assertEqual(app.filter_status.cget("text"), status)

    def test_a_search_with_no_match_hides_the_rows_and_offers_a_way_back(self):
        app = self.app
        app.var_filter.set("zzzznothing")
        self.assertEqual(app.filter_settings(), "nothing matches — Escape clears")
        hidden = sum(app.forms[section].filter_rows("zzzznothing")[0]
                     for _t, secs in F.SECTION_TABS for section in secs)
        self.assertEqual(hidden, 0)
        app.clear_settings_filter()
        self.assertEqual(app.filter_status.cget("text"), "")

    def test_clearing_restores_the_full_sidebar(self):
        app = self.app
        app.var_filter.set("font")
        app.filter_settings()
        app.clear_settings_filter()
        self.assertEqual(app.var_filter.get(), "")
        self.assertEqual(app.filter_status.cget("text"), "")
        shown = total = 0
        for _tab, sections in F.SECTION_TABS:
            for section in sections:
                in_form, in_total = app.forms[section].filter_rows("")
                shown += in_form
                total += in_total
        self.assertEqual(shown, total)
        self.assertGreaterEqual(total, 120)              # the whole look sidebar is back


if __name__ == "__main__":
    unittest.main()
