"""Window layout, menus and navigation helpers (composition kept out of window.py)."""
from __future__ import annotations

from PySide6.QtCore import QSettings as QSettings
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QDockWidget,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..desktop_state import revision
from . import workspace_layouts as workspaces
from .preview import PdfPane
from .shortcuts import ShortcutDialog, action_entries


def _layout(self):
    self._compact_buttons = []

    def button(label, call, short=None):
        widget = QPushButton(label)
        widget.clicked.connect(call)
        if short:
            self._compact_buttons.append((widget, label, short))
            widget.setToolTip(label)
        return widget
    placeholder = QWidget(self)
    placeholder.setMaximumSize(0, 0)
    self.setCentralWidget(placeholder)
    self.setDockOptions(QMainWindow.DockOption.AnimatedDocks | QMainWindow.DockOption.AllowTabbedDocks | QMainWindow.DockOption.AllowNestedDocks)
    self.setDockNestingEnabled(True)
    self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)
    toolbar = QToolBar('Main')
    toolbar.setObjectName('main_toolbar')
    toolbar.setMovable(False)
    toolbar.setFloatable(False)
    self.main_toolbar = toolbar
    self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
    for widget in (self.heading, button('Add Markdown…', self.add_files, 'Add +'), button('GitHub…', self.import_github, 'GitHub'), button('Open job…', self.open_job, 'Open'), button('Save job…', self.save_job, 'Save')):
        toolbar.addWidget(widget)
    toolbar.addSeparator()
    spacer = QWidget()
    spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    toolbar.addWidget(spacer)
    for widget in (self.auto, self.build_button, self.print_button):
        toolbar.addWidget(widget)
    toolbar.addSeparator()
    self.statusBar().addWidget(self.status, 1)
    left = self.documents_panel = QWidget()
    left.setMinimumWidth(0)
    left.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    documents = QVBoxLayout(left)
    documents.setContentsMargins(2, 0, 2, 0)
    documents.addWidget(self.scope)
    documents.addWidget(self.items, 1)
    controls = QHBoxLayout()
    for label, callback, short in (('Remove', self.remove_file, '−'), ('Up', lambda: self.move_file(-1), '↑'), ('Down', lambda: self.move_file(1), '↓')):
        controls.addWidget(button(label, callback, short))
    documents.addLayout(controls)
    documents.addWidget(self.summary)
    self.compare_button = button('Compare builds…', self.compare_builds, 'Compare')
    documents.addWidget(self.compare_button)
    documents.addWidget(button('Open output folder', self.open_output, 'Output'))
    self.activity_check = QCheckBox('Build activity')
    documents.addWidget(self.activity_check)
    documents.addSpacing(6)
    documents.addStretch(1)
    center = QWidget()
    center.setMinimumSize(0, 0)
    center.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
    self.preview.setMinimumWidth(0)
    self.preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
    center_layout = QVBoxLayout(center)
    center_layout.setContentsMargins(8, 0, 8, 0)
    center_layout.addWidget(self.doc_label)
    center_layout.addWidget(self.proof_progress)
    center_layout.addWidget(self.build_progress)
    center_layout.addWidget(self.preview, 1)

    def dock(title, name, widget):
        box = QDockWidget(title, self)
        box.setObjectName(name)
        box.setWidget(widget)
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        return box
    self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
    self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)
    self.documents_dock = dock('Documents', 'documents_dock', left)
    self.proof_dock = dock('Proof', 'proof_dock', center)
    self.setCentralWidget(self.proof_dock)
    for panel in (self.settings, self.imposition_settings, self.style_settings, self.blocks_settings, self.document_settings):
        panel.setMinimumWidth(0)
        panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    self.imposition_dock = dock('Imposition', 'imposition_dock', self.imposition_settings)
    self.settings_dock = dock('Layout', 'settings_dock', self.settings)
    self.style_settings_dock = dock('Style', 'style_settings_dock', self.style_settings)
    self.blocks_dock = dock('Blocks', 'blocks_dock', self.blocks_settings)
    self.document_dock = dock('Document', 'document_dock', self.document_settings)
    self.console_dock = dock('Console', 'console_dock', self.log)
    self.workspace_docks = {'documents': self.documents_dock, 'imposition': self.imposition_dock, 'proof': self.proof_dock, 'settings': self.settings_dock, 'style': self.style_settings_dock, 'blocks': self.blocks_dock, 'document': self.document_dock, 'console': self.console_dock}
    self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.documents_dock)
    self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.imposition_dock)
    self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.settings_dock)
    self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.style_settings_dock)
    self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.blocks_dock)
    self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.document_dock)
    self.splitDockWidget(self.documents_dock, self.imposition_dock, Qt.Orientation.Horizontal)
    self.splitDockWidget(self.settings_dock, self.blocks_dock, Qt.Orientation.Horizontal)
    self.splitDockWidget(self.blocks_dock, self.style_settings_dock, Qt.Orientation.Horizontal)
    self.tabifyDockWidget(self.settings_dock, self.document_dock)
    self.settings_dock.raise_()
    self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.console_dock)
    self.console_dock.hide()
    for _dock in (self.documents_dock, self.imposition_dock, self.proof_dock, self.settings_dock, self.style_settings_dock, self.blocks_dock, self.document_dock):
        _dock.show()
    self.panels = self
    self.resizeDocks([self.documents_dock, self.imposition_dock, self.settings_dock, self.style_settings_dock], [140, 140, 250, 220], Qt.Orientation.Horizontal)
    self.activity_check.toggled.connect(self.console_dock.setVisible)
    self.console_dock.visibilityChanged.connect(self.activity_check.setChecked)

