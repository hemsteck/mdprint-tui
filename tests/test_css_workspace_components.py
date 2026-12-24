"""Shared colour/unit validation and reusable M11 CSS editor components."""
import unittest

from PySide6.QtWidgets import QApplication

from mdprint import colour
from mdprint.qt_gui.css_components import (
    EffectiveVariablesView,
    InlineCssEditor,
    ModuleCssEditor,
    VariableGrid,
)
from mdprint.qt_gui.css_inspection import (
    VariableInfo,
    inspect_variables,
    normalise_variable_value,
    validate_variable_value,
    variable_label,
)
from mdprint.qt_gui.css_workspace import CssWorkspace
from mdprint.spec import Job


class ColourParsingTest(unittest.TestCase):
    def test_hex_rgb_hsl_and_names_share_one_route(self):
        self.assertEqual(colour.normalise_colour("#ABC"), "#aabbcc")
        self.assertEqual(colour.normalise_colour("abc"), "#aabbcc")
        self.assertEqual(colour.normalise_colour("rgb(31, 58, 95)"), "#1f3a5f")
        self.assertEqual(colour.normalise_colour("rgba(31 58 95 / 50%)"), "#1f3a5f")
        self.assertEqual(colour.normalise_colour("hsl(210, 51%, 25%)"), "#1f4060")
        self.assertEqual(colour.normalise_colour("teal"), "#008080")
        self.assertEqual(colour.normalise_colour("not-a-colour"), "")

    def test_validation_message_is_inline_and_helpful(self):
        self.assertIsNone(colour.validate_colour(""))
        self.assertIsNone(colour.validate_colour("hsl(210 51% 25%)"))
        self.assertIn("Colour:", colour.validate_colour("bogus"))
        self.assertTrue(colour.is_dark("navy"))
        self.assertFalse(colour.is_dark("ivory"))
        self.assertAlmostEqual(colour.contrast_ratio("black", "white"), 21.0, places=2)


class VariableValidationTest(unittest.TestCase):
    def test_colour_values_are_validated_and_normalised(self):
        self.assertIsNotNone(validate_variable_value("--mdp-accent", "chartreuse"))
        self.assertIsNone(validate_variable_value("--mdp-accent", "teal"))
        self.assertEqual(normalise_variable_value("--mdp-accent", "teal"), "#008080")
        self.assertEqual(variable_label("--mdp-accent"), "Accent")

    def test_units_follow_the_unit_table(self):
        self.assertIsNone(validate_variable_value("--mdp-body-size", "9.5pt"))
        self.assertIsNotNone(validate_variable_value("--mdp-body-size", "9.5 zz"))
        self.assertIsNone(validate_variable_value("--mdp-para-gap", "3mm"))
        self.assertIsNone(validate_variable_value("--mdp-columns", "3"))
        self.assertIsNotNone(validate_variable_value("--mdp-columns", "2.5"))
        self.assertTrue(validate_variable_value("--mdp-body-size", "huge"))
        self.assertTrue(validate_variable_value("--mdp-columns", "many"))


class ComponentReuseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_variable_grid_round_trips_values(self):
        grid = VariableGrid({"ink": "#111111"})
        grid.add("accent", "#008080")
        self.assertEqual(grid.values(), {"ink": "#111111", "accent": "#008080"})
        grid.remove_selected()
        self.assertIn("ink", grid.values())

    def test_inline_editor_emits_changes_and_diagnostics(self):
        editor = InlineCssEditor("p { color: red }")
        seen = []
        editor.changed.connect(lambda: seen.append(True))
        editor.append_rule("td { padding: 1mm }")
        self.assertIn("td", editor.text())
        self.assertTrue(seen)

    def test_module_editor_keeps_scopes(self):
        editor = ModuleCssEditor({"tables": "td { padding: 1mm }"})
        self.assertEqual(editor.values(), {"tables": "td { padding: 1mm }"})
        editor.module_scope.setCurrentIndex(0)
        editor.module_text.setPlainText("th { color: navy }")
        self.assertEqual(editor.values()["tables"], "th { color: navy }")

    def test_effective_variables_view_uses_registry_metadata(self):
        view = EffectiveVariablesView()
        view.populate([
            VariableInfo("--mdp-accent", "#1f3a5f", "Job settings", False, "Accent", "content.accent_color", "colour"),
            VariableInfo("--mdp-para-gap", "3mm", "Style", False, "", "", "mm"),
        ])
        self.assertEqual(view.effective.rowCount(), 2)
        self.assertEqual(view._row_for("--mdp-accent") >= 0, True)
        self.assertEqual(view.selected_variable(), "")
        row = view._row_for("--mdp-accent")
        self.assertEqual(view.effective.item(row, 1).text(), "Accent")
        self.assertEqual(view.effective.item(view._row_for("--mdp-para-gap"), 1).text(), "Paragraph spacing (mm)")
        view.search.setText("accent")
        view.filter_rows()
        self.assertFalse(view.effective.isRowHidden(row))
        self.assertTrue(view.effective.isRowHidden(view._row_for("--mdp-para-gap")))


class WorkspaceComponentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_workspace_is_composed_from_reusable_widgets(self):
        workspace = CssWorkspace(None, Job())
        self.assertIsInstance(workspace.variables, EffectiveVariablesView)
        self.assertIsInstance(workspace.inline_editor, InlineCssEditor)
        self.assertIsInstance(workspace.module_editor, ModuleCssEditor)
        self.assertIsInstance(workspace.content, VariableGrid)
        self.assertIs(workspace.inline, workspace.inline_editor.editor)
        self.assertIs(workspace.effective, workspace.variables.effective)
        self.assertGreater(workspace.effective.rowCount(), 0)
        self.assertEqual(workspace.draft().css.variables, {})

    def test_workbench_editor_validates_override_inline(self):
        from mdprint.qt_gui.css_workbench import CssWorkbenchPanel
        panel = CssWorkbenchPanel()
        panel.sync(Job())
        panel.current_var = "--mdp-accent"
        panel.table.selectRow(panel._row_for("--mdp-accent"))
        panel._populate_editor()
        sent = []
        panel.field_changed.connect(lambda key, value: sent.append((key, value)))
        panel.override_edit.setText("chartreuse")
        panel.apply_override()
        self.assertEqual(sent, [])
        self.assertTrue(panel.validation.text())
        self.assertFalse(panel.apply_button.isEnabled())
        panel.override_edit.setText("teal")
        panel.apply_override()
        self.assertEqual(sent, [("css.var.mdp-accent", "#008080")])
        self.assertFalse(panel.validation.text())
        self.assertEqual(panel.override_edit.text(), "#008080")
        self.assertTrue(inspect_variables)


if __name__ == "__main__":
    unittest.main()
