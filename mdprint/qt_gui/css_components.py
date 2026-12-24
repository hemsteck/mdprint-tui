"""Reusable CSS editor components shared by the dock, dialogs and CSS workspace.

These widgets carry no job-level orchestration: the CSS workspace dialog, the
bottom workbench and future panels can host the same variable table, inline CSS
editor, module CSS editor and override grid without re-implementing them.
"""
from __future__ import annotations

from pygments.lexers import CssLexer
from pygments.token import Comment, Keyword, Name, Number, String
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .css_editor import CodeEditor, EditorTools
from .css_inspection import (
    read_variables,
    variable_label,
)


class VariableGrid(QWidget):
    """Editable key/value grid for content or CSS overrides."""

    def __init__(self, values):
        super().__init__()
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Variable", "Value"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for key, value in values.items():
            self.add(key, str(value))
        add = QPushButton("Add variable")
        add.clicked.connect(lambda: self.add(edit=True))
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_selected)
        actions = QHBoxLayout()
        actions.addWidget(add)
        actions.addWidget(remove)
        actions.addStretch()
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addLayout(actions)

    def add(self, name="", value="", *, edit=False):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, 0, QTableWidgetItem(name))
        self.table.setItem(row, 1, QTableWidgetItem(value))
        if edit:
            self.table.setCurrentCell(row, 0)
            self.table.editItem(self.table.item(row, 0))

    def values(self):
        rows = ((self.table.item(row, 0).text(), self.table.item(row, 1).text())
                for row in range(self.table.rowCount()))
        return read_variables(rows)

    def remove_selected(self):
        for row in sorted({item.row() for item in self.table.selectedItems()}, reverse=True):
            self.table.removeRow(row)


class InlineHighlighter(QSyntaxHighlighter):
    """CSS syntax colours shared by the inline and module editors."""

    def __init__(self, document):
        super().__init__(document)
        self.lexer = CssLexer()
        self.formats = {}
        for token, color in ((Comment, "#6b7280"), (Keyword, "#6d55ad"), (Name, "#227a9c"),
                             (Number, "#986417"), (String, "#31805d")):
            style = QTextCharFormat()
            style.setForeground(QColor(color))
            self.formats[token] = style

    def highlightBlock(self, text):
        ascii_only = text.isascii()
        for offset, token, value in self.lexer.get_tokens_unprocessed(text, stack=("root", "content")):
            style = next((fmt for kind, fmt in self.formats.items() if token in kind), None)
            if style:
                # Qt uses UTF-16 offsets while the lexer indexes Python characters.
                start = offset if ascii_only else len(text[:offset].encode("utf-16-le")) // 2
                size = len(value) if ascii_only else len(value.encode("utf-16-le")) // 2
                self.setFormat(start, size, style)


class InlineCssEditor(QWidget):
    """Inline CSS code editor with highlighter, editor tools and diagnostics."""

    changed = Signal()
    reload_requested = Signal()

    def __init__(self, text: str = "", *, extra_css_file: str = "", parent=None):
        super().__init__(parent)
        self.editor = CodeEditor(text)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.highlighter = InlineHighlighter(self.editor.document())
        self.tools = EditorTools(self.editor)
        self.reload_button = QPushButton("Reload external CSS")
        self.reload_button.setVisible(bool(extra_css_file))
        self.reload_button.clicked.connect(self.reload_requested.emit)
        self.diagnostics = QPlainTextEdit(readOnly=True)
        self.diagnostics.setMaximumHeight(110)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self.tools)
        layout.addWidget(self.reload_button)
        layout.addWidget(self.editor, 1)
        layout.addWidget(self.diagnostics)
        self.editor.textChanged.connect(self.changed.emit)

    def text(self) -> str:
        return self.editor.toPlainText()

    def set_text(self, text: str) -> None:
        self.editor.setPlainText(text)

    def append_rule(self, rule: str) -> None:
        self.editor.appendPlainText(rule)

    @property
    def document(self):
        return self.editor.document()


class ModuleCssEditor(QWidget):
    """Scoped module CSS editor: scope picker, code editor, tools and pin switch."""

    changed = Signal()

    def __init__(self, values: dict[str, str] | None = None, *,
                 pinned: bool = False, font=None, parent=None):
        super().__init__(parent)
        from ..typography import SCOPES

        self.module_values = dict(values or {})
        self.module_scope = QComboBox()
        for scope, targets in SCOPES.items():
            self.module_scope.addItem(f"{scope.title()} · {targets}", scope)
        self.module_text = CodeEditor(self.module_values.get("tables", ""))
        if font is not None:
            self.module_text.setFont(font)
        self.module_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.module_highlighter = InlineHighlighter(self.module_text.document())
        self.pin_modules = QCheckBox("Pin module CSS when applying presets")
        self.pin_modules.setChecked(bool(pinned))
        self.module_tools = EditorTools(self.module_text)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Enter declarations for the entire scope or rules for its listed "
                                "elements, e.g. td { padding: 1mm }"))
        layout.addWidget(self.pin_modules)
        layout.addWidget(self.module_scope)
        layout.addLayout(self.module_tools)
        layout.addWidget(self.module_text)
        self.module_scope.currentIndexChanged.connect(self._switch_module)
        self.module_text.textChanged.connect(self._update_module)

    def _switch_module(self):
        self.module_text.setPlainText(self.module_values.get(self.module_scope.currentData(), ""))

    def _update_module(self):
        scope = self.module_scope.currentData()
        text = self.module_text.toPlainText()
        if text.strip():
            self.module_values[scope] = text
        else:
            self.module_values.pop(scope, None)
        self.changed.emit()

    def values(self) -> dict[str, str]:
        return dict(self.module_values)


