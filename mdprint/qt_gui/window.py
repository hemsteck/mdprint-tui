"""Qt desktop workbench for planning, previewing, building and sending PDFs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import QSettings, Qt, QTimer, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtWidgets import QFileDialog as QFileDialog
from PySide6.QtWidgets import QInputDialog as QInputDialog

from .. import pipeline, presets, printout
from ..desktop_state import revision, stamps_current
from . import calibration
from .file_tools import FileActionsMixin
from .preflight_panel import PreflightPanel
from .preview import PdfPane, ProofPair, SheetMap
from .print_dialog import PrintConfirmation
from .proof_work import EXCLUSIVE_WORK, ProofWorkMixin
from .settings import SettingsPanel
from .style_dock import StyleDockMixin
from .work import (
    Finished,
    ProofCache,
    Request,
    Worker,
    canonical,
    draft,
    full_proof,
)

BUILD_STAGES = {
    "start": (0, "Preparing document"),
    "layout": (0, "Preparing Markdown and CSS"),
    "render": (1, "Rendering reading pages"),
    "pdf": (2, "Checking page geometry"),
    "pages": (3, "Imposing sheets"),
    "impose": (4, "Checking and saving PDFs"),
    "done": (5, "PDF saved"),
    "failed": (5, "Build failed"),
}
BUILD_STEPS = 5


class MainWindow(ProofWorkMixin, StyleDockMixin, FileActionsMixin, QMainWindow):
    def __init__(self, job):
        super().__init__()
        self.setWindowTitle("mdprint")
        self.setAcceptDrops(True)
        self.resize(1350, 850)
        self.setMinimumSize(900, 590)
        self.preferences = QSettings("mdprint", "Qt desktop")
        self.proofs = TemporaryDirectory(prefix="mdprint-proof-", ignore_cleanup_errors=True)
        self.proof_cache = ProofCache()
        self.worker = Worker(self)
        self.worker.finished.connect(self._work_finished, Qt.ConnectionType.QueuedConnection)
        self.worker.progress.connect(self._report, Qt.ConnectionType.QueuedConnection)
        self.worker.build_progress.connect(self._update_build_progress, Qt.ConnectionType.QueuedConnection)
        self.active = set()
        self.build_request = None
        self.finished: dict[str, Finished] = {}
        self.previous: dict[str, Finished] = {}
        self.finished_revisions: dict[str, tuple] = {}
        self.print_after = False
        self.draft_key = None
        self.draft_cancel = Event()
        self.draft_dependencies = ()
        self.displayed_draft = None
        self.automatic_proof = None
        self.style_sample_cancel = Event()
        self.style_sample_request = None
        self.proof_review = None
        self.presented_source = ""
        self.last_revision = None
        self.plan_geometry = None
        self.reader_geometry = None
        job.inputs = [canonical(item) for item in job.inputs]
        self.settings = SettingsPanel(job)
        self.settings.variables_panel.open_workspace.connect(self.open_css_workspace)
        self.settings.job_changed.connect(self.refresh)
        self.settings.title.connect(self._report)
        self.settings.catalog_changed.connect(self._refresh_preset_lists)
        self.settings.ai_style_requested.connect(self.create_ai_style)
        self.items = QListWidget()
        self.items.setAccessibleName("Markdown documents")
        self.items.currentRowChanged.connect(lambda _: self.refresh())
        self.status = QLabel("Add Markdown to begin")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.heading = QLabel("mdprint")
        self.heading.setObjectName("heading")
        self.doc_label = QLabel()
        self.doc_label.setWordWrap(True)
        self.doc_label.setObjectName("document")
        self.sheet = PdfPane()
        self.reader = PdfPane()
        self.live = PdfPane()
        self.live.set_actual_size()
        self.reader.add_action("Find on sheet", self._find_on_sheet)
        self.map = SheetMap()
        self.map.reader_requested.connect(self._open_reader)
        self.map.sheet_requested.connect(self._open_sheet)
        self.map.assembly_requested.connect(self._show_assembly)
        self.preview = QTabWidget()
        self.preflight = PreflightPanel(self._open_finding, self.settings.focus_field, self._open_table_finding)
        for widget, title in ((self.sheet, "Sheet PDF"), (self.reader, "Reading PDF"),
                              (self.map, "Sheet map"), (self.preflight, "Preflight")):
            self.preview.addTab(widget, title)
        self.proof_pair = ProofPair()
        self.pair_tab = self.preview.addTab(self.proof_pair, "Reader & sheet")
        self.live_tab = self.preview.addTab(self.live, "Live type (1:1)")
        self.proof_progress = QProgressBar(visible=False, textVisible=False, maximum=0)
        self.proof_progress.setAccessibleName("Rendering the reader and sheet proofs")
        self.proof_progress.setFixedHeight(5)
        self.build_progress = QProgressBar(visible=False, maximum=0)
        self.build_progress.setAccessibleName("Build progress")
        self.scope = QComboBox()
        self.scope.setAccessibleName("Multiple document output")
        self.scope.addItem("Combine into one PDF", True)
        self.scope.addItem("Separate PDFs", False)
        self.scope.currentIndexChanged.connect(self._set_scope)
        self.auto = QCheckBox("Auto draft")
        self.auto.setChecked(True)
        self.auto.toggled.connect(self.refresh)
        self.build_button = QPushButton("Build && preview")   # && renders a literal &
        self.build_button.setObjectName("primary")
        self.build_button.clicked.connect(self.build)
        self.print_button = QPushButton("Print…")
        self.print_button.clicked.connect(self.print_current)
        self.timer = QTimer(self, singleShot=True, interval=500)
        self.timer.timeout.connect(self._start_draft)
        self.watch = QTimer(self, interval=700)
        self.watch.timeout.connect(self._poll)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.document().setMaximumBlockCount(300)
        self.log.setMaximumHeight(120)
        self.log.hide()
        self._layout()
        self._menu()
        self._init_style_dock()
        self._sync_inputs()
        geometry = self.preferences.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        layout = self.preferences.value("panels")
        if layout:
            self.panels.restoreState(layout)
        self.watch.start()
        self.refresh()

    @property
    def job(self):
        return self.settings.job

    def _layout(self):
        def button(label, call):
            widget = QPushButton(label)
            widget.clicked.connect(call)
            return widget

        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 10)
        toolbar = QHBoxLayout()
        for widget in (self.heading, button("Add Markdown…", self.add_files),
                       button("GitHub…", self.import_github),
                       button("Open job…", self.open_job), button("Save job…", self.save_job)):
            toolbar.addWidget(widget)
        toolbar.addStretch()
        for widget in (self.auto, self.build_button, self.print_button):
            toolbar.addWidget(widget)
        outer.addLayout(toolbar)

        left = self.documents_panel = QWidget()
        documents = QVBoxLayout(left)
        documents.setContentsMargins(2, 0, 2, 0)
        documents.addWidget(QLabel("Documents"))
        documents.addWidget(self.scope)
        documents.addWidget(self.items, 1)
        controls = QHBoxLayout()
        for label, callback in (
                ("Remove", self.remove_file), ("Up", lambda: self.move_file(-1)),
                ("Down", lambda: self.move_file(1))):
            controls.addWidget(button(label, callback))
        documents.addLayout(controls)
        documents.addWidget(self.summary)
        self.compare_button = button("Compare builds…", self.compare_builds)
        documents.addWidget(self.compare_button)
        documents.addWidget(button("Open output folder", self.open_output))
        activity = QCheckBox("Build activity")
        activity.toggled.connect(self.log.setVisible)
        documents.addWidget(activity)
        documents.addSpacing(6)
        self.preset_lists = {}
        for title, group in (("Imposition presets", "output"), ("Style presets", "format")):
            documents.addWidget(QLabel(title))
            listing = QListWidget()
            listing.setAccessibleName(f"{title} list")
            listing.setMaximumHeight(118)
            listing.setToolTip("Double-click a preset to apply it")
            listing.itemDoubleClicked.connect(
                lambda item, g=group: self.settings.apply_preset(g, item.text()))
            documents.addWidget(listing)
            self.preset_lists[group] = listing
        self._refresh_preset_lists()

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(8, 0, 8, 0)
        center_layout.addWidget(self.doc_label)
        center_layout.addWidget(self.proof_progress)
        center_layout.addWidget(self.build_progress)
        center_layout.addWidget(self.preview, 1)
        panels = self.panels = QSplitter()
        panels.setChildrenCollapsible(False)
        panels.addWidget(left)
        panels.addWidget(center)
        panels.addWidget(self.settings)
        panels.setStretchFactor(1, 1)
        panels.setSizes([205, 780, 345])
        outer.addWidget(panels, 1)
        outer.addWidget(self.log)
        outer.addWidget(self.status)
        self.setCentralWidget(root)

    def _refresh_preset_lists(self):
        if not hasattr(self, "preset_lists"):
            return
        for group, listing in self.preset_lists.items():
            current = listing.currentItem().text() if listing.currentItem() else ""
            listing.blockSignals(True)
            listing.clear()
            listing.addItems(sorted(presets.all_presets(group)))
            matches = listing.findItems(current, Qt.MatchFlag.MatchExactly)
            if matches:
                listing.setCurrentItem(matches[0])
            listing.blockSignals(False)

    def _menu(self):
        file_menu = self.menuBar().addMenu("File")
        build_menu = self.menuBar().addMenu("Build")
        style_menu = self.menuBar().addMenu("Style")
        view_menu = self.menuBar().addMenu("View")
        style_menu.addAction("Modular style presets…", self.choose_style_module)
        style_menu.addAction("CSS workspace…", self.open_css_workspace)
        style_menu.addAction("AI style preset…", self.create_ai_style)
        style_menu.addAction("Choose style…", self.choose_style)
        style_menu.addAction("Choose font…", self.choose_font)
        self.block_layout = style_menu.addAction("Block layout and table panels…", self.edit_block_layout)
        self.edit_span = style_menu.addAction("Set Markdown block span…", self.edit_markdown_span)
        style_menu.addAction("Export portable style…", self.export_style)
        for menu, label, key, callback in (
                (file_menu, "Add Markdown…", "Ctrl+O", self.add_files),
                (file_menu, "Open job…", "Ctrl+Shift+O", self.open_job),
                (file_menu, "Save job…", "Ctrl+S", self.save_job),
                (file_menu, "Print…", "Ctrl+P", self.print_current),
                (build_menu, "Build or show proof", "Ctrl+B", self.build),
                (build_menu, "Refresh draft", "Ctrl+R", self._start_draft),
                (view_menu, "Find in preview", "Ctrl+F", self.find_in_pdf)):
            action = QAction(label, self)
            action.setShortcut(QKeySequence(key))
            action.triggered.connect(callback)
            menu.addAction(action)
        self.rebuild = build_menu.addAction("Rebuild & preview", lambda: self._start_build())
        file_menu.addAction("Import GitHub repository…", self.import_github)
        file_menu.addAction("Printer calibration…", self.configure_calibration)
        file_menu.addAction("Print recipes…", self.choose_recipe)
        file_menu.addAction("Recent jobs…", self.open_recent_job)
        file_menu.addAction("Build && print history…", self.show_history)
        file_menu.addAction("Open current proof PDF", self.open_current_pdf)
        file_menu.addAction("Export sheet map SVG…", self.export_map_svg)
        file_menu.addAction("Export rebuild bundle…", self.export_bundle)
        file_menu.addAction("Open rebuild bundle…", self.open_bundle)
        file_menu.addSeparator()
        file_menu.addAction("Style and module history…", self.style_history)
        file_menu.addAction("Rename preset…", self.rename_preset)
        file_menu.addAction("Delete preset…", self.delete_preset)
        file_menu.addAction("Import presets…", self.import_presets)
        file_menu.addAction("Export presets…", self.export_presets)
        self.rebuild.setShortcut(QKeySequence("Ctrl+Shift+B"))
        self.build_all = build_menu.addAction("Build all separate PDFs", lambda: self._start_build(all_files=True))
        self.density = build_menu.addAction("Compare column counts…", self.compare_density)
        self.table_flow = build_menu.addAction("Compare wide-table flow…", self.compare_table_flow)
        self.budget = build_menu.addAction("Compare layouts for a sheet budget…", self.compare_budget)
        self.save_extras = build_menu.addAction("Save CSS, job and assembly instructions with build")
        self.save_extras.setCheckable(True)
        self.save_extras.toggled.connect(self.refresh)
        self.show_documents = view_menu.addAction("Documents")
        self.show_settings = view_menu.addAction("Settings")
        for action, panel in ((self.show_documents, self.documents_panel),
                              (self.show_settings, self.settings)):
            action.setCheckable(True)
            action.setChecked(True)
            action.toggled.connect(panel.setVisible)
        focus = view_menu.addAction("Toggle proof focus", self._toggle_proof_focus)
        focus.setShortcut(QKeySequence("F11"))
        view_menu.addAction("Sheet layout", lambda: self.preview.setCurrentWidget(self.map))
        view_menu.addAction("Renderer support and PDF fonts…", self.show_capabilities)
        view_menu.addAction("Inspect text flow…", lambda: self.show_text_flow())
        view_menu.addAction("Markdown feature report…", self.show_markdown_report)
        view_menu.addAction("Inspect element…", lambda: self.show_text_flow("Inspect element"))
        view_menu.addAction("Live type (1:1)", lambda: self.preview.setCurrentWidget(self.live))

    def _find_on_sheet(self):
        if not self._current():
            self._report("Build the PDF to locate the reading page on a sheet.")
            return
        page = self.reader.nav.currentPage() + 1
        current_face = self.map.face.currentIndex()
        faces = self.map.plan.faces_by_page.get(page, ()) if self.map.plan else ()
        if faces:
            index = current_face if current_face in faces else faces[0]
            self.map.face.setCurrentIndex(index)
            self._open_sheet(index)
            return
        self._report(f"Page {page} is outside the imposed sheet plan.")

    def _open_reader(self, page):
        self.preview.setCurrentWidget(self.reader)
        self.reader.jump(page)

    def _open_sheet(self, page):
        self.sheet.clear_issue()
        self.preview.setCurrentWidget(self.sheet)
        self.sheet.jump(page)

    def _open_finding(self, finding):
        fresh_proof = (self.automatic_proof and self.displayed_draft == (self.last_revision, self.source())
                       and self.automatic_proof[0].files_current())
        if not self._current() and not fresh_proof:
            self.refresh()
            return
        self._open_sheet(finding.face)
        if finding.region:
            self.sheet.show_issue(finding.face, finding.region, finding.text)

    def _open_table_finding(self, cell):
        from .flow_preview import show_table_source

        source = self.source()
        state = revision(self.job, source=source)
        item = self._current(state)
        if not item and self.automatic_proof and self.displayed_draft == (state, source):
            item, _ = self.automatic_proof
        if not item or not item.files_current() or not any(issue.cell == cell for issue in item.result.table_findings):
            self._report("Refresh the proof before opening its table source.")
            return
        try:
            show_table_source(self, cell)
        except (OSError, UnicodeError) as error:
            self._report(f"Could not open the table source · {error}")

    def _show_assembly(self):
        proof = self._current()
        if proof and proof.result.instructions:
            QMessageBox.information(self, "Assembly instructions", proof.result.instructions)

    def find_in_pdf(self):
        widget = self.preview.currentWidget()
        if isinstance(widget, PdfPane):
            widget.search_entry.setFocus()
            widget.search_entry.selectAll()

    def _start_draft(self):
        if self.active or self.settings.errors or not self.source() or self._current() or self.plan_geometry is None:
            return
        request = Request.capture(self.job, self.source())
        cancel = self.draft_cancel = Event()
        if request.job.renderer == "vivliostyle":
            self.active.add("proof")
            self.proof_progress.show()
            self._report("Rendering reader and sheet proofs…")
            workspace = self.proofs.name
            self.worker.start("proof", request, lambda queued: full_proof(queued, workspace, cancel.is_set))
            return
        self.active.add("draft")
        self._report("Rendering draft…")
        self.worker.start("draft", request, lambda queued: draft(queued, cancel.is_set))

    def build(self):
        current = self._current()
        if self._can_reuse(current) and not EXCLUSIVE_WORK & self.active:
            self.refresh()
            self.preview.setCurrentWidget(self.proof_pair if self.job.renderer == "vivliostyle" else self.sheet)
            self._report(f"Current proof · {Path(current.result.print_pdf).name}")
            return
        self._start_build()

    def _can_reuse(self, current):
        if not current:
            return False
        result = current.result
        extras = [result.css_path, result.job_path, result.instructions_path]
        if self.job.keep_html:
            extras.append(result.html_path)
        if self.save_extras.isChecked() or self.job.keep_html:
            return all(path and Path(path).is_file() for path in extras)
        return True

    def _start_build(self, print_after=False, all_files=False):
        if self.settings.errors or self.plan_geometry is None or EXCLUSIVE_WORK & self.active:
            return
        self.timer.stop()
        self.draft_cancel.set()
        request = Request.capture(self.job, self.source(), all_files=all_files)
        self.print_after = print_after
        self.build_request = request
        self.active.add("build")
        count = 1 if request.job.combine else len(request.job.inputs)
        self.build_progress.setRange(0, count * BUILD_STEPS)
        self.build_progress.setValue(0)
        self.build_progress.setFormat("Preparing build…")
        self.build_progress.setToolTip("")
        self._report("Building PDF…")
        self.refresh()
        # Capture UI options before dispatching to the worker thread.
        extras = self.save_extras.isChecked() or request.job.keep_html
        self.worker.start("build", request, lambda queued: self._build_outputs(queued, extras))

    def _build_outputs(self, request, extras):
        request.job.open_after = False
        results = pipeline.build_job(request.job, emit_extras=extras, proof_dir=Path(self.proofs.name),
                                     track_table_sources=True,
                                     progress=lambda step, detail: self.worker.progress.emit(f"{step} · {detail}"),
                                     document_progress=lambda index, total, name, stage:
                                     self.worker.build_progress.emit(request, index, total, name, stage))
        outputs = [Finished.capture(result) for result in results if result.print_pdf]
        warnings = [
            f"{Path(result.source).name} · {warning}"
            for result in results for warning in result.warnings
        ]
        return outputs, warnings, len(results) - len(outputs)

    @Slot(object, int, int, str, str)
    def _update_build_progress(self, request, index, total, name, stage):
        if request is not self.build_request or "build" not in self.active or stage not in BUILD_STAGES:
            return
        step, label = BUILD_STAGES[stage]
        value = index * BUILD_STEPS + step
        if value >= self.build_progress.value():
            self.build_progress.setValue(value)
            self.build_progress.setFormat(f"PDF {index + 1} of {total} · {label}")
            self.build_progress.setToolTip(name)

    @Slot(str, object, object, str)
    def _work_finished(self, action, request, payload, error):
        if action == "candidate-review":
            self._show_proof_review(request, payload, error)
            return
        if action == "style-sample":
            pending = self.style_sample_request
            if pending and pending[0] is request:
                pending[1].show_sample(pending[2], payload, error)
            return
        self.active.discard(action)
        matches = revision(self.job, source=request.source) == request.revision and not self.settings.errors
        if action == "proof":
            selected = matches and self.source() == request.source and not EXCLUSIVE_WORK & self.active
            if payload:
                item, scratch = payload
                if selected and item.files_current():
                    result = item.result
                    reader = result.reader_pdf or result.print_pdf
                    self._show_documents(result.print_pdf, reader, request.source)
                    self._discard_automatic_proof()
                    self.automatic_proof = item, scratch
                    self.draft_key = self.displayed_draft = request.revision, request.source
                    self.draft_dependencies = item.dependencies
                    self._report("Full proof ready")
                else:
                    scratch.cleanup()
            elif selected and error:
                self.draft_key = request.revision, request.source
                self._report(f"Proof unavailable · {error}")
        elif action == "draft":
            if matches and self.source() == request.source and (payload is not None or error):
                self.draft_key = request.revision, request.source
                if not error and not EXCLUSIVE_WORK & self.active:
                    path, self.draft_dependencies = payload
                    if not stamps_current(self.draft_dependencies):
                        self.draft_key = None
                        self.refresh()
                        return
                    was_empty = not self.sheet.path and not self.reader.path
                    if was_empty or not self.sheet.path:
                        self.sheet.status.setText("Build & preview to see the exact sheet PDF.")
                    self.reader.open(path, keep_position=not was_empty)
                    self.live.open(path, keep_position=not was_empty)
                    self.reader_geometry = self.plan_geometry
                    if was_empty and self.preview.currentWidget() == self.sheet:
                        self.preview.setCurrentWidget(self.reader)
                    self.displayed_draft = self.draft_key
            if not EXCLUSIVE_WORK & self.active and (payload is not None or error):
                self._report(f"Draft unavailable · {error}" if error else "Draft ready")
        elif action == "build":
            self.build_request = None
            print_after, self.print_after = self.print_after, False
            if error:
                self._report(f"Build failed · {error}")
            else:
                outputs, warnings, failed = payload
                for warning in warnings:
                    self.log.appendPlainText(warning)
                built = {canonical(item.result.source): item for item in outputs}
                for source, item in built.items():
                    if source in self.finished:
                        self.previous[source] = self.finished[source]
                    self.finished[source] = item
                    known = request.result_revisions.get(source)
                    if known is None:
                        known = revision(request.job, source=source)
                    self.finished_revisions[source] = known
                if matches and self.source() in built:
                    target = self.proof_pair if request.job.renderer == "vivliostyle" else self.sheet
                    self.preview.setCurrentWidget(target)
                amount = f"{len(outputs)} PDF{'' if len(outputs) == 1 else 's'}"
                summary = f"Built {amount}" if matches else f"Saved {amount} earlier"
                if failed:
                    summary += f" · {failed} failed. See Build activity."
                elif warnings:
                    summary += f" · {len(warnings)} notice{'' if len(warnings) == 1 else 's'}"
                self._report(summary)
                if print_after and matches and self.source() == request.source and self._current():
                    self.refresh()
                    self.print_current()
        elif action == "density":
            if error:
                self._report(f"Comparison unavailable · {error}")
            elif matches and self.source() == request.source:
                self._report("Column counts measured")
                self._choose_density(payload)
            else:
                self._report("The job changed during comparison.")
        elif action == "budget":
            if error:
                self._report(f"Comparison unavailable · {error}")
            elif payload:
                try:
                    if matches and self.source() == request.source:
                        self._report("Layout proofs ready to compare")
                        self._choose_budget(request, payload)
                    else:
                        self._report("The job changed during comparison.")
                finally:
                    payload.close()
            elif not matches:
                self._report("The job changed during comparison.")
        elif action == "table-flow":
            try:
                if error:
                    self._report(f"Comparison unavailable · {error}")
                elif not matches or self.source() != request.source or not payload.files_current():
                    self._report("The job or one of its resources changed during comparison.")
                else:
                    self._report("Wide-table flow proofs ready to compare")
                    self._choose_table_flow(request, payload)
            finally:
                if payload:
                    payload.close()
        elif action == "print":
            if error:
                self._report(f"Print failed · {error}")
            else:
                self._report(payload[0]["message"] if payload else "No PDF sent")
        self.refresh()

    def print_current(self):
        if self.settings.errors or not self.source() or EXCLUSIVE_WORK & self.active:
            return
        item = self._current()
        if item is None:
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, "Rebuild and print?",
                                    "Build the current job before reviewing the print settings?") == yes:
                self._start_build(print_after=True)
            return
        dialog = PrintConfirmation(self, item.result.print_pdf, self.job)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if item.result.content_findings:
            findings = item.result.content_findings
            messages = "\n".join(message for _, message in findings[:8])
            if len(findings) > 8:
                messages += f"\nSee Preflight for {len(findings) - 8} more findings."
            confirm = QMessageBox.question(self, "Print despite proof findings?",
                                           f"{messages}\n\nSend this PDF to the selected printer?",
                                           defaultButton=QMessageBox.StandardButton.No)
            if confirm != QMessageBox.StandardButton.Yes:
                return
        if self._current() is not item:
            self._report("The PDF changed while reviewing print settings. Review it again.")
            return
        printer, copies, paper = dialog.values()
        calibrated = calibration.applied_printer(self.job)
        if calibrated and calibrated != (printer or QPrinterInfo.defaultPrinterName()):
            self._report(f"This proof is calibrated for {calibrated}. Select that printer or rebuild with another profile.")
            return
        request = Request.capture(self.job, self.source())
        self.active.add("print")
        self._report("Sending PDF to printer…")
        self.refresh()

        def send(queued):
            if revision(queued.job, source=queued.source) != queued.revision or not item.files_current():
                raise RuntimeError("The PDF or its source changed before printing.")
            return printout.print_job_results(queued.job, [item.result], printer=printer, copies=copies, paper=paper)

        self.worker.start("print", request, send)

    def closeEvent(self, event):
        if self.active & EXCLUSIVE_WORK:
            self._report("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        self.timer.stop()
        self.draft_cancel.set()
        self.style_sample_cancel.set()
        self._cancel_proof_review()
        self.watch.stop()
        self.preferences.setValue("geometry", self.saveGeometry())
        self.preferences.setValue("panels", self.panels.saveState())
        self.worker.shutdown()
        self.sheet.open(None)
        self.reader.open(None)
        self.live.open(None)
        self.proof_pair.open(None, None, keep_position=False)
        self._discard_automatic_proof()
        self.proofs.cleanup()
        event.accept()
