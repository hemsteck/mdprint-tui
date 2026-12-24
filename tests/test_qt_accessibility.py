"""Keyboard shortcut discovery and accessibility checks for the Qt workbench."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QWidget

from mdprint import presets
from mdprint.qt_gui.accessibility import AccessibilityDialog, accessibility_findings
from mdprint.qt_gui.shortcuts import ShortcutDialog, action_entries, shortcut_conflicts
from mdprint.qt_gui.window import MainWindow


class QtAccessibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings

        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                          cls.storage.name)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.env = mock.patch.dict(os.environ, {
            "MDPRINT_PRESETS": str(self.root / "presets.json"),
            "MDPRINT_LOCKS": str(self.root / "locks.json"),
            "MDPRINT_ACTIVITY": str(self.root / "activity.jsonl"),
            "MDPRINT_PREFS": str(self.root / "prefs.json"),
        })
        self.env.start()
        self.window = MainWindow(presets.default_job())
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temp.cleanup)

    def test_main_window_interactive_widgets_all_have_names(self):
        findings = accessibility_findings(self.window)
        self.assertEqual(findings, [], findings)

    def test_accessibility_findings_detect_missing_name_and_dialog_lists_it(self):
        box = QWidget()
        edit = QLineEdit(box)
        edit.setAccessibleName("")
        labelled = QLineEdit(box)
        labelled.setAccessibleName("Named field")
        button = QPushButton("Visible button", box)
        findings = accessibility_findings(box)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["class"], "QLineEdit")
        dialog = AccessibilityDialog(box)
        self.assertEqual(len(dialog.findings), 1)
        self.assertEqual(dialog.lines.count(), 1)
        self.assertIn("accessible name", dialog.lines.item(0).text())
        self.assertEqual(dialog.close_button.text(), "Close")
        self.assertTrue(button.text())
        box.deleteLater()

    def test_shortcut_entries_find_undo_redo_and_no_conflicts(self):
        entries = action_entries(self.window)
        labels = {entry["label"]: entry for entry in entries}
        self.assertIn("Undo", labels)
        self.assertEqual(labels["Undo"]["shortcut"], "Ctrl+Z")
        self.assertEqual(labels["Redo"]["shortcut"], "Ctrl+Y")
        self.assertIn("Keyboard shortcuts…", labels)
        self.assertEqual(shortcut_conflicts(entries), {})

    def test_shortcut_dialog_filters_selects_and_runs_action(self):
        fired = []
        action = QAction("Run smoke", self.window)
        action.setShortcut("Ctrl+Alt+T")
        action.triggered.connect(lambda: fired.append("ran"))
        entries = [{"menu": "Test", "label": "Run smoke", "shortcut": "Ctrl+Alt+T",
                    "enabled": True, "checkable": False, "action": action},
                   {"menu": "Test", "label": "Other action", "shortcut": "",
                    "enabled": True, "checkable": False, "action": action}]
        self.assertEqual(shortcut_conflicts(entries), {})
        dialog = ShortcutDialog(entries)
        self.assertEqual(dialog.table.rowCount(), 2)
        dialog.filter.setText("smoke")
        self.assertEqual(dialog.table.rowCount(), 1)
        dialog.table.selectRow(0)
        self.assertTrue(dialog.run_button.isEnabled())
        dialog.run_button.click()
        self.assertEqual(fired, ["ran"])
        self.assertEqual(dialog.warning.text(), "No duplicate shortcuts found.")

    def test_shortcut_conflicts_are_reported_in_dialog(self):
        action = QAction("A", self.window)
        entries = [{"menu": "M", "label": "First", "shortcut": "Ctrl+K",
                    "enabled": True, "checkable": False, "action": action},
                   {"menu": "M", "label": "Second", "shortcut": "Ctrl+K",
                    "enabled": True, "checkable": False, "action": action}]
        conflicts = shortcut_conflicts(entries)
        self.assertEqual(list(conflicts), ["Ctrl+K"])
        dialog = ShortcutDialog(entries)
        self.assertIn("Shortcut conflicts", dialog.warning.text())
        self.assertIn("First", dialog.warning.text())

    def test_window_opens_shortcuts_and_accessibility_dialogs(self):
        seen = []

        def inspect(dialog):
            seen.append((dialog.table.rowCount(), dialog.warning.text()))
            return 0

        with mock.patch.object(ShortcutDialog, "exec", new=inspect):
            self.window.show_shortcuts()
        self.assertEqual(len(seen), 1)
        self.assertGreater(seen[0][0], 20)
        self.assertEqual(seen[0][1], "No duplicate shortcuts found.")

        shown = []

        def inspect_access(dialog):
            shown.append((dialog.windowTitle(), len(dialog.findings)))
            return 0

        with mock.patch.object(AccessibilityDialog, "exec", new=inspect_access):
            self.window.show_accessibility()
        self.assertEqual(shown, [("Accessibility check", 0)], shown)


if __name__ == "__main__":
    unittest.main()
