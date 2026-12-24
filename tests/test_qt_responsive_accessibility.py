"""Narrow-window responsive layout, focus order and workspace visibility."""
from __future__ import annotations

import importlib.util
import os
import unittest
from unittest.mock import patch


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(have_qt(), "install mdprint[qt] for responsive layout tests")
class ResponsiveAndFocusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-responsive-test"])

    def _window(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel, QMainWindow, QSplitter, QWidget
        window = QMainWindow()
        window.resize(1300, 700)
        splitter = window.panels = QSplitter(Qt.Orientation.Horizontal)
        window.documents_panel = QLabel("Documents")
        window.settings = QLabel("Settings")
        splitter.addWidget(window.documents_panel)
        splitter.addWidget(QLabel("Center"))
        splitter.addWidget(window.settings)
        window.setCentralWidget(splitter)
        window.show()
        return window

    def test_narrow_window_hides_documents_and_widening_restores_it(self):
        from mdprint.qt_gui.responsive_layout import apply_responsive
        window = self._window()
        self.addCleanup(window.deleteLater)
        self.assertEqual(apply_responsive(window, 800), "narrow")
        self.assertFalse(window.documents_panel.isVisible())
        self.assertTrue(window.settings.isVisible())
        self.assertEqual(apply_responsive(window, 1400), "wide")
        self.assertTrue(window.documents_panel.isVisible())
        # A panel the user hid explicitly stays hidden after a narrow/wide cycle.
        window.documents_panel.setVisible(False)
        apply_responsive(window, 800)
        apply_responsive(window, 1400)
        self.assertFalse(window.documents_panel.isVisible())

    def test_focus_order_lists_tab_chain_and_finds_unreachable_control(self):
        from PySide6.QtWidgets import QLineEdit, QPushButton, QVBoxLayout, QWidget

        from mdprint.qt_gui.accessibility import focus_order, focus_order_findings
        root = QWidget()
        self.addCleanup(root.deleteLater)
        layout = QVBoxLayout(root)
        first = QPushButton("First")
        second = QLineEdit()
        second.setAccessibleName("Second field")
        unreachable = QPushButton("Unreachable")
        unreachable.setFocusPolicy(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.FocusPolicy.NoFocus)
        layout.addWidget(first)
        layout.addWidget(second)
        layout.addWidget(unreachable)
        root.show()
        rows = focus_order(root)
        names = [row["name"] for row in rows]
        self.assertIn("First", names)
        self.assertIn("Second field", names)
        self.assertEqual(focus_order_findings(root), [])

    def test_workspace_layout_round_trips_panel_visibility(self):
        import tempfile
        from pathlib import Path

        from PySide6.QtCore import QSettings

        from mdprint.qt_gui import workspace_layouts as ui
        with tempfile.TemporaryDirectory() as tmp:
            prefs = QSettings(str(Path(tmp) / "prefs.ini"), QSettings.Format.IniFormat)
            window = self._window()
            self.addCleanup(window.deleteLater)
            window.settings.setVisible(False)
            ui.save_current(window, "Compact", prefs)
            window.settings.setVisible(True)
            ui.restore(window, "Compact", prefs)
            self.assertFalse(window.settings.isVisible())
            self.assertTrue(window.documents_panel.isVisible())


if __name__ == "__main__":
    unittest.main()
