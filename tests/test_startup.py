"""Desktop startup regressions: launch path must not create helper windows."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch


class DesktopStartupTest(unittest.TestCase):
    def test_gui_run_uses_single_qapplication_without_app_name_override(self):
        """Setting applicationName in the GUI launch path flashes helper windows on Windows."""
        calls: list[tuple] = []

        class FakeApplication:
            def __init__(self, args):
                calls.append(("init", list(args)))

            # Deliberately no setApplicationName: calling it causes hundreds of
            # tiny top-level windows before MainWindow appears on Windows.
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
                patch.object(app_module, "MainWindow", FakeWindow), \
                patch.object(app_module.render, "stop_warm", lambda: None):
            result = app_module.run()
        self.assertEqual(result, 0)
        self.assertIn(("show",), calls)
        self.assertIn(("exec",), calls)
        self.assertIn(("init", ["mdprint"]), calls)

    def test_cli_gui_dispatches_to_app_run_without_subprocess(self):
        from mdprint import cli
        args = SimpleNamespace(inputs=[], job="", style_dir=None, theme=None)
        with patch.dict("sys.modules", {"mdprint.qt_gui.app": SimpleNamespace(run=lambda **kw: 0)}):
            self.assertEqual(cli.cmd_gui(args), 0)


if __name__ == "__main__":
    unittest.main()
