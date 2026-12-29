"""Workspace features: compact mode, movable/tabbable docks and autosave recovery."""
from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(have_qt(), "install mdprint[qt] for workspace feature tests")
class WorkspaceAutosaveUnitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-workspace-feature-tests"])

    def _window(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel, QListWidget, QMainWindow, QSplitter, QTabWidget
        window = QMainWindow()
        window.resize(900, 600)
        window.panels = QSplitter(Qt.Orientation.Horizontal)
        window.panels.addWidget(QLabel("documents"))
        window.panels.addWidget(QLabel("settings"))
        window.setCentralWidget(window.panels)
        window.preview = QTabWidget()
        window.preview.addTab(QLabel("Sheet"), "Sheet PDF")
        window.preview.addTab(QLabel("Reader"), "Reading PDF")
        window.items = QListWidget()
        window.items.addItem("a.md")
        window.items.addItem("b.md")
        window.items.setCurrentRow(1)
        window.job = SimpleNamespace(inputs=["a.md", "b.md"])
        return window

    def test_autosave_roundtrip_files_row_tab_and_crash_flag(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui import workspace_layouts as ui
        with tempfile.TemporaryDirectory() as tmp:
            prefs = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            window = self._window()
            self.addCleanup(window.deleteLater)
            window.preview.setCurrentIndex(1)
            self.assertTrue(ui.save_autosave(window, prefs, clean=False))
            restored_window = self._window()
            self.addCleanup(restored_window.deleteLater)
            restored_window.preview.setCurrentIndex(0)
            restored_window.items.setCurrentRow(0)
            info = ui.restore_autosave(restored_window, prefs)
            self.assertIsNotNone(info)
            self.assertTrue(info["crashed"])
            self.assertEqual(info["files"], ["a.md", "b.md"])
            self.assertEqual(info["row"], 1)
            self.assertEqual(restored_window.preview.currentIndex(), 1)
            self.assertEqual(restored_window.items.currentRow(), 1)
            ui.save_autosave(window, prefs, clean=True)
            second = ui.restore_autosave(restored_window, prefs)
            self.assertFalse(second["crashed"])
            self.assertTrue(second["clean"])

    def test_restore_autosave_files_skips_missing_paths(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui import workspace_layouts as ui
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keep = root / "keep.md"
            keep.write_text("# Keep\n", encoding="utf-8")
            prefs = QSettings(str(root / "prefs.ini"), QSettings.Format.IniFormat)
            window = self._window()
            self.addCleanup(window.deleteLater)
            window.job = SimpleNamespace(inputs=[str(keep), str(root / "gone.md")])
            ui.save_autosave(window, prefs)
            target = self._window()
            self.addCleanup(target.deleteLater)
            target.job = SimpleNamespace(inputs=[])
            calls = []
            target._sync_inputs = lambda row=0: calls.append(row)
            info = ui.restore_autosave(target, prefs)
            paths = ui.restore_autosave_files(target, info)
            self.assertEqual(paths, [str(keep)])
            self.assertEqual(target.job.inputs, [str(keep)])
            self.assertEqual(calls, [1])
            ui.clear_autosave(prefs)
            self.assertIsNone(ui.restore_autosave(target, prefs))

    def test_compact_layout_narrows_sidebar_labels_without_docks(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel, QMainWindow, QPushButton, QSplitter

        from mdprint.qt_gui.responsive_layout import apply_compact
        window = QMainWindow()
        self.addCleanup(window.deleteLater)
        window.resize(1200, 700)
        window.panels = QSplitter(Qt.Orientation.Horizontal)
        window.documents_panel = QLabel("Documents")
        window.settings = QLabel("Settings")
        window.log = QLabel("Log")
        window.panels.addWidget(window.documents_panel)
        window.panels.addWidget(QLabel("Center"))
        window.panels.addWidget(window.settings)
        window.setCentralWidget(window.panels)
        window.show()
        button = QPushButton("Add Markdown…")
        window._compact_buttons = [(button, "Add Markdown…", "Add +")]
        self.assertTrue(apply_compact(window, True))
        self.assertEqual(button.text(), "Add +")
        self.assertEqual(window.documents_panel.maximumWidth(), 190)
        self.assertEqual(window.settings.maximumWidth(), 320)
        self.assertLess(window.panels.sizes()[0], 200)
        self.assertFalse(apply_compact(window, False))
        self.assertEqual(button.text(), "Add Markdown…")
        self.assertGreater(window.documents_panel.maximumWidth(), 190)


@unittest.skipUnless(have_qt(), "install mdprint[qt] for workspace feature tests")
class WorkspaceFullWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-workspace-window-tests"])

    def setUp(self):
        from PySide6.QtCore import QSettings
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root, ignore_errors=True))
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
        window.resize(1400, 900)
        window.show()
        self.app.processEvents()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_docks_can_move_bottom_tabify_and_toggle_from_view_menu(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDockWidget
        window = self._window()
        docks = window.workspace_docks
        self.assertEqual(set(docks), {"documents", "proof", "settings", "design",
                                      "vivliostyle", "console"})
        self.assertTrue(all(isinstance(dock, QDockWidget) for dock in docks.values()))
        options = window.dockOptions()
        self.assertTrue(options & window.DockOption.AllowTabbedDocks)
        self.assertTrue(options & window.DockOption.AllowNestedDocks)
        self.assertTrue(options & window.DockOption.AnimatedDocks)
        self.assertTrue(docks["documents"].isVisible())
        self.assertTrue(docks["proof"].isVisible())
        window.show_console.setChecked(True)
        self.app.processEvents()
        self.assertTrue(docks["console"].isVisible())
        window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, docks["settings"])
        self.assertEqual(window.dockWidgetArea(docks["settings"]),
                         Qt.DockWidgetArea.BottomDockWidgetArea)
        window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, docks["proof"])
        window.tabifyDockWidget(docks["documents"], docks["proof"])
        self.app.processEvents()
        self.assertIn(docks["proof"], window.tabifiedDockWidgets(docks["documents"]))

    def test_compact_action_shortens_labels_narrows_docks_and_persists(self):
        window = self._window()
        window.compact_action.setChecked(True)
        self.app.processEvents()
        self.assertTrue(window.compact_mode)
        labels = [button.text() for button, _, _ in window._compact_buttons]
        self.assertIn("Add +", labels)
        self.assertIn("Output", labels)
        self.assertEqual(window.documents_panel.maximumWidth(), 190)
        self.assertEqual(window.settings.maximumWidth(), 320)
        self.assertTrue(bool(window.preferences.value("compact_layout", False, type=bool)))
        window.compact_action.setChecked(False)
        self.app.processEvents()
        self.assertFalse(window.compact_mode)
        self.assertGreater(window.documents_panel.maximumWidth(), 190)
        self.assertIn("Add Markdown…",
                      [button.text() for button, _, _ in window._compact_buttons])

    def test_autosave_restores_open_files_tab_and_clean_shutdown_flag(self):
        window = self._window()
        source = self.root / "recover.md"
        source.write_text("# Recovered\n\nText.\n", encoding="utf-8")
        window.add_paths([str(source)])
        self.app.processEvents()
        window.preview.setCurrentWidget(window.reader)
        self.app.processEvents()
        window._autosave_workspace()
        prefs = window.preferences
        self.assertTrue(prefs.value("workspace_autosave/state"))
        self.assertFalse(bool(prefs.value("workspace_autosave/clean", True, type=bool)))
        second = self._window()
        self.assertEqual(len(second.job.inputs), 1)
        self.assertEqual(Path(second.job.inputs[0]).resolve(), source.resolve())
        self.assertEqual(second.preview.tabText(second.preview.currentIndex()), "Reading PDF")
        window.close()
        self.assertTrue(bool(prefs.value("workspace_autosave/clean", False, type=bool)))


if __name__ == "__main__":
    unittest.main()
