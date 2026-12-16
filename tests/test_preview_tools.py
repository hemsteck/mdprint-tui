"""The preview pane's proof-reader tools, asserted by reading widget state back.

Five things the pane gained: a `page / total` navigator, search inside the rendered pages
(Ctrl+F, hits drawn on the canvas, Escape clears), print-from-the-preview through the ONE
shared path (`printout.print_job_results`), a changed-page mark since the previous build of the
same input (via `mdprint.pdfdiff`), and a visible label naming which of the three things is
on screen — a type sample (no imposition), the imposed sheet, or the reading copy.

Every test builds the window under `MDPRINT_TEST_MODE=1` (set by `tests/__init__.py`), drives
real methods, and reads the result off the widgets — never intent.  The "built documents" are
real PDFs made with PyMuPDF, so nothing here waits on a browser render.

Run:  cd <project root> && MDPRINT_NO_TEST_LOCK=1 .venv/Scripts/python.exe -m unittest \
        tests.test_preview_tools -v
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as fitz

from mdprint import pipeline, printout
from mdprint.gui.app import compare_builds
from tests.test_gui import GuiTestCase


def text_pdf(path: Path, page_texts) -> Path:
    """A PDF with one line of text per page — a stand-in for a built document."""
    doc = fitz.open()
    for text in page_texts:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 96), text, fontsize=16)
    doc.save(str(path))
    doc.close()
    return path


def built_result(pdf: Path, source: str = "doc.md") -> pipeline.BuildResult:
    """The part of a build result the print and change paths read: the print PDF."""
    return pipeline.BuildResult(source=source, mode="pages", style="style",
                                style_name="Style", print_pdf=str(pdf))


class PageNavigatorTest(GuiTestCase):
    """`page / total` for the current source, an entry that jumps, and keyboard paging."""

    def test_the_navigator_shows_the_page_over_the_whole_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf", [f"p{i}" for i in range(6)]),
                                    None)
            self.assertEqual(app.preview.var_page.get(), "1")
            self.assertEqual(app.preview.label_pages.cget("text"), "/ 6")
            self.assertEqual(app.preview.page_total(), 6)
            self.assertEqual(str(app.preview.nav_entry.cget("state")), "normal")

    def test_the_entry_jumps_and_the_page_in_view_moves(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf", [f"p{i}" for i in range(6)]),
                                    None)
            before = app.preview.var_page.get()
            app.preview.var_page.set("4")
            app.preview._nav_jump()                         # Enter in the entry
            self.assertEqual(before, "1")
            self.assertEqual(app.preview.index, 3)           # 0-based page 4
            self.assertEqual(app.preview.var_page.get(), "4")
            app.preview.page_last()
            self.assertEqual(app.preview.var_page.get(), "6")
            app.preview.page_first()
            self.assertEqual(app.preview.var_page.get(), "1")

    def test_it_degrades_honestly_with_no_document(self):
        app = self.make_app()
        self.assertEqual(app.preview.page_total(), 0)
        self.assertEqual(str(app.preview.nav_entry.cget("state")), "disabled")
        self.assertEqual(app.preview.label_pages.cget("text"), "/ –")
        app.preview.var_page.set("3")                        # a jump with nothing to jump to
        app.preview._nav_jump()
        self.assertEqual(app.preview.index, 0)               # unchanged, no crash

    def test_home_end_pageup_pagedown_are_bound_and_page_the_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf", [f"p{i}" for i in range(6)]),
                                    None)
            for seq in ("<Home>", "<End>", "<Prior>", "<Next>"):
                self.assertTrue(app.preview.canvas.bind(seq), f"{seq} not bound")
            app.preview.page_forward()
            self.assertEqual(app.preview.index, 1)
            app.preview.page_back()
            self.assertEqual(app.preview.index, 0)
            app.preview.page_last()
            self.assertEqual(app.preview.index, 5)
            app.preview.page_first()
            self.assertEqual(app.preview.index, 0)


class SearchTest(GuiTestCase):
    """Ctrl+F: search the shown source, count the hits, jump to them, clear on Escape."""

    def test_search_finds_a_known_word_counts_and_jumps(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf",
                                             ["Intro", "a zebra here", "middle",
                                              "zebra again", "end", "last zebra"]), None)
            count = app.preview.run_search("zebra")
            self.assertEqual(count, 3)
            self.assertEqual(app.preview.label_search.cget("text"), "1 of 3")
            self.assertEqual(app.preview.index, 1)           # the page of the first hit
            app.preview.search_next(1)
            self.assertEqual(app.preview.label_search.cget("text"), "2 of 3")
            self.assertEqual(app.preview.index, 3)           # the page of the second hit
            # the hit rectangles are drawn on the canvas for the page in view
            self.assertGreaterEqual(len(app.preview.canvas.find_withtag("search_hit")), 1)

    def test_escape_clears_the_hits(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf", ["x", "zebra"]), None)
            self.assertEqual(app.preview.run_search("zebra"), 1)
            self.assertEqual(len(app.preview._hits), 1)
            self.assertEqual(app.preview.close_search(), "break")   # Escape / the ✕
            self.assertEqual(app.preview._hits, [])
            self.assertEqual(app.preview.canvas.find_withtag("search_hit"), ())
            self.assertEqual(app.preview.var_search.get(), "")
            self.assertEqual(app.preview.label_search.cget("text"), "")

    def test_a_word_that_is_not_there_reports_no_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf", ["alpha"]), None)
            self.assertEqual(app.preview.run_search("nothinghere"), 0)
            self.assertEqual(app.preview.label_search.cget("text"), "no matches")


class PrintFromPreviewTest(GuiTestCase):
    """Print the sheet through `printout.print_job_results` — never the reading copy."""

    def test_print_is_routed_to_the_shared_path_with_the_print_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            printer_pdf = text_pdf(Path(tmp) / "doc_pages.pdf", ["one"])
            reader_pdf = text_pdf(Path(tmp) / "doc_pages_Leseseiten.pdf", ["one, reading"])
            app.last_results = [built_result(printer_pdf)]
            app.preview.set_sources(printer_pdf, reader_pdf)
            report = {"ok": True, "pdf": printer_pdf.name, "tool": "sumatrapdf",
                      "printer": "ACME LJ", "paper": "A4", "command": "x", "dry_run": False,
                      "status": "exit 0", "message": "sent"}
            app.workflow.complete(app._collect(), app.last_results[-1].print_pdf)
            with mock.patch("mdprint.gui.printing.PrintDialog") as dialog, \
                    mock.patch.object(printout, "print_job_results", return_value=[report]) as stub:
                dialog.return_value.result = ("ACME LJ", 2)
                app.action_print_preview()
            self.assertTrue(stub.called, "print must go through printout.print_job_results")
            sent = stub.call_args[0][1]                       # the results list it was given
            self.assertEqual(sent[0].print_pdf, str(printer_pdf))
            self.assertNotEqual(sent[0].print_pdf, str(reader_pdf))
            self.assertIn("ACME LJ", app.log.text.get("1.0", "end"))
            self.assertEqual(app.var_status.get(), "sent to ACME LJ")

    def test_nothing_built_says_so_and_prints_nothing(self):
        app = self.make_app()
        with mock.patch.object(printout, "print_job_results") as stub:
            app.action_print_preview()
        stub.assert_not_called()
        self.assertEqual(app.var_status.get(), "nothing to print")
        self.assertIn("Nothing to print", app.log.text.get("1.0", "end"))

    def test_the_preview_print_button_is_shared_with_the_old_print_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.last_results = [built_result(text_pdf(Path(tmp) / "doc_pages.pdf", ["one"]))]
            report = {"ok": True, "pdf": "doc_pages.pdf", "tool": "shell", "printer": "",
                      "paper": "A4", "command": "y", "dry_run": False,
                      "status": "sent", "message": "sent"}
            app.workflow.complete(app._collect(), app.last_results[-1].print_pdf)
            with mock.patch("mdprint.gui.printing.PrintDialog") as dialog, \
                    mock.patch.object(printout, "print_job_results", return_value=[report]) as stub:
                dialog.return_value.result = ("ACME LJ", 2)
                app.action_print()                            # the older Ctrl+Shift+P action
            self.assertTrue(stub.called, "the old print action must use the one print path")


class BuildChangeMarksTest(GuiTestCase):
    """Which pages moved since the previous build of the same input (via pdfdiff)."""

    def test_the_comparison_reuses_pdfdiff(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = text_pdf(Path(tmp) / "b1.pdf", ["one", "two", "three", "four"])
            after = text_pdf(Path(tmp) / "b2.pdf", ["one", "TWO", "three", "FOUR"])
            self.assertEqual(compare_builds(before, after), (4, [1, 3]))
            self.assertEqual(compare_builds(before, before), (4, []))
            self.assertEqual(compare_builds(Path(tmp) / "gone.pdf", after), (0, []))

    def test_the_changed_page_count_after_a_second_build_with_a_changed_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = self.make_app()
            first = text_pdf(tmp / "doc_pages.pdf",
                             ["one", "two", "three", "four", "five", "six"])
            app._build_done([built_result(first)], [])
            self.assertNotIn("differ", app.var_status.get(),
                             "a first build has no previous build — it must say nothing")

            app.job.content.columns = 3                       # a setting changed
            second = text_pdf(tmp / "doc_pages_2.pdf",
                              ["one", "TWO changed", "three", "FOUR changed", "five", "six"])
            app._build_done([built_result(second)], [])

            self.assertEqual(app.var_status.get(),
                             "2 of 6 pages differ from the last build")
            self.assertEqual(app.preview._changed_pages, {1, 3})
            # and the pages in view carry the mark
            app.preview.goto_page(2)
            self.assertGreaterEqual(len(app.preview.canvas.find_withtag("changed_hit")), 1)


class SourceLabelTest(GuiTestCase):
    """A visible label naming which of the three things is on screen."""

    def test_the_label_names_each_of_the_three_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            printer_pdf = text_pdf(Path(tmp) / "doc.pdf", ["one"])
            reader_pdf = text_pdf(Path(tmp) / "doc_Leseseiten.pdf", ["one, reading"])
            app.preview.set_sources(printer_pdf, reader_pdf)

            # 1) the imposed print sheet
            self.assertEqual(app.preview.source_kind(), "print")
            print_label = app.preview.source_label_text()
            self.assertIn("imposed", print_label)

            # 2) the reading copy
            app.preview.var_source.set("reader")
            app.preview._source_changed()
            self.assertEqual(app.preview.source_kind(), "reader")
            self.assertIn("not imposed", app.preview.source_label_text())

            # 3) the type sample — the label must say the imposition is absent
            app.live.set_sources(printer_pdf, None)
            self.assertEqual(app.live.source_kind(), "sample")
            sample_label = app.live.source_label_text()
            self.assertIn("Type sample", sample_label)
            self.assertIn("imposition", sample_label.lower())
            self.assertIn("NO", sample_label)

    def test_the_label_is_a_visible_widget_not_a_tooltip(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(text_pdf(Path(tmp) / "doc.pdf", ["one"]), None)
            self.assertTrue(app.preview.label_source.winfo_manager(),
                            "the source label must be packed (a visible label)")
            self.assertEqual(app.preview.var_source_label.get(),
                             app.preview.source_label_text())

    def test_a_type_sample_pane_has_no_print_button(self):
        app = self.make_app()
        self.assertFalse(hasattr(app.live, "btn_print"),
                         "a type sample must not offer to print the sheet")
        self.assertTrue(hasattr(app.preview, "btn_print"))


if __name__ == "__main__":
    unittest.main()
