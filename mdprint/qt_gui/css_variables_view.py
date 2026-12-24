"""Reusable effective-variable and role views for the CSS workspace.

Both views are registry-driven: semantic groups and role names come from
``mdprint.style_registry`` and effective values from ``VariableInfo`` rows.  The
source table keeps its historical attributes (``effective``, ``search``, ...) so
existing callers and tests continue to work unchanged.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import colour, tokens
from ..style_registry import (
    CUSTOM_GROUP,
    GROUP_ORDER,
    group_label,
    role_for_variable,
)
from .css_inspection import (
    normalise_variable_value,
    read_variables,
    validate_variable_value,
    variable_label,
)


def _variable_group(name: str) -> str:
    from ..style_registry import group_for_variable

    return group_for_variable(name) or CUSTOM_GROUP.key


class VariableGrid(QWidget):
    """Editable key/value grid for content or CSS overrides.

    ``group_by`` can show semantic or role group headers inside the same table;
    the headers are collapsible (click to fold) and never hide unrelated values
    unless folded by the user.
    """

    def __init__(self, values):
        super().__init__()
        self._entries: list[tuple[str, str]] = [(str(key), str(value))
                                                for key, value in values.items()]
        self._collapsed: set[str] = set()
        self._building = False
        self.group_by = QComboBox()
        self.group_by.setAccessibleName("Group variables by")
        for label, key in (("Flat", "flat"), ("Group", "group"), ("Role", "role")):
            self.group_by.addItem(label, key)
        self.group_by.currentIndexChanged.connect(lambda _: self.rebuild())
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Variable", "Value"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.cellClicked.connect(self._header_clicked)
        self.table.itemChanged.connect(self._item_changed)
        add = QPushButton("Add variable")
        add.clicked.connect(lambda: self.add(edit=True))
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_selected)
        actions = QHBoxLayout()
        actions.addWidget(add)
        actions.addWidget(remove)
        actions.addStretch()
        header = QHBoxLayout()
        header.addWidget(QLabel("Group by"))
        header.addWidget(self.group_by, 1)
        header.addStretch()
        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self.table)
        layout.addLayout(actions)
        self.rebuild()

    def group_mode(self) -> str:
        return str(self.group_by.currentData() or "flat")

    def _group_for(self, name: str) -> tuple[str, str]:
        """(group key, human label) for the current grouping mode."""
        normalized = name if str(name).startswith("--") else f"--mdp-{name}"
        if self.group_mode() == "role":
            role = role_for_variable(normalized) or CUSTOM_GROUP.label
            return role, role
        group = _variable_group(normalized)
        return group, group_label(group)

    def rebuild(self, *, select: str = "", edit: bool = False) -> None:
        self._building = True
        self.table.blockSignals(True)
        self.table.clearSpans()
        self.table.setRowCount(0)
        mode = self.group_mode()
        rows = [(name, value) for name, value in self._entries if name.strip() or value.strip()]
        if mode == "flat":
            for index, (name, value) in enumerate(rows):
                row = self.table.rowCount()
                self.table.insertRow(row)
                key_item = QTableWidgetItem(name)
                key_item.setData(Qt.ItemDataRole.UserRole, ("entry", index))
                value_item = QTableWidgetItem(value)
                self.table.setItem(row, 0, key_item)
                self.table.setItem(row, 1, value_item)
        else:
            buckets: dict[str, list[tuple[int, str, str]]] = {}
            labels: dict[str, str] = {}
            for index, (name, value) in enumerate(rows):
                key, label = self._group_for(name)
                buckets.setdefault(key, []).append((index, name, value))
                labels[key] = label
            order = list(GROUP_ORDER) + ([CUSTOM_GROUP.key] if CUSTOM_GROUP.key in buckets else [])
            order = [key for key in order if key in buckets]
            order += [key for key in buckets if key not in order]
            if mode == "role":
                order = sorted(buckets, key=lambda key: (key == CUSTOM_GROUP.label, rows[buckets[key][0][0]][0].casefold()))
            for key in order:
                entries = buckets[key]
                header_row = self.table.rowCount()
                self.table.insertRow(header_row)
                collapsed = key in self._collapsed
                marker = "▸" if collapsed else "▾"
                header_item = QTableWidgetItem(f"{marker} {labels[key]} ({len(entries)})")
                header_item.setData(Qt.ItemDataRole.UserRole, ("header", key))
                header_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.table.setItem(header_row, 0, header_item)
                self.table.setItem(header_row, 1, QTableWidgetItem(""))
                self.table.setSpan(header_row, 0, 1, 2)
                for index, name, value in entries:
                    row = self.table.rowCount()
                    self.table.insertRow(row)
                    key_item = QTableWidgetItem(name)
                    key_item.setData(Qt.ItemDataRole.UserRole, ("entry", index))
                    self.table.setItem(row, 0, key_item)
                    self.table.setItem(row, 1, QTableWidgetItem(value))
                    if collapsed:
                        self.table.setRowHidden(row, True)
        self.table.blockSignals(False)
        self._building = False
        if select:
            self._select(select, edit=edit)

    def _select(self, name: str, *, edit: bool = False) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == name and not self.table.isRowHidden(row):
                self.table.setCurrentCell(row, 1 if edit else 0)
                if edit:
                    self.table.editItem(self.table.item(row, 1))
                return

    def _header_clicked(self, row: int, _column: int) -> None:
        item = self.table.item(row, 0)
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, tuple) and data and data[0] == "header":
            key = data[1]
            if key in self._collapsed:
                self._collapsed.remove(key)
            else:
                self._collapsed.add(key)
            self.rebuild()

    def _item_changed(self, item: QTableWidgetItem) -> None:
        if self._building:
            return
        self._collect()
        self.rebuild()

    def _collect(self) -> None:
        """Read current table rows into the entry list (header rows skipped).

        Reading rows directly (rather than trusting stored indices) keeps the grid
        in sync when callers edit or remove rows through the public ``table``.
        """
        entries: list[tuple[str, str]] = []
        for row in range(self.table.rowCount()):
            first = self.table.item(row, 0)
            if first is None:
                continue
            data = first.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and len(data) == 2 and data[0] == "header":
                continue
            second = self.table.item(row, 1)
            value = second.text() if second is not None else ""
            entries.append((first.text(), value))
        self._entries = entries

    def add(self, name="", value="", *, edit=False):
        self._collect()
        self._entries.append((str(name), str(value)))
        self.rebuild(select=str(name) if edit else "", edit=edit)

    def values(self):
        self._collect()
        rows = ((table_name, value) for table_name, value in self._entries)
        return read_variables(rows)

    def set_values(self, values) -> None:
        """Replace the grid rows from a mapping (used after applying a doctor fix)."""
        self._entries = [(str(key), str(value)) for key, value in dict(values or {}).items()]
        self._collapsed.clear()
        self.rebuild()

    def remove_selected(self):
        self._collect()
        data = set()
        for item in self.table.selectedItems():
            first = self.table.item(item.row(), 0)
            if first is None:
                continue
            marker = first.data(Qt.ItemDataRole.UserRole)
            if not (isinstance(marker, tuple) and len(marker) == 2 and marker[0] == "entry"):
                continue
            index = int(marker[1])
            if 0 <= index < len(self._entries):
                data.add(index)
        if data:
            for index in sorted(data, reverse=True):
                del self._entries[index]
        self.rebuild()


class _RoleFieldControl(QWidget):
    """Typed editor for one role row, emitting ``var, value`` on commit."""

    committed = Signal(str, str)

    def __init__(self, field, variable: str, value: str = "", parent=None):
        super().__init__(parent)
        self.field = field
        self.variable = variable
        self._initial = str(value or "")
        self.line_edit: QLineEdit | None = None
        self.combo: QComboBox | None = None
        self.swatch: QPushButton | None = None
        self.error = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label = field.style_role or field.label or field.key
        if field.kind in ("enum", "bool"):
            self.combo = QComboBox()
            choices = list(field.choices) if field.choices else []
            if field.kind == "bool":
                choices = ["true", "false"]
            for choice in choices:
                self.combo.addItem(str(choice))
            current = str(value or "")
            if current and current not in choices:
                self.combo.addItem(current)
            index = self.combo.findText(current)
            if index >= 0:
                self.combo.setCurrentIndex(index)
            self.combo.setAccessibleName(f"{label} value")
            self.combo.activated.connect(lambda _: self._commit())
            layout.addWidget(self.combo, 1)
        else:
            self.line_edit = QLineEdit(str(value or ""))
            self.line_edit.setAccessibleName(f"{label} value")
            self.line_edit.setToolTip(f"{field.label} ({','.join(field.variables)})")
            self.line_edit.editingFinished.connect(self._commit)
            layout.addWidget(self.line_edit, 1)
            if field.kind == "color":
                self.swatch = QPushButton()
                self.swatch.setFixedWidth(22)
                self.swatch.setAccessibleName(f"{label} colour swatch")
                self.swatch.clicked.connect(self._choose_colour)
                layout.addWidget(self.swatch)
                self._update_swatch(str(value or ""))
        layout.addStretch()

    def _update_swatch(self, value: str) -> None:
        if self.swatch is None:
            return
        normalized = colour.normalise_colour(value) or (value if value.startswith("#") else "")
        if normalized:
            self.swatch.setStyleSheet(
                f"background: {normalized}; border: 1px solid #888; border-radius: 2px;")
        else:
            self.swatch.setStyleSheet("")

    def _choose_colour(self) -> None:
        if self.line_edit is None:
            return
        start = QColor(self.line_edit.text())
        chosen = QColorDialog.getColor(start, self, f"Choose {self.field.style_role or self.field.label}")
        if chosen.isValid():
            self.line_edit.setText(chosen.name())
            self._commit()

    def _commit(self) -> None:
        if self.combo is not None:
            value = self.combo.currentText()
            if value == self._initial:
                return
            self.error = validate_variable_value(self.variable, value) or ""
            if self.error:
                self.combo.setToolTip(self.error)
                return
            self.combo.setToolTip("")
            self._initial = value
            self.committed.emit(self.variable, value)
            return
        if self.line_edit is None:
            return
        raw = self.line_edit.text().strip()
        if raw == self._initial:
            self.line_edit.setStyleSheet("")
            return
        error = validate_variable_value(self.variable, raw) or ""
        self.error = error
        if error:
            self.line_edit.setStyleSheet("border: 1px solid #c62828;")
            self.line_edit.setToolTip(error)
            return
        self.line_edit.setStyleSheet("")
        self.line_edit.setToolTip(f"{self.field.label} ({','.join(self.field.variables)})")
        if not raw:
            return
        normalized = normalise_variable_value(self.variable, raw)
        if normalized != raw:
            self.line_edit.setText(normalized)
        if self.field.kind == "color":
            self._update_swatch(normalized)
        self._initial = normalized
        self.committed.emit(self.variable, normalized)


class EffectiveVariablesView(QWidget):
    """Searchable effective-variable inspector with source filtering and copy/override actions."""

    override_requested = Signal(str, str)
    remove_requested = Signal(str)
    trace_requested = Signal(str)
    group_preset_requested = Signal(str)
    COLUMNS = ("Variable", "Setting", "Value", "Source")
    ROLE_COLUMNS = ("Role", "Value", "Source", "Also sets")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: dict[str, tuple[str, str, bool]] = {}
        self.labels: dict[str, str] = {}
        self.meta: dict[str, object] = {}
        self.role_controls: dict[str, _RoleFieldControl] = {}
        self._roles_dirty = True
        self.search = QLineEdit(placeholderText="Find a CSS variable, value, setting, or source")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.filter_rows())
        self.source_filter = QComboBox()
        self.source_filter.setAccessibleName("Variable source filter")
        self.source_filter.addItem("All sources")
        self.source_filter.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.group_by = QComboBox()
        self.group_by.setAccessibleName("Group variables by")
        self.group_by.addItem("Source", "source")
        self.group_by.addItem("Group", "group")
        self.group_by.addItem("Role", "role")
        self.group_by.currentIndexChanged.connect(lambda _: self._set_view())
        self.count = QLabel()
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Source"))
        filters.addWidget(self.source_filter, 1)
        filters.addWidget(QLabel("Group by"))
        filter_group = self.group_by
        filters.addWidget(filter_group, 1)
        filters.addWidget(self.count)
        self.effective = QTableWidget(0, len(self.COLUMNS))
        self.effective.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.effective.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.effective.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.effective.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.effective.setSortingEnabled(True)
        self.effective.cellDoubleClicked.connect(lambda *_: self._emit_edit())
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(list(self.COLUMNS))
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tree.setAccessibleName("Variables grouped by style group")
        self.role_table = QTableWidget(0, len(self.ROLE_COLUMNS))
        self.role_table.setHorizontalHeaderLabels(list(self.ROLE_COLUMNS))
        self.role_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.role_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.role_table.setAccessibleName("Style roles")
        self.stack = QStackedWidget()
        self.stack.addWidget(self.effective)
        self.stack.addWidget(self.tree)
        self.stack.addWidget(self.role_table)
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
        self.group_chips = QHBoxLayout()
        self.group_chips.setContentsMargins(0, 0, 0, 0)
        for key, label in (("ink", "Ink & paper"), ("type", "Type"), ("rhythm", "Rhythm"),
                           ("tables", "Tables"), ("code", "Code")):
            chip = QPushButton(label)
            chip.setAccessibleName(f"Variable group {label}")
            chip.setToolTip(f"Group preset for {label}")
            chip.clicked.connect(lambda _checked=False, scope=key: self._group_chip(scope))
            self.group_chips.addWidget(chip)
        self.group_chips.addStretch()
        layout.addLayout(self.group_chips)
        layout.addWidget(self.stack, 1)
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

    def current_group_by(self) -> str:
        return str(self.group_by.currentData() or "source")

    def _group_chip(self, scope: str) -> None:
        self.group_by.setCurrentIndex(self.group_by.findData("group"))
        self.group_preset_requested.emit(str(scope))

    def _set_view(self):
        mode = self.current_group_by()
        if mode == "group":
            self.stack.setCurrentWidget(self.tree)
            self._populate_tree()
        elif mode == "role":
            self.stack.setCurrentWidget(self.role_table)
            self._populate_roles()
        else:
            self.stack.setCurrentWidget(self.effective)
        self.filter_rows()

    def populate(self, infos, *, selected: str = "") -> None:
        self.rows = {info.name: (info.value, info.source, info.important) for info in infos}
        self.labels = {info.name: info.label for info in infos}
        self.meta = {info.name: info for info in infos}
        self._roles_dirty = True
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
        mode = self.current_group_by()
        if mode == "group":
            self._populate_tree()
        elif mode == "role":
            self._populate_roles()
        self.filter_rows(self.search.text())

    def _populate_tree(self) -> None:
        self.tree.clear()
        buckets: dict[str, list[str]] = {}
        for name in sorted(self.rows):
            buckets.setdefault(_variable_group(name), []).append(name)
        ordered = [group for group in GROUP_ORDER if group in buckets]
        if CUSTOM_GROUP.key in buckets:
            ordered.append(CUSTOM_GROUP.key)
        for group in ordered:
            names = buckets[group]
            parent = QTreeWidgetItem([f"{group_label(group)} ({len(names)})", "", "", ""])
            parent.setFirstColumnSpanned(True)
            parent.setData(0, Qt.ItemDataRole.UserRole, ("header", group))
            for name in names:
                value, layer, _important = self.rows[name]
                label = self.labels.get(name) or variable_label(name)
                child = QTreeWidgetItem([name, label, value, layer])
                child.setData(0, Qt.ItemDataRole.UserRole, ("row", name))
                parent.addChild(child)
            self.tree.addTopLevelItem(parent)
            parent.setExpanded(True)

    def _populate_roles(self) -> None:
        self.role_table.setUpdatesEnabled(False)
        self.role_table.setRowCount(0)
        self.role_controls = {}
        for token in tokens.REGISTRY.role_rows():
            variables = token.variables
            if not variables:
                continue
            primary = variables[0]
            info = self.meta.get(primary)
            value = str(getattr(info, "value", "") or "")
            source = str(getattr(info, "source", "") or "")
            row = self.role_table.rowCount()
            self.role_table.insertRow(row)
            role_item = QTableWidgetItem(token.style_role or token.label)
            role_item.setToolTip(f"{token.label} · {token.key} · {token.style_group_label}")
            role_item.setData(Qt.ItemDataRole.UserRole, ("role", token.key))
            self.role_table.setItem(row, 0, role_item)
            control = _RoleFieldControl(token, primary, value)
            control.committed.connect(self.override_requested.emit)
            self.role_controls[token.key] = control
            self.role_table.setCellWidget(row, 1, control)
            self.role_table.setItem(row, 2, QTableWidgetItem(source))
            chips = QWidget()
            chip_layout = QHBoxLayout(chips)
            chip_layout.setContentsMargins(2, 0, 2, 0)
            chip_layout.setSpacing(3)
            for name in variables:
                chip = QLabel(name)
                chip.setAccessibleName(f"Also sets {name}")
                chip.setToolTip(f"{token.style_role} also sets {name}")
                chip.setStyleSheet(
                    "QLabel { border: 1px solid palette(mid); border-radius: 3px; padding: 0 4px; }")
                chip_layout.addWidget(chip)
            chip_layout.addStretch()
            self.role_table.setCellWidget(row, 3, chips)
        self._roles_dirty = False
        self.role_table.setUpdatesEnabled(True)
        self._filter_roles()

    def filter_rows(self, text=None):
        text = self.search.text() if text is None else text
        source = self.source_filter.currentText()
        needle = text.casefold()
        visible = 0
        for row in range(self.effective.rowCount()):
            values = " ".join(self.effective.item(row, col).text() for col in range(len(self.COLUMNS)))
            hidden = needle not in values.casefold()
            if not hidden and source != "All sources":
                hidden = self.effective.item(row, 3).text() != source
            self.effective.setRowHidden(row, hidden)
            visible += not hidden
        self._filter_tree(needle, source)
        self._filter_roles(needle, source)
        if self.rows:
            mode = self.current_group_by()
            if mode == "source":
                self.count.setText(f"{self.effective.rowCount()} variables · {visible} shown")
            elif mode == "group":
                shown = sum(1 for row in range(self.tree.topLevelItemCount())
                            if not self.tree.topLevelItem(row).isHidden())
                self.count.setText(f"{len(self.rows)} variables · {shown} groups shown")
            else:
                shown = sum(1 for row in range(self.role_table.rowCount())
                            if not self.role_table.isRowHidden(row))
                self.count.setText(f"{self.role_table.rowCount()} roles · {shown} shown")

    def _filter_tree(self, needle: str, source: str) -> None:
        for top in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(top)
            any_visible = False
            for index in range(parent.childCount()):
                child = parent.child(index)
                values = " ".join(child.text(col) for col in range(len(self.COLUMNS)))
                hidden = needle not in values.casefold()
                if not hidden and source != "All sources":
                    hidden = child.text(3) != source
                child.setHidden(hidden)
                any_visible = any_visible or not hidden
            parent.setHidden(not any_visible)

    def _filter_roles(self, needle: str = "", source: str = "") -> None:
        if not self.role_table.rowCount():
            return
        needle = (needle if needle is not None else self.search.text()).casefold()
        source = source if source is not None else self.source_filter.currentText()
        for row in range(self.role_table.rowCount()):
            role_item = self.role_table.item(row, 0)
            if role_item is None:
                continue
            marker = role_item.data(Qt.ItemDataRole.UserRole)
            key = marker[1] if isinstance(marker, tuple) and len(marker) == 2 else ""
            token = tokens.REGISTRY.get(key) if key else None
            values = " ".join((role_item.text(), self.role_table.item(row, 2).text()
                               if self.role_table.item(row, 2) is not None else "",
                               token.label if token else "", token.key if token else "",
                               " ".join(token.variables) if token else ""))
            control = self.role_controls.get(key)
            if control is not None and control.line_edit is not None:
                values += " " + control.line_edit.text()
            hidden = needle not in values.casefold()
            if not hidden and source != "All sources":
                hidden = role_item.toolTip().find(source) < 0 and (
                    self.role_table.item(row, 2) is None
                    or self.role_table.item(row, 2).text() != source)
            self.role_table.setRowHidden(row, hidden)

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
