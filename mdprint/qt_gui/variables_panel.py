"""Live CSS variable inspector embedded in the Qt style sidebar."""
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import cssbuild, geometry
from ..styles import get_style
from .css_inspection import inspect_variables, variable_label


class VariablesPanel(QWidget):
    open_workspace = Signal()

    COLUMNS = ("Variable", "Setting", "Value", "Source")

    def __init__(self):
        super().__init__()
        self.rows = {}
        self._timer = QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self._reload_pending)
        self._pending_job = None
        self.search = QLineEdit(placeholderText="Find a CSS variable, value, setting, or source")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.filter_rows())
        self.source = QComboBox()
        self.source.setAccessibleName("Variable source filter")
        self.source.addItem("All sources")
        self.source.currentIndexChanged.connect(lambda _: self.filter_rows())
        self.count = QLabel()
        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSortingEnabled(True)
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Source"))
        filters.addWidget(self.source, 1)
        filters.addWidget(self.count)
        buttons = QHBoxLayout()
        for label, callback in (
                ("Open CSS workspace…", self.open_workspace.emit),
                ("Copy variable", self.copy_selected),
                ("Copy visible as CSS", self.copy_visible_css)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        buttons.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.search)
        layout.addLayout(filters)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)
        note = QLabel("Top-level :root declarations from the live stylesheet. "
                      "Edit overrides in the CSS workspace.")
        note.setWordWrap(True)
        layout.addWidget(note)

    def schedule(self, job):
        self._pending_job = job
        self._timer.start()

    def _reload_pending(self):
        if self._pending_job is not None:
            self.refresh(self._pending_job)

    def refresh(self, job):
        self._pending_job = None
        try:
            style = get_style(job.effective_style_id(), job.css.style_dir or None)
            geom = geometry.resolve(job, style)
            foundation, engine = cssbuild.stylesheet_parts(job, style, geom)
            infos = inspect_variables(foundation + engine, job)
        except (OSError, ValueError, KeyError) as error:
            infos = []
            self.count.setText(f"Variables unavailable · {error}")
        self.rows = {info.name: (info.value, info.source, info.important) for info in infos}
        header = self.table.horizontalHeader()
        sort_section, sort_order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        self.table.setSortingEnabled(False)
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(infos))
        for row, info in enumerate(infos):
            cells = (info.name, info.label or variable_label(info.name), info.value, info.source)
            for column, cell in enumerate(cells):
                self.table.setItem(row, column, QTableWidgetItem(str(cell)))
        layers = sorted({info.source for info in infos})
        current = self.source.currentText()
        self.source.blockSignals(True)
        self.source.clear()
        self.source.addItems(["All sources", *layers])
        index = self.source.findText(current)
        self.source.setCurrentIndex(index if index >= 0 else 0)
        self.source.blockSignals(False)
        self.table.setSortingEnabled(True)
        if sort_section >= 0:
            self.table.sortItems(sort_section, sort_order)
        self.table.setUpdatesEnabled(True)
        self.filter_rows()

    def filter_rows(self):
        text = self.search.text().casefold()
        source = self.source.currentText()
        visible = 0
        for row in range(self.table.rowCount()):
            values = " ".join(self.table.item(row, col).text() for col in range(len(self.COLUMNS)))
            hidden = text not in values.casefold()
            if not hidden and source != "All sources":
                hidden = self.table.item(row, 3).text() != source
            self.table.setRowHidden(row, hidden)
            visible += not hidden
        if self.rows:
            self.count.setText(f"{self.table.rowCount()} variables · {visible} shown")

    def _selected_row_text(self, column):
        row = self.table.currentRow()
        if row < 0 or self.table.isRowHidden(row):
            return ""
        item = self.table.item(row, column)
        return item.text() if item is not None else ""

    def copy_selected(self):
        name = self._selected_row_text(0)
        if name:
            QApplication.clipboard().setText(f"{name}: {self._selected_row_text(2)};")
            self.count.setText(f"Copied {name}")

    def copy_visible_css(self):
        lines = [":root {"]
        for row in range(self.table.rowCount()):
            if not self.table.isRowHidden(row):
                lines.append(f"  {self.table.item(row, 0).text()}: {self.table.item(row, 2).text()};")
        lines.append("}")
        QApplication.clipboard().setText("\n".join(lines))
        self.count.setText("Copied visible declarations as CSS")
