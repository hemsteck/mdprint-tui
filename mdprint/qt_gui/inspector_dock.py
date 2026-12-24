"""Right-hand Inspector 2.0 dock: Element, Tokens in effect and Rules cards."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .css_inspection import normalise_variable_value, validate_variable_value


class InspectorDock(QWidget):
    """Read-only element/rules cards plus editable token override rows."""

    override_requested = Signal(str, str)
    remove_requested = Signal(str)
    explain_requested = Signal()
    sizing_requested = Signal()
    COLUMNS = ("Role", "Variable", "Value", "Source", "Override")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("Inspector dock")
        self.payload: dict = {}
        self.selector = ""
        self.override_edits: dict[str, QLineEdit] = {}
        self.element_text = QPlainTextEdit(readOnly=True)
        self.element_text.setAccessibleName("Inspected element details")
        self.element_text.setMaximumHeight(118)
        self.copy_selector_button = QPushButton("Copy selector")
        self.copy_selector_button.setAccessibleName("Copy role selector")
        self.copy_selector_button.clicked.connect(self.copy_selector)
        self.sizing_button = QPushButton("Edit sizing")
        self.sizing_button.setAccessibleName("Edit sizing for inspected element")
        self.sizing_button.clicked.connect(self.sizing_requested.emit)
        self.explain_button = QPushButton("Explain CSS")
        self.explain_button.setAccessibleName("Explain CSS for inspected element")
        self.explain_button.clicked.connect(self.explain_requested.emit)
        self.message = QLabel()
        self.message.setWordWrap(True)
        element_box = QGroupBox("Element")
        element_layout = QVBoxLayout(element_box)
        element_layout.addWidget(self.element_text)
        row = QHBoxLayout()
        for button in (self.copy_selector_button, self.sizing_button, self.explain_button):
            row.addWidget(button)
        row.addStretch()
        element_layout.addLayout(row)
        element_layout.addWidget(self.message)

        self.tokens = QTableWidget(0, len(self.COLUMNS))
        self.tokens.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.tokens.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tokens.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tokens.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tokens.setAccessibleName("Tokens in effect")
        tokens_box = QGroupBox("Tokens in effect")
        tokens_layout = QVBoxLayout(tokens_box)
        tokens_layout.addWidget(self.tokens)

        self.rules = QListWidget()
        self.rules.setAccessibleName("Matched CSS rules")
        rules_box = QGroupBox("Rules")
        rules_layout = QVBoxLayout(rules_box)
        rules_layout.addWidget(self.rules)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(element_box)
        layout.addWidget(tokens_box, 2)
        layout.addWidget(rules_box, 1)

    def clear(self) -> None:
        self.payload = {}
        self.selector = ""
        self.override_edits = {}
        self.element_text.clear()
        self.message.clear()
        self.tokens.setRowCount(0)
        self.rules.clear()

    def show_element(self, payload: dict) -> None:
        self.clear()
        self.payload = dict(payload or {})
        self.selector = str(self.payload.get("selector", "") or "")
        lines = [
            f"{self.payload.get('role') or 'element'} · {self.payload.get('description', '').splitlines()[0] if self.payload.get('description') else ''}",
            self.payload.get("description", ""),
        ]
        if self.payload.get("block_key"):
            lines.append(f"Block key · {self.payload['block_key']}")
        lines.append(f"Selector · {self.selector or '(unresolved)'}")
        if self.payload.get("box"):
            lines.append(f"Box · {self.payload['box']}")
        self.element_text.setPlainText("\n".join(line for line in lines if line))
        tokens = list(self.payload.get("tokens") or [])
        self.tokens.setRowCount(len(tokens))
        for row, token in enumerate(tokens):
            name = str(token.get("variable", ""))
            values = (token.get("role") or name, name, token.get("value", ""),
                      token.get("source", ""))
            for column, text in enumerate(values):
                self.tokens.setItem(row, column, QTableWidgetItem(str(text)))
            edit = QLineEdit()
            edit.setAccessibleName(f"Override {name}")
            edit.setPlaceholderText("Override…")
            edit.editingFinished.connect(lambda var=name, widget=edit: self._commit(var, widget))
            edit.returnPressed.connect(lambda var=name, widget=edit: self._commit(var, widget))
            self.override_edits[name] = edit
            self.tokens.setCellWidget(row, 4, edit)
        self.rules.clear()
        for rule in self.payload.get("rules") or []:
            self.rules.addItem(str(rule))
        self.message.setText("")

    def _commit(self, name: str, widget: QLineEdit) -> None:
        raw = widget.text().strip()
        if not raw:
            return
        error = validate_variable_value(name, raw)
        if error:
            widget.setStyleSheet("border: 1px solid #c62828;")
            widget.setToolTip(error)
            self.message.setText(error)
            return
        widget.setStyleSheet("")
        value = normalise_variable_value(name, raw)
        if value != raw:
            widget.setText(value)
        self.override_requested.emit(name, value)
        self.message.setText(f"Override sent · {name}: {value}")

    def copy_selector(self) -> None:
        if not self.selector:
            self.message.setText("No selector for this element.")
            return
        QApplication.clipboard().setText(self.selector)
        self.message.setText(f"Copied selector · {self.selector}")

    def set_selector(self, selector: str, *, block_key: str = "", rules=None) -> None:
        self.selector = str(selector or "")
        if block_key:
            self.payload["block_key"] = block_key
        if rules is not None:
            self.rules.clear()
            for rule in rules:
                self.rules.addItem(str(rule))
            self.payload["rules"] = list(rules)
        lines = [line for line in self.element_text.toPlainText().splitlines()
                 if not line.startswith(("Selector ·", "Block key ·"))]
        if block_key:
            lines.append(f"Block key · {block_key}")
        lines.append(f"Selector · {self.selector or '(unresolved)'}")
        self.element_text.setPlainText("\n".join(lines))


__all__ = ["InspectorDock"]
