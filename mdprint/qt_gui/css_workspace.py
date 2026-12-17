"""Edit CSS overrides and inspect the stylesheet produced for the current job."""
from dataclasses import replace
from pathlib import Path

from cssselect2 import SelectorError
from pygments.lexers import CssLexer
from pygments.token import Comment, Keyword, Name, Number, String
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import cssbuild, fields, geometry
from ..styles import get_style
from .css_inspection import (
    CONTENT,
    OVERRIDES,
    inline_diagnostics,
    matched_declarations,
    read_variables,
    root_values,
    rules,
)
from .sizing import SizingEditor


class VariableGrid(QWidget):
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


class CssWorkspace(QDialog):
    compare_requested = Signal(object)

    def __init__(self, parent, job):
        super().__init__(parent)
        self.setWindowTitle("CSS workspace")
        self.resize(880, 630)
        self.job = job
        self.source = None
        self.edited_job = None
        self.tabs = QTabWidget()
        self.effective = QTableWidget(0, 4)
        self.effective.setHorizontalHeaderLabels(["Variable", "Setting", "Value", "Source"])
        self.effective.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.effective.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.search = QLineEdit(placeholderText="Find a CSS variable, value, setting, or source")
        self.search.textChanged.connect(self.filter_rows)
        variables = QWidget()
        layout = QVBoxLayout(variables)
        layout.addWidget(self.search)
        layout.addWidget(self.effective)
        override = QPushButton("Edit selected as CSS override")
        override.clicked.connect(self.override_selected)
        layout.addWidget(override)
        layout.addWidget(QLabel("Top-level :root declarations. Other selectors and conditional rules can change the proof."))
        self.tabs.addTab(variables, "Effective variables")
        self.content = VariableGrid(job.content.variables)
        self.overrides = VariableGrid(job.css.variables)
        self.tabs.addTab(self.content, CONTENT)
        self.tabs.addTab(self.overrides, OVERRIDES)
        self.inline = QPlainTextEdit(job.css.extra_css)
        self.inline.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.inline.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.highlighter = InlineHighlighter(self.inline.document())
        self.diagnostics = QPlainTextEdit(readOnly=True)
        self.diagnostics.setMaximumHeight(110)
        inline_tab = QWidget()
        layout = QVBoxLayout(inline_tab)
        layout.addWidget(self.inline, 1)
        layout.addWidget(self.diagnostics)
        self.tabs.addTab(inline_tab, "Inline CSS")
        sizing = SizingEditor()
        sizing.rule_added.connect(self._append_rule)
        sizing.rules_requested.connect(self._find_matches)
        sizing_scroll = QScrollArea(widgetResizable=True)
        sizing_scroll.setWidget(sizing)
        self.tabs.addTab(sizing_scroll, "Sizing")
        self.assembled = QPlainTextEdit(readOnly=True)
        self.assembled.setFont(self.inline.font())
        assembled_tab = QWidget()
        layout = QVBoxLayout(assembled_tab)
        layout.addWidget(self.assembled)
        self.save_css = QPushButton("Save stylesheet…")
        self.save_css.clicked.connect(self.export_stylesheet)
        layout.addWidget(self.save_css)
        self.tabs.addTab(assembled_tab, "Assembled stylesheet")

        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                        QDialogButtonBox.StandardButton.Cancel)
        self.compare = self.buttons.addButton("Compare draft proof", QDialogButtonBox.ButtonRole.ActionRole)
        self.compare.hide()
        self.compare.clicked.connect(self._compare_draft)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        if job.renderer == "dense":
            layout.addWidget(QLabel("Dense uses built-in typography. These CSS edits apply when a CSS renderer is selected."))
        layout.addWidget(self.tabs)
        layout.addWidget(self.status)
        layout.addWidget(self.buttons)

        self.timer = QTimer(self, singleShot=True, interval=250)
        self.timer.timeout.connect(self.refresh)
        for table in (self.content.table, self.overrides.table):
            table.itemChanged.connect(lambda _: self.timer.start())
            table.model().rowsRemoved.connect(lambda *_: self.timer.start())
        self.inline.textChanged.connect(lambda: self.timer.start())
        self.refresh()

    def _append_rule(self, rule):
        self.inline.appendPlainText(rule)
        self.tabs.setCurrentIndex(3)

    def _find_matches(self, selector):
        if not self.source:
            self.status.setText("Open Markdown to look up rules in the draft HTML.")
            return
        from ..typesetting import Document

        try:
            job = self.draft()
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            document = Document(job, Path(self.source), style, geom)
            html, _ = document.typeset()
            matches = matched_declarations(html, selector, document.css)
        except (OSError, ValueError, SelectorError) as error:
            self.status.setText(str(error))
            return
        if matches is None:
            self.status.setText("No element in the draft HTML matches that selector.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Matching CSS rules")
        dialog.resize(700, 500)
        detail = QPlainTextEdit(readOnly=True)
        detail.setPlainText("\n\n".join(
            f"Line {line} of assembled CSS · {pattern}\n"
            + (" → ".join(context) + "\n" if context else "") + declarations
            for line, pattern, context, declarations in matches) or "The first matching element has no direct rules.")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("First matching HTML element. Conditional rules are listed with their context."))
        layout.addWidget(detail)
        dialog.exec()
        dialog.deleteLater()

    def _compare_draft(self):
        try:
            snapshot = self.draft()
        except ValueError as error:
            self.status.setText(str(error))
        else:
            self.compare_requested.emit(snapshot)

    def draft(self):
        values = []
        for grid, title in ((self.content, CONTENT), (self.overrides, OVERRIDES)):
            try:
                values.append(grid.values())
            except ValueError as error:
                raise ValueError(f"{title} · {error}") from error
        return replace(self.job, content=replace(self.job.content, variables=values[0]),
                       css=replace(self.job.css, variables=values[1], extra_css=self.inline.toPlainText()))

    def refresh(self):
        self.timer.stop()
        warnings = list(inline_diagnostics(rules(self.inline.toPlainText())))
        self.diagnostics.setPlainText("\n".join(warnings) or "No CSS syntax or page geometry findings.")
        try:
            job = self.draft()
        except ValueError as error:
            self.status.setText(str(error))
            self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
            self.save_css.setEnabled(False)
            return
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self.status.clear()
        try:
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geometry_for_job = geometry.resolve(job, style)
            foundation, engine = cssbuild.stylesheet_parts(job, style, geometry_for_job)
            rows = root_values(foundation + engine, job)
            stylesheet = cssbuild.assemble_stylesheet(foundation, engine)
        except (OSError, ValueError, KeyError) as error:
            rows, stylesheet = {}, ""
            self.status.setText(f"Stylesheet unavailable · {error}")
        self.assembled.setPlainText(stylesheet)
        self.save_css.setEnabled(bool(stylesheet))
        self.effective.setSortingEnabled(False)
        self.effective.setRowCount(len(rows))
        settings = {field.var: field.label for field in fields.FIELDS if field.var}
        for row, (name, (value, layer, _)) in enumerate(sorted(rows.items())):
            for column, cell in enumerate((name, settings.get(name, ""), value, layer)):
                self.effective.setItem(row, column, QTableWidgetItem(cell))
        self.effective.setSortingEnabled(True)
        self.filter_rows(self.search.text())

    def filter_rows(self, text):
        for row in range(self.effective.rowCount()):
            values = " ".join(self.effective.item(row, col).text() for col in range(4))
            self.effective.setRowHidden(row, text.casefold() not in values.casefold())

    def override_selected(self):
        row = self.effective.currentRow()
        if row < 0 or self.effective.isRowHidden(row):
            return
        name, value = (self.effective.item(row, column).text() for column in (0, 2))
        self.tabs.setCurrentWidget(self.overrides)
        table = self.overrides.table
        for row in range(table.rowCount()):
            if cssbuild.custom_property_name(table.item(row, 0).text().strip()) == name:
                table.setCurrentCell(row, 1)
                table.editItem(table.item(row, 1))
                return
        self.overrides.add(name, value)
        row = table.rowCount() - 1
        table.setCurrentCell(row, 1)
        table.editItem(table.item(row, 1))

    def export_stylesheet(self):
        self.refresh()
        if not self.save_css.isEnabled():
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save stylesheet", "mdprint.css", "CSS (*.css)")
        if path:
            try:
                Path(path).write_text(self.assembled.toPlainText(), encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, "Could not save stylesheet", str(error))

    def accept(self):
        try:
            self.edited_job = self.draft()
        except ValueError:
            self.refresh()
            return
        super().accept()
