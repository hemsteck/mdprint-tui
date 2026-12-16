"""Qt desktop workbench for planning, previewing, building and sending PDFs."""
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, Slot
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import pipeline, printout
from ..desktop_state import revision
from ..spec import Job
from .preview import PdfPane, SheetMap
from .print_dialog import PrintConfirmation
from .settings import SettingsPanel
from .work import Finished, Request, Worker, draft, plan_for

MARKDOWN_FILTER = "Documents (*.md *.markdown *.mdown *.mkd *.txt);;All files (*)"


class MainWindow(QMainWindow):
    def __init__(self, job):
        super().__init__()
        self.setWindowTitle("mdprint")
        self.setAcceptDrops(True)
        self.resize(1350, 850)
        self.setMinimumSize(900, 590)
        self.preferences = QSettings("mdprint", "Qt desktop")
        self.worker = Worker(self)
        self.worker.finished.connect(self._work_finished, Qt.ConnectionType.QueuedConnection)
        self.worker.progress.connect(self._report, Qt.ConnectionType.QueuedConnection)
        self.active = set()
        self.finished: dict[str, Finished] = {}
        self.previous: dict[str, Finished] = {}
        self.finished_revision = None
        self.print_after = False
        self.draft_key = None
        self.displayed_draft = None
        self.measured = {}
        self.presented_source = ""
        self.last_revision = None
        self.settings = SettingsPanel(job)
        self.settings.job_changed.connect(self.refresh)
        self.settings.title.connect(self._report)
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
        self.reader.add_action("Find on sheet", self._find_on_sheet)
        self.map = SheetMap()
        self.map.reader_requested.connect(self._open_reader)
        self.map.sheet_requested.connect(self._open_sheet)
        self.preview = QTabWidget()
        for widget, title in ((self.sheet, "Sheet PDF"), (self.reader, "Reading PDF"), (self.map, "Sheet map")):
            self.preview.addTab(widget, title)
        self.auto = QCheckBox("Auto draft")
        self.auto.setChecked(True)
        self.auto.toggled.connect(self.refresh)
        self.build_button = QPushButton("Build + preview")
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
        self._sync_inputs()
        geometry = self.preferences.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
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
                       button("Open job…", self.open_job), button("Save job…", self.save_job)):
            toolbar.addWidget(widget)
        toolbar.addStretch()
        for widget in (self.auto, self.build_button, self.print_button):
            toolbar.addWidget(widget)
        outer.addLayout(toolbar)

        left = QWidget()
        documents = QVBoxLayout(left)
        documents.setContentsMargins(2, 0, 2, 0)
        documents.addWidget(QLabel("Documents"))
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

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(8, 0, 8, 0)
        center_layout.addWidget(self.doc_label)
        center_layout.addWidget(self.preview, 1)
        panels = QSplitter()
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

    def _menu(self):
        file_menu = self.menuBar().addMenu("File")
        build_menu = self.menuBar().addMenu("Build")
        view_menu = self.menuBar().addMenu("View")
        for menu, label, key, callback in (
                (file_menu, "Add Markdown…", "Ctrl+O", self.add_files),
                (file_menu, "Open job…", "Ctrl+Shift+O", self.open_job),
                (file_menu, "Save job…", "Ctrl+S", self.save_job),
                (file_menu, "Print…", "Ctrl+P", self.print_current),
                (build_menu, "Build + preview", "Ctrl+B", self.build),
                (build_menu, "Refresh draft", "Ctrl+R", self._start_draft),
                (view_menu, "Find in preview", "Ctrl+F", self.find_in_pdf)):
            action = QAction(label, self)
            action.setShortcut(QKeySequence(key))
            action.triggered.connect(callback)
            menu.addAction(action)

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
            candidate = str(Path(path).expanduser().resolve())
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

    def open_job(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open job", filter="mdprint job (*.json)")
        if not path:
            return
        try:
            job = Job.load(path)
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.warning(self, "Could not open job", str(error))
            return
        job.inputs = [str(Path(item).expanduser().resolve()) for item in job.inputs]
        self.settings.applied.clear()
        self.settings.bind_job(job)
        self._sync_inputs()
        self.refresh()

    def save_job(self):
        if self.settings.errors:
            self._report("Correct highlighted settings before saving.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save job", "mdprint.job.json", "mdprint job (*.json)")
        if path:
            try:
                self.job.save(path)
            except OSError as error:
                self._report(str(error))
            else:
                self._report(f"Saved {Path(path).name}")

    def open_output(self):
        from PySide6.QtCore import QUrl
        folder = Path(self.job.output_dir or (Path(self.source()).parent if self.source() else "."))
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))
        else:
            self._report("The output folder will be created during the build.")

    def _report(self, text):
        self.status.setText(text)
        self.log.appendPlainText(text)

    def _poll(self):
        state = revision(self.job)
        target = self.finished.get(self.source())
        if state != self.last_revision or (self.finished_revision == state and target
                                           and self.print_button.text() == "Print…" and not target.files_current()):
            self.refresh()

    def _current(self):
        if self.settings.errors or self.finished_revision != revision(self.job):
            return None
        item = self.finished.get(self.source())
        return item if item and item.files_current() else None

    def refresh(self):
        self.timer.stop()
        source = self.source()
        previous_revision = self.last_revision
        self.last_revision = revision(self.job)
        title = Path(source).name if source else "No document selected"
        if source and self.job.combine and len(self.job.inputs) > 1:
            title = f"{title} · combined with {len(self.job.inputs) - 1} more"
        if self.presented_source != source:
            self.draft_key = None
            self._show_documents(None, None, source)
        current = self._current()
        blocked = bool(self.settings.errors or not source or {"build", "print"} & self.active)
        self.build_button.setEnabled(not blocked)
        self.print_button.setEnabled(not blocked)
        self.compare_button.setEnabled(bool(current and source in self.previous))
        self.print_button.setText("Print…" if current or not self.sheet.path else "Rebuild and print…")
        if self.settings.errors:
            self.doc_label.setText(f"{title} · correct highlighted settings")
            return
        if current:
            result = current.result
            reader = result.reader_pdf or (result.print_pdf if result.mode == "pages" else None)
            self._show_documents(result.print_pdf, reader, source)
            self.doc_label.setText(f"{title} · Final PDF")
        else:
            state = "Draft" if self.displayed_draft == (self.last_revision, source) else "Awaiting draft"
            if self.sheet.path and state != "Draft":
                state = "Out of date"
            self.doc_label.setText(f"{title} · {state}" if source else title)
            if source and self.auto.isChecked() and not self.active and self.draft_key != (self.last_revision, source):
                self.timer.start()
        self._update_plan(current, source)
        self.preview.setTabEnabled(1, bool(self.reader.path) or not current)
        if previous_revision is None:
            self.status.setText("Open Markdown, choose a layout, and build a PDF.")

    def _update_plan(self, current, source):
        if not source:
            self.map.set_plan(None)
            self.summary.setText("Choose Markdown files to plan a job.")
            return
        draft_pages = self.measured.get((self.last_revision, source), 0)
        pages = current.result.logical_pages if current else draft_pages or 8
        try:
            plan = plan_for(self.job, pages)
        except (KeyError, OSError, ValueError, RuntimeError) as error:
            self.map.set_plan(None)
            self.summary.setText(str(error))
            return
        exact = bool(current)
        label = "Built" if exact else "Estimated"
        self.map.set_plan(plan, exact=exact, reader=bool(self.reader.path), flip=self.job.sheet.flip)
        self.summary.setText(f"{label} · {pages} pages\n{plan.sheet_count} sheets · {plan.blank_slots} blank slots")
        if exact and current.result.warnings:
            self.summary.setToolTip("\n".join(current.result.warnings))
        else:
            self.summary.setToolTip("\n".join(plan.notes))

    def _show_documents(self, sheet, reader, source):
        keep = source == self.presented_source
        self.sheet.open(sheet, keep_position=keep)
        self.reader.open(reader, keep_position=keep)
        self.presented_source = source
        self.displayed_draft = None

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

    def _find_on_sheet(self):
        if not self._current():
            self._report("Build the PDF to locate the reading page on a sheet.")
            return
        page = self.reader.nav.currentPage() + 1
        ordered = range(len(self.map.faces))
        current_face = self.map.face.currentIndex()
        for index in dict.fromkeys((current_face, *ordered)):
            if index >= 0 and any(page in row for row in self.map.faces[index]):
                self.map.face.setCurrentIndex(index)
                self._open_sheet(index)
                return
        self._report(f"Page {page} is outside the imposed sheet plan.")

    def _open_reader(self, page):
        self.preview.setCurrentWidget(self.reader)
        self.reader.jump(page)

    def _open_sheet(self, page):
        self.preview.setCurrentWidget(self.sheet)
        self.sheet.jump(page)

    def find_in_pdf(self):
        widget = self.preview.currentWidget()
        if isinstance(widget, PdfPane):
            widget.search_entry.setFocus()
            widget.search_entry.selectAll()

    def _start_draft(self):
        if self.active or self.settings.errors or not self.source() or self._current():
            return
        request = Request.capture(self.job, self.source())
        self.active.add("draft")
        self._report("Rendering draft…")
        self.worker.start("draft", request, draft)

    def build(self):
        self._start_build()

    def _start_build(self, print_after=False):
        if self.settings.errors or not self.source() or {"build", "print"} & self.active:
            return
        self.timer.stop()
        request = Request.capture(self.job, self.source())
        self.print_after = print_after
        self.active.add("build")
        self._report("Building PDF…")
        self.refresh()
        self.worker.start("build", request, self._build_outputs)

    def _build_outputs(self, request):
        results = pipeline.build_job(request.job,
                                     progress=lambda step, detail: self.worker.progress.emit(f"{step} · {detail}"))
        return [Finished.capture(result) for result in results if result.print_pdf], [
            f"{Path(result.source).name} · {warning}"
            for result in results for warning in result.warnings
        ]

    @Slot(str, object, object, str)
    def _work_finished(self, action, request, payload, error):
        self.active.discard(action)
        matches = revision(self.job) == request.revision and not self.settings.errors
        if action == "draft":
            if matches and self.source() == request.source:
                self.draft_key = request.revision, request.source
                if not error and "build" not in self.active:
                    self.measured = {self.draft_key: payload.pages}
                    self._show_documents(payload.sheet_pdf, payload.reader_pdf, request.source)
                    self.displayed_draft = self.draft_key
            if "build" not in self.active:
                self._report(f"Draft unavailable · {error}" if error else "Draft ready")
        elif action == "build":
            print_after, self.print_after = self.print_after, False
            if error:
                self._report(f"Build failed · {error}")
            else:
                outputs, warnings = payload
                for warning in warnings:
                    self.log.appendPlainText(warning)
                if matches:
                    built = {item.result.source: item for item in outputs}
                    self.previous = {source: item for source, item in self.finished.items() if source in built}
                    self.finished = built
                    self.finished_revision = request.revision
                    self.preview.setCurrentWidget(self.sheet)
                self._report(f"Built {len(outputs)} PDF(s) · {len(warnings)} notices"
                             if matches else f"Saved {len(outputs)} PDF(s) from an earlier revision")
                if print_after and matches and self.source() == request.source and self._current():
                    self.refresh()
                    self.print_current()
        else:
            if error:
                self._report(f"Print failed · {error}")
            else:
                self._report(payload[0]["message"] if payload else "No PDF sent")
        self.refresh()

    def print_current(self):
        if self.settings.errors or not self.source() or {"build", "print"} & self.active:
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
        if self._current() is not item:
            self._report("The PDF changed while reviewing print settings. Review it again.")
            return
        printer, copies = dialog.values()
        request = Request.capture(self.job, self.source())
        self.active.add("print")
        self._report("Sending PDF to printer…")
        self.refresh()

        def send(queued):
            if revision(queued.job) != queued.revision or not item.files_current():
                raise RuntimeError("The PDF or its source changed before printing.")
            return printout.print_job_results(queued.job, [item.result], printer=printer, copies=copies)

        self.worker.start("print", request, send)

    def closeEvent(self, event):
        if self.active & {"build", "print"}:
            self._report("Wait for the build or print job to finish before closing.")
            event.ignore()
            return
        self.timer.stop()
        self.watch.stop()
        self.preferences.setValue("geometry", self.saveGeometry())
        event.accept()
