"""Qt helpers and dialog for named workspace layouts."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from .. import workspace_layouts as core


def _default_preferences():
    fmt = QSettings.defaultFormat()
    if fmt != QSettings.Format.NativeFormat:
        return QSettings(fmt, QSettings.Scope.UserScope, 'mdprint', 'Qt desktop')
    return QSettings('mdprint', 'Qt desktop')

def preferences_for(window):
    prefs = getattr(window, 'preferences', None)
    return prefs if prefs is not None else _default_preferences()

def _visible(window, dock_name: str, widget_name: str) -> bool:
    dock = getattr(window, dock_name, None)
    if dock is not None:
        return not dock.isHidden()
    widget = getattr(window, widget_name, None)
    return bool(widget.isVisible()) if widget is not None else True

def capture(window) -> dict:
    geometry = window.saveGeometry()
    panels = window.panels.saveState()
    preview = getattr(window, 'preview', None)
    preview_index = preview.currentIndex() if preview is not None and hasattr(preview, 'currentIndex') else 0
    preview_tab = ''
    if preview is not None and hasattr(preview, 'tabText') and hasattr(preview, 'count'):
        if 0 <= preview_index < preview.count():
            preview_tab = str(preview.tabText(preview_index) or '')
    return {'geometry': geometry, 'panels': panels, 'preview': preview_index, 'preview_tab': preview_tab, 'documents_visible': _visible(window, 'documents_dock', 'documents_panel'), 'imposition_visible': _visible(window, 'imposition_dock', 'imposition_settings'), 'settings_visible': _visible(window, 'settings_dock', 'settings'), 'style_visible': _visible(window, 'style_settings_dock', 'style_settings'), 'blocks_visible': _visible(window, 'blocks_dock', 'blocks_settings'), 'document_visible': _visible(window, 'document_dock', 'document_settings'), 'modules_visible': _visible(window, 'modules_dock', 'modules_settings'), 'vivliostyle_visible': _visible(window, 'vivliostyle_dock', 'vivliostyle_settings')}

def encode_window(window) -> str:
    state = capture(window)
    return core.encode_state(geometry=state['geometry'], panels=state['panels'], preview=state['preview'], preview_tab=state['preview_tab'], documents_visible=state['documents_visible'], imposition_visible=state['imposition_visible'], settings_visible=state['settings_visible'], style_visible=state['style_visible'], blocks_visible=state['blocks_visible'], document_visible=state['document_visible'], modules_visible=state['modules_visible'], vivliostyle_visible=state['vivliostyle_visible'])

def apply_state(window, state: dict) -> None:
    if state.get('geometry'):
        window.restoreGeometry(QByteArray(state['geometry']))
    legacy_panels = int(state.get('layout_version', 1) or 1) < 4 or not any((key in state for key in ('style_visible', 'blocks_visible', 'document_visible', 'modules_visible')))
    if state.get('panels') and hasattr(window, 'panels') and (not legacy_panels):
        window.panels.restoreState(QByteArray(state['panels']))
    documents = getattr(window, 'documents_dock', None) or getattr(window, 'documents_panel', None)
    if documents is not None and 'documents_visible' in state:
        documents.setVisible(bool(state['documents_visible']))
    imposition = getattr(window, 'imposition_dock', None)
    if imposition is not None and 'imposition_visible' in state:
        imposition.setVisible(bool(state['imposition_visible']))
    settings = getattr(window, 'settings_dock', None) or getattr(window, 'settings', None)
    if settings is not None and 'settings_visible' in state:
        settings.setVisible(bool(state['settings_visible']))
    legacy_design = state.get('design_visible', True)
    for key, dock_name, widget_name in (('style_visible', 'style_settings_dock', 'style_settings'), ('blocks_visible', 'blocks_dock', 'blocks_settings'), ('document_visible', 'document_dock', 'document_settings'), ('modules_visible', 'modules_dock', 'modules_settings')):
        dock = getattr(window, dock_name, None) or getattr(window, widget_name, None)
        visible = state.get(key, legacy_design if key == 'style_visible' else True)
        if dock is not None and (key in state or key == 'style_visible'):
            dock.setVisible(bool(visible))
            if key == 'modules_visible' and visible and hasattr(window, '_context_revealed'):
                window._context_revealed['modules'] = True
    vivliostyle = getattr(window, 'vivliostyle_dock', None) or getattr(window, 'vivliostyle_settings', None)
    if vivliostyle is not None and 'vivliostyle_visible' in state:
        visible = bool(state['vivliostyle_visible'])
        vivliostyle.setVisible(visible)
        if visible and hasattr(window, '_context_revealed'):
            window._context_revealed['vivliostyle'] = True
        action = getattr(window, 'show_vivliostyle', None)
        if action is not None:
            action.blockSignals(True)
            action.setChecked(visible)
            action.blockSignals(False)
    preview = getattr(window, 'preview', None)
    if preview is not None and hasattr(preview, 'setCurrentIndex'):
        index = int(state.get('preview', 0) or 0)
        tab = str(state.get('preview_tab', '') or '')
        chosen = -1
        if tab and hasattr(preview, 'findText'):
            chosen = preview.findText(tab)
        if chosen < 0 and hasattr(preview, 'count'):
            chosen = index if 0 <= index < preview.count() else -1
        if chosen >= 0:
            preview.setCurrentIndex(chosen)

def list_names(preferences=None) -> list[str]:
    return core.list_names(preferences or _default_preferences())

def save_current(window, name: str, preferences=None) -> str:
    prefs = preferences or preferences_for(window)
    return core.save(prefs, name, encode_window(window))

DEFAULT_WORKSPACES = ('Standard', 'Proof', 'Print check')
ALL_INFO_FLAGS = {'documents_visible': True, 'imposition_visible': True, 'settings_visible': True, 'style_visible': True, 'blocks_visible': True, 'document_visible': True, 'modules_visible': True, 'vivliostyle_visible': True}


def _encode_with(window, flags: dict, preview: int=0, preview_tab: str='') -> str:
    state = capture(window)
    values = {**flags}
    return core.encode_state(geometry=state['geometry'], panels=state['panels'], preview=preview, preview_tab=preview_tab, documents_visible=values.get('documents_visible', True), imposition_visible=values.get('imposition_visible', True), settings_visible=values.get('settings_visible', True), style_visible=values.get('style_visible', True), blocks_visible=values.get('blocks_visible', True), document_visible=values.get('document_visible', True), modules_visible=values.get('modules_visible', True), vivliostyle_visible=values.get('vivliostyle_visible', True))


def _preset_state(window, name: str) -> str:
    if name == 'Standard':
        return _encode_with(window, ALL_INFO_FLAGS, preview=0, preview_tab='Sheet PDF')
    if name == 'Proof':
        flags = dict(ALL_INFO_FLAGS)
        flags.update(imposition_visible=False, settings_visible=False, blocks_visible=False, document_visible=False, modules_visible=False, vivliostyle_visible=False)
        return _encode_with(window, flags, preview=0, preview_tab='Sheet PDF')
    flags = dict(ALL_INFO_FLAGS)
    flags.update(settings_visible=True, style_visible=False, blocks_visible=False, document_visible=False, modules_visible=False, vivliostyle_visible=False)
    return _encode_with(window, flags, preview=3, preview_tab='Preflight')


def migrate_layouts(window, preferences=None) -> list[str]:
    """Upgrade legacy saved layouts (layout_version < 4) to the current dock grid."""
    prefs = preferences or preferences_for(window)
    migrated = []
    for name in core.list_names(prefs):
        state = core.get(prefs, name)
        if state is None:
            continue
        if int(state.get('layout_version', 1) or 1) < 4:
            fresh = core.decode_state(_encode_with(window, {
                'documents_visible': state.get('documents_visible', True),
                'imposition_visible': state.get('imposition_visible', True),
                'settings_visible': state.get('settings_visible', True),
                'style_visible': state.get('style_visible', True),
                'blocks_visible': state.get('blocks_visible', True),
                'document_visible': state.get('document_visible', True),
                'modules_visible': state.get('modules_visible', True),
                'vivliostyle_visible': state.get('vivliostyle_visible', True),
            }, preview=int(state.get('preview', 0) or 0), preview_tab=str(state.get('preview_tab', '') or '')))
            core.save(prefs, name, _encode_with(window, {
                'documents_visible': fresh['documents_visible'],
                'imposition_visible': fresh['imposition_visible'],
                'settings_visible': fresh['settings_visible'],
                'style_visible': fresh['style_visible'],
                'blocks_visible': fresh['blocks_visible'],
                'document_visible': fresh['document_visible'],
                'modules_visible': fresh['modules_visible'],
                'vivliostyle_visible': fresh['vivliostyle_visible'],
            }, preview=fresh['preview'], preview_tab=fresh['preview_tab']))
            migrated.append(name)
    return migrated


def ensure_defaults(window, preferences=None) -> list[str]:
    """Create default workspaces (Standard = all information) and migrate legacy ones."""
    prefs = preferences or preferences_for(window)
    created = []
    names = core.list_names(prefs)
    migrate_layouts(window, prefs)
    for name in DEFAULT_WORKSPACES:
        if name not in names:
            core.save(prefs, name, _preset_state(window, name))
            created.append(name)
    return created


def restore(window, name: str, preferences=None) -> dict:
    prefs = preferences or preferences_for(window)
    state = core.get(prefs, name)
    if state is None:
        raise KeyError(f'No saved workspace layout named {name!r}.')
    apply_state(window, state)
    if name == 'Standard' and hasattr(window, '_show_all_panels'):
        window._show_all_panels()
    return state

def delete(name: str, preferences=None) -> bool:
    prefs = preferences or _default_preferences()
    return core.delete(prefs, name)

def quick_restore(window, index: int, preferences=None):
    """Restore the workspace layout at ``index`` (1-based, the digit-key order).

    Returns the restored name, or ``None`` when the index is out of range.
    """
    prefs = preferences or preferences_for(window)
    names = core.list_names(prefs)
    if not 1 <= index <= len(names):
        return None
    name = names[index - 1]
    restore(window, name, prefs)
    return name

class WorkspaceLayoutsDialog(QDialog):
    """List, save, restore and delete named window/dock layouts."""

    def __init__(self, window, preferences=None):
        super().__init__(window)
        self.window = window
        self.preferences = preferences or preferences_for(window)
        self.setWindowTitle('Workspace layouts')
        self.resize(460, 320)
        self.list_widget = QListWidget()
        self.list_widget.setAccessibleName('Saved workspace layouts')
        self.status = QLabel(wordWrap=True)
        save_button = QPushButton('Save current…')
        save_button.clicked.connect(self.save_current)
        restore_button = QPushButton('Restore')
        restore_button.clicked.connect(self.restore_selected)
        delete_button = QPushButton('Delete')
        delete_button.clicked.connect(self.delete_selected)
        row = QHBoxLayout()
        row.addWidget(save_button)
        row.addWidget(restore_button)
        row.addWidget(delete_button)
        row.addStretch(1)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('Workspace layouts store window geometry, panel/dock state and the active proof tab.', wordWrap=True))
        layout.addWidget(self.list_widget, 1)
        layout.addWidget(self.status)
        layout.addLayout(row)
        layout.addWidget(close)
        self.refresh()

    def refresh(self) -> None:
        names = core.list_names(self.preferences)
        self.list_widget.clear()
        for index, name in enumerate(names, start=1):
            item = QListWidgetItem(f'{index}. {name}')
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.list_widget.addItem(item)
        self.status.setText(f'{self.list_widget.count()} saved layout(s): press 1-{max(len(names), 1)} to restore.')

    def selected_name(self) -> str:
        item = self.list_widget.currentItem()
        if item is None:
            return ''
        return str(item.data(Qt.ItemDataRole.UserRole) or '') or item.text()

    def save_current(self) -> str:
        name, ok = QInputDialog.getText(self, 'Save workspace layout', 'Layout name:')
        name = str(name or '').strip()
        if not ok or not name:
            return ''
        try:
            saved = save_current(self.window, name, self.preferences)
        except ValueError as error:
            self.status.setText(str(error))
            return ''
        self.refresh()
        self.status.setText(f'Saved workspace layout: {saved}')
        return saved

    def restore_selected(self) -> dict | None:
        name = self.selected_name()
        if not name:
            self.status.setText('Select a workspace layout to restore.')
            return None
        try:
            state = restore(self.window, name, self.preferences)
        except (KeyError, ValueError) as error:
            self.status.setText(str(error))
            return None
        self.status.setText(f'Restored workspace layout: {name}')
        return state

    def keyPressEvent(self, event):
        """Digit keys restore the layout at that visible index (quick access)."""
        text = event.text()
        if text and text.isdigit() and (1 <= int(text) <= 9):
            index = int(text) - 1
            item = self.list_widget.item(index)
            if item is not None:
                self.list_widget.setCurrentItem(item)
                self.restore_selected()
                event.accept()
                return
        super().keyPressEvent(event)

    def delete_selected(self) -> bool:
        name = self.selected_name()
        if not name:
            self.status.setText('Select a workspace layout to delete.')
            return False
        removed = delete(name, self.preferences)
        self.refresh()
        self.status.setText(f'Deleted workspace layout: {name}' if removed else f'Workspace layout not found: {name}')
        return removed

def save_workspace_layout(self) -> str:
    """Window action: ask for a name and save the current geometry/panels/active tab."""
    name, ok = QInputDialog.getText(self, 'Save workspace layout', 'Layout name:')
    name = str(name or '').strip()
    if not ok or not name:
        return ''
    try:
        saved = save_current(self, name)
    except ValueError as error:
        self._report(str(error))
        return ''
    self._report(f'Saved workspace layout: {saved}')
    return saved

def manage_workspace_layouts(self) -> None:
    """Window action: open the named workspace layouts manager."""
    dialog = WorkspaceLayoutsDialog(self)
    dialog.exec()
    dialog.setParent(None)
    dialog.deleteLater()

def _quick_workspace(self, index: int) -> None:
    """Window action: restore the saved layout at ``index`` (1-based) via Ctrl+Shift+N."""
    name = quick_restore(self, index)
    if name is None:
        self._report('No saved workspace layout for that position.')
    else:
        self._report(f'Restored workspace layout: {name}')
AUTOSAVE_STATE = 'workspace_autosave/state'
AUTOSAVE_FILES = 'workspace_autosave/files'
AUTOSAVE_ROW = 'workspace_autosave/row'
AUTOSAVE_CLEAN = 'workspace_autosave/clean'

def save_autosave(window, preferences=None, *, clean: bool=False) -> bool:
    """Persist the current arrangement, preview tab and open documents for recovery."""
    prefs = preferences or preferences_for(window)
    try:
        encoded = encode_window(window)
    except (AttributeError, TypeError, ValueError):
        return False
    prefs.setValue(AUTOSAVE_STATE, encoded)
    job = getattr(window, 'job', None)
    inputs = list(getattr(job, 'inputs', ()) or ()) if job is not None else []
    prefs.setValue(AUTOSAVE_FILES, [str(path) for path in inputs if str(path)])
    items = getattr(window, 'items', None)
    row = items.currentRow() if items is not None and hasattr(items, 'currentRow') else 0
    prefs.setValue(AUTOSAVE_ROW, max(0, int(row or 0)))
    prefs.setValue(AUTOSAVE_CLEAN, bool(clean))
    sync = getattr(prefs, 'sync', None)
    if callable(sync):
        sync()
    return True

def restore_autosave(window, preferences=None) -> dict | None:
    """Restore the autosaved arrangement and report open document paths."""
    prefs = preferences or preferences_for(window)
    raw = prefs.value(AUTOSAVE_STATE)
    if not raw:
        return None
    try:
        state = core.decode_state(raw)
    except ValueError:
        return None
    apply_state(window, state)
    files = prefs.value(AUTOSAVE_FILES, []) or []
    if isinstance(files, str):
        files = [files]
    try:
        row = int(prefs.value(AUTOSAVE_ROW, 0) or 0)
    except (TypeError, ValueError):
        row = 0
    clean = bool(prefs.value(AUTOSAVE_CLEAN, True, type=bool))
    items = getattr(window, 'items', None)
    if items is not None and hasattr(items, 'setCurrentRow') and hasattr(items, 'count'):
        if items.count():
            items.setCurrentRow(min(row, items.count() - 1))
    return {'state': state, 'files': [str(path) for path in files if str(path)], 'row': max(0, row), 'clean': clean, 'crashed': not clean}

def restore_autosave_files(window, info: dict) -> list[str]:
    """Reopen autosaved documents that still exist; returns the restored paths."""
    paths = [path for path in (info or {}).get('files', ()) if Path(path).is_file()]
    job = getattr(window, 'job', None)
    if not paths or job is None:
        return []
    job.inputs = list(paths)
    if hasattr(window, '_sync_inputs'):
        window._sync_inputs(max(0, int(info.get('row', 0) or 0)))
    return paths

def clear_autosave(preferences=None) -> None:
    prefs = preferences or _default_preferences()
    for key in (AUTOSAVE_STATE, AUTOSAVE_FILES, AUTOSAVE_ROW, AUTOSAVE_CLEAN):
        prefs.remove(key)
    sync = getattr(prefs, 'sync', None)
    if callable(sync):
        sync()

def _autosave_workspace(self) -> None:
    """Window hook: save the current arrangement without marking a clean shutdown."""
    save_autosave(self, clean=False)
