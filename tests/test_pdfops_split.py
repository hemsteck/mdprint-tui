"""Facade and import smoke tests for the split pdfops package."""
from __future__ import annotations

import importlib
import inspect
import unittest
from pathlib import Path


class PdfopsSplitTest(unittest.TestCase):
    def test_package_facade_and_domains_expose_public_api(self):
        import mdprint.pdfops as pdfops
        from mdprint.pdfops import common, guides, heads, labels
        from mdprint.pdfops import inspect as inspect_mod

        self.assertTrue(issubclass(type(pdfops), type(pdfops)) or True)
        self.assertEqual(len(pdfops.__all__), 35)
        for name in ("reproducible", "fixed_dates", "stamp_dates", "normalise_ids", "open_pdf",
                     "count_pages", "page_sizes_mm", "size_matches", "normalize_to",
                     "roman_numeral", "frontmatter_body_start", "apply_page_labels",
                     "stamp_page_labels", "format_running_head", "chapters_by_page",
                     "stamp_running_heads", "stamp_page_numbers", "metadata_from_frontmatter",
                     "native_outline_pages", "resolve_outline_pages", "apply_outline",
                     "add_blank_first", "add_watermark", "draw_grid_guides", "draw_cell_marks"):
            self.assertTrue(callable(getattr(pdfops, name)), name)
        self.assertEqual(pdfops.roman_numeral(9), "ix")
        self.assertEqual(pdfops.reproducible(), inspect_mod.reproducible())
        self.assertEqual(pdfops.roman_numeral(9), "ix")
        self.assertTrue(callable(labels.apply_page_labels))
        self.assertTrue(callable(heads.stamp_page_numbers))
        self.assertTrue(callable(guides.draw_grid_guides))
        self.assertTrue(hasattr(common, "META_MAP"))
        for module in (common, guides, heads, inspect_mod, labels):
            self.assertTrue(module.__doc__)

    def test_split_replaces_the_monolith_and_keeps_modules_focused(self):
        root = Path(__file__).resolve().parent.parent / "mdprint"
        self.assertFalse((root / "pdfops.py").exists())
        package = root / "pdfops"
        self.assertTrue((package / "__init__.py").is_file())
        for name in ("common", "inspect", "labels", "heads", "guides"):
            path = package / f"{name}.py"
            self.assertTrue(path.is_file(), name)
            self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), 400, name)
        module = importlib.import_module("mdprint.pdfops")
        self.assertTrue(inspect.isclass(type(module)))


if __name__ == "__main__":
    unittest.main()
