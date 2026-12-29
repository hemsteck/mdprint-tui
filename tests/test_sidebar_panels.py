"""Layout + Design right sidebars: registry, split search/focus and workspace state."""
from __future__ import annotations

import importlib.util
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


class SidebarRegistryTest(unittest.TestCase):
    def test_registry_splits_tabs_into_layout_and_design(self):
        from mdprint.qt_gui.sidebar_panels import (
            SIDEBAR_PANELS,
            SIDEBAR_TABS,
            panel_for_tab,
            tab_spec,
        )
        self.assertEqual([p[0] for p in SIDEBAR_PANELS],
                         ["layout", "design", "vivliostyle"])
        layout = next(p for p in SIDEBAR_PANELS if p[0] == "layout")
        design = next(p for p in SIDEBAR_PANELS if p[0] == "design")
        engine = next(p for p in SIDEBAR_PANELS if p[0] == "vivliostyle")
        self.assertEqual(layout[2], ("Imposition", "Output"))
        self.assertEqual(design[2], ("Type", "Page", "Blocks", "Style", "Document"))
        self.assertEqual(engine[2], ("Vivliostyle",))
        self.assertEqual(layout[3], "output")
        self.assertEqual(design[3], "format")
        self.assertEqual(engine[3], "")
        self.assertEqual(panel_for_tab("Type")[0], "design")
        self.assertEqual(panel_for_tab("Output")[0], "layout")
        self.assertEqual(panel_for_tab("Vivliostyle")[0], "vivliostyle")
        self.assertIsNone(panel_for_tab("Missing"))
        self.assertEqual(tuple(t[0] for t in SIDEBAR_TABS),
                         ("Imposition", "Output", "Type", "Page", "Blocks", "Style",
                          "Document", "Vivliostyle"))
        self.assertEqual(tab_spec("Type")[1], ("format",))


@unittest.skipUnless(have_qt(), "install mdprint[qt] for sidebar tests")
class SidebarPanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-sidebar-tests"])

    def test_panel_rows_search_sync_and_preset_bar_ownership(self):
        from mdprint import presets
        from mdprint.qt_gui.settings import SettingsPanel
        from mdprint.qt_gui.theme import apply_theme
        apply_theme(self.app, "light", "compact")
        panel = SettingsPanel(presets.default_job())
        self.addCleanup(panel.deleteLater)
        self.assertEqual([panel.layout_tabs.tabText(i) for i in range(panel.layout_tabs.count())],
                         ["Imposition", "Output"])
        self.assertEqual([panel.design_tabs.tabText(i) for i in range(panel.design_tabs.count())],
                         ["Type", "Page", "Blocks", "Style", "Document"])
        self.assertEqual(list(panel.layout_sidebar.preset_bars), ["output"])
        self.assertEqual(list(panel.design_sidebar.preset_bars), ["format"])
        self.assertEqual(list(panel.vivliostyle_sidebar.preset_bars), [])
        self.assertEqual(list(panel.pickers), ["output", "format"])
        # Compatibility facade still exposes all sidebar tabs in registry order.
        self.assertEqual(panel.tabs.count(), 8)
        self.assertEqual(panel.tabs.tabText(2), "Type")
        self.assertEqual(panel.tabs.tabText(7), "Vivliostyle")
        self.assertEqual([panel.vivliostyle_tabs.tabText(i)
                          for i in range(panel.vivliostyle_tabs.count())], ["Vivliostyle"])
        # Search from Design synchronises Layout, Design and Vivliostyle.
        panel.design_sidebar.search.setText("heading")
        self.assertEqual(panel.search.text(), "heading")
        self.assertEqual(panel.vivliostyle_sidebar.search.text(), "heading")
        labels = [panel.design_tabs.tabText(i) for i in range(panel.design_tabs.count())]
        self.assertIn("(", next(label for label in labels if label.startswith("Type")))
        panel.design_sidebar.search.clear()
        self.assertEqual(panel.search.text(), "")
        self.assertEqual(panel.vivliostyle_sidebar.search.text(), "")
        self.assertEqual(panel.design_tabs.tabText(0), "Type")
        # Search from Layout synchronises Design and the Vivliostyle panel.
        panel.search.setText("paper")
        self.assertEqual(panel.design_sidebar.search.text(), "paper")
        self.assertEqual(panel.vivliostyle_sidebar.search.text(), "paper")
        self.assertIn("(", panel.layout_tabs.tabText(0))
        panel.search.clear()
        # Engine-only fields live in the Vivliostyle panel, not Design/Layout.
        from mdprint.qt_gui.sidebar_panels import ENGINE_ONLY_KEYS
        for key in ENGINE_ONLY_KEYS:
            self.assertIs(panel._row_view[key], panel.vivliostyle_sidebar, key)
        # Rows live in the expected sidebar and keep their shared editor access.
        self.assertIs(panel._row_view["sheet.paper"], panel.layout_sidebar)
        self.assertIs(panel._row_view["content.body_size_pt"], panel.design_sidebar)
        self.assertIs(panel._row_view["mode"], panel.layout_sidebar)
        # Table width/span controls remain in Tables (Design).
        for key in ("content.table_span", "content.span_wide_tables",
                    "content.span_min_table_cols", "content.table_wrap"):
            self.assertIs(panel._row_view[key], panel.design_sidebar, key)


