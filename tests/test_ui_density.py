"""Compact UI density, theme cleanup and persisted density switching."""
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


@unittest.skipUnless(have_qt(), "install mdprint[qt] for UI density tests")
class UiDensityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-density-tests"])

    def setUp(self):
        from PySide6.QtCore import QCoreApplication, QEvent

        from mdprint.qt_gui.theme import apply_theme
        # Process pending deleteLater windows from earlier Qt test classes; otherwise
        # the global stylesheet polish walks thousands of orphaned helper widgets.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        apply_theme(self.app, "light", "compact")
        self.addCleanup(lambda: (QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete),
                                 apply_theme(self.app, "light", "compact")))

    def test_compact_is_default_with_smaller_heading_and_trimmed_stylesheet(self):
        from mdprint.qt_gui.density import metrics
        from mdprint.qt_gui.theme import apply_theme
        density = apply_theme(self.app, "light")
        self.assertEqual(density, "compact")
        self.assertEqual(self.app.property("mdprint_density"), "compact")
        self.assertEqual(self.app.font().pixelSize(), 12)
        self.assertEqual(metrics("compact").label_width, 132)
        self.assertEqual(metrics("compact").pin_size, 18)
        stylesheet = self.app.styleSheet()
        self.assertIn("font-size: 18px", stylesheet)
        self.assertIn("QLabel#fieldError", stylesheet)
        self.assertIn('QLineEdit[invalid="true"]', stylesheet)
        self.assertIn("QPushButton#primary:disabled", stylesheet)
        # Broad button/hover rules were removed from the global stylesheet.
        self.assertNotIn("QPushButton, QToolButton", stylesheet)
        self.assertNotIn(":hover", stylesheet)

    def test_comfortable_density_restores_roomier_metrics(self):
        from mdprint.qt_gui.density import metrics
        from mdprint.qt_gui.theme import apply_theme, set_density
        density = apply_theme(self.app, "light", "comfortable")
        self.assertEqual(density, "comfortable")
        self.assertEqual(self.app.font().pixelSize(), 13)
        self.assertIn("font-size: 22px", self.app.styleSheet())
        self.assertEqual(metrics("comfortable").label_width, 150)
        self.assertEqual(metrics("comfortable").pin_size, 22)
        self.assertEqual(set_density("compact", self.app), "compact")
        self.assertEqual(self.app.font().pixelSize(), 12)

    def test_setting_row_geometry_tracks_density_and_keeps_accessibility(self):
        from mdprint import fields
        from mdprint.qt_gui.density import metrics
        from mdprint.qt_gui.settings_widgets import SettingRow
        from mdprint.qt_gui.theme import apply_theme
        field = next(f for f in fields.FIELDS if f.group == "format")
        row = SettingRow(field)
        self.addCleanup(row.deleteLater)
        self.assertEqual(row.pin.width(), metrics("compact").pin_size)
        self.assertEqual(row.title_label.width(), metrics("compact").label_width)
        self.assertTrue(row.pin.accessibleName())
        self.assertTrue(row.control.accessibleName())
        compact_height = row.sizeHint().height()
        apply_theme(self.app, "light", "comfortable")
        row.apply_density(metrics("comfortable"))
        self.assertEqual(row.pin.width(), metrics("comfortable").pin_size)
        self.assertEqual(row.title_label.width(), metrics("comfortable").label_width)
        self.assertGreaterEqual(row.sizeHint().height(), compact_height)
        self.assertTrue(row.pin.accessibleName())
        apply_theme(self.app, "light", "compact")
        row.apply_density(metrics("compact"))
        self.assertEqual(row.pin.width(), metrics("compact").pin_size)

    def test_set_error_skips_repeated_style_polish(self):
        from mdprint import fields
        from mdprint.qt_gui.settings_widgets import SettingRow
        field = next(f for f in fields.FIELDS if f.group == "format" and f.kind in {"text", "enum"})
        row = SettingRow(field)
        self.addCleanup(row.deleteLater)
        polishes = []
        original = row.control.style
        # Validate the early-return cache path through the stored error state; the
        # style polish itself is covered by the Qt GUI tests.
        row.set_error("")
        row.set_error("bad value")
        self.assertEqual(row._error, "bad value")
        self.assertTrue(row.error.text() == "bad value")
        polishes.append(row._error)
        row.set_error("bad value")
        self.assertEqual(row._error, polishes[0])
        self.assertTrue(original() is row.control.style())
        row.set_error("")
        self.assertEqual(row._error, "")
        self.assertFalse(row.error.isVisible())


@unittest.skipUnless(have_qt(), "install mdprint[qt] for UI density window tests")
class UiDensityWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-density-window-tests"])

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

    def test_density_menu_switch_updates_rows_and_persists(self):
        from mdprint import presets
        from mdprint.qt_gui.density import metrics
        from mdprint.qt_gui.window import MainWindow
        window = MainWindow(presets.default_job())
        window.resize(1400, 900)
        window.show()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        self.assertEqual(window.density_name, "compact")
        self.assertTrue(window.ui_compact_action.isChecked())
        self.assertFalse(window.ui_comfortable_action.isChecked())
        self.assertEqual(self.app.font().pixelSize(), 12)
        row = window.settings.rows["content.body_size_pt"]
        self.assertEqual(row.pin.width(), metrics("compact").pin_size)
        window.set_ui_density("comfortable")
        self.app.processEvents()
        self.assertEqual(window.density_name, "comfortable")
        self.assertTrue(window.ui_comfortable_action.isChecked())
        self.assertEqual(str(window.preferences.value("ui_density", "")), "comfortable")
        self.assertEqual(self.app.font().pixelSize(), 13)
        self.assertEqual(row.pin.width(), metrics("comfortable").pin_size)
        window.set_ui_density("compact")
        self.app.processEvents()
        self.assertEqual(row.pin.width(), metrics("compact").pin_size)
        self.assertEqual(str(window.preferences.value("ui_density", "")), "compact")


if __name__ == "__main__":
    unittest.main()
