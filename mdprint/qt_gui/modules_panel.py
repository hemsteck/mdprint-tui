"""Modular styling inside the main window: an ordered, enableable module stack."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import presets
from ..preset_scope import STYLE_MODULES
from ..spec import Job
from .editor_session import EditorSession


class ModulesPanel(QWidget):
    """Pick modular presets, toggle/reorder them, and preview the stack live."""
    stack_applied = Signal(object, object)
    edit_requested = Signal(str)
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.session = EditorSession()
        self._baseline_ready = False
        self._job = None
        self._base_job = None
        self._applying = False
        self.locks = ()
        self.choice = QComboBox()
        self.choice.setAccessibleName('Available style modules')
        self.add_button = QPushButton('Add module')
        self.add_button.clicked.connect(self.add_module)
        self.stack = QListWidget()
        self.stack.setAccessibleName('Style modules in application order')
        self.stack.setToolTip('Tick a module to include it; order matters. Drag or use Up/Down to reorder.')
        self.stack.setDragDropMode(self.stack.DragDropMode.InternalMove)
        self.stack.itemChanged.connect(self._item_changed)
        self.stack.currentRowChanged.connect(self._selection_changed)
        self.up = QPushButton('Up')
        self.up.clicked.connect(lambda: self.move_selected(-1))
        self.down = QPushButton('Down')
        self.down.clicked.connect(lambda: self.move_selected(1))
        self.remove = QPushButton('Remove')
        self.remove.clicked.connect(self.remove_selected)
        self.edit = QPushButton('Edit module…')
        self.edit.setToolTip("Review or change this module's settings in the modular style editor")
        self.edit.clicked.connect(self.edit_selected)
        self.live = QCheckBox('Live preview (apply stack automatically)', checked=True)
        self.live.setToolTip('Apply enabled modules in order and refresh the proof as the stack changes')
        self.live.toggled.connect(lambda _: self._maybe_apply())
        self.apply_button = QPushButton('Apply stack')
        self.apply_button.clicked.connect(self.apply_stack)
        self.status = QLabel('Add modular presets and tick the ones to apply. Order runs top to bottom.')
        self.status.setWordWrap(True)
        add_row = QHBoxLayout()
        add_row.addWidget(QLabel('Module'))
        add_row.addWidget(self.choice, 1)
        add_row.addWidget(self.add_button)
        order_row = QHBoxLayout()
        for widget in (self.up, self.down, self.remove, self.edit):
            order_row.addWidget(widget)
        order_row.addStretch(1)
        action_row = QHBoxLayout()
        action_row.addWidget(self.live)
        action_row.addStretch(1)
        action_row.addWidget(self.apply_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.addLayout(add_row)
        layout.addWidget(self.stack, 1)
        layout.addLayout(order_row)
        layout.addLayout(action_row)
        layout.addWidget(self.status)
        self.refresh_presets()

    def refresh_presets(self):
        prior = self.choice.currentText()
        modules = [(name, recipe) for name, recipe in presets.all_presets().items() if presets.style_module(recipe)]
        self.choice.blockSignals(True)
        self.choice.clear()
        grouped: dict[str, list] = {}
        for name, recipe in modules:
            scope = presets.style_module(recipe)
            grouped.setdefault(scope, []).append((name, recipe))
        for scope in sorted(grouped, key=lambda value: STYLE_MODULES.get(value, (value, ()))[0].casefold()):
            label = STYLE_MODULES.get(scope, (scope, ()))[0]
            header = f'── {label} ──'
            self.choice.addItem(header)
            index = self.choice.count() - 1
            item = self.choice.model().item(index)
            if item is not None:
                item.setEnabled(False)
            for name, recipe in sorted(grouped[scope], key=lambda pair: pair[0].casefold()):
                self.choice.addItem(f'{name}', name)
        index = self.choice.findText(prior)
        self.choice.setCurrentIndex(index if index >= 0 else self._first_enabled())
        self.choice.blockSignals(False)

    def _first_enabled(self) -> int:
        for index in range(self.choice.count()):
            item = self.choice.model().item(index)
            if item is not None and item.isEnabled():
                return index
        return 0

    def bind_session(self, session: EditorSession):
        self.session = session
        self._baseline_ready = False

    def sync_job(self, job, locks=(), *, capture_base: bool=False):
        self._job = job
        self.locks = locks
        if capture_base or not self._baseline_ready or self.stack.count() == 0:
            self.capture_base(job)
        self.refresh_presets()
        self._update_status()

    def capture_base(self, job):
        self._job = job
        self._base_job = Job.from_dict(job.to_dict())
        self.session.capture_baseline({'modules.enabled': tuple(self.enabled_modules()), 'modules.base': job.to_dict()}, prefix='modules.', reset_history=False)
        self._baseline_ready = True
        self._update_status()

    def _scope_label(self, name: str) -> str:
        recipe = presets.all_presets().get(name)
        scope = presets.style_module(recipe) if recipe is not None else ''
        return STYLE_MODULES.get(scope, (scope or 'style', ()))[0]

    def add_module(self, name: str | None=None):
        name = name or self.choice.currentData()
        if not name:
            return
        recipe = presets.all_presets().get(name)
        if recipe is None or not presets.style_module(recipe):
            self.status.setText(f'No modular preset named “{name}”.')
            return
        item = QListWidgetItem(f'{name} · {self._scope_label(name)}')
        item.setData(Qt.ItemDataRole.UserRole, name)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked)
        item.setToolTip('Tick to include this module; order runs top to bottom.')
        with QSignalBlocker(self.stack):
            self.stack.addItem(item)
        self.stack.setCurrentItem(item)
        self._update_status()
        self._maybe_apply()

    def _item_changed(self, _item):
        self._update_status()
        self._maybe_apply()

    def _selection_changed(self, *_):
        row = self.stack.currentRow()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < self.stack.count() - 1)
        self.remove.setEnabled(row >= 0)
        self.edit.setEnabled(row >= 0)

    def move_selected(self, offset: int):
        row = self.stack.currentRow()
        target = row + offset
        if row < 0 or not 0 <= target < self.stack.count():
            return
        with QSignalBlocker(self.stack):
            item = self.stack.takeItem(row)
            self.stack.insertItem(target, item)
            self.stack.setCurrentRow(target)
        self._update_status()
        self._maybe_apply()

    def remove_selected(self):
        row = self.stack.currentRow()
        if row < 0:
            return
        self.stack.takeItem(row)
        self._selection_changed()
        self._update_status()
        self._maybe_apply()

    def edit_selected(self):
        row = self.stack.currentRow()
        if row >= 0:
            item = self.stack.item(row)
            self.edit_requested.emit(str(item.data(Qt.ItemDataRole.UserRole) or ''))

    def selected_module(self) -> str:
        row = self.stack.currentRow()
        if row < 0:
            return ''
        item = self.stack.item(row)
        return str(item.data(Qt.ItemDataRole.UserRole) or '') if item else ''

    def enabled_modules(self) -> list[str]:
        names = []
        for row in range(self.stack.count()):
            item = self.stack.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                names.append(str(item.data(Qt.ItemDataRole.UserRole) or ''))
        return [name for name in names if name]

    def _maybe_apply(self):
        if self.live.isChecked() and (self.stack.count() or self._base_job is not None):
            self.apply_stack()

    def _update_status(self):
        names = self.enabled_modules()
        if not self.stack.count():
            self.status.setText('Add modular presets and tick the ones to apply. Order runs top to bottom.')
        elif names:
            self.status.setText(f"{len(names)} of {self.stack.count()} module(s) enabled · order: {' → '.join(names)}")
        else:
            self.status.setText('All modules are unticked; applying the stack restores the baseline settings.')

    def compose(self, job, names: list[str], locks=()) -> tuple[Job, list]:
        """Compose *names* onto *job* in order; returns (new job, [(name, Change), ...])."""
        target = Job.from_dict(job.to_dict())
        trace = []
        for name in names:
            recipe = presets.all_presets().get(name)
            if recipe is None or not presets.style_module(recipe):
                continue
            target, changes = presets.compose_module(target, recipe, locks)
            trace.extend(((name, change) for change in changes))
        return (target, trace)

    def restore_enabled(self, names):
        """Restore the check states from an EditorSession undo/redo snapshot."""
        wanted = set((str(name) for name in names or ()))
        with QSignalBlocker(self.stack):
            for row in range(self.stack.count()):
                item = self.stack.item(row)
                name = str(item.data(Qt.ItemDataRole.UserRole) or '')
                item.setCheckState(Qt.CheckState.Checked if name in wanted else Qt.CheckState.Unchecked)
        self._update_status()

    def set_modules(self, names, *, apply=True):
        """Replace the stack with *names* (preserving checks) and optionally apply it."""
        wanted = [str(name) for name in (names or [])]
        self._applying = True
        try:
            with QSignalBlocker(self.stack):
                self.stack.clear()
                for name in wanted:
                    recipe = presets.all_presets().get(name)
                    if recipe is None or not presets.style_module(recipe):
                        continue
                    item = QListWidgetItem(f'{name} · {self._scope_label(name)}')
                    item.setData(Qt.ItemDataRole.UserRole, name)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked)
                    item.setToolTip('Tick to include this module; order runs top to bottom.')
                    self.stack.addItem(item)
            self._selection_changed()
            self._update_status()
        finally:
            self._applying = False
        if apply:
            self.apply_stack()

    def apply_stack(self):
        if self._job is None:
            return
        base = self._base_job if self._base_job is not None else self._job
        names = self.enabled_modules()
        if not names and self._base_job is not None:
            target = Job.from_dict(self._base_job.to_dict())
            trace = []
        else:
            target, trace = self.compose(base, names, self.locks)
        self._applying = True
        try:
            with self.session.transaction('modules.apply'):
                self.session.set('modules.enabled', tuple(names))
            self.stack_applied.emit(target, trace)
        finally:
            self._applying = False
        count = sum((1 for _name, change in trace if not change.pinned))
        self.status.setText(f'Applied {len(names)} module(s) · {count} setting change(s)' if names else 'Restored baseline settings (no modules enabled)')
