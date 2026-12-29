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

    def test_sizing_rule_and_matched_declarations_keep_print_context(self):
        from mdprint.qt_gui.css_inspection import matched_declarations
        from mdprint.qt_gui.sizing import sizing_rule

        rule = sizing_rule("table td", {"min-width": "8mm", "font-size": "7pt"})
        html = "<html><body><table><tr><td>Cell</td></tr></table></body></html>"
        clauses = matched_declarations(html, "td", f"@media print {{{rule}}}\np {{color: blue}}")
        self.assertEqual(len(clauses), 1)
        self.assertEqual(clauses[0][2], ("@media print",))
        self.assertIn("min-width: 8mm", clauses[0][3])
        self.assertIsNone(matched_declarations(html, "h2", rule))
        with self.assertRaises(ValueError):
            sizing_rule("td", {"width": "4mm; color: red"})

    def test_css_editor_scopes_diagnostics_conflicts_and_reset(self):
        from mdprint.qt_gui.capabilities import Capabilities
        from mdprint.qt_gui.css_workspace import CssWorkspace

        window = self.window
        path = self.root / "external.css"
        path.write_text("body { color: red }")
        window.job.css.extra_css_file = str(path)
        editor = CssWorkspace(window.settings, window.job)
        self.addCleanup(editor.deleteLater)
        editor.module_text.setPlainText("td { padding: 1mm }")
        editor.module_scope.setCurrentIndex(1)
        editor.module_text.setPlainText("--mono: 8pt; font-size: var(--mono)")
        self.assertEqual(set(editor.draft().css.module_css), {"tables", "code"})
        editor.inline.setPlainText("p { width: 10bogus }")
        editor.refresh()
        self.assertIn("invalid length", editor.diagnostics.toPlainText())
        self.assertFalse(editor.buttons.button(editor.buttons.StandardButton.Ok).isEnabled())
        editor.inline.setPlainText("p { width: 20mm }")
        path.write_text("body { color: blue }")
        with self.assertRaisesRegex(ValueError, "changed"):
            editor.draft()
        editor.reload_external()
        self.assertIn("body { color: blue }", editor.assembled.toPlainText())
        self.assertTrue(editor.buttons.button(editor.buttons.StandardButton.Ok).isEnabled())
        window.job.content.h2_spacing = "3mm 0"
        window.settings.bind_job(window.job)
        window.settings.rows["content.h2_spacing"].control.setText("4mm 0")
        window.settings._inherit("content.h2_spacing")
        self.assertEqual(window.job.content.h2_spacing, "3mm 0")
        dialog = Capabilities(window, window.job, None)
        self.addCleanup(dialog.deleteLater)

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

    def test_module_dialog_shows_pinned_and_replaced_settings(self):
        from mdprint.qt_gui.style_modules import StyleModules

        job = self.window.job
        job.content.table_banding = "off"
        job.content.table_rules = "none"
        dialog = StyleModules(self.window, job, {"content.table_banding"})
        self.addCleanup(dialog.deleteLater)
        dialog.preset.setCurrentText("Ruled tables")
        self.assertEqual(dialog.status.text(), "1 changes · 1 pinned")
        self.assertEqual(dialog.updated_job.content.table_rules, "all")
        self.assertEqual(dialog.updated_job.content.table_banding, "off")
        self.assertEqual(dialog.updated_job.sheet, job.sheet)
        self.assertTrue(dialog.apply.isEnabled())
        self.assertEqual(job.content.table_rules, "none")

    def test_candidate_proofs_compare_modules_and_recipes_without_applying(self):
        from shutil import copyfile

        from mdprint.desktop_state import Finished, revision
        from mdprint.qt_gui.comparison import CandidateProofReview
        from mdprint.qt_gui.recipes import RecipeDialog
        from mdprint.qt_gui.style_modules import StyleModules

        window = self.window
        window.job.content.table_rules = "none"
        reader, longer, sheet = self.pdf("current", 1), self.pdf("proposed", 2), self.pdf("sheet", 1)
        outputs, views = [], []

        def build(job, source, *, outdir, emit_extras, log_build, cancelled):
            self.assertTrue(job.sheet.reader_pdf)
            self.assertFalse(job.open_after or emit_extras or log_build or cancelled())
            outdir.mkdir()
            candidate = job.content.table_rules == "all"
            print_pdf, reader_pdf = outdir / "sheet.pdf", outdir / "reader.pdf"
            copyfile(sheet, print_pdf)
            copyfile(longer if candidate else reader, reader_pdf)
            outputs.append((outdir, job.sheet.paper))
            return pipeline.BuildResult(source=source, mode="pages", style="", style_name="",
                                        print_pdf=str(print_pdf), reader_pdf=str(reader_pdf),
                                        logical_pages=2 if candidate else 1, padded_pages=2,
                                        sheets=1, blank_slots=0)

        def inspect(dialog):
            views.append((dialog.changes.itemText(1), dialog.proofs.panes[1].doc.pageCount()))
            dialog.changes.setCurrentIndex(1)
            views.append(dialog.proofs.panes[1].nav.currentPage())
            dialog.regions.setChecked(True)
            views.append((dialog.thumbnails[0].text(), dialog.thumbnails[1].toolTip()))
            dialog.display.setCurrentIndex(1)
            views.append((dialog.changes.isEnabled(), dialog.proofs.panes[1].doc.pageCount()))
            return dialog.result()

        def compare(dialog):
            if isinstance(dialog, RecipeDialog):
                dialog.style.setCurrentText("a4-4column")
                dialog.imposition.setCurrentText("A5 stock")
                dialog.module_choice.setCurrentIndex(dialog.module_choice.findData("Ruled tables"))
                dialog.add_module.click()
            else:
                dialog.preset.setCurrentText("Ruled tables")
            dialog.compare.click()
            self.wait_for(lambda: bool(views))
            self.assertEqual(dialog.status.text(), "Comparison ready.")
            return dialog.result()

        stock = presets.default_job()
        stock.sheet.paper = "A5"
        presets.save_preset("A5 stock", stock, "output")
        source = window.source()
        dependency = self.root / "proof-asset.txt"
        dependency.write_text("original")
        previous = pipeline.BuildResult(source=source, mode="pages", style="", style_name="",
                                        print_pdf=str(sheet), reader_pdf=str(reader), logical_pages=1,
                                        padded_pages=1, sheets=1, blank_slots=0, assets=[str(dependency)])
        for chooser, editor, paper, cache in ((window.choose_style_module, StyleModules, "A4", "empty"),
                                             (window.choose_recipe, RecipeDialog, "A5", "empty"),
                                             (window.choose_style_module, StyleModules, "A4", "current"),
                                             (window.choose_recipe, RecipeDialog, "A5", "stale")):
            with self.subTest(editor=editor.__name__, cache=cache):
                if cache == "current":
                    window.finished[source] = Finished.capture(previous)
                    window.finished_revisions[source] = revision(window.job, source=source)
                elif cache == "stale":
                    dependency.write_text("revised asset")
                outputs.clear()
                views.clear()
                with patch.object(pipeline, "build_file", side_effect=build), \
                        patch.object(editor, "exec", new=compare), patch.object(CandidateProofReview, "exec", new=inspect):
                    chooser()
                self.assertEqual(views, [("Page 2 · Added", 2), 1, ("Page unavailable", "Page added or removed"),
                                         (False, 1)])
                self.assertEqual(window.job.content.table_rules, "none")
                self.assertEqual(window.job.sheet.paper, "A4")
                self.assertEqual([stock for _, stock in outputs], [paper] if cache == "current" else ["A4", paper])
                self.assertFalse(any(path.exists() for path, _ in outputs))
                self.assertTrue(sheet.is_file() and reader.is_file())

    def test_wide_table_flow_compares_exact_proofs_before_applying(self):
        from shutil import copyfile

        from PySide6.QtWidgets import QDialog, QPushButton

        from mdprint.desktop_state import Finished, revision
        from mdprint.qt_gui.comparison import CandidateProofReview

        window = self.window
        self.assertFalse(window.table_flow.isEnabled())
        window.job.renderer = "vivliostyle"
        window.job.content.columns = 4
        window.job.content.wide_table_flow = "compact"
        window.refresh()
        self.assertTrue(window.table_flow.isEnabled())
        source = window.source()
        current = self.pdf("compact-proof", 4)
        alternate = self.pdf("below-proof", 3)
        saved = pipeline.BuildResult(source=source, mode="pages", style="", style_name="",
                                     print_pdf=str(current), reader_pdf=str(current), logical_pages=4, sheets=4)
        window.finished[source] = Finished.capture(saved)
        window.finished_revisions[source] = revision(window.job, source=source)
        outputs, views = [], []

        def build(job, _source, *, outdir, **_options):
            self.assertEqual(job.content.wide_table_flow, "prose-below")
            self.assertEqual(job.content.columns, 4)
            self.assertTrue(job.sheet.reader_pdf)
            outdir.mkdir()
            path = outdir / "proof.pdf"
            copyfile(alternate, path)
            outputs.append(path)
            return pipeline.BuildResult(source=source, mode="pages", style="", style_name="",
                                        print_pdf=str(path), reader_pdf=str(path), logical_pages=3, sheets=3,
                                        content_findings=[(2, "Review the last table row.")])

        def inspect(dialog):
            self.assertEqual(window.job.content.wide_table_flow, "compact")
            left, right = dialog.proofs.titles
            self.assertEqual(left.text(), "Current · Compact · 4 pages · 4 sheets")
            self.assertEqual(right.text(), "Prose below · 3 pages · 3 sheets · 1 content finding")
            self.assertEqual(right.toolTip(), "Review the last table row.")
            dialog.display.setCurrentIndex(1)
            self.assertIn("3 faces", right.text())
            views.append(right.text())
            if len(views) == 1:
                dialog.reject()
            else:
                next(button for button in dialog.findChildren(QPushButton)
                     if button.text() == "Use prose below").click()
            return dialog.result()

        with patch.object(pipeline, "build_file", side_effect=build), \
                patch.object(CandidateProofReview, "exec", new=inspect):
            window.table_flow.trigger()
            self.wait_for(lambda: len(views) == 1)
            self.assertEqual(window.job.content.wide_table_flow, "compact")
            window.table_flow.trigger()
            self.wait_for(lambda: len(views) == 2)
        self.assertEqual(window.job.content.wide_table_flow, "prose-below")
        self.assertEqual(len(outputs), 2)
        self.assertFalse(any(path.exists() for path in outputs))
        self.assertTrue(current.exists())

    def test_proof_regions_mark_only_changed_tiles(self):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QColor, QImage

        from mdprint.qt_gui.comparison import changed_regions

        first = QImage(35, 18, QImage.Format.Format_RGB32)
        first.fill(QColor("white"))
        second = first.copy()
        self.assertEqual(changed_regions(first, second), [])
        second.setPixelColor(17, 0, QColor("black"))
        second.setPixelColor(34, 0, QColor("blue"))
        second.setPixelColor(0, 17, QColor("black"))
        self.assertEqual(changed_regions(first, second), [QRect(16, 0, 19, 16), QRect(0, 16, 16, 2)])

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

    def test_block_editor_validates_saves_and_refuses_stale_edits(self):
        from PySide6.QtWidgets import QDialog

        from mdprint.qt_gui.block_editor import BlockEditor
        from mdprint.qt_gui.span_editor import with_span
        from mdprint.spec import Job

        source = "<!-- mdprint:span = 2 repeat=1 -->\n\nTable: Values\n| ID | Name |\n|---|---|\n| A | B |\n"
        updated = with_span(source, 3, 3)
        self.assertIn("<!-- mdprint:span=3 repeat=1 -->", updated)
        self.assertIn("<!-- mdprint:repeat=1 -->", with_span(updated, 3, 0))
        self.source.write_text(source)
        self.window.job.renderer = "vivliostyle"
        self.window.job.content.columns = 4
        self.window.refresh()

        def apply(editor):
            self.assertFalse(editor.apply.isEnabled())
            editor.fields["repeat"].setText("1,1")
            self.assertFalse(editor.compare.isEnabled())
            editor.fields["repeat"].setText("")
            editor.fields["decimal"].setText("3:comma")
            self.assertFalse(editor.apply.isEnabled())
            editor.fields["decimal"].setText("2:comma")
            self.assertTrue(editor.compare.isEnabled())
            return QDialog.DialogCode.Accepted

        with patch.object(BlockEditor, "exec", new=apply):
            self.assertTrue(self.window.edit_block_layout())
        saved = self.window.job.save(self.root / "block.json")
        self.assertEqual(list(Job.load(saved).block_layouts.values()), [{"decimal": "2:comma"}])
        self.assertEqual(self.source.read_text(), source)

        def stale(editor):
            self.assertEqual(editor.fields["decimal"].text(), "2:comma")
            editor.fields["decimal"].setText("auto")
            self.source.write_text(source + "\nChanged.")
            return QDialog.DialogCode.Accepted

        with patch.object(BlockEditor, "exec", new=stale):
            self.assertFalse(self.window.edit_block_layout())
        self.assertEqual(self.window.job.block_layouts, Job.load(saved).block_layouts)

    def test_automatic_baseline_and_bounded_candidate_reuse(self):
        from dataclasses import replace
        from shutil import copyfile

        from mdprint.desktop_state import Finished
        from mdprint.qt_gui import work

        window = self.window
        source = window.source()
        current = work.Request.capture(window.job, source)
        proposed = work.Request.capture(replace(window.job, name_suffix="_draft"), source)
        dependency = self.root / "asset.txt"
        dependency.write_text("before")
        original = self.pdf("original", 1)
        result = pipeline.BuildResult(source=source, mode="pages", style="", style_name="", engine="test",
                                      print_pdf=str(original), reader_pdf=str(original), assets=[str(dependency)])
        finished = Finished.capture(result)
        window.automatic_proof = finished, tempfile.TemporaryDirectory(dir=self.root)
        window.displayed_draft = (current.revision, source)
        self.assertIs(window._comparison_baseline(current), finished)
        self.assertIsNone(window._comparison_baseline(proposed))

        def build(job, source, *, outdir, **_kwargs):
            outdir.mkdir()
            path = copyfile(original, outdir / "doc.pdf")
            return replace(result, print_pdf=str(path), reader_pdf=str(path))

        def compare(cache):
            versions = work.compare_candidate_proofs(current, proposed, self.root, lambda: False,
                                                     cached_current=window._comparison_baseline(current), cache=cache)
            self.assertEqual(versions.current.reading, versions.proposed.reading)
            self.assertTrue(versions.files_current())
            versions.close()

        with patch.object(pipeline, "build_file", side_effect=build) as render, \
                patch.object(work, "proof_signatures", wraps=work.proof_signatures) as signatures:
            cache = work.ProofCache()
            compare(cache)
            compare(cache)
            self.assertEqual(render.call_count, 1)
            self.assertEqual(signatures.call_count, 2)
            limited = work.ProofCache(budget=1)
            compare(limited)
            self.assertFalse(limited.entries)
            dependency.write_text("another version")
            self.assertIsNone(window._comparison_baseline(current))
            compare(cache)
            self.assertEqual(render.call_count, 4)

    def test_setting_provenance_survives_reopen_and_omits_preset_exports(self):
        from mdprint.preset_scope import Change, project

        panel = self.window.settings
        key = "content.body_size_pt"
        panel.record_sources([("Narrow", Change(key, 9, 7.5, False)),
                              ("Retain", Change(key, 7.5, 6, True))])
        panel._edit(key, "8")
        saved = self.window.job.save(self.root / "provenance.json")
        self.assertTrue(self.window.load_job_path(saved))
        history = panel.origin_trace[key]
        self.assertIn("Narrow · applied", history[0])
        self.assertIn("Retain · pinned · kept", history[1])
        self.assertIn("Job override · 8", history[2])
        for kind in ("format", "output"):
            self.assertNotIn("setting_sources", project(self.window.job, kind))

    @unittest.skipUnless(os.environ.get("MDPRINT_RUN_VIVLIOSTYLE_TESTS"), "requires a print runtime")
    def test_explain_selected_table_cell_shows_winning_scope_and_reason(self):
        from types import SimpleNamespace

        from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit

        from mdprint.qt_gui.css_workspace import CssWorkspace
        from mdprint.source_map import TableCell

        self.source.write_text("| ID | Value |\n|---|---|\n| A | 12 |\n")
        job = self.window.job
        job.renderer = "vivliostyle"
        job.css.module_css = {"tables": "td {color: red !important}"}
        job.css.extra_css = "td {color: green}"
        editor = CssWorkspace(self.window, job)
        self.addCleanup(editor.deleteLater)
        editor.source = self.window.source()
        editor.select_proof(SimpleNamespace(table_cell=TableCell(editor.source, 3, 2), description="",
                                            details=lambda: "test cell"))
        self.assertIn("data-mdp-block", editor.sizing.selector.text())
        reports = []

        def inspect(dialog):
            search = next(field for field in dialog.findChildren(QLineEdit)
                          if field.placeholderText().startswith("Filter by property"))
            search.setText("Module · tables")
            reports.append(dialog.findChild(QPlainTextEdit).toPlainText())
            return QDialog.DialogCode.Rejected

        with patch.object(QDialog, "exec", new=inspect):
            editor._find_matches(editor.sizing.selector.text())
        self.assertIn("color · computed on selection = rgb(255, 0, 0)", reports[0])
        self.assertIn("!important beats a normal declaration", reports[0])
        self.assertIn("Inline CSS", reports[0])

    def test_build_progress_tracks_batch_stages_and_ignores_late_updates(self):
        from threading import Event

        window = self.window
        second = self.root / "other.md"
        second.write_text("# Other\n")
        window.add_paths([second])
        window.scope.setCurrentIndex(1)
        release = Event()

        def fake_build(job, *, document_progress, **_):
            document_progress(0, 2, Path(job.inputs[0]).name, "failed")
            document_progress(1, 2, second.name, "render")
            release.wait(5)
            document_progress(1, 2, second.name, "done")
            return [pipeline.BuildResult(
                source=str(second), mode="pages", style="", style_name="",
                print_pdf=str(self.pdf("other", 1)), logical_pages=1),
                pipeline.BuildResult(source=str(self.source), mode="pages", style="",
                                     style_name="", print_pdf="", warnings=["failed"])]

        with patch.object(pipeline, "build_job", side_effect=fake_build):
            window._start_build(all_files=True)
            request = window.build_request
            try:
                self.wait_for(lambda: window.build_progress.format() == "PDF 2 of 2 · Rendering reading pages")
                self.assertFalse(window.build_progress.isHidden())
                self.assertEqual(window.build_progress.maximum(), 10)
                self.assertEqual(window.build_progress.value(), 6)
            finally:
                release.set()
            self.wait_for(lambda: "build" not in window.active)
        self.assertTrue(window.build_progress.isHidden())
        self.assertIn("1 failed", window.status.text())
        window.worker.build_progress.emit(request, 0, 2, second.name, "start")
        self.app.processEvents()
        self.assertEqual(window.build_progress.format(), "PDF 2 of 2 · PDF saved")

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

    def test_preflight_profile_selector_rerenders_findings(self):
        from mdprint.preflight import Face, Report

        window = self.window
        report = Report(str(self.root / "profile.pdf"), pages=1,
                        faces=[Face("Helvetica", "Type1", False, (1,))])
        result = pipeline.BuildResult(str(self.source), "pages", "", "", str(self.root / "profile.pdf"),
                                      logical_pages=1, proof_report=report)
        window.preflight.show_findings(window.job, result=result)
        self.assertEqual(window.preflight.items.count(), 1)
        proof_index = window.preflight.profile.findData("proof")
        window.preflight.profile.setCurrentIndex(proof_index)
        self.app.processEvents()
        self.assertEqual(window.preflight.items.count(), 0)
        self.assertIn("Proof only", window.preflight.status.text())
        shop_index = window.preflight.profile.findData("print-shop")
        window.preflight.profile.setCurrentIndex(shop_index)
        self.app.processEvents()
        self.assertEqual(window.preflight.items.count(), 1)
        self.assertIn("Print shop", window.preflight.status.text())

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
        recipe = references["Room proofs"]
        self.assertEqual((recipe.style.name, recipe.imposition.name, recipe.printer),
                         ("Letterpress text", "A5 stock", printer))
        self.assertTrue(recipe.style.identity and recipe.imposition.identity)
        self.assertEqual(window.job.calibration_printer, "")
        self.assertIn("Saved Room proofs", dialog.summary.text())
        dialog.deleteLater()

        style.content.body_size_pt = 9.0
        presets.save_preset("Letterpress text", style, "format")
        presets.rename_preset("Letterpress text", "Letterpress revision")
        presets.rename_preset("A5 stock", "A5 house stock")
        style.content.body_size_pt = 11.0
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
        self.assertEqual(window.settings.applied, {"format": "Letterpress revision", "output": "A5 house stock"})
        self.assertEqual(window.job.content.leading, leading)
        self.assertEqual(window.job.calibration_x_mm, -0.75)
        with patch.object(printout, "available", return_value={"sumatrapdf": False, "lp": True}):
            confirmation = PrintConfirmation(window, self.pdf("recipe-proof", 1), window.job)
        self.assertEqual(confirmation.values()[0], printer)
        confirmation.reject()
        self.assertEqual(confirmation.result(), QDialog.DialogCode.Rejected)

    def test_print_recipe_reorders_modules_and_reports_a_missing_reference(self):
        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.recipes import RecipeDialog, saved_recipes

        settings = QSettings(str(self.root / "recipes.ini"), QSettings.Format.IniFormat)
        job = self.window.job
        job.content.table_banding = "off"
        custom = presets.default_job()
        custom.content.table_rules = "none"
        custom.content.table_banding = "accent"
        presets.save_preset("Quiet tables", custom, "format", module="tables")
        locks = {"content.table_banding"}
        dialog = RecipeDialog(self.window, job, settings, locks, {})
        self.addCleanup(dialog.deleteLater)
        dialog.name.setText("Table proof")
        dialog.style.setCurrentText("a4-4column")
        dialog.imposition.setCurrentText("a4-1sheet")
        for name in ("Ruled tables", "Quiet tables"):
            dialog.module_choice.setCurrentIndex(dialog.module_choice.findData(name))
            dialog.add_module.click()
        dialog.module_up.click()
        trace = dialog.trace.toPlainText()
        self.assertIn("content.table_banding · Quiet tables · pinned", trace)
        self.assertLess(trace.index("content.table_rules · Quiet tables"), trace.index("content.table_rules · Ruled tables"))
        dialog.save.click()
        refs = saved_recipes(settings)["Table proof"].modules
        self.assertEqual(tuple(ref.name for ref in refs), ("Quiet tables", "Ruled tables"))
        self.assertTrue(all(ref.identity for ref in refs))
        dialog.accept()
        self.assertEqual(dialog.updated_job.content.table_rules, "all")
        self.assertEqual(dialog.updated_job.content.table_banding, "off")

        presets.rename_preset("Quiet tables", "Borderless tables")
        renamed = RecipeDialog(self.window, job, settings, locks, {})
        self.addCleanup(renamed.deleteLater)
        renamed.pick.setCurrentText("Table proof")
        self.assertEqual(renamed.modules.item(0).text(), "Borderless tables")
        self.assertTrue(renamed.apply.isEnabled())
        self.assertEqual(renamed.proposed_job.content.table_rules, "all")

        presets.delete_preset("Borderless tables")
        presets.save_preset("Quiet tables", custom, "format", module="tables")
        reopened = RecipeDialog(self.window, job, settings, locks, {})
        self.addCleanup(reopened.deleteLater)
        reopened.pick.setCurrentText("Table proof")
        self.assertIn("Quiet tables” is missing", reopened.summary.text())
        self.assertFalse(reopened.apply.isEnabled())
        self.assertFalse(reopened.save.isEnabled())
        reopened.modules.setCurrentRow(0)
        reopened.remove_module.click()
        self.assertTrue(reopened.apply.isEnabled())

    def test_legacy_recipe_resolves_presets_renamed_before_opening(self):
        import json

        from PySide6.QtCore import QSettings

        from mdprint.qt_gui.recipes import STORAGE_PREFIX, RecipeDialog

        settings = QSettings(str(self.root / "recipes.ini"), QSettings.Format.IniFormat)
        job = self.window.job
        path = presets.store_path()
        path.write_text(json.dumps({"presets": {"Earlier tables": {
            "kind": "format", "module": "tables", "content": {"table_rules": "all"},
        }}}), encoding="utf-8")
        settings.setValue(STORAGE_PREFIX + "old", json.dumps({
            "name": "Earlier recipe", "style": "a4-4column", "imposition": "a4-1sheet",
            "printer": "", "modules": ["Earlier tables"],
        }))
        presets.rename_preset("Earlier tables", "Renamed tables")
        presets.save_preset("Earlier tables", job, "format", module="tables")
        dialog = RecipeDialog(self.window, job, settings, set(), {})
        self.addCleanup(dialog.deleteLater)
        dialog.pick.setCurrentText("Earlier recipe")
        self.assertEqual(dialog.modules.item(0).text(), "Renamed tables")
        self.assertEqual(dialog.proposed_job.content.table_rules, "all")

    def test_import_presets_reviews_keep_replace_and_rename_before_writing(self):
        import json

        from PySide6.QtWidgets import QDialog

        from mdprint.qt_gui.preset_import import PresetImportDialog

        job = self.window.job
        job.content.columns = 4
        for name in ("Keep this", "Replace this", "Rename this"):
            presets.save_preset(name, job, "format")
        original_id = presets.identity("Replace this", presets.get_preset("Replace this"))
        path = self.root / "incoming.json"
        path.write_text(json.dumps({"presets": {
            "Keep this": {"kind": "format", "content": {"columns": 5}},
            "Replace this": {"kind": "format", "content": {"columns": 2}},
            "Rename this": {"kind": "format", "module": "tables", "content": {"table_rules": "all"}},
            "New preset": {"kind": "format", "content": {"columns": 3}},
        }}), encoding="utf-8")
        store = presets.store_path()
        original = store.read_bytes()

        with (
            patch("mdprint.qt_gui.file_tools.QFileDialog.getOpenFileName", return_value=(str(path), "")),
            patch.object(PresetImportDialog, "exec", return_value=QDialog.DialogCode.Rejected),
        ):
            self.window.import_presets()
        self.assertEqual(store.read_bytes(), original)

        def choices(dialog):
            row = dialog.received.index("Replace this")
            dialog.table.setCurrentCell(row, 0)
            differences = [(dialog.details.item(i, 1).text(), dialog.details.item(i, 2).text())
                           for i in range(dialog.details.rowCount())]
            self.assertIn(("4", "2"), differences)
            action, _ = dialog.controls[row]
            action.setCurrentIndex(action.findData("original"))
            action, destination = dialog.controls[dialog.received.index("Rename this")]
            self.assertEqual(action.findData("original"), -1)
            action.setCurrentIndex(action.findData("copy"))
            destination.setText("Rename this")
            self.assertFalse(dialog.apply.isEnabled())
            destination.setText("New preset")
            self.assertFalse(dialog.apply.isEnabled())
            destination.setText("Imported rules")
            self.assertTrue(dialog.apply.isEnabled())
            self.assertEqual(store.read_bytes(), original)
            dialog.accept()
            return dialog.result()

        with (
            patch("mdprint.qt_gui.file_tools.QFileDialog.getOpenFileName", return_value=(str(path), "")),
            patch.object(PresetImportDialog, "exec", new=choices),
        ):
            self.window.import_presets()
        saved = presets.all_presets()
        self.assertEqual(saved["Keep this"].content.columns, 4)
        self.assertEqual(saved["Replace this"].content.columns, 2)
        self.assertEqual(presets.identity("Replace this", saved["Replace this"]), original_id)
        self.assertEqual(saved["Rename this"].content.columns, 4)
        self.assertEqual(saved["Imported rules"].content.table_rules, "all")
        self.assertEqual(saved["New preset"].content.columns, 3)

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

    def test_bulk_recipe_repair_previews_and_replaces_only_the_shared_missing_preset(self):
        import json
        from dataclasses import asdict, replace

        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QDialog

        from mdprint.qt_gui import recipes

        job = self.window.job
        settings = QSettings(str(self.root / "recipes.ini"), QSettings.Format.IniFormat)

        def ref(name):
            return recipes.PresetRef.selected(name, presets.all_presets())

        presets.save_preset("Thin tables", job, "format", module="tables")
        missing = ref("Thin tables")
        first = recipes.Recipe(ref("a4-4column"), ref("a4-1sheet"), "Room A", (missing, ref("Wrapped code")))
        second = replace(first, printer="Room B", modules=(ref("Wrapped code"), replace(missing, name="Old name")))
        unrelated = replace(first, modules=(replace(missing, identity="another-preset"),))
        originals = {"A proofs": first, "B proofs": second, "Unrelated": unrelated}
        for name, recipe in originals.items():
            settings.setValue(recipes.STORAGE_PREFIX + name, json.dumps({"name": name, **asdict(recipe)}))
        settings.sync()
        presets.delete_preset("Thin tables")

        editor = recipes.RecipeDialog(self.window, job, settings, set(), {})
        self.addCleanup(editor.deleteLater)
        editor.pick.setCurrentText("A proofs")
        self.assertTrue(editor.repair.isEnabled())
        self.assertFalse(editor.apply.isEnabled())

        with patch.object(recipes.RecipeRepairDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            editor.repair.click()
        self.assertEqual(recipes.saved_recipes(settings), originals)

        def preview_and_repair(dialog):
            self.assertEqual(dialog.affected.toPlainText().splitlines(), ["A proofs", "B proofs"])
            self.assertEqual(dialog.replacement.findData("Wrapped code"), -1)
            self.assertFalse(dialog.repair.isEnabled())
            dialog.replacement.setCurrentIndex(dialog.replacement.findData("Ruled tables"))
            dialog.repair.click()
            return dialog.result()

        def change_during_review(dialog):
            result = preview_and_repair(dialog)
            settings.setValue(recipes.STORAGE_PREFIX + "B proofs",
                              json.dumps({"name": "B proofs", **asdict(replace(second, printer="Room C"))}))
            settings.sync()
            return result

        with patch.object(recipes.RecipeRepairDialog, "exec", new=change_during_review):
            editor.repair.click()
        self.assertIn("recipes changed", editor.status.text())
        self.assertEqual(recipes.saved_recipes(settings)["A proofs"], first)
        self.assertEqual(recipes.saved_recipes(settings)["B proofs"].printer, "Room C")
        settings.setValue(recipes.STORAGE_PREFIX + "B proofs",
                          json.dumps({"name": "B proofs", **asdict(second)}))
        settings.sync()

        with patch.object(recipes.RecipeRepairDialog, "exec", new=preview_and_repair):
            editor.repair.click()
        reopened = QSettings(str(self.root / "recipes.ini"), QSettings.Format.IniFormat)
        saved = recipes.saved_recipes(reopened)
        self.assertEqual(saved, {
            "A proofs": replace(first, modules=(ref("Ruled tables"), ref("Wrapped code"))),
            "B proofs": replace(second, modules=(ref("Wrapped code"), ref("Ruled tables"))),
            "Unrelated": unrelated,
        })
        self.assertEqual(len(reopened.allKeys()), 3)
        self.assertEqual(editor.modules.item(0).text(), "Ruled tables")
        self.assertTrue(editor.apply.isEnabled())
        self.assertEqual(editor.status.text(), "Repaired 2 recipes.")
        self.assertTrue(editor.repair.isEnabled())

    def test_budget_proofs_require_confirmation_for_a_tighter_layout(self):
        import shutil

        from PySide6.QtWidgets import QDialog, QMessageBox

        from mdprint.qt_gui import budget
        from mdprint.qt_gui.comparison import BudgetReview
        from mdprint.qt_gui.work import Request

        window = self.window
        window.settings.rows["renderer"].control.setCurrentText("vivliostyle")
        window.settings.rows["content.body_size_pt"].control.setText("8")
        window.settings.rows["content.para_gap_mm"].control.setText("0.8")
        request = Request.capture(window.job, str(self.source))
        limits = budget.Budget(1, 8, 8, 0.8, 0.8)
        printed = []

        def fake_build(job, source, *, outdir, **_):
            candidate = len(printed)
            outdir.mkdir(parents=True)
            path, reader = outdir / "sheet.pdf", outdir / "reader.pdf"
            shutil.copyfile(self.pdf(f"trial-{candidate}", 2 if job.content.body_size_pt == 8 else 1), path)
            shutil.copyfile(self.pdf(f"reader-{candidate}", 3 if job.content.body_size_pt == 8 else 2), reader)
            printed.append(Path(outdir).parent)
            return pipeline.BuildResult(source, "pages", "", "", str(path), reader_pdf=str(reader),
                                        logical_pages=3 if job.content.body_size_pt == 8 else 2,
                                        sheets=2 if job.content.body_size_pt == 8 else 1)

        with patch.object(pipeline, "build_file", side_effect=fake_build):
            trials = budget.compare(request, limits, self.root, cancelled=lambda: False)
        path = Path(trials.scratch.name)
        self.addCleanup(trials.close)
        self.assertTrue(all(scratch == path for scratch in printed))
        self.assertEqual(len([option for option in trials.options if option.tighter]), 1)
        self.assertEqual(window.job.content.body_size_pt, 8)

        def review(dialog):
            tighter = next(i for i, option in enumerate(trials.options) if option.tighter)
            dialog.right.setCurrentIndex(tighter)
            self.assertEqual(dialog.changes.count(), 2)
            self.assertIn("Page 3 · Only in left", dialog.changes.itemText(1))
            dialog.display.setCurrentText("Imposed faces")
            self.assertIn("Face 2 · Only in left", dialog.changes.itemText(1))
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
                dialog._apply(dialog.right)
            self.assertIsNone(dialog.chosen)
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                dialog._apply(dialog.right)
            self.assertEqual(dialog.chosen.sheets, 1)
            self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
            return dialog.result()

        with patch.object(BudgetReview, "exec", new=review):
            window._work_finished("budget", request, trials, "")
        self.assertEqual(window.job.content.body_size_pt, 7.5)
        self.assertAlmostEqual(window.job.content.para_gap_mm, 0.7)
        self.assertFalse(path.exists())
        self.assertIsNone(window._current())

    def test_flow_preview_uses_the_reader_snapshot_and_never_changes_the_pdf(self):
        import pymupdf as fitz
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtTest import QTest

        from mdprint.qt_gui.flow_preview import MODES, FlowPreview
        from mdprint.qt_gui.work import geometry_for
        from mdprint.units import PT_PER_MM

        window = self.window
        window.settings.rows["content.columns"].control.setText("4")
        geometry = geometry_for(window.job)
        path = self.root / "flow.pdf"
        with fitz.open() as pdf:
            image = fitz.Pixmap(fitz.csRGB, 6, 6, bytes((0, 100, 120)) * 36, False)
            for label in ("First proof page", "Second proof page"):
                page = pdf.new_page(width=geometry.page_w_mm * PT_PER_MM, height=geometry.page_h_mm * PT_PER_MM)
                page.insert_text((330, 40), label)
                page.insert_text((28, 180), "Read this next.")
                page.insert_image(fitz.Rect(34, 250, 90, 306), pixmap=image)
            pdf.save(path)
        original = path.read_bytes()
        window.reader.open(path)
        window.reader.jump(1)
        window.reader_geometry = geometry

        def inspect(dialog):
            self.assertEqual(dialog.page.value(), 2)
            self.assertEqual(dialog.canvas.mode, "Inspect element")
            self.assertEqual(len(dialog.canvas.columns), 4)
            self.assertEqual(len(dialog.canvas.blocks), 2)
            self.assertGreater(dialog.canvas.blocks[0].x0, dialog.canvas.blocks[1].x0)
            self.assertTrue(dialog.canvas.gaps)
            for label in MODES:
                dialog.mode.setCurrentText(label)
                self.assertEqual(dialog.canvas.mode, label)
                self.assertFalse(dialog.canvas.grab().isNull())
            for zoom, selection, detail in (("Fit page", 0, "Second proof page"), ("150%", 2, "6 × 6 px")):
                dialog.zoom.setCurrentText(zoom)
                offset, scale = dialog.canvas.page_transform()
                center = (dialog.canvas.elements[selection].box.tl + dialog.canvas.elements[selection].box.br) / 2
                position = offset + QPointF(center.x * scale, center.y * scale)
                QTest.mouseClick(dialog.canvas, Qt.MouseButton.LeftButton, pos=position.toPoint())
                self.assertIn(detail, dialog.details.text())
            QTest.keyClick(dialog.canvas, Qt.Key.Key_Left)
            self.assertIn("Read this next.", dialog.details.text())
            dialog.page.setValue(1)
            self.assertEqual(len(dialog.canvas.blocks), 2)
            self.assertEqual(dialog.details.text(), "")

        with patch.object(FlowPreview, "exec", new=inspect):
            window.show_text_flow("Inspect element")
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(window.reader.nav.currentPage(), 1)

    def test_proof_table_hit_opens_its_markdown_row_and_rejects_stale_sources(self):
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QDialog, QPlainTextEdit

        from mdprint.desktop_state import Finished, revision
        from mdprint.qt_gui.flow_preview import FlowPreview
        from mdprint.source_map import TableCell, TableHit
        from mdprint.table_preflight import TableFinding
        from mdprint.typesetting import file_stamp

        window = self.window
        path = self.pdf("row-proof", 1)
        source = self.root / "table.md"
        source.write_text("# Table\n\n| A | B |\n| --- | --- |\n| Ink | 4 ml |\n", encoding="utf-8")
        table_hit = TableHit(0, (60, 55, 180, 90), TableCell(str(source), 5, 2))
        finding = TableFinding(table_hit.cell, None, "row-unlocated")
        primary = window.source()
        result = pipeline.BuildResult(primary, "pages", "", "", str(path), reader_pdf=str(path),
                                      table_hits=(table_hit,), table_findings=(finding,),
                                      content_findings=[(None, finding.message())],
                                      dependency_stamps=(file_stamp(source),))
        window.finished[primary] = Finished.capture(result)
        window.finished_revisions[primary] = revision(window.job, source=primary)
        window.reader.open(path)
        selected = []

        def editor(dialog):
            self.assertEqual(dialog.windowTitle(), "table.md · line 5")
            selected.append(dialog.findChild(QPlainTextEdit).textCursor().selectedText())
            return 0

        window.preflight.show_findings(window.job, result=result)
        window.preflight.items.setCurrentRow(0)
        self.assertTrue(window.preflight.source_button.isEnabled())
        with patch.object(QDialog, "exec", new=editor):
            window.preflight.source_button.click()

        def inspect(dialog):
            dialog.canvas.resize(600, 800)
            offset, scale = dialog.canvas.page_transform()
            point = offset + QPointF(100 * scale, 72 * scale)
            QTest.mouseClick(dialog.canvas, Qt.MouseButton.LeftButton, pos=point.toPoint())
            self.assertIn("column 2", dialog.details.text())
            self.assertTrue(dialog.open_row.isEnabled())
            with patch.object(QDialog, "exec", new=editor):
                dialog.open_row.click()
                source.write_text("# Edited\n", encoding="utf-8")
                dialog.open_row.click()
            self.assertIn("source changed", dialog.status.text())
            return 0

        with patch.object(FlowPreview, "exec", new=inspect):
            window.show_text_flow("Inspect element")
        self.assertEqual(selected, ["| Ink | 4 ml |"] * 2)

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

    def test_settings_undo_redo_tracks_sidebar_and_inline_css_edits(self):
        window = self.window
        self.assertFalse(window.undo_action.isEnabled())
        window.settings._edit("sheet.paper", "A5")
        window.settings._edit("content.accent_color", "#112233")
        self.assertTrue(window.undo_action.isEnabled())
        self.assertEqual(window.job.content.accent_color, "#112233")
        window.undo()
        self.assertEqual(window.job.content.accent_color, "")
        self.assertEqual(window.job.sheet.paper, "A5")
        self.assertTrue(window.redo_action.isEnabled())
        window.redo()
        self.assertEqual(window.job.content.accent_color, "#112233")
        window._style_inline_changed("p { color: red }")
        self.assertEqual(window.job.css.extra_css, "p { color: red }")
        window.undo()
        self.assertEqual(window.job.css.extra_css, "")
        window.redo()
        self.assertEqual(window.job.css.extra_css, "p { color: red }")

    def test_shared_preview_toolbar_tracks_active_pane(self):
        window = self.window
        self.fake_build()
        preview = window.preview
        preview.setCurrentWidget(window.reader)
        self.app.processEvents()
        self.assertEqual(preview.total.text(), "/ 4")
        self.assertEqual(preview.page.value(), 1)
        preview.page.setValue(3)
        self.app.processEvents()
        self.assertEqual(window.reader.nav.currentPage(), 2)
        preview.following.click()
        self.app.processEvents()
        self.assertEqual(window.reader.nav.currentPage(), 3)
        preview.zoom.setCurrentIndex(3)
        self.app.processEvents()
        self.assertEqual(window.reader.zoom.currentIndex(), 3)
        preview.setCurrentWidget(window.sheet)
        self.app.processEvents()
        self.assertEqual(preview.total.text(), "/ 2")
        self.assertEqual(preview.title.text(), "Sheet PDF")

    def test_mode_change_keeps_explicit_sheet_stock(self):
        window = self.window
        messages = []
        window.settings.title.connect(messages.append)
        window.settings._edit("sheet.paper", "A5")
        window.settings._edit("mode", "booklet")
        self.assertEqual(window.job.mode, "booklet")
        self.assertEqual(window.job.sheet.paper, "A5")
        self.assertIn("a7-booklet-a4", messages[-1])
        self.assertIn("kept sheet.paper", messages[-1])

    def test_style_sidebar_tabs_variables_panel_live_type_and_preset_lists(self):
        from mdprint import presets
        from mdprint.qt_gui.css_workspace import CssWorkspace

        window = self.window
        titles = [window.settings.tabs.tabText(i) for i in range(window.settings.tabs.count())]
        self.assertEqual(titles, ["Imposition", "Output", "Type", "Page", "Blocks",
                                  "Style", "Document", "Vivliostyle"])
        self.assertFalse(hasattr(window.settings, "variables_panel"))
        self.assertFalse(hasattr(window, "preset_lists"))
        opened = []

        def capture_workspace(dialog):
            opened.append((dialog.source, not dialog.compare.isHidden()))
            return dialog.result()

        with patch.object(CssWorkspace, "exec", new=capture_workspace):
            window.open_css_workspace()
        self.assertEqual(opened, [(canonical(self.source), True)])
        self.assertGreaterEqual(window.preview.indexOf(window.live), 0)
        self.assertEqual(window.preview.tabText(window.preview.indexOf(window.live)), "Live type (1:1)")
        self.assertGreaterEqual(window.live.view.zoomFactor(), 1.0)
        window.settings.search.setText("heading")
        self.assertIn("(", window.settings.tabs.tabText(titles.index("Type")))
        window.settings.search.clear()

    def test_release_all_pins_and_inherited_value_placeholders(self):
        from PySide6.QtWidgets import QLineEdit

        from mdprint import presets

        settings = self.window.settings
        row = settings.rows["content.body_size_pt"]
        row.pin.setChecked(True)
        self.assertIn("content.body_size_pt", presets.load_locks())
        settings.release_all_pins()
        self.assertNotIn("content.body_size_pt", presets.load_locks())
        self.assertFalse(row.pin.isChecked())
        self.assertIn("Released all pins", self.window.status.text())
        settings.release_all_pins()
        self.assertIn("No pinned settings", self.window.status.text())
        placeholders = [r.control.placeholderText() for r in settings.rows.values()
                        if isinstance(r.control, QLineEdit) and not r.control.text()]
        self.assertTrue(any(text.startswith("Inherited: ") for text in placeholders))

    def test_open_bundle_reviews_then_extracts(self):
        from unittest.mock import patch

        from PySide6.QtWidgets import QMessageBox

        window = self.window
        self.fake_build()
        bundle_path = self.root / "bundle.zip"
        with patch("mdprint.qt_gui.window.QFileDialog.getSaveFileName",
                   return_value=(str(bundle_path), "")):
            window.export_bundle()
        self.assertTrue(bundle_path.is_file())
        target = self.root / "unpacked"
        with patch("mdprint.qt_gui.file_tools.QFileDialog.getOpenFileName",
                   return_value=(str(bundle_path), "")), \
                patch("mdprint.qt_gui.file_tools.QMessageBox.question",
                      return_value=QMessageBox.StandardButton.Yes), \
                patch("mdprint.qt_gui.file_tools.QFileDialog.getExistingDirectory",
                      return_value=str(target)):
            window.open_bundle()
        self.assertTrue((target / "README.txt").is_file())
        self.assertTrue((target / "manifest.json").is_file())
        self.assertIn("Extracted", window.status.text())

    def test_github_dialog_searches_and_fetches_all_markdown(self):
        from PySide6.QtWidgets import QDialog

        from mdprint import github_import as gh
        from mdprint.qt_gui.github_import import GitHubDialog

        dialog = GitHubDialog(self.window)
        dialog.input.setText("markdown docs")
        found = [{"owner": "octo", "repo": "docs", "full_name": "octo/docs",
                  "description": "Docs", "stars": 9, "default_branch": "main",
                  "html_url": "https://github.com/octo/docs"}]
        with patch.object(gh, "search_repositories", return_value=found):
            dialog.search()
        self.assertEqual(dialog.results.count(), 1)
        self.assertIn("octo/docs", dialog.results.item(0).text())
        dialog.mode.setCurrentIndex(1)
        fetched = {"owner": "octo", "repo": "docs", "branch": "main",
                   "files": [str(self.root / "a.md"), str(self.root / "b.md")],
                   "paths": ["README.md", "docs/b.md"]}
        with patch.object(gh, "fetch_repository", return_value=fetched) as fetch:
            dialog.run_fetch()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.selected_files, fetched["files"])
        self.assertEqual(fetch.call_args.kwargs["mode"], "all")

    def test_github_dialog_multi_select_combines_repositories(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog, QListWidgetItem

        from mdprint import github_import as gh
        from mdprint.qt_gui.github_import import GitHubDialog

        dialog = GitHubDialog(self.window)
        for owner, repo in (("one", "alpha"), ("two", "beta")):
            item = QListWidgetItem(f"{owner}/{repo}")
            item.setData(Qt.ItemDataRole.UserRole, {
                "owner": owner, "repo": repo, "full_name": f"{owner}/{repo}",
                "description": "", "stars": 0, "html_url": ""})
            dialog.results.addItem(item)
        dialog.results.selectAll()
        files = [str(self.root / "alpha.md"), str(self.root / "beta.md")]
        combined = {"repositories": [{"owner": "one"}, {"owner": "two"}],
                    "files": files, "assets": [], "paths": ["README.md", "README.md"],
                    "mode": "readme"}
        with patch.object(gh, "fetch_repositories", return_value=combined) as fetch:
            dialog.run_fetch()
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.selected_files, files)
        self.assertEqual(fetch.call_args.args[0], ["one/alpha", "two/beta"])
        self.assertIn("2 repositories", dialog.status.text())

    def test_import_github_adds_files_and_combines(self):
        from PySide6.QtWidgets import QDialog

        extra = self.root / "repo-readme.md"
        extra.write_text("# Imported\n", encoding="utf-8")
        second = self.root / "repo-docs.md"
        second.write_text("# Docs\n", encoding="utf-8")

        class FakeDialog:
            def __init__(self, _parent):
                self.selected_files = [str(extra), str(second)]
                self.result_info = {"owner": "octo", "repo": "docs"}

            def exec(self):
                return QDialog.DialogCode.Accepted

            def deleteLater(self):
                pass

        with patch("mdprint.qt_gui.github_import.GitHubDialog", FakeDialog):
            self.window.import_github()
        self.assertIn(canonical(extra), self.window.job.inputs)
        self.assertIn(canonical(second), self.window.job.inputs)
        self.assertTrue(self.window.job.combine)
        self.assertIn("Imported 2 GitHub Markdown files", self.window.status.text())
        with patch("mdprint.qt_gui.github_import.GitHubDialog", FakeDialog):
            self.window.import_github()
        self.assertIn("already in this job", self.window.status.text())

    def test_ai_style_dialog_generates_previews_and_saves(self):
        from PySide6.QtWidgets import QDialog

        from mdprint import ai_styles
        from mdprint.qt_gui.ai_styles import AIStyleDialog
        from mdprint.spec import Job

        dialog = AIStyleDialog(self.window, self.window.job)
        dialog.description.setPlainText("warm academic handout with serif body")
        job = Job.from_dict(self.window.job.to_dict())
        generated = [
            {"name": "Warm Academic", "description": "Serif handout",
             "rationale": "Warm serif body", "settings": {"content.body_font": "Georgia"},
             "warnings": [], "job": job, "model": "test-model", "candidate": index}
            for index in (1, 2, 3)]
        with patch.object(ai_styles, "generate_style_candidates", return_value=generated) as call, \
                patch("mdprint.qt_gui.ai_styles.AICandidateDialog") as candidate_class:
            candidate_class.return_value.exec.return_value = QDialog.DialogCode.Accepted
            candidate_class.return_value.selected_candidate.return_value = generated[1]
            dialog.generate()
        self.assertEqual(call.call_args.args[0], "warm academic handout with serif body")
        self.assertEqual(call.call_args.kwargs["count"], 3)
        self.assertTrue(dialog.save_button.isEnabled())
        self.assertIn("Name: Warm Academic", dialog.preview.toPlainText())
        self.assertEqual(dialog.preset_name.text(), "Warm Academic")
        dialog.preset_name.setText("warm-academic-ai")
        with patch("mdprint.qt_gui.ai_styles.presets.save_preset",
                   return_value=self.root / "presets.json") as save:
            dialog.save_preset()
        save.assert_called_once()
        self.assertEqual(save.call_args.kwargs["kind"], "format")
        self.assertEqual(dialog.saved_name, "warm-academic-ai")
        self.assertEqual(dialog.result(), QDialog.DialogCode.Accepted)

    def test_window_ai_style_action_refreshes_and_applies_saved_preset(self):
        from PySide6.QtWidgets import QDialog

        class FakeDialog:
            def __init__(self, _parent, _job):
                self.saved_name = "ai-warm"

            def exec(self):
                return QDialog.DialogCode.Accepted

            def deleteLater(self):
                pass

        with patch("mdprint.qt_gui.ai_styles.AIStyleDialog", FakeDialog), \
                patch.object(self.window.settings, "refresh_catalog") as refresh, \
                patch.object(self.window.settings, "apply_preset") as apply:
            self.window.create_ai_style()
        refresh.assert_called_once()
        apply.assert_called_once_with("format", "ai-warm")
        self.assertIn("Saved AI style preset", self.window.status.text())

    def test_markdown_report_dialog_and_view_action(self):
        from unittest.mock import patch

        from mdprint.qt_gui.md_report import MarkdownReportDialog

        source = self.root / "report.md"
        source.write_text("# Heading\n\n- [x] task\n\n$math$ and :rocket:\n", encoding="utf-8")
        dialog = MarkdownReportDialog(self.window, source, self.window.job)
        self.assertIn("report.md", dialog.header.text())
        self.assertGreaterEqual(dialog.table.rowCount(), 2)
        features = [dialog.table.item(row, 0).text() for row in range(dialog.table.rowCount())]
        self.assertIn("Heading", features)

        opened = []

        class FakeReport:
            def __init__(self, _parent, path, job):
                opened.append((Path(path).name, job))

            def exec(self):
                return 0

            def deleteLater(self):
                pass

        self.window.items.setCurrentRow(0)
        with patch("mdprint.qt_gui.md_report.MarkdownReportDialog", FakeReport):
            self.window.show_markdown_report()
        self.assertEqual(opened[0][0], Path(self.window.source()).name)

    def test_changed_regions_respects_colour_tolerance(self):
        from PySide6.QtGui import QColor, QImage

        from mdprint.qt_gui.comparison import changed_regions

        left = QImage(32, 32, QImage.Format.Format_RGB32)
        left.fill(QColor("white"))
        right = left.copy()
        right.setPixelColor(20, 20, QColor(240, 240, 240))
        exact = changed_regions(left, right, tile=16, tolerance=0)
        self.assertTrue(exact)
        self.assertTrue(changed_regions(left, right, tile=16, tolerance=10))
        self.assertEqual(changed_regions(left, right, tile=16, tolerance=20), [])
