"""The preview pane shows the page in view, not the whole document.

Run:  cd <project root> && .venv/Scripts/python.exe -m unittest tests.test_preview_scope -v
"""
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

try:
    import tkinter as tk
except ImportError:                                     # pragma: no cover
    tk = None

from mdprint.gui.widgets import PdfPreview


def make_pdf(path: Path, pages: int) -> Path:
    doc = fitz.open()
    for index in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 96), f"Seite {index + 1}", fontsize=18)
    doc.save(str(path))
    doc.close()
    return path


@unittest.skipUnless(tk is not None, "no Tk available")
class PreviewScopeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="mdprint_preview_scope_")
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.pdf = make_pdf(self.root / "doc.pdf", 8)
        try:
            self.window = tk.Tk()
        except tk.TclError as exc:                      # pragma: no cover
            self.skipTest(f"no display: {exc}")
        self.window.withdraw()
        self.addCleanup(self.window.destroy)

    def pane(self) -> PdfPreview:
        pane = PdfPreview(self.window, scratch=self.root)
        pane.pack()
        self.window.update_idletasks()
        return pane

    def test_default_source_is_the_print_sheet(self):
        """The sheet you send to the printer is the default, not the reader copy."""
        self.assertEqual(self.pane().var_source.get(), "print")

    def test_only_the_page_in_view_is_loaded(self):
        pane = self.pane()
        count = pane.load_pdf(self.pdf)
        self.assertEqual(count, 1, "the pane must hold one page by default")
        self.assertEqual(pane.doc_pages, 8, "the real document length is still known")
        self.assertIn("all pages", pane.label_info.cget("text"),
                      "the label must point at the toggle when pages are hidden")

    def test_the_toggle_loads_the_whole_document(self):
        pane = self.pane()
        pane.load_pdf(self.pdf)
        self.assertEqual(pane.page_count, 1)
        pane.var_all_pages.set(True)
        pane._pages_scope_changed()
        self.assertEqual(pane.page_count, 8)
        self.assertNotIn("all pages", pane.label_info.cget("text"),
                         "with every page loaded there is nothing to point at")

    def test_scope_is_part_of_the_cache_identity(self):
        """Re-showing the same PDF with a different scope must not keep the old limit."""
        pane = self.pane()
        pane.load_pdf(self.pdf)
        pane.var_all_pages.set(True)
        pane.load_pdf(self.pdf)
        self.assertEqual(pane.page_count, 8)

    def test_stepping_does_nothing_with_a_single_page(self):
        pane = self.pane()
        pane.load_pdf(self.pdf)
        pane.step(1)
        pane.step(1)
        self.assertEqual(pane.index, 0, "there is only one page to stand on")
        pane.var_all_pages.set(True)
        pane._pages_scope_changed()
        pane.step(1)
        self.assertEqual(pane.index, 1, "with all pages loaded stepping works again")

    def test_spread_needs_two_loaded_pages(self):
        pane = self.pane()
        pane.load_pdf(self.pdf)
        pane.var_spread.set(True)
        pane._render_current()
        self.assertEqual(pane.spread_indices(), [0], "one page cannot be a spread")
        pane.var_all_pages.set(True)
        pane._pages_scope_changed()
        pane.var_spread.set(True)
        pane._render_current()
        self.assertEqual(len(pane.spread_indices()), 2)

    def test_explicit_limit_still_wins(self):
        """Callers that pass a limit (tests, tools) are not overridden by the toggle."""
        pane = self.pane()
        pane.var_all_pages.set(True)
        self.assertEqual(pane.load_pdf(self.pdf, max_pages=3), 3)


if __name__ == "__main__":
    unittest.main()
