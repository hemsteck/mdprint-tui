"""An unset setting has to show what it will use.

An empty box means "the style decides", which is invisible: the same empty box is 18mm in one
style and 24mm in another.  Sliders already parked at the value in force and named it; this is the
same information for every other kind of row — an enum, a text box, a checkbox — and for fields
that feed no CSS variable at all, where the default is the spec's own.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tkinter as tk  # noqa: E402

from mdprint import geometry, presets  # noqa: E402
from mdprint.gui.widgets import FormGrid  # noqa: E402
from mdprint.styles import get_style  # noqa: E402
from mdprint.tui import fields as F  # noqa: E402


class SpecDefaultTest(unittest.TestCase):
    """The default a fresh job starts from, read from the spec rather than guessed."""

    def test_a_content_field_reports_its_default(self):
        self.assertEqual(F.spec_default("content.table_rules"), "style")

    def test_a_sheet_field_reports_its_default(self):
        self.assertEqual(F.spec_default("sheet.paper"), "A4")

    def test_a_virtual_row_has_no_single_default(self):
        # a view over two spec fields: answering one of them would be a lie
        self.assertEqual(F.spec_default("content.margin_mm"), "")
        self.assertEqual(F.spec_default("content.margins_explicit"), "")

    def test_a_top_level_job_attribute_is_not_a_spec_field(self):
        self.assertEqual(F.spec_default("output_dir"), "")
        self.assertEqual(F.spec_default("renderer"), "")

    def test_a_list_valued_default_says_nothing(self):
        self.assertEqual(F.spec_default("content.margins_mm"), "")

    def test_an_unknown_leaf_says_nothing(self):
        self.assertEqual(F.spec_default("content.no_such_setting"), "")


class EffectiveValuesTest(unittest.TestCase):
    def values(self, **content):
        job = presets.default_job()
        for key, value in content.items():
            setattr(job.content, key, value)
        style = get_style(None)
        return F.effective_values(job, style, geometry.resolve(job, style))

    def test_sliders_are_still_reported(self):
        values = self.values()
        self.assertIn("content.body_size_pt", values)
        self.assertTrue(values["content.body_size_pt"])

    def test_non_slider_fields_are_reported_too(self):
        values = self.values()
        non_slider = [key for key, value in values.items()
                      if F.FIELDS_BY_KEY[key].kind != "slider" and value]
        self.assertTrue(non_slider, "an unset enum or checkbox needs a value to show too")

    def test_a_field_with_no_variable_still_reports_the_spec_default(self):
        values = self.values()
        key = next((k for k, v in values.items()
                    if not F.FIELDS_BY_KEY[k].var and v), None)
        self.assertIsNotNone(key, "fields without a CSS variable have a spec default to show")
        self.assertEqual(values[key], F.spec_default(key))

    def test_a_virtual_row_refuses_a_spec_default_but_reports_its_variable(self):
        # `content.margin_mm` is a view over two spec fields, so `spec_default` will not name a
        # default for it — but its CSS variable resolves to a value in force, which is exactly what
        # an empty box needs to show.  The two answers are different on purpose.
        self.assertEqual(F.spec_default("content.margin_mm"), "")
        values = self.values()
        for key in F.VIRTUAL_KEYS:
            field = F.FIELDS_BY_KEY[key]
            if field.var:
                self.assertIn(key, values)
                self.assertGreater(len(values[key]), 0)

    def test_the_spec_default_is_what_the_spec_actually_says(self):
        # a guard against the descriptor trap: `getattr(cls, leaf)` on a __slots__ class returns
        # `<member 'paper' of 'SheetSpec' objects>`, which is not a default
        for key in ("sheet.paper", "sheet.orientation", "content.table_rules"):
            self.assertNotIn("member '", F.spec_default(key))
            self.assertTrue(F.spec_default(key))


class EffectiveNoteTest(unittest.TestCase):
    """The grey note on the row itself."""

    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.form = FormGrid(self.root, "Layout", presets.default_job())
        self.root.update_idletasks()

    def test_a_note_appears_for_an_unset_row_and_names_the_value(self):
        self.form.show_effective("content.columns", "2")
        label = self.form.effective_labels["content.columns"]
        self.assertEqual(label.cget("text"), "→ 2")
        self.assertEqual(label.winfo_manager(), "grid")

    def test_the_note_disappears_once_the_row_has_its_own_value(self):
        self.form.show_effective("content.columns", "2")
        self.form.show_effective("content.columns", "")
        self.assertEqual(self.form.effective_labels["content.columns"].winfo_manager(), "")

    def test_an_unset_row_gets_a_note_and_a_set_row_does_not(self):
        # picked by kind, not by name: a default job fills in some fields (columns is 2) and the
        # ones this is about are the empty, non-slider rows — an enum or a text box
        empty = [key for key, var in self.form.vars.items()
                 if not str(var.get() or "").strip()
                 and F.FIELDS_BY_KEY[key].kind in ("text", "enum")]
        self.assertGreaterEqual(len(empty), 2, "the form should have unset text/enum rows")
        unset, filled = empty[0], empty[1]
        self.form.vars[filled].set("a value of its own")
        self.form.set_effective({unset: "style", filled: "style"})
        self.form.update_idletasks()
        self.assertEqual(self.form.effective_labels[unset].winfo_manager(), "grid")
        self.assertNotIn(filled, self.form.effective_labels)

    def test_the_note_travels_with_its_row_when_the_filter_reorders(self):
        self.form.show_effective("content.columns", "2")
        shown, _total = self.form.filter_rows("columns")
        self.assertGreater(shown, 0)
        label = self.form.effective_labels["content.columns"]
        self.assertEqual(int(label.grid_info()["row"]),
                         int(self.form.labels["content.columns"].grid_info()["row"]),
                         "the note must sit on its row after the filter re-gridded everything")


if __name__ == "__main__":
    unittest.main()
