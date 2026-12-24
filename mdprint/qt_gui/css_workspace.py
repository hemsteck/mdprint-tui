"""CSS workspace dialog composed from reusable editor components."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from cssselect2 import SelectorError
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import css_doctor, cssbuild, geometry
from ..styles import get_style
from .css_components import (
    EffectiveVariablesView,
    InlineCssEditor,
    ModuleCssEditor,
    VariableGrid,
)
from .css_diagnostics import CssDiagnosticsPanel
from .css_editor import PROPERTIES, CodeEditor, EditorTools
from .css_inspection import (
    CONTENT,
    OVERRIDES,
    inline_diagnostics,
    inspect_variables,
    matched_declarations,
    proof_selector,
    rules,
    stylesheet_findings,
)
from .sizing import SizingEditor


class CssWorkspace(QDialog):
    compare_requested = Signal(object)

    def __init__(self, parent, job):
        super().__init__(parent)
        self.setWindowTitle("CSS workspace")
        self.resize(880, 630)
        self.job = job
        self.external = self._external_text()
        self.source = None
        self.edited_job = None
        self.tabs = QTabWidget()

        self.variables = EffectiveVariablesView()
        self.variables.override_requested.connect(self.override_selected)
        self.variables.remove_requested.connect(self.remove_override)
        self.variables.trace_requested.connect(self.trace_variable)
        # Compatibility attributes used by existing callers/tests.
        self.effective = self.variables.effective
        self.search = self.variables.search
        self.source_filter = self.variables.source_filter
        self.count = self.variables.count
        self.copy_variable = self.variables.copy_variable
        self.copy_block = self.variables.copy_block
        self.reset_override = self.variables.reset_override
        self.tabs.addTab(self.variables, "Effective variables")

        self.content = VariableGrid(job.content.variables)
        self.overrides = VariableGrid(job.css.variables)
        self.tabs.addTab(self.content, CONTENT)
        self.tabs.addTab(self.overrides, OVERRIDES)

        self.inline_editor = InlineCssEditor(
            job.css.extra_css, extra_css_file=job.css.extra_css_file)
        self.inline_editor.reload_requested.connect(self.reload_external)
        self.inline_editor.changed.connect(lambda: self.timer.start())
        self.inline = self.inline_editor.editor
        self.highlighter = self.inline_editor.highlighter
        self.tools = self.inline_editor.tools
        self.diagnostics = self.inline_editor.diagnostics
        self.tabs.addTab(self.inline_editor, "Inline CSS")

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

        self.module_editor = ModuleCssEditor(
            job.css.module_css,
            pinned="css.module_css" in getattr(parent, "locks", ()),
            font=self.inline.font(),
        )
        self.module_editor.changed.connect(lambda: self.timer.start())
        self.module_scope = self.module_editor.module_scope
        self.module_text = self.module_editor.module_text
        self.module_highlighter = self.module_editor.module_highlighter
        self.module_tools = self.module_editor.module_tools
        self.pin_modules = self.module_editor.pin_modules
        self.module_values = self.module_editor.module_values
        self.tabs.addTab(self.module_editor, "Module CSS")

        self.diagnostics_panel = CssDiagnosticsPanel()
        self.diagnostics_panel.fix_requested.connect(self._apply_doctor_fix)
        self.tabs.addTab(self.diagnostics_panel, "Diagnostics")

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
        self.refresh()

    def _switch_module(self):
        self.module_editor._switch_module()

    def _update_module(self):
        self.module_editor._update_module()

    def _external_text(self):
        if self.job.css.extra_css_file:
            try:
                return Path(self.job.css.extra_css_file).expanduser().read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                return None
        return ""

    def reload_external(self):
        self.external = self._external_text()
        if hasattr(self, "inline_editor"):
            self.inline_editor.reload_button.setVisible(bool(self.job.css.extra_css_file))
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
        self.inline_editor.append_rule(rule)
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
        inline_text = self.inline.toPlainText()
        inline_lines = inline_text.splitlines()
        offset = document.css.count("\n") - len(inline_text.strip().splitlines())
        leading = len(inline_lines) - len(inline_text.lstrip().splitlines())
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
        for scope, text in self.module_editor.values().items():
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
                       css=replace(self.job.css, variables=values[1],
                                   extra_css=self.inline_editor.text(),
                                   module_css=self.module_editor.values()))

    def _findings(self, *, errors_only=False):
        text = self.inline_editor.text()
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
            infos = inspect_variables(foundation + engine, job)
            stylesheet = cssbuild.assemble_stylesheet(foundation, engine)
        except (OSError, ValueError, KeyError) as error:
            infos, stylesheet = [], ""
            self.status.setText(f"Stylesheet unavailable · {error}")
        for tools in (self.tools, self.module_tools):
            tools.model.setStringList(sorted([*[info.name for info in infos], *PROPERTIES]))
        if stylesheet and any("@page" in message for message in warnings):
            warnings.append(f"Planned · {job.renderer} · {cssbuild.at_page_rule(geometry_for_job)}")
            self.diagnostics.setPlainText("\n".join(warnings))
        self.assembled.setPlainText(stylesheet)
        self.save_css.setEnabled(bool(stylesheet))
        selected = self.selected_variable()
        self.variables.populate(infos, selected=selected)
        try:
            self.diagnostics_panel.refresh(job, style, geometry_for_job)
        except (NameError, UnboundLocalError):
            pass

    def _apply_doctor_fix(self, fix: dict) -> None:
        """Apply a safe doctor fix to the dialog draft and keep cancel semantics."""
        try:
            current = self.draft()
            updated = css_doctor.apply_fix(current, fix)
        except (KeyError, TypeError, ValueError, OSError) as error:
            self.status.setText(f"Could not apply fix · {error}")
            return
        if str(fix.get("layer", "")) == "content.variables":
            self.content.set_values(updated.content.variables)
        else:
            self.overrides.set_values(updated.css.variables)
        self.refresh()
        label = fix.get("label") or f"{fix.get('action')} {fix.get('key')}"
        self.status.setText(f"Applied fix · {label}")

    def filter_rows(self, text=None):
        self.variables.filter_rows(text)

    def trace_variable(self, name=None):
        from .css_inspection import variable_trace
        name = name or self.selected_variable()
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
        return self.variables.selected_variable()

    def override_selected(self, name=None, value=None):
        if name is None:
            name = self.selected_variable()
        if not name:
            return
        if value is None:
            row = self.variables._row_for(name)
            value = self.variables.effective.item(row, 2).text() if row >= 0 else ""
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

    def remove_override(self, name=None):
        name = name or self.selected_variable()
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
        self.variables.copy_selected()

    def copy_visible_css(self):
        self.variables.copy_visible_css()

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
