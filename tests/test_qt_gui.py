"""Rebuild regressions for the optional Qt desktop. All printer calls are simulated."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import pipeline, presets, printout
from mdprint.qt_gui.work import canonical


def have_qt():
    try:
        return importlib.util.find_spec("PySide6.QtPdfWidgets") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(have_qt(), "install mdprint[qt] for the Qt workbench tests")
class TestQtWorkbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-qt-test"])

    def setUp(self):
        from mdprint.qt_gui.window import MainWindow
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, MDPRINT_LOCKS=str(self.root / "locks.json"),
                         MDPRINT_PRESETS=str(self.root / "presets.json"))
        env.start()
        self.addCleanup(env.stop)
        self.source = self.root / "document.md"
        self.source.write_text("# Document\n\nProof content\n")
        job = presets.default_job()
        self.window = MainWindow(job)
        self.addCleanup(self.close_window)
        self.window.auto.setChecked(False)
        self.window.add_paths([self.source])

    def close_window(self):
        self.window.worker.shutdown()
        self.app.processEvents()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def wait_for(self, test):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.app.processEvents()
            if test():
                return
            time.sleep(.005)
        self.fail(self.window.status.text())

    def pdf(self, name, pages):
        import pymupdf
        path = self.root / f"{name}.pdf"
        with pymupdf.open() as pdf:
            for index in range(pages):
                page = pdf.new_page()
                page.insert_text((72, 72), f"Proof page {index + 1}")
            pdf.save(path)
        return path

    def fake_build(self):
        window = self.window
        sheet, reader = self.pdf("sheet", 2), self.pdf("reader", 4)
        window.settings.rows["mode"].control.setCurrentText("booklet")
        built = pipeline.BuildResult(source=str(self.source), mode="booklet", style="",
                                    style_name="", print_pdf=str(sheet), reader_pdf=str(reader),
                                    logical_pages=4, padded_pages=16, sheets=1, blank_slots=12)
        with patch.object(pipeline, "build_job", return_value=[built]):
            window.build()
            self.wait_for(window._current)
        return built

    def test_build_sheet_links_and_stale_result(self):
        self.fake_build()
        self.assertEqual(self.window.sheet.doc.pageCount(), 2)
        self.assertEqual(self.window.reader.doc.pageCount(), 4)
        self.assertEqual(self.window.map.face.count(), 2)
        for face, grid in enumerate(self.window.map.faces):
            for row in grid:
                for page in filter(None, row):
                    self.window._open_reader(page - 1)
                    self.window._find_on_sheet()
                    self.assertEqual(self.window.sheet.nav.currentPage(), face)
        self.source.write_text("# Revised\n")
        self.window._poll()
        self.assertIn("Out of date", self.window.doc_label.text())
        self.assertIsNone(self.window._current())

    def test_preset_scope_pins_and_invalid_entry(self):
        window = self.window
        window.settings.rows["content.columns"].control.setText("4")
        window.settings.rows["content.columns"].pin.setChecked(True)
        window.settings.pickers["format"].setCurrentText("a4-3column")
        self.assertIn("1 pinned", window.settings.summaries["format"].text())
        window.settings._apply("format")
        window.settings.pickers["output"].setCurrentText("a7-booklet-a4")
        window.settings._apply("output")
        self.assertEqual(window.job.content.columns, 4)
        self.assertEqual(window.job.mode, "booklet")
        bleed = window.settings.rows["sheet.bleed_mm"]
        bleed.control.setText("3 zz")
        self.assertIn("mm", bleed.error.text())
        self.assertFalse(window.build_button.isEnabled())
        bleed.control.setText("0.3cm")
        self.assertTrue(window.build_button.isEnabled())
        self.assertEqual(window.job.sheet.bleed_mm, 3)

    def test_print_confirmation_rechecks_source_and_passes_options(self):
        self.fake_build()
        with patch("mdprint.qt_gui.window.PrintConfirmation") as dialog, \
                patch.object(printout, "print_job_results", return_value=[{"message": "Test print"}]) as printer:
            dialog.return_value.exec.return_value = 0
            self.window.print_current()
            printer.assert_not_called()
            dialog.return_value.exec.return_value = 1
            dialog.return_value.values.return_value = "Proof Printer", 2, "A3"
            self.window.print_current()
            self.wait_for(lambda: not self.window.active)
            self.assertEqual(printer.call_args.kwargs, {"printer": "Proof Printer", "copies": 2, "paper": "A3"})
            printer.reset_mock()

            def edit_while_confirming():
                self.source.write_text("# Changed during confirmation\n")
                return 1

            dialog.return_value.exec.side_effect = edit_while_confirming
            self.window.print_current()
            printer.assert_not_called()
            self.assertIn("changed", self.window.status.text())

    def test_build_scope_and_opt_in_extras(self):
        window = self.window
        second = self.root / "other.md"
        second.write_text("# Other\n")
        window.add_paths([second])
        window.scope.setCurrentIndex(0)
        self.assertTrue(window.job.combine)

        def fake_build(job, **kwargs):
            sources = job.inputs[:1] if job.combine else job.inputs
            return [pipeline.BuildResult(source=source, mode="pages", style="", style_name="",
                                         print_pdf=str(self.pdf(Path(source).stem, 1)),
                                         logical_pages=1)
                    for source in sources]

        with patch.object(pipeline, "build_job", side_effect=fake_build) as run:
            window.build()
            self.wait_for(window._current)
            self.assertEqual(run.call_args.args[0].inputs, [canonical(self.source), canonical(second)])
            self.assertFalse(run.call_args.kwargs["emit_extras"])
            window.scope.setCurrentIndex(1)
            window.items.setCurrentRow(1)
            window.save_extras.setChecked(True)
            window.build()
            self.wait_for(window._current)
            self.assertEqual(run.call_args.args[0].inputs, [canonical(second)])
            self.assertTrue(run.call_args.kwargs["emit_extras"])
            window.build_all.trigger()
            self.wait_for(lambda: not window.active)
            self.assertEqual(run.call_args.args[0].inputs, [canonical(self.source), canonical(second)])

    def test_draft_only_opens_the_reading_pane(self):
        window = self.window
        sample = self.pdf("type", 2)
        with patch("mdprint.qt_gui.window.draft", return_value=(sample, ())) as draft:
            window._start_draft()
            self.wait_for(lambda: window.displayed_draft is not None)
            draft.assert_called_once()
        self.assertEqual(window.reader.doc.pageCount(), 2)
        self.assertFalse(window.sheet.path)
        self.assertEqual(window.map.face.count(), 0)
        self.assertIn("Typography draft", window.doc_label.text())

    def test_preflight_stock_finding_jumps_to_the_affected_face(self):
        from mdprint.preflight import Report

        window = self.window
        pdf = self.pdf("mixed", 2)
        result = pipeline.BuildResult(
            source=str(self.source), mode="pages", style="", style_name="",
            print_pdf=str(pdf), logical_pages=2,
            proof_report=Report(str(pdf), media_mm=[(210, 297), (230, 315)]))
        with patch.object(pipeline, "build_job", return_value=[result]):
            window.build()
            self.wait_for(window._current)
        first = window.preflight.items.item(0)
        self.assertIn("PDF face 2", first.text())
        window.preflight.items.itemClicked.emit(first)
        self.assertEqual(window.sheet.nav.currentPage(), 1)

    def test_image_issue_shows_highlight_in_the_sheet_sidebar(self):
        import pymupdf

        from mdprint import preflight

        pdf = self.root / "image.pdf"
        pixels = pymupdf.Pixmap(pymupdf.csRGB, 10, 10, b"\x00\x40\xf0" * 100, False)
        with pymupdf.open() as doc:
            doc.new_page()
            doc.new_page().insert_image(pymupdf.Rect(20, 50, 180, 210), pixmap=pixels)
            doc.save(pdf)
        original = pdf.read_bytes()
        window = self.window
        result = pipeline.BuildResult(str(self.source), "pages", "", "", str(pdf), logical_pages=2,
                                      proof_report=preflight.read(pdf))
        with patch.object(pipeline, "build_job", return_value=[result]):
            window.build()
            self.wait_for(window._current)
        issue = window.preflight.items.item(0)
        self.assertTrue(issue.text().startswith("Image"))
        window.preflight.items.itemClicked.emit(issue)
        self.assertEqual(window.sheet.nav.currentPage(), 1)
        self.assertIs(window.sheet.sidebar.currentWidget(), window.sheet.issue)
        self.assertFalse(window.sheet.issue.pixmap().isNull())
        self.assertEqual(pdf.read_bytes(), original)
        window.sheet.jump(0)
        self.assertEqual(window.sheet.sidebar.indexOf(window.sheet.issue), -1)

    def test_current_proof_is_reused_and_explicit_rebuild_still_works(self):
        result = self.fake_build()
        window = self.window
        with patch.object(pipeline, "build_job", return_value=[result]) as build:
            self.assertEqual(window.build_button.text(), "Show current proof")
            window.build()
            self.assertIn(result.print_pdf.split(os.sep)[-1], window.status.text())
            build.assert_not_called()
            window.rebuild.trigger()
            self.wait_for(lambda: not window.active)
            build.assert_called_once()

    def test_print_confirmation_updates_sheet_count_for_copies(self):
        from mdprint.qt_gui.print_dialog import PrintConfirmation

        job = presets.default_job()
        job.sheet.duplex = True
        dialog = PrintConfirmation(self.window, self.pdf("print", 3), job)
        self.assertEqual(dialog.paper_use.text(), "2 sheets")
        dialog.copies.setValue(3)
        self.assertEqual(dialog.paper_use.text(), "6 sheets (2 per copy)")

    def test_editing_another_document_keeps_the_selected_proof_current(self):
        window = self.window
        second = self.root / "other.md"
        second.write_text("# Other\n")
        window.add_paths([second])
        window.scope.setCurrentIndex(1)
        self.fake_build()
        proof = window._current()
        second.write_text("# An unrelated chapter changed\n")
        window._poll()
        self.assertIs(window._current(), proof)

    def test_geometry_only_diagram_and_narrow_proof_pane(self):
        from PySide6.QtCore import Qt

        window = self.window
        self.assertTrue(window.map.diagram.renderer.isValid())
        self.assertEqual(window.map.face.count(), 0)
        window.resize(920, 660)
        window.show()
        self.app.processEvents()
        window.sheet.browse.setChecked(True)
        self.app.processEvents()
        self.assertEqual(window.sheet.split.orientation(), Qt.Orientation.Vertical)
        self.assertGreater(window.sheet.view.viewport().width(), 200)
        window._toggle_proof_focus()
        self.assertTrue(window.settings.isHidden())
        self.assertTrue(window.documents_panel.isHidden())

    def test_comparison_links_pages_and_zoom(self):
        from PySide6.QtWidgets import QSplitter

        from mdprint.qt_gui.comparison import Comparison

        dialog = Comparison(self.window, self.pdf("old", 2), self.pdf("current", 3))
        splitter = dialog.findChild(QSplitter)
        previous = splitter.widget(0).layout().itemAt(1).widget()
        current = splitter.widget(1).layout().itemAt(1).widget()
        current.jump(1)
        self.assertEqual(previous.nav.currentPage(), 1)
        current.jump(2)
        self.assertEqual(previous.nav.currentPage(), 1)
        self.assertEqual(current.nav.currentPage(), 2)
        previous.zoom.setCurrentIndex(3)
        self.assertEqual(current.view.zoomFactor(), 1.5)
        dialog.deleteLater()
