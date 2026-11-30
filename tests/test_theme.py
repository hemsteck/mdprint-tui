"""Window themes: Light (default) and Dark, both drawn by the app.

The old Windows-native and Windows-classic themes were replaced by the Light
theme; their names resolve to light so an old gui.json still opens.
"""
from __future__ import annotations

import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest import mock

from mdprint.gui import theme


def have_display() -> bool:
    try:
        root = tk.Tk()
        root.destroy()
        return True
    except tk.TclError:
        return False


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        path = Path(self._tmp.name) / "gui.json"
        patcher = mock.patch.dict(os.environ, {"MDPRINT_GUI_SETTINGS": str(path)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._tmp.cleanup)
        os.environ.pop("MDPRINT_THEME", None)

    def test_names_ids_and_labels_normalise(self):
        for raw in ("light", "Light", "", None, "nonsense"):
            self.assertEqual(theme.normalise(raw), theme.LIGHT, raw)
        for raw in ("dark", "Dark"):
            self.assertEqual(theme.normalise(raw), theme.DARK, raw)

    def test_the_removed_native_and_classic_names_resolve_to_light(self):
        """Old gui.json files may still say native or classic: they open as light."""
        for raw in ("native", "Windows (native)", "vista", "classic",
                    "windows-classic", "win2000", "win98"):
            self.assertEqual(theme.normalise(raw), theme.LIGHT, raw)

    def test_the_choice_is_remembered_and_the_environment_overrides_it(self):
        self.assertEqual(theme.saved_theme(), theme.LIGHT, "light is the default")
        theme.remember("dark")
        self.assertEqual(theme.saved_theme(), theme.DARK)
        with mock.patch.dict(os.environ, {"MDPRINT_THEME": "light"}):
            self.assertEqual(theme.saved_theme(), theme.LIGHT)

    def test_saving_a_setting_keeps_the_others(self):
        theme.save_settings({"theme": "dark", "other": 3})
        theme.remember("light")
        self.assertEqual(theme.load_settings(), {"theme": "light", "other": 3})

    def test_a_corrupt_settings_file_falls_back_to_the_default(self):
        path = theme.settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json", encoding="utf-8")
        self.assertEqual(theme.saved_theme(), theme.LIGHT)

    def test_the_theme_table_is_light_and_dark(self):
        self.assertEqual(set(theme.THEMES), {theme.LIGHT, theme.DARK})


@unittest.skipUnless(have_display(), "no display for Tk")
class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.well = tk.Canvas(self.root, background="#dcdce0", highlightthickness=1)
        self.log = tk.Text(self.root, background="#f4f4f6", foreground="#23262b")
        self.log.tag_configure("err", foreground="#ff7b72")
        self.label = ttk.Label(self.root, text="x", font=("Segoe UI", 9, "bold"))
        self.card = tk.Frame(self.root, background="#e8e8ec")
        self.untouched = tk.Canvas(self.root, background="#123456")

    def test_dark_recolours_the_literals(self):
        theme.apply(self.root, "dark")
        self.assertEqual(theme.current(self.root), theme.DARK)
        self.assertEqual(str(self.well.cget("background")), "#15181c")
        self.assertEqual(str(self.log.cget("background")), "#101318")
        self.assertEqual(str(self.log.tag_cget("err", "foreground")), "#ff8f88")
        self.assertEqual(str(self.card.cget("background")), "#1f2329")
        self.assertEqual(str(self.untouched.cget("background")), "#123456",
                         "a colour the theme does not know must stay as it is")

    def test_light_restores_every_original_value(self):
        before = {
            "well": (self.well.cget("background"), self.well.cget("relief"),
                     self.well.cget("highlightthickness")),
            "log": (self.log.cget("background"), self.log.cget("foreground"),
                    self.log.tag_cget("err", "foreground")),
            "card": self.card.cget("background"),
            "font": str(self.label.cget("font")),
        }
        theme.apply(self.root, "dark")
        theme.apply(self.root, "light")
        self.assertEqual(theme.current(self.root), theme.LIGHT)
        self.assertEqual((self.well.cget("background"), self.well.cget("relief"),
                          self.well.cget("highlightthickness")), before["well"])
        self.assertEqual((self.log.cget("background"), self.log.cget("foreground"),
                          self.log.tag_cget("err", "foreground")), before["log"])
        self.assertEqual(self.card.cget("background"), before["card"])
        self.assertEqual(str(self.label.cget("font")), before["font"])

    def test_switching_back_and_forth_is_stable(self):
        for _ in range(3):
            theme.apply(self.root, "dark")
            theme.apply(self.root, "light")
        self.assertEqual(str(self.log.cget("background")), "#f4f4f6")
        theme.apply(self.root, "dark")
        self.assertEqual(str(self.log.cget("background")), "#101318")

    def test_persist_writes_the_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gui.json"
            with mock.patch.dict(os.environ, {"MDPRINT_GUI_SETTINGS": str(path)}):
                theme.apply(self.root, "dark", persist=True)
                self.assertEqual(theme.load_settings()["theme"], "dark")


@unittest.skipUnless(have_display(), "no display for Tk")
class AppThemeTest(unittest.TestCase):
    """The real window: menu entry, live switch, restart keeps the choice."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {
            "MDPRINT_GUI_SETTINGS": str(Path(self._tmp.name) / "gui.json"),
            "MDPRINT_PRESETS": str(Path(self._tmp.name) / "presets.json"),
            "MDPRINT_LOCKS": str(Path(self._tmp.name) / "locks.json")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def make(self, **kw):
        from mdprint.gui.app import MdprintGui
        app = MdprintGui(**kw)
        app.withdraw()
        app.update()
        self.addCleanup(app.destroy)
        return app

    def test_menu_offers_light_and_dark_and_switching_is_live_and_remembered(self):
        app = self.make()
        self.assertEqual(theme.current(app), theme.LIGHT)
        menu = app.nametowidget(app.cget("menu"))
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                  if menu.type(i) == "cascade"]
        self.assertIn("Theme", labels)
        self.assertNotIn("Hilfe", labels, "menus are English")
        app.set_theme("dark")
        self.assertEqual(theme.current(app), theme.DARK)
        self.assertEqual(str(app.log.text.cget("background")), "#101318")
        self.assertEqual(theme.load_settings()["theme"], "dark")
        again = self.make()                      # a "restart"
        self.assertEqual(theme.current(again), theme.DARK)
        self.assertEqual(str(again.log.text.cget("background")), "#101318",
                         "widgets built after the style was set are re-themed too")

    def test_the_command_line_theme_beats_the_saved_one(self):
        theme.remember("dark")
        app = self.make(theme_name="light")
        self.assertEqual(theme.current(app), theme.LIGHT)

    def test_a_saved_native_theme_opens_as_light(self):
        theme.remember("native")                 # a legacy gui.json
        app = self.make()
        self.assertEqual(theme.current(app), theme.LIGHT)


if __name__ == "__main__":
    unittest.main()