def _menu(self):
    file_menu = self.menuBar().addMenu('File')
    edit_menu = self.menuBar().addMenu('Edit')
    build_menu = self.menuBar().addMenu('Build')
    style_menu = self.menuBar().addMenu('Style')
    view_menu = self.menuBar().addMenu('View')
    self.undo_action = QAction('Undo', self)
    self.undo_action.setShortcut(QKeySequence('Ctrl+Z'))
    self.undo_action.setEnabled(False)
    self.undo_action.triggered.connect(self.undo)
    self.redo_action = QAction('Redo', self)
    self.redo_action.setShortcut(QKeySequence('Ctrl+Y'))
    self.redo_action.setEnabled(False)
    self.redo_action.triggered.connect(self.redo)
    edit_menu.addAction(self.undo_action)
    edit_menu.addAction(self.redo_action)
    style_menu.addAction('Modular style presets…', self.choose_style_module)
    style_menu.addAction('CSS workspace…', self.open_css_workspace)
    style_menu.addAction('AI style preset…', self.create_ai_style)
    style_menu.addAction('Choose style…', self.choose_style)
    style_menu.addAction('Choose font…', self.choose_font)
    self.block_layout = style_menu.addAction('Block layout and table panels…', self.edit_block_layout)
    self.edit_span = style_menu.addAction('Set Markdown block span…', self.edit_markdown_span)
    style_menu.addAction('Export portable style…', self.export_style)
    for menu, label, key, callback in ((file_menu, 'Add Markdown…', 'Ctrl+O', self.add_files), (file_menu, 'Open job…', 'Ctrl+Shift+O', self.open_job), (file_menu, 'Save job…', 'Ctrl+S', self.save_job), (file_menu, 'Print…', 'Ctrl+P', self.print_current), (build_menu, 'Build or show proof', 'Ctrl+B', self.build), (build_menu, 'Refresh draft', 'Ctrl+R', self._start_draft), (view_menu, 'Find in preview', 'Ctrl+F', self.find_in_pdf)):
        action = QAction(label, self)
        action.setShortcut(QKeySequence(key))
        action.triggered.connect(callback)
        menu.addAction(action)
    self.rebuild = build_menu.addAction('Rebuild & preview', lambda: self._start_build())
    file_menu.addAction('Import GitHub repository…', self.import_github)
    file_menu.addAction('Printer calibration…', self.configure_calibration)
    file_menu.addAction('Print recipes…', self.choose_recipe)
    file_menu.addAction('Recent jobs…', self.open_recent_job)
    file_menu.addAction('Build && print history…', self.show_history)
    file_menu.addAction('Open current proof PDF', self.open_current_pdf)
    file_menu.addAction('Export sheet map SVG…', self.export_map_svg)
    file_menu.addAction('Export rebuild bundle…', self.export_bundle)
    file_menu.addAction('Open rebuild bundle…', self.open_bundle)
    file_menu.addSeparator()
    file_menu.addAction('Style and module history…', self.style_history)
    file_menu.addAction('Rename preset…', self.rename_preset)
    file_menu.addAction('Delete preset…', self.delete_preset)
    file_menu.addAction('Import presets…', self.import_presets)
    file_menu.addAction('Export presets…', self.export_presets)
    self.rebuild.setShortcut(QKeySequence('Ctrl+Shift+B'))
    self.build_all = build_menu.addAction('Build all separate PDFs', lambda: self._start_build(all_files=True))
    self.density = build_menu.addAction('Compare column counts…', self.compare_density)
    self.table_flow = build_menu.addAction('Compare wide-table flow…', self.compare_table_flow)
    self.budget = build_menu.addAction('Compare layouts for a sheet budget…', self.compare_budget)
    self.save_extras = build_menu.addAction('Save CSS, job and assembly instructions with build')
    self.save_extras.setCheckable(True)
    self.save_extras.toggled.connect(self.refresh)
    self.show_documents = view_menu.addAction('Documents')
    self.show_imposition = view_menu.addAction('Imposition')
    self.show_settings = view_menu.addAction('Layout')
    self.show_style = view_menu.addAction('Style')
    self.show_blocks = view_menu.addAction('Blocks')
    self.show_document = view_menu.addAction('Document')
    self.show_proof = view_menu.addAction('Proof')
    self.show_console = view_menu.addAction('Console')
    for action, dock, content in ((self.show_documents, self.documents_dock, self.documents_panel), (self.show_imposition, self.imposition_dock, self.imposition_settings), (self.show_proof, self.proof_dock, None), (self.show_settings, self.settings_dock, self.settings), (self.show_style, self.style_settings_dock, self.style_settings), (self.show_blocks, self.blocks_dock, self.blocks_settings), (self.show_document, self.document_dock, self.document_settings), (self.show_console, self.console_dock, self.log)):
        action.setCheckable(True)
        action.setChecked(not dock.isHidden())
        action.toggled.connect(lambda visible, d=dock, c=content: (d.setVisible(bool(visible)), c.setVisible(bool(visible)) if c is not None else None))

        def sync_checked(visible, target=action, body=content, d=dock):
            try:
                checked = not d.isHidden()
                target.blockSignals(True)
                target.setChecked(checked)
                target.blockSignals(False)
                if body is not None:
                    body.setVisible(checked)
            except RuntimeError:
                pass
        dock.visibilityChanged.connect(sync_checked)
    focus = view_menu.addAction('Toggle proof focus', self._toggle_proof_focus)
    focus.setShortcut(QKeySequence('F11'))
    view_menu.addAction('Sheet layout', lambda: self.preview.setCurrentWidget(self.map))
    view_menu.addAction('Renderer support and PDF fonts…', self.show_capabilities)
    view_menu.addAction('Inspect text flow…', lambda: self.show_text_flow())
    view_menu.addAction('Markdown feature report…', self.show_markdown_report)
    view_menu.addAction('Inspect element…', lambda: self.show_text_flow('Inspect element'))
    view_menu.addAction('Live type', lambda: self.preview.setCurrentWidget(self.live))
    view_menu.addSeparator()
    self.compact_action = view_menu.addAction('Compact layout')
    self.compact_action.setCheckable(True)
    self.compact_action.setShortcut(QKeySequence('Ctrl+Shift+C'))
    self.compact_action.setChecked(bool(self.preferences.value('compact_layout', False, type=bool)))
    self.compact_action.toggled.connect(lambda checked: (_set_compact_layout(self, checked), self._autosave_workspace()))
    view_menu.addAction('Save workspace layout…', self.save_workspace_layout)
    view_menu.addAction('Manage workspace layouts…', self.manage_workspace_layouts)
    density_menu = view_menu.addMenu('UI density')
    density_menu.setAccessibleName('UI density')
    density_group = QActionGroup(self)
    density_group.setExclusive(True)
    self.ui_compact_action = density_menu.addAction('Compact')
    self.ui_comfortable_action = density_menu.addAction('Comfortable')
    for action, name in ((self.ui_compact_action, 'compact'), (self.ui_comfortable_action, 'comfortable')):
        action.setCheckable(True)
        action.setChecked(getattr(self, 'density_name', 'compact') == name)
        density_group.addAction(action)
        action.triggered.connect(lambda _checked=False, n=name: self.set_ui_density(n))
    quick_menu = view_menu.addMenu('Restore saved layout…')
    quick_menu.setAccessibleName('Restore saved layout')
    quick_menu.aboutToShow.connect(lambda: _populate_quick_workspaces(self, quick_menu))
    view_menu.addAction('Diagnostics report…', self.show_diagnostics_report)
    view_menu.addSeparator()
    shorts = view_menu.addAction('Keyboard shortcuts…', self.show_shortcuts)
    shorts.setShortcut(QKeySequence('Ctrl+Shift+/'))
    view_menu.addAction('Accessibility check…', self.show_accessibility)
    toolbar = getattr(self, 'main_toolbar', None)
    if toolbar is not None:
        for label, menu in (('File', file_menu), ('Build', build_menu), ('View', view_menu), ('Style', style_menu), ('Density', density_menu)):
            command = QToolButton()
            command.setText(label)
            command.setAccessibleName(f'{label} command menu')
            command.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            command.setMenu(menu)
            toolbar.addWidget(command)
        presets = QToolButton()
        presets.setText('Presets')
        presets.setAccessibleName('Modular style presets')
        presets.setToolTip('Open modular style presets')
        presets.clicked.connect(self.choose_style_module)
        toolbar.addWidget(presets)
        for name, label in (('qt_menubar_ext_button', 'More menus'), ('qt_toolbar_ext_button', 'More toolbar items')):
            for button in self.findChildren(QToolButton, name):
                button.setAccessibleName(label)
                button.setToolTip(label)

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
        self._report('Build the PDF to locate the reading page on a sheet.')
        return
    page = self.reader.nav.currentPage() + 1
    current_face = self.map.face.currentIndex()
    faces = self.map.plan.faces_by_page.get(page, ()) if self.map.plan else ()
    if faces:
        index = current_face if current_face in faces else faces[0]
        self.map.face.setCurrentIndex(index)
        self._open_sheet(index)
        return
    self._report(f'Page {page} is outside the imposed sheet plan.')

