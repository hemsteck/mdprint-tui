"""Named workspace layouts: portable encoding, QSettings store and Qt restore/dialog."""
from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import workspace_layouts as core


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


class WorkspaceCoreTest(unittest.TestCase):
    def test_names_validate(self):
        self.assertEqual(core.clean_name("  Review  "), "Review")
        for bad in ("", "   ", "a/b", "a:b", "x" * 61, ".."):
            with self.assertRaises(ValueError, msg=bad):
                core.clean_name(bad)
        with self.assertRaises(ValueError):
            core.encode_state(geometry=b"x", panels=b"y", preview=0)
            core.decode_state("not-json")
        self.assertEqual(core.decode_state(core.encode_state(
            geometry=b"\x01\x02", panels=b"panels", preview=2, preview_tab="Sheet PDF")),
            {"version": 1, "geometry": b"\x01\x02", "panels": b"panels",
             "preview": 2, "preview_tab": "Sheet PDF",
             "documents_visible": True, "settings_visible": True,
             "design_visible": True, "vivliostyle_visible": True})
        with self.assertRaises(ValueError):
            core.decode_state('{"version": 99}')

    def test_store_roundtrip_list_delete_and_corrupt_ignored(self):
        from PySide6.QtCore import QSettings
        with tempfile.TemporaryDirectory() as tmp:
            settings = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            state = core.encode_state(geometry=b"geo", panels=b"pan", preview=1)
            self.assertEqual(core.save(settings, "Writing", state), "Writing")
            self.assertIn("Writing", core.list_names(settings))
            self.assertEqual(core.get(settings, "Writing")["geometry"], b"geo")
            self.assertTrue(core.exists(settings, "Writing"))
            settings.setValue("workspaces/Broken", "{bad json")
            self.assertIsNone(core.get(settings, "Broken"))
            self.assertEqual(core.list_names(settings), ["Broken", "Writing"])
            self.assertTrue(core.delete(settings, "Writing"))
            self.assertFalse(core.delete(settings, "Writing"))
            self.assertEqual(core.list_names(settings), ["Broken"])


@unittest.skipUnless(have_qt(), "install mdprint[qt] for workspace layout tests")
class WorkspaceLayoutsQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-workspace-tests"])

    def _window(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel, QMainWindow, QSplitter, QTabWidget
        window = QMainWindow()
        window.resize(900, 600)
        panels = window.panels = QSplitter(Qt.Orientation.Horizontal)
        panels.addWidget(QLabel("documents"))
        panels.addWidget(QLabel("settings"))
        panels.setSizes([300, 600])
        window.setCentralWidget(panels)
        window.preview = QTabWidget()
        window.preview.addTab(QLabel("Sheet"), "Sheet PDF")
        window.preview.addTab(QLabel("Reader"), "Reading PDF")
        window.preview.addTab(QLabel("Preflight"), "Preflight")
        return window

    def test_save_change_restore_and_delete_window_layout(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui import workspace_layouts as ui
        with tempfile.TemporaryDirectory() as tmp:
            prefs = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            window = self._window()
            self.addCleanup(window.deleteLater)
            window.preview.setCurrentIndex(2)
            self.assertEqual(ui.save_current(window, "Proof", prefs), "Proof")
            self.assertEqual(ui.list_names(prefs), ["Proof"])
            window.preview.setCurrentIndex(0)
            window.resize(600, 400)
            window.panels.setSizes([600, 300])
            ui.apply_state(window, {"geometry": b"", "panels": b"", "preview": 1,
                                    "preview_tab": "Proof"})
            state = ui.restore(window, "Proof", prefs)
            self.assertEqual(state["preview_tab"], "Preflight")
            self.assertEqual(window.preview.currentIndex(), 2)
            self.assertNotEqual(window.panels.sizes(), [600, 300])
            with self.assertRaises(KeyError):
                ui.restore(window, "Missing", prefs)
            self.assertTrue(ui.delete("Proof", prefs))
            self.assertEqual(ui.list_names(prefs), [])

    def test_quick_restore_by_digit_key_and_helper(self):
        from PySide6.QtCore import QEvent, QSettings, Qt
        from PySide6.QtGui import QKeyEvent

        from mdprint.qt_gui import workspace_layouts as ui
        with tempfile.TemporaryDirectory() as tmp:
            prefs = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            window = self._window()
            self.addCleanup(window.deleteLater)
            window.preview.setCurrentIndex(0)   # Alpha -> "Sheet PDF" (index 0)
            ui.save_current(window, "Alpha", prefs)
            window.preview.setCurrentIndex(1)   # Bravo -> "Reading PDF" (index 1)
            ui.save_current(window, "Bravo", prefs)
            # quick_restore is 1-based by visible order.
            window.preview.setCurrentIndex(0)
            self.assertEqual(ui.quick_restore(window, 2, prefs), "Bravo")
            self.assertEqual(window.preview.currentIndex(), 1)  # Bravo preview_tab
            self.assertIsNone(ui.quick_restore(window, 9, prefs))  # out of range
            # Digit key in the dialog restores the corresponding row.
            dialog = ui.WorkspaceLayoutsDialog(window, prefs)
            self.addCleanup(dialog.deleteLater)
            window.preview.setCurrentIndex(2)
            key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_1,
                            Qt.KeyboardModifier.NoModifier, "1")
            dialog.list_widget.setCurrentItem(dialog.list_widget.item(0))
            dialog.keyPressEvent(key)
            self.assertIn("Restored workspace layout: Alpha", dialog.status.text())
            self.assertEqual(window.preview.currentIndex(), 0)

    def test_dialog_saves_restores_and_deletes_named_layouts(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui import workspace_layouts as ui
        with tempfile.TemporaryDirectory() as tmp:
            prefs = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            window = self._window()
            self.addCleanup(window.deleteLater)
            dialog = ui.WorkspaceLayoutsDialog(window, prefs)
            self.addCleanup(dialog.deleteLater)
            with patch("mdprint.qt_gui.workspace_layouts.QInputDialog.getText",
                       return_value=("Handout", True)):
                self.assertEqual(dialog.save_current(), "Handout")
            self.assertEqual(dialog.list_widget.count(), 1)
            self.assertIn("Saved workspace layout", dialog.status.text())
            dialog.list_widget.setCurrentRow(0)
            self.assertIsNotNone(dialog.restore_selected())
            self.assertIn("Restored workspace layout", dialog.status.text())
            self.assertTrue(dialog.delete_selected())
            self.assertEqual(dialog.list_widget.count(), 0)
            self.assertIn("Deleted workspace layout", dialog.status.text())
            with patch("mdprint.qt_gui.workspace_layouts.QInputDialog.getText",
                       return_value=("bad/name", True)):
                self.assertEqual(dialog.save_current(), "")
            self.assertIn("cannot contain", dialog.status.text())



if __name__ == "__main__":
    unittest.main()