@unittest.skipUnless(have_qt(), "install mdprint[qt] for sidebar window tests")
class SidebarWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-sidebar-window-tests"])

    def setUp(self):
        from PySide6.QtCore import QSettings
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        prefs_file = self.root / "qt-prefs.ini"

        class LocalSettings:
            Format = QSettings.Format
            Scope = QSettings.Scope

            @staticmethod
            def defaultFormat():
                return QSettings.defaultFormat()

            def __new__(cls, *_args, **_kwargs):
                return QSettings(str(prefs_file), QSettings.Format.IniFormat)

        self.settings_patch = patch("mdprint.qt_gui.window.QSettings", new=LocalSettings)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)
        self.env = patch.dict(os.environ, {
            "MDPRINT_PRESETS": str(self.root / "presets.json"),
            "MDPRINT_LOCKS": str(self.root / "locks.json"),
            "MDPRINT_ACTIVITY": str(self.root / "activity.jsonl"),
            "MDPRINT_PREFS": str(self.root / "prefs.json"),
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def _window(self):
        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow
        window = MainWindow(presets.default_job())
        window.resize(1500, 900)
        window.show()
        self.app.processEvents()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_two_right_docks_and_view_toggles(self):
        from mdprint.qt_gui.density import metrics
        from mdprint.qt_gui.theme import apply_theme
        apply_theme(self.app, "light", "compact")
        window = self._window()
        self.assertEqual(window.settings_dock.windowTitle(), "Layout")
        self.assertEqual(window.design_dock.windowTitle(), "Design")
        self.assertEqual(window.vivliostyle_dock.windowTitle(), "Vivliostyle")
        self.assertEqual(window.vivliostyle_dock.objectName(), "vivliostyle_dock")
        self.assertIn("design", window.workspace_docks)
        self.assertIn("vivliostyle", window.workspace_docks)
        self.assertTrue(window.settings_dock.isVisible())
        self.assertTrue(window.design_dock.isVisible())
        self.assertTrue(window.vivliostyle_dock.isVisible())
        self.assertTrue(window.show_settings.isChecked())
        self.assertTrue(window.show_design.isChecked())
        self.assertTrue(window.show_vivliostyle.isChecked())
        from PySide6.QtCore import Qt
        self.assertEqual(window.dockWidgetArea(window.style_dock),
                         Qt.DockWidgetArea.BottomDockWidgetArea)
        self.assertEqual(window.dockWidgetArea(window.vivliostyle_dock),
                         Qt.DockWidgetArea.BottomDockWidgetArea)
        window.show_vivliostyle.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.vivliostyle_dock.isHidden())
        window.show_vivliostyle.setChecked(True)
        self.app.processEvents()
        self.assertTrue(window.vivliostyle_dock.isVisible())
        self.assertEqual([button.text() for button in window.vivliostyle_dock.buttons()],
                         ["Block layout…", "Compare table flow…", "Inspect text flow…",
                          "Renderer support…"])
        window.show_design.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.design_dock.isHidden())
        window.show_settings.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.settings_dock.isHidden())
        window.show_design.setChecked(True)
        window.show_settings.setChecked(True)
        self.app.processEvents()
        self.assertTrue(window.design_dock.isVisible())
        self.assertTrue(window.settings_dock.isVisible())
        self.assertEqual(window.settings.rows["content.body_size_pt"].pin.width(),
                         metrics("compact").pin_size)

    def test_search_focus_routes_to_owner_dock_and_tab(self):
        window = self._window()
        window.show_design.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.design_dock.isHidden())
        window.settings.focus_field("content.body_size_pt")
        self.app.processEvents()
        self.assertFalse(window.design_dock.isHidden())
        self.assertEqual(window.settings.design_tabs.currentIndex(), 0)
        self.assertEqual(window.settings.design_tabs.tabText(0), "Type")
        window.show_settings.setChecked(False)
        self.app.processEvents()
        window.settings.focus_field("sheet.paper")
        self.app.processEvents()
        self.assertFalse(window.settings_dock.isHidden())
        self.assertEqual(window.settings.layout_tabs.currentIndex(), 0)
        self.assertEqual(window.settings.layout_tabs.tabText(0), "Imposition")
        # Engine fields route to the bottom Vivliostyle panel and show it when hidden.
        window.show_vivliostyle.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.vivliostyle_dock.isHidden())
        window.settings.focus_field("content.wide_table_flow")
        self.app.processEvents()
        self.assertFalse(window.vivliostyle_dock.isHidden())
        self.assertEqual(window.settings.vivliostyle_tabs.currentIndex(), 0)
        self.assertEqual(window.settings.vivliostyle_tabs.tabText(0), "Vivliostyle")
        self.assertIs(window.settings._row_view["content.wide_table_flow"],
                      window.vivliostyle_sidebar)

    def test_design_dock_visibility_persists_in_workspace_layout_and_autosave(self):
        from mdprint.qt_gui import workspace_layouts as ui
        window = self._window()
        window.show_design.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.design_dock.isHidden())
        self.assertEqual(ui.save_current(window, "NoDesign"), "NoDesign")
        window.show_design.setChecked(True)
        self.app.processEvents()
        self.assertTrue(window.design_dock.isVisible())
        state = ui.restore(window, "NoDesign")
        self.app.processEvents()
        self.assertFalse(state["design_visible"])
        self.assertTrue(state["vivliostyle_visible"])
        self.assertTrue(window.design_dock.isHidden())
        window.show_design.setChecked(True)
        self.app.processEvents()
        window.show_design.setChecked(False)
        self.app.processEvents()
        window._autosave_workspace()
        window.show_design.setChecked(True)
        self.app.processEvents()
        self.assertTrue(window.design_dock.isVisible())
        info = ui.restore_autosave(window)
        self.app.processEvents()
        self.assertIsNotNone(info)
        self.assertFalse(info["state"]["design_visible"])
        self.assertTrue(window.design_dock.isHidden())

    def test_vivliostyle_panel_visibility_persists_and_focus_shows_it(self):
        from mdprint.qt_gui import workspace_layouts as ui
        window = self._window()
        self.assertEqual(window.vivliostyle_dock.windowTitle(), "Vivliostyle")
        window.show_vivliostyle.setChecked(False)
        self.app.processEvents()
        self.assertTrue(window.vivliostyle_dock.isHidden())
        self.assertEqual(ui.save_current(window, "NoViv"), "NoViv")
        window.show_vivliostyle.setChecked(True)
        self.app.processEvents()
        state = ui.restore(window, "NoViv")
        self.app.processEvents()
        self.assertFalse(state["vivliostyle_visible"])
        self.assertTrue(window.vivliostyle_dock.isHidden())
        # Focusing an engine field reopens the panel and selects its page.
        window.settings.focus_field("renderer")
        self.app.processEvents()
        self.assertFalse(window.vivliostyle_dock.isHidden())
        self.assertEqual(window.settings.vivliostyle_tabs.currentIndex(), 0)
        # Autosave records a hidden Vivliostyle panel too.
        window.show_vivliostyle.setChecked(False)
        self.app.processEvents()
        window._autosave_workspace()
        window.show_vivliostyle.setChecked(True)
        self.app.processEvents()
        info = ui.restore_autosave(window)
        self.app.processEvents()
        self.assertIsNotNone(info)
        self.assertFalse(info["state"]["vivliostyle_visible"])
        self.assertTrue(window.vivliostyle_dock.isHidden())


if __name__ == "__main__":
    unittest.main()
