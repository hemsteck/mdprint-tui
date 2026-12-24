"""View-only panel for the data-driven block-pattern library."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..cssbuild.patterns import load_patterns, resolve_options
from .stack_editor import StackEditor


class PatternsPanel(QWidget):
    patterns_changed = Signal(dict)
    message = Signal(str)

    def __init__(self, parent=None, *, directory=None):
        super().__init__(parent)
        self.directory = directory
        self._options: dict[str, dict] = {}
        self._updating = False
        self.library = load_patterns(directory)
        self.stack = StackEditor(accessible_name="Block patterns in application order")
        self.stack.changed.connect(self._changed)
        self.stack.selected.connect(self._select)
        self.option_row = QWidget()
        self.option_form = QFormLayout(self.option_row)
        self.option_form.setContentsMargins(0, 0, 0, 0)
        self.option_combos: dict[str, QComboBox] = {}
        self.sample = QPlainTextEdit(readOnly=True)
        self.sample.setAccessibleName("Pattern sample Markdown")
        self.sample.setMaximumHeight(110)
        self.up = QPushButton("Up")
        self.down = QPushButton("Down")
        self.up.clicked.connect(lambda: self.stack.move_selected(-1))
        self.down.clicked.connect(lambda: self.stack.move_selected(1))
        buttons = QHBoxLayout()
        buttons.addWidget(self.up)
        buttons.addWidget(self.down)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.addWidget(QLabel("Enable patterns; order runs top to bottom. Options are typed per pattern."))
        layout.addWidget(self.stack, 1)
        layout.addLayout(buttons)
        layout.addWidget(QLabel("Options"))
        layout.addWidget(self.option_row)
        layout.addWidget(QLabel("Sample"))
        layout.addWidget(self.sample)
        self._populate()

    def _populate(self):
        self._updating = True
        with QSignalBlocker(self.stack):
            self.stack.clear()
            for pattern in self.library.values():
                self.stack.add(pattern.id, f"{pattern.name} · {pattern.summary}",
                               checked=pattern.id in self._options,
                               data=pattern.id)
        self._updating = False

    def set_patterns(self, mapping: dict):
        self._options = {key: dict(value or {}) for key, value in (mapping or {}).items()
                         if key in self.library}
        self._populate()

    def patterns(self) -> dict:
        ordered = {}
        for pattern_id in self.stack.checked():
            if pattern_id in self.library:
                ordered[pattern_id] = resolve_options(self.library[pattern_id],
                                                      self._options.get(pattern_id, {}))
        return ordered

    def _changed(self, *_):
        if self._updating:
            return
        # preserve checked order from the stack
        selected_order = self.stack.checked()
        self._options = {key: self._options.get(key, {}) for key in selected_order}
        self._emit()

    def _emit(self):
        payload = self.patterns()
        self.patterns_changed.emit(payload)
        self.message.emit(f"{len(payload)} pattern(s) active")

    def _select(self, pattern_id: str):
        while self.option_form.rowCount():
            self.option_form.removeRow(0)
        self.option_combos.clear()
        pattern = self.library.get(pattern_id or "")
        if pattern is None:
            self.sample.setPlainText("")
            return
        self.sample.setPlainText(pattern.sample)
        current = resolve_options(pattern, self._options.get(pattern_id, {}))
        for option in pattern.options:
            combo = QComboBox()
            combo.addItems(list(option.choices))
            combo.setCurrentText(current.get(option.key, option.default))
            combo.setAccessibleName(option.label)
            combo.currentTextChanged.connect(
                lambda value, pid=pattern_id, key=option.key: self._option_changed(pid, key, value))
            self.option_form.addRow(option.label, combo)
            self.option_combos[option.key] = combo

    def _option_changed(self, pattern_id: str, key: str, value: str):
        if pattern_id not in self._options:
            return
        self._options[pattern_id][key] = value
        self._emit()

    def preview_payload(self) -> dict:
        return {"patterns": self.patterns(),
                "sample": self.sample.toPlainText()}


__all__ = ["PatternsPanel"]
