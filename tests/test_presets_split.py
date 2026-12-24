"""Facade and import smoke tests for the presets package."""
from __future__ import annotations

import unittest
from pathlib import Path


class PresetsSplitTest(unittest.TestCase):
    def test_presets_package_and_text_helpers(self):
        from mdprint import presets
        from mdprint.presets import text

        self.assertEqual(presets.columns_text(0), "style default")
        self.assertEqual(presets.columns_text(1), "1 column")
        self.assertEqual(presets.columns_text(4), "4 columns")
        self.assertEqual(presets.kind_text("format"), "look")
        self.assertIsInstance(presets.heading(), dict)
        self.assertTrue(callable(presets.all_presets))
        self.assertTrue(callable(presets.default_job))
        self.assertTrue(callable(presets.get_preset))
        self.assertIs(presets.columns_text, text.columns_text)
        self.assertTrue(text.__doc__)

    def test_presets_is_a_package_with_focused_text_module(self):
        root = Path(__file__).resolve().parent.parent / "mdprint"
        self.assertFalse((root / "presets.py").exists())
        package = root / "presets"
        self.assertTrue((package / "__init__.py").is_file())
        self.assertTrue((package / "text.py").is_file())
        self.assertLess(len((package / "text.py").read_text(encoding="utf-8").splitlines()), 100)


if __name__ == "__main__":
    unittest.main()