def _open_reader(self, page):
    self.preview.setCurrentWidget(self.reader)
    self.reader.jump(page)

def _open_sheet(self, page):
    self.sheet.clear_issue()
    self.preview.setCurrentWidget(self.sheet)
    self.sheet.jump(page)

def _open_finding(self, finding):
    fresh_proof = self.automatic_proof and self.displayed_draft == (self.last_revision, self.source()) and self.automatic_proof[0].files_current()
    if not self._current() and (not fresh_proof):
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
    if not item and self.automatic_proof and (self.displayed_draft == (state, source)):
        item, _ = self.automatic_proof
    if not item or not item.files_current() or (not any((issue.cell == cell for issue in item.result.table_findings))):
        self._report('Refresh the proof before opening its table source.')
        return
    try:
        show_table_source(self, cell)
    except (OSError, UnicodeError) as error:
        self._report(f'Could not open the table source · {error}')

def _show_assembly(self):
    proof = self._current()
    if proof and proof.result.instructions:
        QMessageBox.information(self, 'Assembly instructions', proof.result.instructions)

def find_in_pdf(self):
    widget = self.preview.currentWidget()
    if isinstance(widget, PdfPane):
        widget.search_entry.setFocus()
        widget.search_entry.selectAll()

def _populate_quick_workspaces(self, menu):
    """Rebuild the View-menu quick-restore entries (Ctrl+Shift+1..N) on open."""
    menu.clear()
    names = workspaces.list_names()
    for index, name in enumerate(names[:9], start=1):
        action = menu.addAction(f'{index}. {name}')
        action.setShortcut(QKeySequence(f'Ctrl+Shift+{index}'))
        action.triggered.connect(lambda _=False, n=index: self._quick_workspace(n))
    if not names:
        menu.addAction('No saved layouts').setEnabled(False)

