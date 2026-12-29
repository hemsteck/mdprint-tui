"""Embedded CSS workbench: live variable table, override editor and inline CSS."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import cssbuild, geometry, preset_scope, presets, units
from ..style_registry import GROUPS, group_for_variable, group_label
from ..styles import get_style
from .css_inspection import (
    inspect_variables,
    normalise_variable_value,
    validate_variable_value,
    variable_field,
    variable_label,
)
from .editor_session import EditorSession, format_saved_tooltip
from .quick_style import parse_color
from .stylebot_panel import StyleBotPanel


def _number(text: str) -> float | None:
    parsed = units.css_len(str(text or "")) or units.css_relative(str(text or ""))
    return float(parsed[0]) if parsed is not None else None


def _unit(text: str) -> str:
    parsed = units.css_len(str(text or "")) or units.css_relative(str(text or ""))
    return parsed[1] if parsed is not None else ""


class CssWorkbenchPanel(QWidget):
    field_changed = Signal(str, str)
    inline_changed = Signal(str)
    open_workspace = Signal()
    preset_requested = Signal(str)
    preset_saved = Signal(str)
    message = Signal(str)
    stylebot_applied = Signal(str, object)
    stylebot_reset = Signal(str)
    pick_requested = Signal(bool)

    COLUMNS = ("Variable", "Setting", "Value", "Source", "Group")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.session = EditorSession()
        self._baseline_ready = False
        self.job = None
        self.rows: dict[str, tuple[str, str, bool]] = {}
        self.saved_overrides: dict[str, str] = {}
        self.saved_inline = ""
        self.current_var = ""
        self.inner = QTabWidget()
        variables = QWidget()
        layout = QVBoxLayout(variables)
        layout.setContentsMargins(6, 4, 6, 4)
        self.search = QLineEdit(placeholderText="Find a CSS variable, value, setting, or source")
        self.search.setAccessibleName("Find CSS variable")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.filter_rows())
        self.source_filter = QComboBox()
        self.source_filter.setAccessibleName("Variable source filter")
        self.source_filter.addItem("All sources")
        self.source_filter.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.group_filter = QComboBox()
        self.group_filter.setAccessibleName("Variable group filter")
        self.group_filter.addItem("All groups")
        for group in GROUPS:
            self.group_filter.addItem(group.label)
        self.group_filter.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.count = QLabel()
        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Source"))
        filter_row.addWidget(self.source_filter, 1)
        filter_row.addWidget(QLabel("Group"))
        filter_row.addWidget(self.group_filter, 1)
        filter_row.addWidget(self.count)
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setAccessibleName("CSS variables")
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.itemSelectionChanged.connect(self._selected)
        self.table.cellDoubleClicked.connect(lambda *_: self.apply_override())
        layout.addWidget(self.search)
        layout.addLayout(filter_row)
        splitter = QSplitter()
        splitter.addWidget(self.table)
        splitter.addWidget(self._editor())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([620, 330])
        layout.addWidget(splitter, 1)
        self.inner.addTab(variables, "Variables")
        inline = QWidget()
        inline_layout = QVBoxLayout(inline)
        inline_layout.setContentsMargins(6, 4, 6, 4)
        self.inline = QPlainTextEdit()
        self.inline.setAccessibleName("Inline CSS rules")
        self.inline.setPlaceholderText("Additional CSS rules for this job, e.g. td { padding: 1mm; }")
        self.inline.textChanged.connect(lambda: self.inline_status.setText("Modified — apply to update the proof"))
        inline_layout.addWidget(self.inline, 1)
        inline_row = QHBoxLayout()
        self.apply_inline = QPushButton("Apply inline CSS")
        self.apply_inline.clicked.connect(self._apply_inline)
        self.inline_status = QLabel("Matches the saved job CSS")
        inline_row.addWidget(self.apply_inline)
        inline_row.addWidget(self.inline_status, 1)
        inline_layout.addLayout(inline_row)
        self.inner.addTab(inline, "Inline CSS")
        self.stylebot = StyleBotPanel()
        self.stylebot.rule_applied.connect(self.stylebot_applied.emit)
        self.stylebot.rule_reset.connect(self.stylebot_reset.emit)
        self.stylebot.pick_toggled.connect(self.pick_requested.emit)
        self.stylebot.message.connect(self.message.emit)
        self.inner.addTab(self.stylebot, "StyleBot")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(6, 4, 6, 0)
        preset_row.addWidget(QLabel("CSS preset"))
        self.preset_combo = QComboBox()
        self.preset_combo.setAccessibleName("CSS preset")
        self.preset_combo.addItem("Select a CSS preset", "")
        preset_row.addWidget(self.preset_combo, 1)
        self.apply_preset_button = QPushButton("Apply")
        self.apply_preset_button.clicked.connect(self.apply_selected_preset)
        self.save_preset_button = QPushButton("Save preset…")
        self.save_preset_button.clicked.connect(self._save_preset)
        preset_row.addWidget(self.apply_preset_button)
        preset_row.addWidget(self.save_preset_button)
        outer.addLayout(preset_row)
        group_row = QHBoxLayout()
        group_row.setContentsMargins(6, 0, 6, 0)
        group_row.addWidget(QLabel("Group presets"))
        self.group_scope = QComboBox()
        self.group_scope.setAccessibleName("Variable group scope")
        for key, (label, _semantic) in preset_scope.VARIABLE_GROUPS.items():
            self.group_scope.addItem(label, key)
        group_row.addWidget(self.group_scope)
        self.group_combo = QComboBox()
        self.group_combo.setAccessibleName("Variable group preset")
        self.group_combo.addItem("Select a group preset", "")
        group_row.addWidget(self.group_combo, 1)
        self.apply_group_button = QPushButton("Apply group")
        self.apply_group_button.setAccessibleName("Apply variable group preset")
        self.apply_group_button.clicked.connect(self.apply_selected_group_preset)
        self.save_group_button = QPushButton("Save group…")
        self.save_group_button.setAccessibleName("Save current variable group as preset")
        self.save_group_button.clicked.connect(self._save_group_preset)
        group_row.addWidget(self.apply_group_button)
        group_row.addWidget(self.save_group_button)
        outer.addLayout(group_row)
        outer.addWidget(self.inner)
        self.refresh_presets()

    def refresh_presets(self):
        current = self.preset_combo.currentData()
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        self.preset_combo.addItem("Select a CSS preset", "")
        for name in sorted(presets.all_presets("css")):
            if presets.style_group(presets.all_presets("css")[name]):
                continue
            self.preset_combo.addItem(name, name)
        index = self.preset_combo.findData(current)
        self.preset_combo.setCurrentIndex(index if index >= 0 else 0)
        self.preset_combo.blockSignals(False)
        self.refresh_group_presets()

    def refresh_group_presets(self):
        if not hasattr(self, "group_combo"):
            return
        current = self.group_combo.currentData()
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        self.group_combo.addItem("Select a group preset", "")
        for name in sorted(presets.all_presets("css")):
            preset = presets.all_presets("css")[name]
            group = presets.style_group(preset)
            if group:
                label = preset_scope.group_label(group)
                self.group_combo.addItem(f"{name} · {label}", name)
        index = self.group_combo.findData(current)
        self.group_combo.setCurrentIndex(index if index >= 0 else 0)
        self.group_combo.blockSignals(False)

    def apply_selected_group_preset(self):
        name = self.group_combo.currentData()
        if not name:
            self.message.emit("Choose a variable group preset first.")
            return
        self.preset_requested.emit(str(name))

    def _save_group_preset(self):
        if self.job is None:
            return
        scope = self.group_scope.currentData()
        if not scope:
            self.message.emit("Choose a variable group to save.")
            return
        name, ok = QInputDialog.getText(
            self, "Save group preset", f"{preset_scope.group_label(scope)} preset name")
        name = str(name or "").strip()
        if not ok or not name:
            return
        try:
            existing = presets.all_presets().get(name)
            if existing is not None and not (presets.kind_of(job=existing, name=name) == "css"
                                             and presets.style_group(existing) == scope):
                raise ValueError("This name belongs to another preset scope.")
            if name in presets.user_presets():
                yes = QMessageBox.StandardButton.Yes
                if QMessageBox.question(self, "Replace group preset?",
                                        f"Save over “{name}”?") != yes:
                    return
            presets.save_preset(name, self.job, "css", group=scope)
        except (ValueError, KeyError, OSError) as error:
            QMessageBox.warning(self, "Could not save group preset", str(error))
            return
        self.refresh_presets()
        index = self.group_combo.findData(name)
        if index >= 0:
            self.group_combo.setCurrentIndex(index)
        self.preset_saved.emit(name)
        self.message.emit(f"Saved group preset · {name}")

    def apply_selected_preset(self):
        name = self.preset_combo.currentData()
        if not name:
            self.message.emit("Choose a CSS preset first.")
            return
        self.preset_requested.emit(str(name))

    def _save_preset(self):
        if self.job is None:
            return
        name, ok = QInputDialog.getText(self, "Save CSS preset", "CSS preset name")
        name = str(name or "").strip()
        if not ok or not name:
            return
        try:
            existing = presets.all_presets().get(name)
            if existing is not None and presets.kind_of(job=existing, name=name) != "css":
                raise ValueError("This name belongs to another preset group.")
            if name in presets.user_presets():
                yes = QMessageBox.StandardButton.Yes
                if QMessageBox.question(self, "Replace CSS preset?",
                                        f"Save over “{name}”?") != yes:
                    return
            presets.save_preset(name, self.job, "css")
        except (ValueError, KeyError, OSError) as error:
            QMessageBox.warning(self, "Could not save CSS preset", str(error))
            return
        self.refresh_presets()
        index = self.preset_combo.findData(name)
        if index >= 0:
            self.preset_combo.setCurrentIndex(index)
        self.preset_saved.emit(name)
        self.message.emit(f"Saved CSS preset · {name}")

    def _editor(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 4, 6, 4)
        self.selected_label = QLabel("Select a variable to edit its override")
        self.selected_label.setWordWrap(True)
        self.effective_label = QLabel()
        self.effective_label.setWordWrap(True)
        self.effective_label.setTextFormat(Qt.TextFormat.PlainText)
        self.override_edit = QLineEdit(placeholderText="Empty = inherit the stylesheet value")
        self.override_edit.setAccessibleName("CSS value override")
        self.override_edit.setClearButtonEnabled(True)
        self.override_edit.editingFinished.connect(self._sync_editor_tooltip)
        self.override_edit.textChanged.connect(lambda _text: self._validate_editor())
        self.swatch = QPushButton()
        self.swatch.setFixedSize(34, 24)
        self.swatch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.swatch.setToolTip("Pick a colour for this CSS override")
        self.swatch.clicked.connect(self._pick_colour)
        self.swatch.hide()
        value_row = QHBoxLayout()
        value_row.addWidget(self.override_edit, 1)
        value_row.addWidget(self.swatch)
        self.validation = QLabel()
        self.validation.setWordWrap(True)
        self.validation.setStyleSheet("color: #b42318;")
        self.slider_box = QWidget()
        slider_layout = QHBoxLayout(self.slider_box)
        slider_layout.setContentsMargins(0, 0, 0, 0)
        self.value_slider = QSlider(Qt.Orientation.Horizontal)
        self.value_slider.setAccessibleName("CSS numeric value")
        self.value_spin = QDoubleSpinBox()
        self.value_spin.setAccessibleName("CSS numeric value")
        self.value_spin.setDecimals(2)
        self.value_slider.valueChanged.connect(self._slider_to_edit)
        self.value_spin.valueChanged.connect(self._spin_to_edit)
        slider_layout.addWidget(self.value_slider, 1)
        slider_layout.addWidget(self.value_spin)
        self.slider_box.hide()
        self.apply_button = QPushButton("Apply override")
        self.apply_button.clicked.connect(self.apply_override)
        self.clear_button = QPushButton("Inherit (clear override)")
        self.clear_button.clicked.connect(self.clear_override)
        buttons = QHBoxLayout()
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.clear_button)
        buttons.addStretch(1)
        self.status = QLabel("Values reflect the live job; saved override differences appear in tooltips.")
        self.status.setWordWrap(True)
        buttons_row = QHBoxLayout()
        self.open_workspace_button = QPushButton("Open full CSS workspace…")
        self.open_workspace_button.clicked.connect(self.open_workspace.emit)
        buttons_row.addWidget(self.open_workspace_button)
        buttons_row.addStretch(1)
        layout.addWidget(self.selected_label)
        layout.addWidget(self.effective_label)
        layout.addLayout(value_row)
        layout.addWidget(self.validation)
        layout.addWidget(self.slider_box)
        layout.addLayout(buttons)
        layout.addLayout(buttons_row)
        layout.addWidget(self.status)
        layout.addStretch(1)
        return box

    def bind_session(self, session: EditorSession):
        self.session = session
        self._baseline_ready = False

    def capture_saved(self, job):
        saved = {name: str(value) for name, value in (job.css.variables or {}).items()}
        inline = job.css.extra_css or ""
        self.saved_overrides = saved
        self.saved_inline = inline
        baseline = {"css.override:" + name: value for name, value in saved.items()}
        baseline["css.inline"] = inline
        self.session.capture_baseline(baseline, prefix="css.")
        self._baseline_ready = True
        self._sync_editor_tooltip()

    def sync(self, job, *, capture_saved: bool = False):
        self.job = job
        if capture_saved or not self._baseline_ready:
            self.capture_saved(job)
        try:
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
            infos = inspect_variables(foundation + engine, job)
        except (OSError, ValueError, KeyError, RuntimeError) as error:
            infos = []
            self.status.setText(f"Variables unavailable · {error}")
        self.rows = {info.name: (info.value, info.source, info.important) for info in infos}
        labels = {info.name: info.label for info in infos}
        overrides = job.css.variables or {}
        for name in self.rows:
            if name in overrides or name in self.saved_overrides:
                self.session.observe("css.override:" + name, str(overrides.get(name, "")))
        self.session.observe("css.inline", job.css.extra_css or "")
        header = self.table.horizontalHeader()
        sort_section, sort_order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        self.table.setSortingEnabled(False)
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(self.rows))
        for row, (name, (value, layer, _important)) in enumerate(sorted(self.rows.items())):
            shown = overrides.get(name, value)
            source = "Job override" if name in overrides else layer
            group = group_label(group_for_variable(name)) or "Custom"
            for column, cell in enumerate((name, labels.get(name) or variable_label(name),
                                           shown, source, group)):
                self.table.setItem(row, column, QTableWidgetItem(cell))
        layers = sorted({layer for _value, layer, _important in self.rows.values()})
        current = self.source_filter.currentText()
        self.source_filter.blockSignals(True)
        self.source_filter.clear()
        self.source_filter.addItems(["All sources", "Job override", *layers])
        index = self.source_filter.findText(current)
        self.source_filter.setCurrentIndex(index if index >= 0 else 0)
        self.source_filter.blockSignals(False)
        self.table.setSortingEnabled(True)
        if sort_section >= 0:
            self.table.sortItems(sort_section, sort_order)
        self.table.setUpdatesEnabled(True)
        self.select_variable(self.current_var)
        self.filter_rows()
        self.inline.blockSignals(True)
        self.inline.setPlainText(job.css.extra_css or "")
        self.inline.blockSignals(False)
        self.inline_status.setText("Matches the saved job CSS")
        self.stylebot.sync(job)
        self.refresh_presets()

    def filter_rows(self):
        text = self.search.text().casefold()
        source = self.source_filter.currentText()
        group = self.group_filter.currentText()
        visible = 0
        for row in range(self.table.rowCount()):
            values = " ".join(self.table.item(row, col).text() for col in range(len(self.COLUMNS)))
            hidden = text not in values.casefold()
            if not hidden and source != "All sources":
                hidden = self.table.item(row, 3).text() != source
            if not hidden and group != "All groups":
                hidden = self.table.item(row, 4).text() != group
            self.table.setRowHidden(row, hidden)
            visible += not hidden
        if self.rows:
            self.count.setText(f"{len(self.rows)} variables · {visible} shown")

    def select_variable(self, name: str):
        self.current_var = name or ""
        if not self.current_var:
            self.selected_label.setText("Select a variable to edit its override")
            self.effective_label.clear()
            self.override_edit.clear()
            self.swatch.hide()
            self.slider_box.hide()
            return
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0) and self.table.item(row, 0).text() == self.current_var:
                self.table.blockSignals(True)
                self.table.selectRow(row)
                self.table.blockSignals(False)
                self.table.scrollToItem(self.table.item(row, 0))
                break
        self._populate_editor()

    def _selected(self):
        row = self.table.currentRow()
        if row < 0 or self.table.isRowHidden(row):
            return
        item = self.table.item(row, 0)
        name = item.text() if item else ""
        if name and name != self.current_var:
            self.current_var = name
            self._populate_editor()

    def _row_for(self, name: str) -> int:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == name:
                return row
        return -1

    def _populate_editor(self):
        if not self.current_var or self.job is None:
            return
        name = self.current_var
        override = str((self.job.css.variables or {}).get(name, ""))
        effective = self.rows.get(name, ("", "styles", False))[0]
        self.selected_label.setText(f"{name} · {variable_label(name)}")
        self.effective_label.setText(f"Effective value: {effective or '(unset)'}")
        self.override_edit.blockSignals(True)
        self.override_edit.setText(override)
        self.override_edit.setPlaceholderText(effective or "Empty = inherit")
        self.override_edit.blockSignals(False)
        current = override or effective
        color = parse_color(current)
        self.swatch.setVisible(bool(color))
        if color:
            self.swatch.setStyleSheet(
                f"background:{color.name()}; border:2px solid #8a8a8a; border-radius:3px;")
        field = variable_field(name)
        numeric = _number(current)
        if field is not None and field.kind == "slider" and numeric is not None:
            step = float(field.step or 0.01)
            self.slider_box.show()
            self._block_slider(True)
            self.value_slider.setMinimum(int(round(float(field.lo) / step)))
            self.value_slider.setMaximum(int(round(float(field.hi) / step)))
            self.value_slider.setValue(int(round(numeric / step)))
            self.value_spin.setRange(float(field.lo), float(field.hi))
            self.value_spin.setSingleStep(step)
            self.value_spin.setSuffix(_unit(current))
            self.value_spin.setValue(numeric)
            self._block_slider(False)
        else:
            self.slider_box.hide()
        self._sync_editor_tooltip()
        self._validate_editor()

    def _block_slider(self, blocked: bool):
        self.value_slider.blockSignals(blocked)
        self.value_spin.blockSignals(blocked)

    def _slider_to_edit(self, index: int):
        field = variable_field(self.current_var)
        if field is None:
            return
        step = float(field.step or 0.01)
        self._block_slider(True)
        value = round(index * step, 6)
        self.value_spin.setValue(value)
        self._block_slider(False)
        self.override_edit.setText(f"{value:g}{self.value_spin.suffix()}")

    def _spin_to_edit(self, value: float):
        field = variable_field(self.current_var)
        if field is None:
            return
        step = float(field.step or 0.01)
        self._block_slider(True)
        self.value_slider.setValue(int(round(float(value) / step)))
        self._block_slider(False)
        self.override_edit.setText(f"{float(value):g}{self.value_spin.suffix()}")

    def _pick_colour(self):
        current = parse_color(self.override_edit.text()) or parse_color(
            self.rows.get(self.current_var, ("", "", False))[0])
        color = QColorDialog.getColor(current or QColor("#000000"), self, self.current_var)
        if color.isValid():
            self.override_edit.setText(color.name(QColor.NameFormat.HexRgb))

    def _sync_editor_tooltip(self):
        if not self.current_var:
            return
        saved = str(self.session.saved("css.override:" + self.current_var, ""))
        current = self.override_edit.text().strip()
        if saved != current:
            text = format_saved_tooltip("Saved override:", saved or "(inherited)", True)
            self.override_edit.setToolTip(text)
            self.apply_button.setToolTip(text)
        else:
            self.override_edit.setToolTip("Empty = inherit the stylesheet value")
            self.apply_button.setToolTip("")

    def _validate_editor(self):
        if not hasattr(self, "validation"):
            return
        if not self.current_var:
            self.validation.clear()
            self.apply_button.setEnabled(True)
            return
        error = validate_variable_value(self.current_var, self.override_edit.text())
        self.validation.setText(error or "")
        self.apply_button.setEnabled(error is None)
        if error:
            self.override_edit.setProperty("invalid", True)
        else:
            self.override_edit.setProperty("invalid", False)

    def _key(self, name: str) -> str:
        return "css.var." + name.lstrip("-")

    def apply_override(self):
        if not self.current_var:
            return
        raw = self.override_edit.text().strip()
        error = validate_variable_value(self.current_var, raw)
        if error:
            self._validate_editor()
            self.status.setText(error)
            self.message.emit(error)
            return
        value = normalise_variable_value(self.current_var, raw)
        if value != raw:
            self.override_edit.blockSignals(True)
            self.override_edit.setText(value)
            self.override_edit.blockSignals(False)
        self.session.set("css.override:" + self.current_var, value)
        self.status.setText(f"Applied {self.current_var}: {value or 'inherit'}")
        self.field_changed.emit(self._key(self.current_var), value)

    def clear_override(self):
        if not self.current_var:
            return
        self.override_edit.clear()
        self.apply_override()

    def _apply_inline(self):
        text = self.inline.toPlainText()
        self.session.set("css.inline", text)
        self.status.setText("Applied inline CSS")
        self.inline_changed.emit(text)

