"""Qt view for the Qt-free style doctor (Idea 7)."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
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

from .. import css_doctor
from ..style_registry import group_label


class CssDiagnosticsPanel(QWidget):
    """Read-only findings table with severity/group filters and fix actions."""

    recheck_requested = Signal()
    fix_requested = Signal(object)
    COLUMNS = ("Severity", "Code", "Group", "Layer", "Line", "Message", "Fix")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.report: css_doctor.Report | None = None
        self.findings: list[css_doctor.Finding] = []
        self._context = None
        self.severity_filter = QComboBox()
        self.severity_filter.setAccessibleName("Filter findings by severity")
        self.severity_filter.addItem("All severities", "")
        for severity in ("error", "warning", "info"):
            self.severity_filter.addItem(severity, severity)
        self.severity_filter.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.group_filter = QComboBox()
        self.group_filter.setAccessibleName("Filter findings by style group")
        self.group_filter.addItem("All groups", "")
        self.group_filter.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.count = QLabel()
        self.recheck_button = QPushButton("Re-check")
        self.recheck_button.setAccessibleName("Re-check style diagnostics")
        self.recheck_button.clicked.connect(self.recheck)
        self.fix_button = QPushButton("Apply fix")
        self.fix_button.setAccessibleName("Apply selected style fix")
        self.fix_button.clicked.connect(self.apply_selected_fix)
        self.fix_button.setEnabled(False)
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Severity"))
        filters.addWidget(self.severity_filter, 1)
        filters.addWidget(QLabel("Group"))
        filters.addWidget(self.group_filter, 1)
        filters.addWidget(self.count)
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAccessibleName("Style diagnostics findings")
        self.table.itemSelectionChanged.connect(self._sync_fix_button)
        actions = QHBoxLayout()
        actions.addWidget(self.recheck_button)
        actions.addWidget(self.fix_button)
        actions.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(actions)

    def refresh(self, job, style, geom, *, html: str | None = None) -> None:
        """Run the core doctor against *job* and display its findings."""
        self._context = (job, style, geom, html)
        try:
            report = css_doctor.doctor(job, style=style, geom=geom, html=html)
        except (KeyError, OSError, ValueError, TypeError) as error:
            self.findings = []
            self.report = None
            self.table.setRowCount(0)
            self.count.setText(f"Doctor unavailable · {error}")
            self.fix_button.setEnabled(False)
            return
        self.set_report(report)

    def set_report(self, report: css_doctor.Report) -> None:
        self.report = report
        self.findings = list(report.findings)
        current_group = self.group_filter.currentData()
        groups = sorted({item.group for item in self.findings if item.group})
        self.group_filter.blockSignals(True)
        self.group_filter.clear()
        self.group_filter.addItem("All groups", "")
        for key in groups:
            self.group_filter.addItem(group_label(key) or key, key)
        index = self.group_filter.findData(current_group)
        self.group_filter.setCurrentIndex(index if index >= 0 else 0)
        self.group_filter.blockSignals(False)
        self.table.setRowCount(len(self.findings))
        for row, item in enumerate(self.findings):
            fix_text = (item.fix.get("label") or item.fix.get("action", "")) if item.fix else ""
            values = (item.severity, item.code, group_label(item.group) or item.group or "General",
                      item.layer, str(item.line), item.message, fix_text)
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item.code)
                self.table.setItem(row, column, cell)
        self.filter_rows()

    def filter_rows(self) -> None:
        severity = str(self.severity_filter.currentData() or "")
        group = str(self.group_filter.currentData() or "")
        visible = 0
        for row, item in enumerate(self.findings):
            hidden = bool(severity and item.severity != severity)
            if not hidden and group:
                hidden = item.group != group
            self.table.setRowHidden(row, hidden)
            visible += not hidden
        total = len(self.findings)
        self.count.setText(f"{total} finding(s) · {visible} shown")
        self._sync_fix_button()

    def selected_finding(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.findings) or self.table.isRowHidden(row):
            return None
        return self.findings[row]

    def _sync_fix_button(self) -> None:
        item = self.selected_finding()
        self.fix_button.setEnabled(bool(item and item.fix))

    def recheck(self) -> None:
        if self._context is not None:
            job, style, geom, html = self._context
            self.refresh(job, style, geom, html=html)
        self.recheck_requested.emit()

    def apply_selected_fix(self) -> None:
        item = self.selected_finding()
        if item is None or not item.fix:
            return
        self.fix_requested.emit(dict(item.fix))
