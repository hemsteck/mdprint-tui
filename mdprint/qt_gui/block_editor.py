"""Review one block's logical layout without modifying the Markdown or style."""
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

from ..block_layout import MODES, check_options, span_bounds
from ..measure import Settings
from ..table_layout import validate_columns
from ..units import PT_PER_MM


class BlockEditor(QDialog):
    selection_changed = Signal()

    def __init__(self, parent, job, geometry, blocks, *, key="", measured=""):
        super().__init__(parent)
        self.setWindowTitle("Block layout")
        self.resize(690, 480)
        self.job = job
        self.settings = Settings.from_job(job, geometry)
        self.updated_job = None
        self.loading = False
        self.pick = QComboBox()
        self.pick.setMinimumContentsLength(32)
        self.pick.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for index, block in enumerate(blocks):
            label = f"{index + 1} · {block.kind.title()} · {block.title}"
            self.pick.addItem(label, block)
            if block.key == key:
                self.pick.setCurrentIndex(index)
        self.measurement = QLabel(measured, wordWrap=True)
        self.measurement.setTextFormat(Qt.TextFormat.PlainText)
        self.measured_key = key
        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.form = QFormLayout()
        self.form.addRow("Block", self.pick)
        self.form.addRow(self.measurement)
        self.fields = {}
        for label, keys, maximum in (
                ("Figure width in mm", ("min_mm", "width_mm", "max_mm"), 3000),
                ("Span in columns", ("min_span", "span", "max_span"), 12),
                ("Type size in pt", ("min_pt", "size_pt", "max_pt"), 144)):
            line = QHBoxLayout()
            for name, field in zip(("Min", "Preferred", "Max"), keys):
                widget = QSpinBox() if "span" in field else QDoubleSpinBox()
                widget.setRange(0, maximum)
                widget.setSpecialValueText("Auto")
                widget.setAccessibleName(f"{label} · {name}")
                widget.valueChanged.connect(self.review)
                line.addWidget(QLabel(name))
                line.addWidget(widget)
                self.fields[field] = widget
            self.form.addRow(label, line)
            if field == "max_mm":
                self.figure_width = line
        for field, title in (("overflow", "Overflow"), ("notes", "Sidenotes"), ("panels", "Table panels"),
                             ("rows", "Table row breaks")):
            widget = QComboBox()
            widget.addItem("Inherit", "")
            for mode in MODES[field]:
                widget.addItem(mode.title(), mode)
            widget.currentIndexChanged.connect(self.review)
            self.fields[field] = widget
            self.form.addRow(title, widget)
        self.fields["panel_columns"] = QSpinBox(minimum=0, maximum=1000, specialValueText="Fit to width")
        self.fields["panel_columns"].valueChanged.connect(self.review)
        self.form.addRow("Data columns per panel", self.fields["panel_columns"])
        for field, title, hint in (("repeat", "Repeat columns", "1 or 1,2 or none"),
                                   ("decimal", "Decimal alignment", "auto, dot, comma, off or 2:dot,3:comma")):
            widget = QLineEdit(placeholderText=hint)
            widget.textChanged.connect(self.review)
            self.fields[field] = widget
            self.form.addRow(title, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.compare = buttons.addButton("Compare proofs", QDialogButtonBox.ButtonRole.ActionRole)
        self.apply = buttons.addButton("Apply to job", QDialogButtonBox.ButtonRole.AcceptRole)
        reset = buttons.addButton("Inherit", QDialogButtonBox.ButtonRole.ResetRole)
        reset.clicked.connect(lambda: self.load(reset=True))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(self.form)
        layout.addStretch()
        layout.addWidget(self.status)
        layout.addWidget(buttons)
        self.pick.currentIndexChanged.connect(self.load)
        self.load()

    @property
    def block_key(self):
        return self.pick.currentData().key

    def load(self, *_args, reset=False):
        self.loading = True
        block = self.pick.currentData()
        self.measurement.setVisible(block.key == self.measured_key)
        options = {} if reset else self.job.block_layouts.get(block.key, {})
        table = block.kind == "table"
        self.form.setRowVisible(self.figure_width, block.kind == "figure")
        for field, control in self.fields.items():
            value = options.get(field)
            if field in ("repeat", "decimal", "panels", "rows", "panel_columns"):
                self.form.setRowVisible(control, table)
            if field == "overflow":
                control.clear()
                control.addItem("Inherit", "")
                modes = ("shrink", "stop") if block.kind == "figure" else MODES["overflow"]
                for mode in modes:
                    control.addItem(mode.title(), mode)
            if field == "notes":
                self.form.setRowVisible(control, block.kind in ("paragraph", "list", "callout"))
            if isinstance(control, QComboBox):
                control.setCurrentIndex(max(0, control.findData(value or "")))
            elif isinstance(control, QLineEdit):
                if isinstance(value, list):
                    value = ",".join(map(str, value)) or "none"
                control.setText(value or "")
            else:
                control.setValue(value or 0)
        self.loading = False
        self.review()

    def review(self, *_args):
        if self.loading:
            return
        self.selection_changed.emit()
        self.compare.setEnabled(False)
        self.apply.setEnabled(False)
        self.updated_job = None
        block = self.pick.currentData()
        options = {}
        try:
            for field, control in self.fields.items():
                if isinstance(control, QComboBox):
                    value = control.currentData()
                elif isinstance(control, QLineEdit):
                    value = control.text().strip()
                else:
                    value = control.value()
                if value:
                    if field == "repeat":
                        value = [] if value == "none" else [int(i.strip()) for i in value.split(",")]
                    options[field] = value
            merged = {**block.source, **options}
            check_options(merged)
            minimum, maximum = span_bounds(merged, self.settings.columns)
            if block.kind == "table":
                validate_columns(merged, block.columns)
        except ValueError as error:
            self.status.setText(str(error))
            return
        overrides = self.job.block_layouts.copy()
        if options:
            overrides[block.key] = options
        else:
            overrides.pop(block.key, None)
        self.updated_job = replace(self.job, block_layouts=overrides)
        changed = overrides != self.job.block_layouts
        self.compare.setEnabled(changed)
        self.apply.setEnabled(changed)
        widths = [(span * self.settings.column_width + (span - 1) * self.settings.gap) / PT_PER_MM
                  for span in (minimum, maximum)]
        width = f"{widths[0]:.1f}" if minimum == maximum else f"{widths[0]:.1f}–{widths[1]:.1f}"
        source = " · Markdown " + str(block.source) if block.source else ""
        self.status.setText(f"Available width {width} mm{source}. Save the job to reuse this layout in the CLI.")
