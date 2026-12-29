"""Proof comparison, inspection and density/budget workflows split from window.py."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from threading import Event

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog

from .. import impose
from ..desktop_state import revision, stamps_current
from ..geometry import LayoutError
from . import budget, calibration
from .work import (
    Request,
    canonical,
    compare_candidate_proofs,
    density_options,
    geometry_for,
)

MARKDOWN_FILTER = "Documents (*.md *.markdown *.mdown *.mkd *.txt);;All files (*)"
EXCLUSIVE_WORK = frozenset({"build", "print", "density", "budget", "table-flow"})
TABLE_FLOW_LABELS = {"compact": "Compact", "prose-below": "Prose below"}


class ProofWorkMixin:
    def _toggle_proof_focus(self):
        show_panels = not (self.show_documents.isChecked() or self.show_settings.isChecked()
                           or (hasattr(self, "show_design") and self.show_design.isChecked()))
        self.show_documents.setChecked(show_panels)
        self.show_settings.setChecked(show_panels)
        if hasattr(self, "show_design"):
            self.show_design.setChecked(show_panels)

    def _cancel_proof_review(self):
        if self.proof_review:
            self.proof_review[2].set()
            self.proof_review = None

    def _comparison_baseline(self, request):
        current = self._current(request.revision)
        if current:
            return current
        if self.automatic_proof and self.displayed_draft == (request.revision, request.source):
            item, _ = self.automatic_proof
            if item.files_current():
                return item
        return None

    def _compare_proofs(self, dialog, candidate, label, title):
        source = self.source()
        if not source or candidate is None or EXCLUSIVE_WORK & self.active:
            dialog.status.setText("Wait for the current operation before comparing proofs.")
            return
        self._cancel_proof_review()
        current = Request.capture(self.job, source)
        proposed = Request.capture(candidate, source)
        cached_current = self._comparison_baseline(current)
        cancel = Event()
        self.proof_review = current, dialog, cancel, label, title, proposed
        dialog.compare.setEnabled(False)
        dialog.status.setText("Preparing the current and proposed proofs…")
        workspace = self.proofs.name
        self.worker.start("candidate-review", current, lambda request: compare_candidate_proofs(
            request, proposed, workspace, cancel.is_set, cached_current=cached_current, cache=self.proof_cache))

    def _show_proof_review(self, request, payload, error):
        try:
            if not self.proof_review or self.proof_review[0] is not request:
                return
            _, dialog, _, label, title, proposed = self.proof_review
            self.proof_review = None
            dialog.compare.setEnabled(True)
            if error or payload is None:
                dialog.status.setText(error or "Comparison cancelled.")
                return
            if (self.source() != request.source or revision(self.job, source=request.source) != request.revision
                    or revision(proposed.job, source=proposed.source) != proposed.revision
                    or not payload.files_current()):
                dialog.status.setText("The document or a dependency changed. Compare the proofs again.")
                return
            from .comparison import CandidateProofReview

            review = CandidateProofReview(dialog, payload, label, title)
            dialog.status.setText("Comparison ready.")
            try:
                review.exec()
            finally:
                review.proofs.close_documents()
                review.deleteLater()
        finally:
            if payload:
                payload.close()

    def _set_scope(self):
        separate_or_combined = bool(self.scope.currentData())
        self.settings.rows["combine"].control.setChecked(separate_or_combined)

    def source(self):
        if not self.job.inputs:
            return ""
        if self.job.combine:
            return self.job.inputs[0]
        return self.job.inputs[max(0, self.items.currentRow())]

    def _sync_inputs(self, row=0):
        self.items.blockSignals(True)
        self.items.clear()
        for path in self.job.inputs:
            self.items.addItem(Path(path).name)
            self.items.item(self.items.count() - 1).setToolTip(path)
        if self.job.inputs:
            self.items.setCurrentRow(min(row, len(self.job.inputs) - 1))
        self.items.blockSignals(False)

    def add_paths(self, paths):
        for path in paths:
            candidate = canonical(path)
            if Path(candidate).is_file() and candidate not in self.job.inputs:
                self.job.inputs.append(candidate)
        self._sync_inputs(max(0, self.items.currentRow()))
        self.refresh()

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Add Markdown", filter=MARKDOWN_FILTER)
        if paths:
            self.add_paths(paths)

    def remove_file(self):
        row = self.items.currentRow()
        if 0 <= row < len(self.job.inputs):
            self.job.inputs.pop(row)
            self._sync_inputs(row)
            self.refresh()

    def move_file(self, delta):
        row = self.items.currentRow()
        target = row + delta
        if row >= 0 and 0 <= target < len(self.job.inputs):
            self.job.inputs.insert(target, self.job.inputs.pop(row))
            self._sync_inputs(target)
            self.refresh()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add_paths(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile())
        event.acceptProposedAction()

    def _poll(self):
        source = self.source()
        state = revision(self.job, source=source)
        target = self.finished.get(source)
        if self.draft_key and not stamps_current(self.draft_dependencies):
            self.displayed_draft = self.draft_key = None
            self.draft_dependencies = ()
            self.refresh()
            return
        if state != self.last_revision or (self.finished_revisions.get(source) == state and target
                                           and self.print_button.text() == "Print…" and not target.files_current()):
            self.refresh()

    def _current(self, state=None):
        source = self.source()
        if self.settings.errors or self.finished_revisions.get(source) != (state or revision(self.job, source=source)):
            return None
        item = self.finished.get(source)
        return item if item and item.files_current() else None

    def refresh(self):
        self.timer.stop()
        source = self.source()
        self._style_track_source(source)
        previous_revision = self.last_revision
        paired = self.job.renderer == "vivliostyle"
        self.proof_progress.setVisible(paired and "proof" in self.active and "build" not in self.active)
        self.build_progress.setVisible("build" in self.active)
        was_paired = self.preview.isTabVisible(self.pair_tab)
        self.preview.setTabVisible(self.pair_tab, paired)
        self.edit_span.setEnabled(paired and bool(source))
        self.block_layout.setEnabled(paired and bool(source) and not self.settings.errors and not EXCLUSIVE_WORK & self.active)
        self.auto.setText("Auto proof" if paired else "Auto draft")
        if paired and (not was_paired or previous_revision is None):
            self.preview.setCurrentWidget(self.proof_pair)
        self.last_revision = revision(self.job, source=source)
        if self.last_revision != previous_revision:
            self.draft_cancel.set()
        blocked_signals = self.scope.blockSignals(True)
        self.scope.setCurrentIndex(0 if self.job.combine else 1)
        self.scope.blockSignals(blocked_signals)
        self.scope.setEnabled(len(self.job.inputs) > 1)
        title = Path(source).name if source else "No document selected"
        if source and self.job.combine and len(self.job.inputs) > 1:
            title = f"{title} · combined with {len(self.job.inputs) - 1} more"
        if self.presented_source != source:
            self.draft_key = None
            self.draft_dependencies = ()
            self._show_documents(None, None, source)
            self._discard_automatic_proof()
        current = self._current(self.last_revision)
        automatic = None
        if paired and self.automatic_proof and self.displayed_draft == (self.last_revision, source):
            item, _ = self.automatic_proof
            if item.files_current():
                automatic = item
        self.compare_button.setEnabled(bool(current and source in self.previous))
        self.print_button.setText("Print…" if current or not self.sheet.path else "Rebuild and print…")
        if self._can_reuse(current):
            build_label = "Show current proof"
        elif len(self.job.inputs) > 1 and not self.job.combine:
            build_label = "Build selected && preview"
        else:
            build_label = "Build && preview"
        self.build_button.setText(build_label)
        if self.settings.errors:
            self.doc_label.setText(f"{title} · correct highlighted settings")
            self.build_button.setEnabled(False)
            self.rebuild.setEnabled(False)
            self.build_all.setEnabled(False)
            self.density.setEnabled(False)
            self.table_flow.setEnabled(False)
            self.budget.setEnabled(False)
            self.print_button.setEnabled(False)
            return
        if current:
            result = current.result
            reader = result.reader_pdf or (result.print_pdf if result.mode == "pages" else None)
            self._show_documents(result.print_pdf, reader, source)
            self._discard_automatic_proof()
            self.doc_label.setText(f"{title} · Final PDF")
        else:
            if automatic:
                state = "Full proof · awaiting export"
            elif self.displayed_draft == (self.last_revision, source):
                state = "Typography draft · sheet proof out of date" if self.sheet.path else "Typography draft"
            elif self.sheet.path or self.reader.path:
                state = "Out of date"
            else:
                state = "Awaiting draft"
            self.doc_label.setText(f"{title} · {state}" if source else title)
            if source and self.auto.isChecked() and not self.active and self.draft_key != (self.last_revision, source):
                self.timer.start()
        self._update_plan(current or automatic, source)
        if current or automatic:
            self.proof_pair.plan = self.map.plan
            self.reader_geometry = self.plan_geometry
        blocked = not source or self.plan_geometry is None or bool(EXCLUSIVE_WORK & self.active)
        self.build_button.setEnabled(not blocked)
        self.rebuild.setEnabled(not blocked)
        self.build_all.setEnabled(not blocked and not self.job.combine and len(self.job.inputs) > 1)
        self.density.setEnabled(not blocked)
        self.table_flow.setEnabled(not blocked and paired and self.plan_geometry.content_columns > 1)
        self.budget.setEnabled(not blocked and paired)
        self.print_button.setEnabled(not blocked)
        self.preview.setTabEnabled(1, bool(self.reader.path) or not current)
        if previous_revision is None:
            self.status.setText("Open Markdown, choose a layout, and build a PDF.")

    def _update_plan(self, current, source):
        self.plan_geometry = None
        if not source:
            self.settings.show_layout_error()
            self.map.set_plan(None)
            self.summary.setText("Choose Markdown files to plan a job.")
            self.preflight.show_findings()
            self.preview.setTabText(3, "Preflight")
            return
        result = current.result if current else None
        plan = result.plan if result else None
        try:
            geom = plan.geom if plan else geometry_for(self.job)
            if result and plan is None:
                plan = impose.build_plan(result.logical_pages, geom, self.job)
            preview_job = self.job
            if not plan and geom.mode == "labels":
                preview_job = replace(self.job, sheet=replace(self.job.sheet, label_count=1, label_start_slot=1))
            provisional = None if plan else impose.build_plan(geom.pages_per_sheet, geom, preview_job)
        except (KeyError, OSError, ValueError, RuntimeError) as error:
            self.map.set_plan(None)
            self.summary.setText(str(error))
            key = error.field if isinstance(error, LayoutError) else "mode"
            self.settings.show_layout_error(key if isinstance(error, LayoutError) else "", str(error))
            self.preflight.show_findings(error=str(error), field=key)
            self.preview.setTabText(3, "Preflight (1)")
            return
        self.settings.show_layout_error()
        self.plan_geometry = geom
        self.map.set_plan(plan, exact=bool(result), reader=bool(self.reader.path),
                          flip=self.job.sheet.flip, job=self.job, provisional=provisional)
        if not plan:
            stock = f"{geom.sheet_w_mm:g} × {geom.sheet_h_mm:g} mm sheet trim"
            trim = f"{geom.page_w_mm:.1f} × {geom.page_h_mm:.1f} mm panel trim"
            gap = f"{self.job.sheet.gap_mm or 0:g} mm gutter"
            self.map.note.setText(f"{stock} · {trim} · {gap}. Build to see page order.")
        if result:
            def plural(number, word):
                return f"{number} {word}{'' if number == 1 else 's'}"
            count = (f"{plural(result.logical_pages, 'page')} · "
                     f"{plural(plan.sheet_count, 'sheet')}\n"
                     f"{plural(plan.blank_slots, 'blank slot')}")
        else:
            count = "Build to measure pages and sheets"
        self.summary.setText(f"{geom.sheet_paper} · {geom.cols} × {geom.rows} per side\n{count}")
        printer = calibration.applied_printer(self.job)
        if printer:
            self.summary.setText(f"{self.summary.text()}\nCalibrated for {printer}")
        issues = self.preflight.show_findings(self.job, geom, result)
        self.preview.setTabText(3, f"Preflight ({issues})" if issues else "Preflight")

    def _show_documents(self, sheet, reader, source):
        keep = source == self.presented_source
        self.sheet.open(sheet, keep_position=keep)
        self.reader.open(reader, keep_position=keep)
        self.live.open(reader or sheet, keep_position=keep)
        if not reader:
            self.reader_geometry = None
        if self.job.renderer == "vivliostyle" or self.proof_pair.sheet.path:
            self.proof_pair.open(sheet, reader, keep_position=keep)
            if not sheet:
                self.proof_pair.plan = None
        self.presented_source = source
        self.displayed_draft = None

    def _discard_automatic_proof(self):
        if self.automatic_proof:
            _, scratch = self.automatic_proof
            self.automatic_proof = None
            scratch.cleanup()

    def compare_builds(self):
        from .comparison import Comparison
        item = self._current()
        previous = self.previous.get(self.source())
        if not item or not previous:
            return
        if not Path(previous.result.print_pdf).is_file():
            self._report("The previous PDF could not be found.")
            return
        dialog = Comparison(self, previous.result.print_pdf, item.result.print_pdf,
                            page=self.sheet.nav.currentPage())
        dialog.exec()
        dialog.deleteLater()

    def open_css_workspace(self, checked=False, *, element=None, explain=False):
        def configure(dialog):
            dialog.source = self.source()
            dialog.compare.setVisible(bool(dialog.source))
            dialog.compare_requested.connect(lambda draft: self._compare_proofs(
                dialog, draft, "Draft CSS", "Compare CSS proofs"))
            def invalidate():
                if self.proof_review and self.proof_review[1] is dialog:
                    self._cancel_proof_review()
                    dialog.compare.setEnabled(True)
            for editor in (dialog.inline, dialog.module_text):
                editor.textChanged.connect(invalidate)
            for grid in (dialog.content, dialog.overrides):
                grid.table.itemChanged.connect(invalidate)
                grid.table.model().rowsRemoved.connect(invalidate)
            dialog.finished.connect(invalidate)
            if element and dialog.source:
                dialog.select_proof(element)
                if explain and dialog.sizing.selector.text():
                    QTimer.singleShot(0, dialog.explain_selection)
        self.settings.show_css(configure=configure)

    def show_capabilities(self):
        from .capabilities import Capabilities
        current = self._current()
        dialog = Capabilities(self, self.job, current.result if current else None)
        dialog.exec()
        dialog.deleteLater()

    def show_text_flow(self, mode="Columns"):
        from ..pdfops import open_pdf
        from .flow_preview import FlowPreview

        pane = self.proof_pair.reader if self.preview.currentWidget() == self.proof_pair else self.reader
        if not pane.path:
            self._report("Refresh or build a reading proof to inspect text flow.")
            return
        try:
            item = self._current()
            source = self.source()
            if not item and self.automatic_proof and self.displayed_draft == (revision(self.job, source=source), source):
                item, _ = self.automatic_proof
            mapped = (item if item and item.result.reader_pdf and Path(item.result.reader_pdf) == pane.path
                      and item.result.table_hits and item.files_current() else None)
            inspect_cache = {}

            def resolve_inspector(element):
                from .. import cssbuild, geometry
                from ..proof_inspection import element_payload
                from ..styles import get_style

                style = get_style(self.job.effective_style_id(), self.job.css.style_dir or None)
                geom = geometry.resolve(self.job, style)
                payload = element_payload(self.job, element, style=style, geom=geom)
                if not source:
                    return payload
                try:
                    if "html" not in inspect_cache:
                        from ..typesetting import Document
                        document = Document(self.job, Path(source), style, geom)
                        html, _stats = document.typeset()
                        inspect_cache.update(
                            document=document, html=html,
                            css=cssbuild.build_css(self.job, style, geom))
                    from .css_inspection import matched_declarations, proof_selector

                    document = inspect_cache["document"]
                    html = inspect_cache["html"]
                    selector = proof_selector(document, html, element)
                    block_key = proof_selector(document, html, element, block_only=True)
                    rules = []
                    if selector:
                        for line, pattern, context, declarations in (
                                matched_declarations(html, selector, inspect_cache["css"]) or []):
                            context_text = " › ".join(context)
                            suffix = f" · {context_text}" if context_text else ""
                            rules.append(f"line {line} · {pattern}{suffix} → {declarations}")
                    payload.update(selector=selector, block_key=block_key or "", rules=rules)
                except (OSError, ValueError, KeyError, RuntimeError):
                    pass
                return payload

            with open_pdf(pane.path) as pdf:
                options = {"table_hits": mapped.result.table_hits, "sources_current": mapped.files_current} if mapped else {}
                dialog = FlowPreview(
                    self, pdf, self.reader_geometry, pane.nav.currentPage(), mode,
                    job=self.job, apply_fix=self.apply_gap_fix,
                    inspect_resolver=resolve_inspector,
                    apply_override=lambda name, value: self._style_field_changed(
                        f"css.var.{name.lstrip('-')}", value),
                    **options)
                if mode == "Inspect element":
                    if source:
                        dialog.add_inspector_action("Open Markdown", lambda: QDesktopServices.openUrl(
                            QUrl.fromLocalFile(source)))
                    state = revision(self.job, source=source)
                    def edit_selection(checked=False, *, explain=False):
                        canvas = dialog.canvas
                        element = canvas.elements[canvas.selected] if canvas.selected is not None else None
                        if explain and not element:
                            dialog.status.setText("Select an element to explain its CSS.")
                            return
                        if element and (not item or not item.files_current()
                                        or revision(self.job, source=source) != state):
                            dialog.status.setText("Refresh the proof before editing the selected element.")
                            return
                        self.open_css_workspace(element=element, explain=explain)
                    dialog.add_inspector_action("Explain CSS…", lambda: edit_selection(explain=True))
                    dialog.add_inspector_action("Edit CSS and sizing…", edit_selection)
                    dialog.inspector.explain_requested.connect(lambda: edit_selection(explain=True))
                    dialog.inspector.sizing_requested.connect(edit_selection)
                    if self.job.renderer == "vivliostyle":
                        def layout_selection():
                            canvas = dialog.canvas
                            if canvas.selected is None or not item or not item.files_current() or (
                                    revision(self.job, source=source) != state):
                                dialog.status.setText("Select an element on the current proof first.")
                                return
                            if self.edit_block_layout(element=canvas.elements[canvas.selected]):
                                dialog.accept()
                        dialog.add_inspector_action("Block layout…", layout_selection)
                try:
                    dialog.exec()
                finally:
                    dialog.deleteLater()
        except (OSError, ValueError, RuntimeError) as error:
            self._report(f"Could not inspect text flow · {error}")

    def apply_gap_fix(self, fix, finding):
        """Apply one candidate gap fix to the job, bind the controls and refresh."""
        if self.settings.errors:
            return "Fix the invalid settings before applying a gap fix."
        try:
            updated = fix.apply(self.job)
        except (KeyError, ValueError) as error:
            return f"Could not apply gap fix: {error}"
        self.settings.bind_job(updated)
        self._report(f"Applied gap fix · {fix.label} · {fix.change_text()} "
                     f"(gap was {finding.area_mm2:.1f} mm² on page {finding.page})")
        self.refresh()
        return f"Applied {fix.label} · {fix.change_text()}"

    def compare_density(self):
        if not self.density.isEnabled() or self.settings.errors:
            return
        self.timer.stop()
        self.draft_cancel.set()
        request = Request.capture(self.job, self.source())
        self.active.add("density")
        self._report("Measuring pages and sheets…")
        self.refresh()
        self.worker.start("density", request, density_options)

    def _choose_density(self, options):
        labels = [f"{columns} columns · {width:.1f} mm · {pages} pages · {sheets} sheets"
                  + (" · current" if current else "")
                  for columns, width, pages, sheets, current in options]
        current = next((index for index, option in enumerate(options) if option[-1]), 0)
        selected, accepted = QInputDialog.getItem(
            self, "Compare column counts", "Column width, estimated reader pages and sheets",
            labels, current, False)
        if accepted:
            self.settings.rows["content.columns"].control.setText(str(options[labels.index(selected)][0]))

    def compare_budget(self):
        if not self.budget.isEnabled():
            return
        dialog = budget.BudgetDialog(self, self.job)
        if dialog.exec() != QDialog.DialogCode.Accepted or not self.budget.isEnabled():
            return
        limits = dialog.limits()
        self.timer.stop()
        self.draft_cancel.set()
        request = Request.capture(self.job, self.source())
        cancel = self.draft_cancel = Event()
        self.active.add("budget")
        self._report("Rendering candidate layout proofs…")
        self.refresh()
        workspace = self.proofs.name
        self.worker.start("budget", request, lambda queued: budget.compare(
            queued, limits, workspace, cancelled=cancel.is_set,
            progress=lambda step, detail: self.worker.progress.emit(f"{step} · {detail}")))

    def compare_table_flow(self):
        if not self.table_flow.isEnabled():
            return
        self.timer.stop()
        self.draft_cancel.set()
        cancel = self.draft_cancel = Event()
        current = Request.capture(self.job, self.source())
        flow = "prose-below" if current.job.content.wide_table_flow == "compact" else "compact"
        candidate = replace(current.job, content=replace(current.job.content, wide_table_flow=flow))
        proposed = Request.capture(candidate, current.source)
        cached_current = self._comparison_baseline(current)
        workspace = self.proofs.name
        self.active.add("table-flow")
        self._report("Rendering wide-table flow proofs…")
        self.refresh()
        self.worker.start("table-flow", current, lambda request: compare_candidate_proofs(
            request, proposed, workspace, cancel.is_set, cached_current=cached_current, cache=self.proof_cache))

    def _choose_table_flow(self, request, versions):
        from .comparison import CandidateProofReview

        flow = "prose-below" if request.job.content.wide_table_flow == "compact" else "compact"
        label = TABLE_FLOW_LABELS[flow]
        dialog = CandidateProofReview(self, versions, label, "Compare wide-table flow",
                                      current_label=f"Current · {TABLE_FLOW_LABELS[request.job.content.wide_table_flow]}",
                                      apply_label=f"Use {label.lower()}")
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if (self.settings.errors or self.source() != request.source
                    or revision(self.job, source=request.source) != request.revision
                    or not versions.files_current()):
                self._report("The job or one of its resources changed during comparison.")
                return
            self.settings.bind_job(replace(self.job, content=replace(self.job.content, wide_table_flow=flow)))
            sheets = versions.proposed.proof.result.sheets
            self._report(f"Applied {label.lower()} · {sheets} {'sheet' if sheets == 1 else 'sheets'} in the proof")
        finally:
            dialog.proofs.close_documents()
            dialog.deleteLater()

    def _choose_budget(self, request, payload):
        from .comparison import BudgetReview

        if not payload.options:
            detail = payload.failures[0] if payload.failures else "No candidate fits the selected paper."
            self._report(f"Comparison unavailable · {detail}")
            return
        dialog = BudgetReview(self, payload)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            choice = dialog.chosen
            if (self.settings.errors or self.source() != request.source
                    or revision(self.job, source=request.source) != request.revision
                    or not choice.proof.files_current()):
                self._report("The job or one of its resources changed during comparison.")
                return
            if not choice.current:
                self.settings.bind_job(replace(self.job, content=replace(
                    self.job.content, columns=choice.columns, body_size_pt=choice.body, para_gap_mm=choice.gap)))
                self._report(f"Applied layout · {choice.columns} columns · {choice.sheets} sheets in the proof")
        finally:
            dialog.proofs.close_documents()
            dialog.deleteLater()
