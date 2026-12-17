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

    def test_css_workspace_applies_edits_together_and_updates_sources(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.css_workspace import CssWorkspace

        job = self.window.job
        job.content.variables = {"ink": "navy"}
        job.css.variables = {"--mdp-ink": "teal !important"}
        job.css.extra_css = ":root { --mdp-ink: pink }"
        changes = []
        self.window.settings.job_changed.connect(lambda: changes.append(job.css.extra_css))

        def edit_and_apply():
            dialog = QApplication.activeModalWidget()
            if not isinstance(dialog, CssWorkspace):
                return
            dialog.search.setText("--mdp-ink")
            row = next(i for i in range(dialog.effective.rowCount())
                       if dialog.effective.item(i, 0).text() == "--mdp-ink")
            self.search_hit = not dialog.effective.isRowHidden(row)
            self.checked_origin = dialog.effective.item(row, 3).text()
            dialog.overrides.add("ink", "orange")
            dialog.refresh()
            self.rejected_duplicate = not dialog.buttons.button(dialog.buttons.StandardButton.Ok).isEnabled()
            dialog.overrides.table.removeRow(1)
            dialog.overrides.table.item(0, 1).setText('"quoted; value"')
            dialog.inline.setPlainText("@page { size: A5; }\n:root { --mdp-ink: #123456 }")
            dialog.refresh()
            self.page_warning = dialog.diagnostics.toPlainText()
            self.stylesheet = dialog.assembled.toPlainText()
            dialog.accept()

        QTimer.singleShot(0, edit_and_apply)
        self.window.settings.show_css()
        self.assertTrue(self.search_hit)
        self.assertEqual(self.checked_origin, "CSS overrides")
        self.assertTrue(self.rejected_duplicate)
        self.assertIn("Line 1", self.page_warning)
        self.assertIn("--mdp-ink: #123456", self.stylesheet)
        self.assertEqual(job.content.variables, {"ink": "navy"})
        self.assertEqual(job.css.variables, {"--mdp-ink": '"quoted; value"'})
        self.assertEqual(len(changes), 1)
        self.assertEqual(self.window.settings.rows["css.extra_css"].control.toPlainText(), job.css.extra_css)

        def edit_and_cancel():
            dialog = QApplication.activeModalWidget()
            dialog.inline.clear()
            dialog.reject()

        QTimer.singleShot(0, edit_and_cancel)
        self.window.settings.show_css()
        self.assertEqual(changes, [job.css.extra_css])
        self.assertIn("#123456", job.css.extra_css)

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

    def test_density_comparison_measures_and_applies_selected_columns(self):
        window = self.window
        window.settings.rows["renderer"].control.setCurrentText("auto")
        window.settings.rows["sheet.cover_page"].control.setChecked(True)
        with patch("mdprint.qt_gui.window.QInputDialog.getItem") as choose:
            def choose_five(_parent, _title, _label, options, current, editable):
                self.assertIn("· current", options[current])
                option = next(option for option in options if option.startswith("5 columns"))
                self.assertIn("2 pages · 2 sheets", option)
                self.assertFalse(editable)
                return option, True

            choose.side_effect = choose_five
            window.compare_density()
            self.wait_for(lambda: not window.active)
        choose.assert_called_once()
        self.assertEqual(window.job.content.columns, 5)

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

    def test_content_finding_requires_confirmation_before_printing(self):
        built = self.fake_build()
        built.content_findings.append((0, "A table row is missing from this proof."))
        with patch("mdprint.qt_gui.window.PrintConfirmation") as dialog, \
                patch("mdprint.qt_gui.window.QMessageBox.question") as confirm, \
                patch.object(printout, "print_job_results", return_value=[]) as printer:
            from PySide6.QtWidgets import QMessageBox

            dialog.return_value.exec.return_value = 1
            dialog.return_value.values.return_value = None, 1, "A4"
            confirm.return_value = QMessageBox.StandardButton.No
            self.window.print_current()
            printer.assert_not_called()
            self.assertIn("table row", confirm.call_args.args[2])
            confirm.return_value = QMessageBox.StandardButton.Yes
            self.window.print_current()
            self.wait_for(lambda: not self.window.active)
            printer.assert_called_once()

    def test_span_editor_preserves_fenced_comments_and_CRLF(self):
        from mdprint.qt_gui.span_editor import blocks, with_span

        source = "```\r\n<!-- mdprint:span=1 -->\r\n```\r\n\r\n| A |\r\n|---|\r\n| B |\r\n"
        line = list(blocks(source))[-1][0]
        updated = with_span(source, line, 3)
        self.assertIn("<!-- mdprint:span=3 -->\r\n\r\n| A |", updated)
        self.assertIn("```\r\n<!-- mdprint:span=1 -->", updated)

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

    def test_paired_proof_keeps_its_page_map_while_rebuilding(self):
        from threading import Event

        from mdprint.desktop_state import Finished

        window = self.window
        window.settings.rows["renderer"].control.setCurrentText("vivliostyle")
        previous = self.fake_build()
        plan = window.proof_pair.plan
        self.assertIsNotNone(plan)
        next_sheet, next_reader = self.pdf("next-sheet", 1), self.pdf("next-reader", 1)
        updated = pipeline.BuildResult(source=str(self.source), mode="pages", style="", style_name="",
                                       print_pdf=str(next_sheet), reader_pdf=str(next_reader), logical_pages=1)
        window.settings.rows["mode"].control.setCurrentText("pages")
        release = Event()
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)

        def finish(*_):
            release.wait(5)
            return Finished.capture(updated), scratch

        with patch("mdprint.qt_gui.window.full_proof", side_effect=finish):
            window._start_draft()
            try:
                self.assertFalse(window.proof_progress.isHidden())
                self.assertEqual(window.proof_pair.sheet.path, Path(previous.print_pdf))
                self.assertEqual(window.proof_pair.reader.path, Path(previous.reader_pdf))
                self.assertIs(window.proof_pair.plan, plan)
            finally:
                release.set()
            self.wait_for(lambda: not window.active)
        self.assertTrue(window.proof_progress.isHidden())
        self.assertEqual(window.proof_pair.sheet.path, next_sheet)
        self.assertEqual(window.proof_pair.reader.path, next_reader)
        self.assertIsNot(window.proof_pair.plan, plan)

    def test_print_confirmation_updates_sheet_count_for_copies(self):
        from mdprint.qt_gui.print_dialog import PrintConfirmation

        job = presets.default_job()
        job.sheet.duplex = True
        dialog = PrintConfirmation(self.window, self.pdf("print", 3), job)
        self.assertEqual(dialog.paper_use.text(), "2 sheets")
        dialog.copies.setValue(3)
        self.assertEqual(dialog.paper_use.text(), "6 sheets (2 per copy)")

    def test_print_recipe_reopens_with_updated_presets_and_printer_profile(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QDialog

        from mdprint.qt_gui import calibration, recipes
        from mdprint.qt_gui.print_dialog import PrintConfirmation

        window = self.window
        store = self.root / "recipes.ini"
        window.preferences = QSettings(str(store), QSettings.Format.IniFormat)
        style = presets.default_job()
        style.content.body_size_pt, style.content.leading = 8.5, 1.5
        imposition = presets.default_job()
        imposition.sheet.paper = "A5"
        presets.save_preset("Letterpress text", style, "format")
        presets.save_preset("A5 stock", imposition, "output")
        window.settings.locks.add("content.leading")
        leading = window.job.content.leading
        printer = "Offset room printer"
        key = calibration.profile_key(printer)
        window.preferences.setValue(f"{key}/name", printer)
        window.preferences.setValue(f"{key}/x", 0.5)

        dialog = recipes.RecipeDialog(window, window.job, window.preferences, window.settings.locks, {})
        dialog.name.setText("Room proofs")
        dialog.style.setCurrentText("Letterpress text")
        dialog.imposition.setCurrentText("A5 stock")
        dialog.printer.setCurrentText(printer)
        dialog.save.click()
        references = recipes.saved_recipes(window.preferences)
        self.assertEqual(references["Room proofs"], recipes.Recipe("Letterpress text", "A5 stock", printer))
        self.assertEqual(window.job.calibration_printer, "")
        self.assertIn("Saved Room proofs", dialog.summary.text())
        dialog.deleteLater()

        style.content.body_size_pt = 9.0
        presets.save_preset("Letterpress text", style, "format")
        window.preferences = QSettings(str(store), QSettings.Format.IniFormat)
        window.preferences.setValue(f"{key}/x", -0.75)

        def reopen(saved_dialog):
            saved_dialog.pick.setCurrentText("Room proofs")
            saved_dialog.accept()
            return saved_dialog.result()

        with patch.object(recipes.RecipeDialog, "exec", new=reopen):
            window.choose_recipe()
        self.assertEqual(window.job.inputs, [canonical(self.source)])
        self.assertEqual(window.job.sheet.paper, "A5")
        self.assertEqual(window.job.content.body_size_pt, 9.0)
        self.assertEqual(window.job.content.leading, leading)
        self.assertEqual(window.job.calibration_x_mm, -0.75)
        with patch.object(printout, "available", return_value={"sumatrapdf": False, "lp": True}):
            confirmation = PrintConfirmation(window, self.pdf("recipe-proof", 1), window.job)
        self.assertEqual(confirmation.values()[0], printer)
        confirmation.reject()
        self.assertEqual(confirmation.result(), QDialog.DialogCode.Rejected)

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

    def test_flow_preview_uses_the_reader_snapshot_and_never_changes_the_pdf(self):
        import pymupdf as fitz

        from mdprint.qt_gui.flow_preview import MODES, FlowPreview
        from mdprint.qt_gui.work import geometry_for
        from mdprint.units import PT_PER_MM

        window = self.window
        window.settings.rows["content.columns"].control.setText("4")
        geometry = geometry_for(window.job)
        path = self.root / "flow.pdf"
        with fitz.open() as pdf:
            for label in ("First proof page", "Second proof page"):
                page = pdf.new_page(width=geometry.page_w_mm * PT_PER_MM, height=geometry.page_h_mm * PT_PER_MM)
                page.insert_text((330, 40), label)
                page.insert_text((28, 180), "Read this next.")
            pdf.save(path)
        original = path.read_bytes()
        window.reader.open(path)
        window.reader.jump(1)
        window.reader_geometry = geometry

        def inspect(dialog):
            self.assertEqual(dialog.page.value(), 2)
            self.assertEqual(len(dialog.canvas.columns), 4)
            self.assertEqual(len(dialog.canvas.blocks), 2)
            self.assertGreater(dialog.canvas.blocks[0].x0, dialog.canvas.blocks[1].x0)
            self.assertTrue(dialog.canvas.gaps)
            for label in MODES:
                dialog.mode.setCurrentText(label)
                self.assertEqual(dialog.canvas.mode, label)
                self.assertFalse(dialog.canvas.grab().isNull())
            dialog.page.setValue(1)
            self.assertEqual(len(dialog.canvas.blocks), 2)

        with patch.object(FlowPreview, "exec", new=inspect):
            window.show_text_flow()
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(window.reader.nav.currentPage(), 1)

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

    def test_css_workspace_extended_inspector_labels_filters_and_override_removal(self):
        from mdprint import cssbuild
        from mdprint.qt_gui.css_workspace import CssWorkspace

        job = presets.default_job()
        job.content.link_color = "#123456"
        job.content.quote_bg = "#f4f1e8"
        values = cssbuild.override_vars(job, __import__("mdprint").styles.get_style(None),
                                        __import__("mdprint").geometry.resolve(
                                            job, __import__("mdprint").styles.get_style(None)))
        self.assertEqual(values["--mdp-link-color"], "#123456")
        self.assertEqual(values["--mdp-quote-bg"], "#f4f1e8")
        job.css.variables = {"--mdp-custom-test": "7mm"}
        workspace = CssWorkspace(self.window, job)
        self.addCleanup(workspace.deleteLater)
        table = workspace.effective

        def row_for(name):
            for row in range(table.rowCount()):
                if table.item(row, 0).text() == name:
                    return row
            return -1

        body = row_for("--mdp-body-font")
        self.assertGreaterEqual(body, 0)
        self.assertEqual(table.item(body, 1).text(), "Font family")
        quote = row_for("--mdp-quote-bg")
        self.assertGreaterEqual(quote, 0)
        self.assertEqual(table.item(quote, 1).text(), "Quote background")
        custom = row_for("--mdp-custom-test")
        self.assertGreaterEqual(custom, 0)
        self.assertEqual(table.item(custom, 3).text(), "CSS overrides")
        workspace.source_filter.setCurrentText("CSS overrides")
        self.assertFalse(table.isRowHidden(custom))
        self.assertTrue(table.isRowHidden(body))
        self.assertIn("shown", workspace.count.text())
        workspace.source_filter.setCurrentText("All sources")
        table.selectRow(custom)
        workspace.remove_override()
        self.assertNotIn("--mdp-custom-test", workspace.overrides.values())

    def test_export_sheet_map_svg_and_rebuild_bundle(self):
        import zipfile
        from unittest.mock import patch

        window = self.window
        svg = self.root / "map.svg"
        with patch("mdprint.qt_gui.window.QFileDialog.getSaveFileName", return_value=(str(svg), "")):
            window.export_map_svg()
        self.assertTrue(svg.is_file())
        self.assertIn("<svg", svg.read_text(encoding="utf-8")[:200])

        self.fake_build()
        bundle = self.root / "bundle.zip"
        with patch("mdprint.qt_gui.window.QFileDialog.getSaveFileName", return_value=(str(bundle), "")):
            window.export_bundle()
        self.assertTrue(bundle.is_file())
        with zipfile.ZipFile(bundle) as archive:
            self.assertIn("job.json", archive.namelist())
            self.assertIn("README.txt", archive.namelist())
        self.assertIn("Saved rebuild bundle", window.status.text())

    def test_recent_jobs_and_preset_management_actions(self):
        from unittest.mock import patch

        window = self.window
        job_path = self.root / "saved.job.json"
        with patch("mdprint.qt_gui.window.QFileDialog.getSaveFileName", return_value=(str(job_path), "")):
            window.save_job()
        self.assertIn(canonical(job_path), window.preferences.value("recent_jobs"))
        recent = window._recent_jobs()
        option = Path(recent[0]).name + " — " + recent[0]
        with patch("mdprint.qt_gui.window.QInputDialog.getItem", return_value=(option, True)):
            window.open_recent_job()
        self.assertTrue(job_path.is_file())

        presets.save_preset("my-look", window.job, kind="format")
        window.settings.refresh_catalog()
        with patch("mdprint.qt_gui.window.QInputDialog.getItem", return_value=("my-look", True)), \
                patch("mdprint.qt_gui.window.QInputDialog.getText", return_value=("my-look-2", True)):
            window.rename_preset()
        self.assertIn("my-look-2", presets.all_presets())
        with patch("mdprint.qt_gui.window.QInputDialog.getItem", return_value=("my-look-2", True)), \
                patch("mdprint.qt_gui.window.QMessageBox.question",
                      return_value=__import__("PySide6.QtWidgets", fromlist=["QMessageBox"]).QMessageBox.StandardButton.Yes):
            window.delete_preset()
        self.assertNotIn("my-look-2", presets.all_presets())

    def test_style_sidebar_tabs_variables_panel_live_type_and_preset_lists(self):
        from mdprint import presets

        window = self.window
        titles = [window.settings.tabs.tabText(i) for i in range(window.settings.tabs.count())]
        self.assertEqual(titles, ["Imposition", "Output", "Type", "Page", "Blocks",
                                  "Style", "Document", "Variables"])
        for group in ("output", "format"):
            listing = window.preset_lists[group]
            self.assertEqual(listing.count(), len(presets.all_presets(group)))
        panel = window.settings.variables_panel
        self.assertIsNotNone(panel)
        panel.refresh(window.job)
        self.assertGreater(panel.table.rowCount(), 10)
        self.assertIn("variables", panel.count.text())
        self.assertIn("--mdp-", panel.table.item(0, 0).text())
        self.assertTrue(panel.table.item(0, 1).text())
        self.assertGreaterEqual(window.preview.indexOf(window.live), 0)
        self.assertEqual(window.preview.tabText(window.preview.indexOf(window.live)), "Live type (1:1)")
        self.assertGreaterEqual(window.live.view.zoomFactor(), 1.0)
        window.settings.search.setText("heading")
        self.assertIn("(", window.settings.tabs.tabText(titles.index("Type")))
        window.settings.search.clear()
