"""Facade and import smoke tests for the split mdpasses package."""
from __future__ import annotations

import unittest
from pathlib import Path


class MdpassesSplitTest(unittest.TestCase):
    def test_facade_re_exports_pass_api_and_shared_vocabulary(self):
        from mdprint import mdpasses
        from mdprint.mdpasses import blocks, common, quotes, tables

        self.assertEqual(mdpasses._BREAK, '<div class="mdp-break"></div>')
        self.assertIn("lead", mdpasses.NAMED_BLOCKS)
        for name in ("slugify", "_tasks", "_bibliography", "_named_classes", "canonical_label",
                     "_reference_plugin", "_sidenote_plugin", "_use_named_blocks",
                     "_table_widths", "split_caption_label", "_captions_of", "_caption_lines",
                     "_tables", "_clean_footnote_labels", "_figures", "_drop_caps",
                     "_heading_ids_and_toc", "smart_quote_body"):
            self.assertTrue(callable(getattr(mdpasses, name)), name)
        self.assertEqual(mdpasses.slugify("Hello World"), "hello-world")
        self.assertEqual(mdpasses._alpha(27), "aa")
        self.assertEqual(mdpasses._roman(9), "IX")
        self.assertEqual(mdpasses.smart_quote_body('"Hi"', "en", _stats()), "\u201cHi\u201d")
        self.assertTrue(blocks.__doc__ and tables.__doc__ and quotes.__doc__ and common.__doc__)

    def test_split_replaces_monolith_with_focused_modules(self):
        root = Path(__file__).resolve().parent.parent / "mdprint"
        self.assertFalse((root / "mdpasses.py").exists())
        package = root / "mdpasses"
        for name in ("common", "blocks", "tables", "quotes"):
            path = package / f"{name}.py"
            self.assertTrue(path.is_file(), name)
            self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), 500, name)
        self.assertTrue((package / "__init__.py").is_file())


def _stats():
    from mdprint.renderstats import RenderStats

    return RenderStats()


if __name__ == "__main__":
    unittest.main()
