"""Tests for AI-suggested font download, portable + Windows installation and @font-face."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mdprint import fontinstall, presets


def ttf(seed: int = 0) -> bytes:
    return b"\x00\x01\x00\x00" + bytes((seed + index) % 256 for index in range(240))


class FontInstallTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_primary_family_unquotes_and_skips_generics(self):
        self.assertEqual(fontinstall.primary_family('"Cormorant Garamond", Georgia, serif'),
                         "Cormorant Garamond")
        self.assertEqual(fontinstall.primary_family("Inter, sans-serif"), "Inter")
        self.assertEqual(fontinstall.primary_family("serif, sans-serif"), "")
        self.assertEqual(fontinstall.primary_family("var(--mdp-body-font)"), "")
        self.assertEqual(fontinstall.primary_family(""), "")

    def test_suggested_families_uses_font_settings_and_skips_installed(self):
        settings = {
            "content.body_font": '"Cormorant Garamond", serif',
            "content.heading_font": '"Playfair Display", serif',
            "content.body_size_pt": 7.0,
            "content.font_features": "tabular-nums",
            "content.heading_weight": 700,
        }
        found = fontinstall.suggested_families(
            settings, installed=lambda name: name == "Playfair Display")
        self.assertEqual(found, ["Cormorant Garamond"])

    def test_fetch_google_font_downloads_ttf_faces(self):
        css = """
        @font-face { font-family: 'Cormorant Garamond'; font-style: normal;
          font-weight: 400; src: url(https://fonts.gstatic.com/a.ttf) format('truetype'); }
        @font-face { font-family: 'Cormorant Garamond'; font-style: italic;
          font-weight: 700; src: url(https://fonts.gstatic.com/b.ttf) format('truetype'); }
        """
        calls = []

        def opener(url, headers=None, timeout=30):
            calls.append((url, headers))
            if "fonts.googleapis.com" in url:
                return css.encode()
            return ttf(len(calls))

        result = fontinstall.fetch_font_family("Cormorant Garamond", self.root / "fonts",
                                               opener=opener)
        self.assertEqual(result["family"], "Cormorant Garamond")
        self.assertEqual(len(result["files"]), 2)
        self.assertTrue(all(Path(item["path"]).is_file() for item in result["files"]))
        self.assertEqual(result["files"][0]["weight"], "400")
        self.assertEqual(result["files"][1]["style"], "italic")
        self.assertIn("Cormorant+Garamond", calls[0][0])
        self.assertIn("Android", calls[0][1]["User-Agent"])

    def test_fetch_rejects_no_font_or_non_ttf(self):
        with self.assertRaises(ValueError):
            fontinstall.fetch_font_family("Missing", self.root, opener=lambda *a, **k: b"")
        css = "@font-face { font-family: X; src: url(https://fonts.gstatic.com/x.ttf); }"
        with self.assertRaises(ValueError):
            fontinstall.fetch_font_family(
                "Missing", self.root,
                opener=lambda url, **k: css.encode() if "googleapis" in url else b"wOFF data")

    def test_font_face_css_is_added_once_to_inline_css(self):
        job = presets.default_job()
        item = {"path": str(self.root / "Inter 400.ttf"), "weight": "400", "style": "normal"}
        css = fontinstall.font_face_css("Inter", [item])
        self.assertIn('font-family: "Inter"', css)
        self.assertIn("file:///", css)
        self.assertIn('format("truetype")', css)
        self.assertTrue(fontinstall.add_font_faces(job, "Inter", [item]))
        first = job.css.extra_css
        self.assertFalse(fontinstall.add_font_faces(job, "Inter", [item]))
        self.assertEqual(job.css.extra_css, first)

    def test_install_system_fonts_copies_and_registers_for_injected_dir(self):
        source = self.root / "portable" / "Cormorant Garamond-400-normal.ttf"
        source.parent.mkdir()
        source.write_bytes(ttf())
        file = {"path": str(source), "weight": "400", "style": "normal",
                "family": "Cormorant Garamond"}
        register = mock.Mock()
        fonts_dir = self.root / "windows-fonts"
        with mock.patch.object(fontinstall.fonts, "installed", return_value=[]):
            installed = fontinstall.install_system_fonts(
                [file], fonts_dir=fonts_dir, register=register, broadcast=False)
        if os.name == "nt":
            self.assertEqual(len(installed), 1)
            self.assertTrue((fonts_dir / source.name).is_file())
            register.assert_called_once()
            self.assertEqual(register.call_args[0][1], "Cormorant Garamond")
        else:
            self.assertEqual(installed, [])

    def test_install_family_downloads_and_wires_job_css(self):
        css = "@font-face { font-family: 'Test Face'; src: url(https://fonts.gstatic.com/t.ttf); }"
        job = presets.default_job()
        with mock.patch.object(fontinstall, "install_system_fonts", return_value=[]):
            result = fontinstall.install_family(
                "Test Face", job, destination=self.root / "portable",
                opener=lambda url, **k: css.encode() if "googleapis" in url else ttf())
        self.assertEqual(result["family"], "Test Face")
        self.assertIn("installed font: Test Face", job.css.extra_css)
        self.assertEqual(result["system_paths"], [])


if __name__ == "__main__":
    unittest.main()
