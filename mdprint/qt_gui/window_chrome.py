"""Window layout, menus and navigation helpers (composition kept out of window.py)."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt  # noqa: F401
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..desktop_state import revision
from .preview import PdfPane
from .shortcuts import ShortcutDialog, action_entries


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
    documents.addStretch(1)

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

def _menu(self):
    file_menu = self.menuBar().addMenu("File")
    edit_menu = self.menuBar().addMenu("Edit")
    build_menu = self.menuBar().addMenu("Build")
    style_menu = self.menuBar().addMenu("Style")
    view_menu = self.menuBar().addMenu("View")
    self.undo_action = QAction("Undo", self)
    self.undo_action.setShortcut(QKeySequence("Ctrl+Z"))
    self.undo_action.setEnabled(False)
    self.undo_action.triggered.connect(self.undo)
    self.redo_action = QAction("Redo", self)
    self.redo_action.setShortcut(QKeySequence("Ctrl+Y"))
    self.redo_action.setEnabled(False)
    self.redo_action.triggered.connect(self.redo)
    edit_menu.addAction(self.undo_action)
    edit_menu.addAction(self.redo_action)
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
    view_menu.addSeparator()
    view_menu.addAction("Save workspace layout…", self.save_workspace_layout)
    view_menu.addAction("Manage workspace layouts…", self.manage_workspace_layouts)
    view_menu.addAction("Diagnostics report…", self.show_diagnostics_report)
    view_menu.addSeparator()
    shorts = view_menu.addAction("Keyboard shortcuts…", self.show_shortcuts)
    shorts.setShortcut(QKeySequence("Ctrl+Shift+/"))
    view_menu.addAction("Accessibility check…", self.show_accessibility)

def show_shortcuts(self):
    dialog = ShortcutDialog(action_entries(self), self)
    dialog.exec()
    dialog.setParent(None)
    dialog.deleteLater()

def show_accessibility(self):
    from .accessibility import AccessibilityDialog
    dialog = AccessibilityDialog(self, self)
    dialog.exec()
    dialog.setParent(None)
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
