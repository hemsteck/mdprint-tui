"""Edit CSS overrides and inspect the stylesheet produced for the current job."""
from dataclasses import replace
from pathlib import Path

from cssselect2 import SelectorError
from pygments.lexers import CssLexer
from pygments.token import Comment, Keyword, Name, Number, String
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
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
    proof_selector,
    read_variables,
    root_values,
    rules,
    stylesheet_findings,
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
        from ..typography import SCOPES
        from .css_editor import CodeEditor, EditorTools
        self.job = job
        self.external = self._external_text()
        self.module_values = dict(job.css.module_css)
        self.source = None
        self.edited_job = None
        self.tabs = QTabWidget()
        self.effective = QTableWidget(0, 4)
        self.effective.setHorizontalHeaderLabels(["Variable", "Setting", "Value", "Source"])
        self.effective.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.effective.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.effective.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.effective.setSortingEnabled(True)
        self.effective.cellDoubleClicked.connect(lambda *_: self.override_selected())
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
        self.copy_variable = QPushButton("Copy variable")
        self.copy_variable.clicked.connect(self.copy_selected)
        self.copy_block = QPushButton("Copy visible as CSS")
        self.copy_block.clicked.connect(self.copy_visible_css)
        self.reset_override = QPushButton("Remove override")
        self.reset_override.clicked.connect(self.remove_override)
        variables = QWidget()
        layout = QVBoxLayout(variables)
        layout.addWidget(self.search)
        layout.addLayout(filters)
        layout.addWidget(self.effective, 1)
        actions = QHBoxLayout()
        override = QPushButton("Edit selected as CSS override")
        override.clicked.connect(self.override_selected)
        actions.addWidget(override)
        actions.addWidget(self.reset_override)
        trace = QPushButton("Trace variable")
        trace.clicked.connect(self.trace_variable)
        actions.addWidget(trace)
        actions.addWidget(self.copy_variable)
        actions.addWidget(self.copy_block)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(QLabel("Top-level :root declarations. Other selectors and conditional rules can change the proof."))
        self.tabs.addTab(variables, "Effective variables")
        self.content = VariableGrid(job.content.variables)
        self.overrides = VariableGrid(job.css.variables)
        self.tabs.addTab(self.content, CONTENT)
        self.tabs.addTab(self.overrides, OVERRIDES)
        self.inline = CodeEditor(job.css.extra_css)
        self.inline.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.inline.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.highlighter = InlineHighlighter(self.inline.document())
        self.diagnostics = QPlainTextEdit(readOnly=True)
        self.diagnostics.setMaximumHeight(110)
        inline_tab = QWidget()
        layout = QVBoxLayout(inline_tab)
        self.tools = EditorTools(self.inline)
        layout.addLayout(self.tools)
        reload_file = QPushButton("Reload external CSS")
        reload_file.setVisible(bool(job.css.extra_css_file))
        reload_file.clicked.connect(self.reload_external)
        layout.addWidget(reload_file)
        layout.addWidget(self.inline, 1)
        layout.addWidget(self.diagnostics)
        self.tabs.addTab(inline_tab, "Inline CSS")
        sizing = self.sizing = SizingEditor()
        sizing.rule_added.connect(self._append_rule)
        sizing.rules_requested.connect(self._find_matches)
        sizing_scroll = QScrollArea(widgetResizable=True)
        sizing_scroll.setWidget(sizing)
        self.tabs.addTab(sizing_scroll, "Sizing")
        self.assembled = CodeEditor("")
        self.assembled.setReadOnly(True)
        self.assembled.setFont(self.inline.font())
        self.assembled.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.assembled_tools = EditorTools(self.assembled)
        assembled_tab = QWidget()
        layout = QVBoxLayout(assembled_tab)
        layout.addLayout(self.assembled_tools)
        layout.addWidget(self.assembled)
        self.save_css = QPushButton("Save stylesheet…")
        self.save_css.clicked.connect(self.export_stylesheet)
        layout.addWidget(self.save_css)
        self.tabs.addTab(assembled_tab, "Assembled stylesheet")

        module_tab = QWidget()
        module_layout = QVBoxLayout(module_tab)
        module_layout.addWidget(QLabel("Enter declarations for the entire scope or rules for its listed elements, e.g. td { padding: 1mm }"))
        self.module_scope = QComboBox()
        for scope, targets in SCOPES.items():
            self.module_scope.addItem(f"{scope.title()} · {targets}", scope)
        self.module_text = CodeEditor(self.module_values.get("tables", ""))
        self.module_text.setFont(self.inline.font())
        self.module_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.module_highlighter = InlineHighlighter(self.module_text.document())
        self.pin_modules = QCheckBox("Pin module CSS when applying presets")
        self.pin_modules.setChecked("css.module_css" in getattr(parent, "locks", ()))
        module_layout.addWidget(self.pin_modules)
        module_layout.addWidget(self.module_scope)
        self.module_tools = EditorTools(self.module_text)
        module_layout.addLayout(self.module_tools)
        module_layout.addWidget(self.module_text)
        self.tabs.addTab(module_tab, "Module CSS")
        self.module_scope.currentIndexChanged.connect(self._switch_module)
        self.module_text.textChanged.connect(self._update_module)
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

    def _switch_module(self):
        self.module_text.setPlainText(self.module_values.get(self.module_scope.currentData(), ""))

    def _update_module(self):
        scope = self.module_scope.currentData()
        text = self.module_text.toPlainText()
        if text.strip():
            self.module_values[scope] = text
        else:
            self.module_values.pop(scope, None)
        self.timer.start()

    def _external_text(self):
        if self.job.css.extra_css_file:
            try:
                return Path(self.job.css.extra_css_file).expanduser().read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                return None
        return ""

    def reload_external(self):
        self.external = self._external_text()
        self.refresh()

    def select_proof(self, element):
        from ..typesetting import Document

        self.tabs.setCurrentIndex(4)
        self.sizing.selector.clear()
        try:
            style = get_style(self.job.effective_style_id(), self.job.css.style_dir or None)
            document = Document(self.job, Path(self.source), style, geometry.resolve(self.job, style),
                                track_table_sources=True)
            html, _ = document.typeset()
            selector = proof_selector(document, html, element)
        except (ValueError, KeyError, OSError) as error:
            self.status.setText(str(error))
            return
        self.sizing.selector.setText(selector)
        self.status.setText(element.details() if selector else "Ambiguous PDF selection. Enter a selector to continue.")

    def _append_rule(self, rule):
        self.inline.appendPlainText(rule)
        self.tabs.setCurrentIndex(3)

    def explain_selection(self):
        if self.isVisible():
            self._find_matches(self.sizing.selector.text())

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
            foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
            sources = {}
            start = 0
            for label, fragment in foundation + engine:
                start = document.css.index(fragment, start)
                first = document.css.count("\n", 0, start) + 1
                if label == "CSS file":
                    label = job.css.extra_css_file
                for line in range(first, first + fragment.count("\n") + 1):
                    sources[line] = label
                start += len(fragment)
        except (OSError, ValueError, SelectorError) as error:
            self.status.setText(str(error))
            return
        if matches is None:
            self.status.setText("No element in the draft HTML matches that selector.")
            return
        from .cascade import inspect_print
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Print cascade · {job.renderer} job")
        dialog.resize(700, 500)
        detail = QPlainTextEdit(readOnly=True)
        matching_text = "\n\n".join(
            f"{sources.get(line, 'Stylesheet')} · assembled line {line} · {pattern}\n"
            + (" → ".join(context) + "\n" if context else "") + declarations
            for line, pattern, context, declarations in matches) or "The first matching element has no direct rules."
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("First matching draft element · printed geometry is measured in Inspect element."))
        try:
            report = inspect_print(html, selector, sources)
        except (ValueError, OSError, RuntimeError) as error:
            report = f"Computed style unavailable · {error}"
        report += "\n\nSelector matches including conditional rules\n\n" + matching_text
        if job.setting_sources:
            report += "\n\nSaved setting history\n" + "\n".join(
                f"{key} · {line}" for key, history in sorted(job.setting_sources.items()) for line in history)
        detail.setPlainText(report)
        search = QLineEdit(placeholderText="Filter by property, selector, source or preset")
        search.setClearButtonEnabled(True)

        def filter_report(text):
            term = text.strip().casefold()
            sections = []
            for section in report.split("\n\n"):
                if not term or term in section.casefold():
                    if term and section.startswith(("All computed values", "Saved setting history")):
                        heading, *lines = section.splitlines()
                        section = "\n".join([heading, *(line for line in lines if term in line.casefold())])
                    sections.append(section)
            detail.setPlainText("\n\n".join(sections) or "No matches")

        search.textChanged.connect(filter_report)
        layout.addWidget(search)
        locations = QComboBox()
        inline_lines = self.inline.toPlainText().splitlines()
        offset = document.css.count("\n") - len(self.inline.toPlainText().strip().splitlines())
        leading = len(inline_lines) - len(self.inline.toPlainText().lstrip().splitlines())
        matched_lines = {number - offset + leading for number, *_ in matches}
        for number, line in enumerate(inline_lines, 1):
            if line.strip():
                prefix = "Matched" if number in matched_lines else "Inline CSS"
                locations.addItem(f"{prefix} · {number} · {line[:75]}", number)
        if matched_lines:
            first = next((i for i in range(locations.count()) if locations.itemData(i) in matched_lines), 0)
            locations.setCurrentIndex(first)

        def edit_rule():
            dialog.accept()
            self.tabs.setCurrentIndex(3)
            if locations.currentData():
                self.tools.jump(locations.currentData())
            self.inline.setFocus()

        def add_rule():
            dialog.accept()
            self._append_rule(selector + " {\n  \n}")
            self.tools.jump(self.inline.blockCount() - 1)
            self.inline.setFocus()
        actions = QHBoxLayout()
        actions.addWidget(locations, 1)
        for label, callback in (("Edit line", edit_rule), ("Add scoped rule", add_rule)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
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
        from ..typography import module_rules
        if self._external_text() != self.external:
            raise ValueError("The external stylesheet changed. Reload external CSS before continuing.")
        if self.external is None:
            raise ValueError("The external stylesheet is unavailable.")
        for scope, text in self.module_values.items():
            scoped = module_rules(scope, text)
            error = next(stylesheet_findings(scoped, Path.cwd(), self.job.renderer, errors_only=True), None)
            if error:
                raise ValueError(f"{scope} · {error}")
        errors = self._findings(errors_only=True)
        if errors:
            raise ValueError(errors[0])
        values = []
        for grid, title in ((self.content, CONTENT), (self.overrides, OVERRIDES)):
            try:
                values.append(grid.values())
            except ValueError as error:
                raise ValueError(f"{title} · {error}") from error
        return replace(self.job, content=replace(self.job.content, variables=values[0]),
                       css=replace(self.job.css, variables=values[1], extra_css=self.inline.toPlainText(),
                                   module_css=dict(self.module_values)))

    def _findings(self, *, errors_only=False):
        text = self.inline.toPlainText()
        base = Path(self.source).parent if self.source else Path.cwd()
        return [*inline_diagnostics(rules(text), errors_only=errors_only),
                *stylesheet_findings(text, base, self.job.renderer, errors_only=errors_only)]

    def refresh(self):
        self.timer.stop()
        warnings = self._findings()
        if self.external:
            base = Path(self.job.css.extra_css_file).expanduser().parent
            warnings.extend(f"External CSS · {message}" for message in (
                *inline_diagnostics(rules(self.external)), *stylesheet_findings(self.external, base, self.job.renderer)))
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
        from .css_editor import PROPERTIES
        for tools in (self.tools, self.module_tools):
            tools.model.setStringList(sorted([*rows, *PROPERTIES]))
        if stylesheet and any("@page" in message for message in warnings):
            warnings.append(f"Planned · {job.renderer} · {cssbuild.at_page_rule(geometry_for_job)}")
            self.diagnostics.setPlainText("\n".join(warnings))
        self.assembled.setPlainText(stylesheet)
        self.save_css.setEnabled(bool(stylesheet))
        header = self.effective.horizontalHeader()
        sort_section, sort_order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        selected = self.selected_variable()
        self.effective.setSortingEnabled(False)
        self.effective.setUpdatesEnabled(False)
        self.effective.setRowCount(len(rows))
        for row, (name, (value, layer, _)) in enumerate(sorted(rows.items())):
            for column, cell in enumerate((name, fields.label_for_var(name), value, layer)):
                self.effective.setItem(row, column, QTableWidgetItem(str(cell)))
        layers = sorted({layer for _value, layer, _important in rows.values()})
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
            for row in range(self.effective.rowCount()):
                item = self.effective.item(row, 0)
                if item and item.text() == selected:
                    self.effective.selectRow(row)
                    break
        self.effective.setUpdatesEnabled(True)
        self.filter_rows(self.search.text())

    def filter_rows(self, text=None):
        text = self.search.text() if text is None else text
        source = self.source_filter.currentText()
        visible = 0
        for row in range(self.effective.rowCount()):
            values = " ".join(self.effective.item(row, col).text() for col in range(4))
            hidden = text.casefold() not in values.casefold()
            if not hidden and source != "All sources":
                hidden = self.effective.item(row, 3).text() != source
            self.effective.setRowHidden(row, hidden)
            visible += not hidden
        self.count.setText(f"{self.effective.rowCount()} variables · {visible} shown")

    def trace_variable(self):
        from .css_inspection import variable_trace
        name = self.selected_variable()
        if not name:
            self.status.setText("Select a CSS variable first.")
            return
        try:
            job = self.draft()
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            lines = variable_trace(name, job, style, geom)
        except (OSError, ValueError, KeyError) as error:
            self.status.setText(str(error))
            return
        QMessageBox.information(self, name, "\n".join(lines))

    def selected_variable(self):
        row = self.effective.currentRow()
        if row < 0 or self.effective.isRowHidden(row):
            return ""
        item = self.effective.item(row, 0)
        return item.text() if item is not None else ""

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

    def remove_override(self):
        name = self.selected_variable()
        if not name:
            self.status.setText("Select a variable with an override first.")
            return
        removed = 0
        for grid in (self.content, self.overrides):
            table = grid.table
            for row in reversed(range(table.rowCount())):
                key = table.item(row, 0)
                if key and cssbuild.custom_property_name(key.text().strip()) == name:
                    table.removeRow(row)
                    removed += 1
        self.status.setText(f"Removed override {name}" if removed
                            else f"{name} has no override to remove.")
        if removed:
            self.refresh()

    def copy_selected(self):
        row = self.effective.currentRow()
        if row < 0 or self.effective.isRowHidden(row):
            return
        name, value = (self.effective.item(row, column).text() for column in (0, 2))
        QApplication.clipboard().setText(f"{name}: {value};")
        self.status.setText(f"Copied {name}")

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
        self.status.setText(f"Copied {shown} declarations as CSS")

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
