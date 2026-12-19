"""Qt desktop workbench for planning, previewing, building and sending PDFs."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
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

from .. import impose, pipeline, presets, printout
from ..desktop_state import revision, stamps_current
from ..geometry import LayoutError
from . import budget, calibration
from .file_tools import FileActionsMixin
from .preflight_panel import PreflightPanel
from .preview import PdfPane, ProofPair, SheetMap
from .print_dialog import PrintConfirmation
from .settings import SettingsPanel
from .style_dock import StyleDockMixin
from .work import (
    Finished,
    ProofCache,
    Request,
    Worker,
    canonical,
    compare_candidate_proofs,
    density_options,
    draft,
    full_proof,
    geometry_for,
)

MARKDOWN_FILTER = "Documents (*.md *.markdown *.mdown *.mkd *.txt);;All files (*)"
EXCLUSIVE_WORK = frozenset({"build", "print", "density", "budget", "table-flow"})
TABLE_FLOW_LABELS = {"compact": "Compact", "prose-below": "Prose below"}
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


class MainWindow(StyleDockMixin, FileActionsMixin, QMainWindow):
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

    def _toggle_proof_focus(self):
        show_panels = not (self.show_documents.isChecked() or self.show_settings.isChecked())
        self.show_documents.setChecked(show_panels)
        self.show_settings.setChecked(show_panels)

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
            with open_pdf(pane.path) as pdf:
                options = {"table_hits": mapped.result.table_hits, "sources_current": mapped.files_current} if mapped else {}
                dialog = FlowPreview(self, pdf, self.reader_geometry, pane.nav.currentPage(), mode,
                                     job=self.job, apply_fix=self.apply_gap_fix, **options)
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
