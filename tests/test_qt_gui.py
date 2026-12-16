"""Rebuild regressions for the optional Qt desktop. All printer calls are simulated."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mdprint import pipeline, presets, printout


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
            dialog.return_value.values.return_value = "Proof Printer", 2
            self.window.print_current()
            self.wait_for(lambda: not self.window.active)
            self.assertEqual(printer.call_args.kwargs, {"printer": "Proof Printer", "copies": 2})
            printer.reset_mock()

            def edit_while_confirming():
                self.source.write_text("# Changed during confirmation\n")
                return 1

            dialog.return_value.exec.side_effect = edit_while_confirming
            self.window.print_current()
            printer.assert_not_called()
            self.assertIn("changed", self.window.status.text())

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
