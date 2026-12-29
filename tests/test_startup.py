"""Desktop startup regressions: launch path must not create helper windows."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch


class DesktopStartupTest(unittest.TestCase):
    def test_gui_run_uses_single_qapplication(self):
        calls: list[tuple] = []

        class FakeApplication:
            def __init__(self, args):
                calls.append(("init", list(args)))

            def setApplicationName(self, name):
                calls.append(("name", name))

            def setWindowIcon(self, icon):
                calls.append(("icon",))

            def setStyle(self, style):
                calls.append(("style", style))

            def setPalette(self, palette):
                calls.append(("palette",))

            def setStyleSheet(self, sheet):
                calls.append(("stylesheet",))

            def exec(self):
                calls.append(("exec",))
                return 0

        class FakeWindow:
            def __init__(self, job):
                self.job = job
                self.worker = SimpleNamespace(shutdown=lambda: calls.append(("shutdown",)))

            def show(self):
                calls.append(("show",))

        class FakeSettings:
            def __init__(self, *args, **kwargs):
                pass

            def value(self, key, default=None):
                return default

            def setValue(self, key, value):
                pass

        from mdprint.qt_gui import app as app_module
        with patch.object(app_module, "QApplication", FakeApplication), \
                patch.object(app_module, "QIcon", lambda *a: object()), \
                patch.object(app_module, "QSettings", FakeSettings), \
                patch.object(app_module, "apply_theme", lambda *a, **k: "compact"), \
                patch.object(app_module, "MainWindow", FakeWindow), \
                patch.object(app_module.render, "stop_warm", lambda: None):
            result = app_module.run()
        self.assertEqual(result, 0)
        self.assertIn(("init", ["mdprint"]), calls)
        self.assertIn(("name", "mdprint"), calls)
        self.assertIn(("show",), calls)
        self.assertIn(("exec",), calls)

    def test_setting_row_pin_is_parented_before_it_is_shown(self):
        """A parentless pin QToolButton flips open as a top-level window on setVisible(True)."""
        from PySide6.QtWidgets import QApplication, QToolButton

        from mdprint import fields
        from mdprint.qt_gui.settings_widgets import SettingRow

        self.assertIsNotNone(QApplication.instance() or QApplication(["test-startup"]))
        field = next(f for f in fields.FIELDS if f.group == "format")
        original = QToolButton.setVisible
        seen: list[tuple[bool, bool]] = []

        def spy(button, visible):
            seen.append((button.isWindow(), bool(visible)))
            return original(button, visible)

        with patch.object(QToolButton, "setVisible", spy):
            row = SettingRow(field)
        self.assertFalse(any(is_window and visible for is_window, visible in seen))
        self.assertFalse(row.pin.isWindow())
        self.assertTrue(row.isAncestorOf(row.pin))

    def test_cli_gui_dispatches_to_app_run_without_subprocess(self):
        from mdprint import cli
        args = SimpleNamespace(inputs=[], job="", style_dir=None, theme=None)
        with patch.dict("sys.modules", {"mdprint.qt_gui.app": SimpleNamespace(run=lambda **kw: 0)}):
            self.assertEqual(cli.cmd_gui(args), 0)


if __name__ == "__main__":
    unittest.main()
