"""Bundled Chromium/Vivliostyle discovery for the portable build."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import paths, render, vivliostyle


class BundledBrowserTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, render, "_FOUND_BROWSER", render._FOUND_BROWSER)
        render._FOUND_BROWSER = None
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_bundled_browser_is_the_vivliostyle_chrome(self):
        chrome = self.root / "vivliostyle" / "browser" / "chrome.exe"
        chrome.parent.mkdir(parents=True)
        chrome.write_bytes(b"MZ")
        with mock.patch("mdprint.paths.data_root", return_value=self.root):
            self.assertEqual(render._bundled_browser(), chrome)
            self.assertEqual(render.find_browser(), chrome)
            self.assertTrue(render.is_bundled_browser(chrome))
            self.assertFalse(render.is_bundled_browser(self.root / "other.exe"))

    def test_runtime_browser_dir_is_also_discovered(self):
        chrome = self.root / "runtime" / "chromium" / "chrome.exe"
        chrome.parent.mkdir(parents=True)
        chrome.write_bytes(b"MZ")
        with mock.patch("mdprint.paths.data_root", return_value=self.root):
            self.assertEqual(render._bundled_browser(), chrome)

    def test_missing_bundled_browser_falls_back_to_system(self):
        system = self.root / "msedge.exe"
        system.write_bytes(b"MZ")
        with mock.patch("mdprint.paths.data_root", return_value=self.root), \
                mock.patch.object(render, "_bundled_browser", return_value=None), \
                mock.patch.object(render.shutil, "which",
                                  side_effect=lambda name: str(system) if name == "msedge" else None):
            self.assertEqual(render.find_browser(), system)

    def test_env_browser_override_wins(self):
        chrome = self.root / "my-chrome.exe"
        chrome.write_bytes(b"MZ")
        with mock.patch.dict(os.environ, {"MDPRINT_BROWSER": str(chrome)}):
            self.assertEqual(render.find_browser(), chrome)

    def test_staged_vivliostyle_bundle_is_used_from_env(self):
        bundle = self.root / "vivliostyle"
        (bundle / "browser").mkdir(parents=True)
        (bundle / "node_modules" / "@vivliostyle" / "cli" / "dist").mkdir(parents=True)
        (bundle / "node.exe").write_bytes(b"MZ")
        (bundle / "browser" / "chrome.exe").write_bytes(b"MZ")
        (bundle / "node_modules" / "@vivliostyle" / "cli" / "dist" / "cli.js").write_text("")
        with mock.patch.dict(os.environ, {"MDPRINT_VIVLIOSTYLE_BUNDLE": str(bundle)}):
            command, browser = vivliostyle.runtime()
        self.assertEqual(command, [str(bundle / "node.exe"),
                                   str(bundle / "node_modules" / "@vivliostyle" / "cli" / "dist" / "cli.js")])
        self.assertEqual(browser, bundle / "browser" / "chrome.exe")


class PortableConfigTest(unittest.TestCase):
    def test_frozen_build_keeps_settings_beside_the_exe(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        exe = Path(scratch.name) / "mdprint.exe"
        exe.write_bytes(b"MZ")
        with mock.patch.object(paths, "is_frozen", return_value=True), \
                mock.patch.object(paths.sys, "executable", str(exe)), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MDPRINT_DATA_DIR", None)
            expected = Path(scratch.name).resolve() / "mdprint-data"
            self.assertEqual(paths.config_dir(), expected)
            self.assertTrue(expected.is_dir())

    def test_source_checkout_uses_per_user_appdata(self):
        with mock.patch.object(paths, "is_frozen", return_value=False), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": "C:/Users/Test"}, clear=False):
            os.environ.pop("MDPRINT_DATA_DIR", None)
            os.environ.pop("XDG_CONFIG_HOME", None)
            self.assertEqual(paths.config_dir(), Path("C:/Users/Test") / "mdprint")

    def test_data_dir_env_override(self):
        with mock.patch.dict(os.environ, {"MDPRINT_DATA_DIR": "D:/portable-settings"}):
            self.assertEqual(paths.config_dir(), Path("D:/portable-settings"))

    def test_prepare_weasyprint_exposes_bundled_fonts(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        conf = root / "etc" / "fonts" / "fonts.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("<fontconfig/>", encoding="utf-8")
        with mock.patch.object(paths, "data_root", return_value=root), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FONTCONFIG_FILE", None)
            os.environ.pop("MDPRINT_GTK_RUNTIME", None)
            render._prepare_weasyprint()
            self.assertEqual(os.environ.get("FONTCONFIG_FILE"), str(conf))


if __name__ == "__main__":
    unittest.main()
