"""Editable variable grid widget extracted from css_variables_view.py."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..style_registry import (
    CUSTOM_GROUP,
    GROUP_ORDER,
    group_label,
    role_for_variable,
)
from .css_inspection import (
    read_variables,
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