class EffectiveVariablesView(QWidget):
    """Searchable effective-variable inspector with source filtering and copy/override actions."""

    override_requested = Signal(str, str)
    remove_requested = Signal(str)
    trace_requested = Signal(str)
    COLUMNS = ("Variable", "Setting", "Value", "Source")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: dict[str, tuple[str, str, bool]] = {}
        self.labels: dict[str, str] = {}
        self.search = QLineEdit(placeholderText="Find a CSS variable, value, setting, or source")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.filter_rows())
        self.source_filter = QComboBox()
        self.source_filter.setAccessibleName("Variable source filter")
        self.source_filter.addItem("All sources")
        self.source_filter.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.count = QLabel()
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Source"))
        filters.addWidget(self.source_filter, 1)
        filters.addWidget(self.count)
        self.effective = QTableWidget(0, len(self.COLUMNS))
        self.effective.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.effective.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.effective.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.effective.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.effective.setSortingEnabled(True)
        self.effective.cellDoubleClicked.connect(lambda *_: self._emit_edit())
        self.copy_variable = QPushButton("Copy variable")
        self.copy_variable.clicked.connect(self.copy_selected)
        self.copy_block = QPushButton("Copy visible as CSS")
        self.copy_block.clicked.connect(self.copy_visible_css)
        self.reset_override = QPushButton("Remove override")
        self.reset_override.clicked.connect(self._emit_reset)
        self.override_button = QPushButton("Edit selected as CSS override")
        self.override_button.clicked.connect(self._emit_edit)
        self.trace_button = QPushButton("Trace variable")
        self.trace_button.clicked.connect(self._emit_trace)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.search)
        layout.addLayout(filters)
        layout.addWidget(self.effective, 1)
        actions = QHBoxLayout()
        for widget in (self.override_button, self.reset_override, self.trace_button,
                       self.copy_variable, self.copy_block):
            actions.addWidget(widget)
        actions.addStretch()
        layout.addLayout(actions)

    def _emit_edit(self):
        name = self.selected_variable()
        if name:
            self.override_requested.emit(name, self._value(name))

    def _emit_reset(self):
        name = self.selected_variable()
        if name:
            self.remove_requested.emit(name)

    def _emit_trace(self):
        name = self.selected_variable()
        if name:
            self.trace_requested.emit(name)

    def _value(self, name):
        row = self._row_for(name)
        return self.effective.item(row, 2).text() if row >= 0 else ""

    def _row_for(self, name):
        for row in range(self.effective.rowCount()):
            item = self.effective.item(row, 0)
            if item and item.text() == name:
                return row
        return -1

    def populate(self, infos, *, selected: str = "") -> None:
        self.rows = {info.name: (info.value, info.source, info.important) for info in infos}
        self.labels = {info.name: info.label for info in infos}
        header = self.effective.horizontalHeader()
        sort_section, sort_order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        self.effective.setSortingEnabled(False)
        self.effective.setUpdatesEnabled(False)
        self.effective.setRowCount(len(self.rows))
        for row, (name, (value, layer, _important)) in enumerate(sorted(self.rows.items())):
            label = self.labels.get(name) or variable_label(name)
            for column, cell in enumerate((name, label, value, layer)):
                self.effective.setItem(row, column, QTableWidgetItem(str(cell)))
        layers = sorted({layer for _value, layer, _important in self.rows.values()})
        current_source = self.source_filter.currentText()
        self.source_filter.blockSignals(True)
        self.source_filter.clear()
        self.source_filter.addItems(["All sources", *layers])
        index = self.source_filter.findText(current_source)
        self.source_filter.setCurrentIndex(index if index >= 0 else 0)
        self.source_filter.blockSignals(False)
        self.effective.setSortingEnabled(True)
        if sort_section >= 0:
            self.effective.sortItems(sort_section, sort_order)
        if selected:
            row = self._row_for(selected)
            if row >= 0:
                self.effective.selectRow(row)
        self.effective.setUpdatesEnabled(True)
        self.filter_rows(self.search.text())

    def filter_rows(self, text=None):
        text = self.search.text() if text is None else text
        source = self.source_filter.currentText()
        visible = 0
        for row in range(self.effective.rowCount()):
            values = " ".join(self.effective.item(row, col).text() for col in range(len(self.COLUMNS)))
            hidden = text.casefold() not in values.casefold()
            if not hidden and source != "All sources":
                hidden = self.effective.item(row, 3).text() != source
            self.effective.setRowHidden(row, hidden)
            visible += not hidden
        if self.rows:
            self.count.setText(f"{self.effective.rowCount()} variables · {visible} shown")

    def selected_variable(self) -> str:
        row = self.effective.currentRow()
        if row < 0 or self.effective.isRowHidden(row):
            return ""
        item = self.effective.item(row, 0)
        return item.text() if item is not None else ""

    def copy_selected(self):
        row = self.effective.currentRow()
        if row < 0 or self.effective.isRowHidden(row):
            return
        name, value = (self.effective.item(row, column).text() for column in (0, 2))
        QApplication.clipboard().setText(f"{name}: {value};")
        self.count.setText(f"Copied {name}")

    def copy_visible_css(self):
        lines = [":root {"]
        for row in range(self.effective.rowCount()):
            if self.effective.isRowHidden(row):
                continue
            name, value = (self.effective.item(row, column).text() for column in (0, 2))
            lines.append(f"  {name}: {value};")
        lines.append("}")
        QApplication.clipboard().setText("\n".join(lines))
        shown = sum(not self.effective.isRowHidden(row) for row in range(self.effective.rowCount()))
        self.count.setText(f"Copied {shown} declarations as CSS")
