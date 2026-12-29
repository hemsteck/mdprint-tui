"""Vivliostyle bottom panel: engine-only fields, actions and renderer notes."""
from __future__ import annotations

import importlib.util
import unittest


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


class EngineFieldSetTest(unittest.TestCase):
    def test_engine_only_field_set_is_canonical(self):
        from mdprint.qt_gui.sidebar_panels import ENGINE_ONLY_KEYS
        self.assertEqual(ENGINE_ONLY_KEYS, (
            "renderer",
            "content.wide_table_flow",
            "content.table_page_floats",
            "content.column_rule",
        ))

    def test_engine_fields_have_registry_rows_and_renderer_notes(self):
        from mdprint import fields
        from mdprint.qt_gui.sidebar_panels import ENGINE_ONLY_KEYS
        self.assertEqual(ENGINE_ONLY_KEYS, (
            "renderer",
            "content.wide_table_flow",
            "content.table_page_floats",
            "content.column_rule",
        ))
        by_key = fields.FIELDS_BY_KEY
        for key in ENGINE_ONLY_KEYS:
            self.assertIn(key, by_key)
        # Table width/span controls stay in the shared table settings, not engine-only.
        for key in ("content.table_span", "content.span_wide_tables",
                    "content.span_min_table_cols", "content.table_wrap",
                    "content.table_layout"):
            self.assertNotIn(key, ENGINE_ONLY_KEYS)

    def test_table_span_controls_carry_vivliostyle_renderer_notes(self):
        from mdprint.setting_info import renderer_note
        for key in ("content.table_span", "content.span_wide_tables",
                    "content.span_min_table_cols", "content.table_wrap"):
            note = renderer_note("chromium", key)
            self.assertIn("Vivliostyle", note, key)
            self.assertIn("planner", note, key)
            self.assertIn("Vivliostyle panel", note, key)
            self.assertIn("Vivliostyle", renderer_note("vivliostyle", key), key)


@unittest.skipUnless(have_qt(), "install mdprint[qt] for Vivliostyle panel tests")
class VivliostylePanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["mdprint-viv-tests"])

    def test_buttons_invoke_the_window_actions(self):
        from PySide6.QtWidgets import QWidget

        from mdprint.qt_gui.vivliostyle_panel import VivliostylePanel

        class Host:
            def __init__(self):
                self.calls = []

            def edit_block_layout(self):
                self.calls.append("block")

            def compare_table_flow(self):
                self.calls.append("compare")

            def show_text_flow(self):
                self.calls.append("flow")

            def show_capabilities(self):
                self.calls.append("capabilities")

        host = Host()
        panel = VivliostylePanel(QWidget(), host)
        self.addCleanup(panel.deleteLater)
        self.assertEqual(panel.objectName(), "vivliostyle_dock")
        self.assertEqual(panel.windowTitle(), "Vivliostyle")
        for button in panel.buttons():
            self.assertTrue(button.isEnabled(), button.text())
            self.assertTrue(button.accessibleName())
            self.assertTrue(button.toolTip())
        for button in panel.buttons():
            button.click()
        self.assertEqual(host.calls, ["block", "compare", "flow", "capabilities"])

    def test_buttons_disable_when_host_lacks_actions(self):
        from PySide6.QtWidgets import QWidget

        from mdprint.qt_gui.vivliostyle_panel import VivliostylePanel
        panel = VivliostylePanel(QWidget(), object())
        self.addCleanup(panel.deleteLater)
        self.assertFalse(any(button.isEnabled() for button in panel.buttons()))


if __name__ == "__main__":
    unittest.main()