def _set_compact_layout(self, enabled: bool) -> None:
    """Window action: narrow sidebars and shorten sidebar button labels."""
    from .responsive_layout import apply_compact
    apply_compact(self, bool(enabled))
    self.preferences.setValue('compact_layout', bool(enabled))
    self.preferences.sync()
    self._report('Compact layout on' if enabled else 'Compact layout off')

def _set_ui_density(self, name: str) -> None:
    """Persist and apply compact/comfortable typography and row metrics."""
    from .density import metrics, normalise_density
    from .theme import set_density
    density = set_density(name)
    m = metrics(density)
    self.density_name = normalise_density(density)
    if hasattr(self, 'ui_compact_action'):
        self.ui_compact_action.setChecked(self.density_name == 'compact')
    if hasattr(self, 'ui_comfortable_action'):
        self.ui_comfortable_action.setChecked(self.density_name == 'comfortable')
    if hasattr(self.settings, 'apply_density'):
        self.settings.apply_density(m)
    if hasattr(self, 'style_dock') and hasattr(self.style_dock, 'apply_density'):
        self.style_dock.apply_density(m)
    if hasattr(self, 'vivliostyle_dock') and hasattr(self.vivliostyle_dock, 'apply_density'):
        self.vivliostyle_dock.apply_density(m)
    self.preferences.setValue('ui_density', self.density_name)
    self.preferences.sync()
    self._report(f'UI density: {self.density_name.title()}')
