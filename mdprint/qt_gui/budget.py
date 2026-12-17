"""Choose bounded layout trials against a physical sheet budget."""
from dataclasses import dataclass, replace

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QSpinBox

from .. import impose, pipeline
from ..geometry import resolve
from .work import style_for


@dataclass(frozen=True)
class Budget:
    sheets: int
    type_min: float
    type_max: float
    gap_min: float
    gap_max: float


class BudgetDialog(QDialog):
    def __init__(self, parent, job):
        super().__init__(parent)
        self.setWindowTitle("Compare layouts against a sheet budget")
        form = QFormLayout(self)
        self.sheets = QSpinBox(minimum=1, maximum=100000, value=8)
        body = job.content.body_size_pt or 7.5
        gap = job.content.para_gap_mm if job.content.para_gap_mm is not None else 0.8
        self.type_min = QDoubleSpinBox(minimum=2, maximum=24, value=body, suffix=" pt")
        self.type_max = QDoubleSpinBox(minimum=2, maximum=24, value=body, suffix=" pt")
        self.gap_min = QDoubleSpinBox(minimum=0, maximum=5, value=gap, suffix=" mm")
        self.gap_max = QDoubleSpinBox(minimum=0, maximum=5, value=gap, suffix=" mm")
        self.type_min.valueChanged.connect(self.type_max.setMinimum)
        self.gap_min.valueChanged.connect(self.gap_max.setMinimum)
        self.type_max.setMinimum(body)
        self.gap_max.setMinimum(gap)
        for label, control in (
                ("Physical sheets", self.sheets), ("Smallest body type", self.type_min),
                ("Largest body type", self.type_max), ("Smallest paragraph gap", self.gap_min),
                ("Largest paragraph gap", self.gap_max)):
            form.addRow(label, control)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def limits(self):
        return Budget(*(control.value() for control in
                        (self.sheets, self.type_min, self.type_max, self.gap_min, self.gap_max)))


def compare(request, budget):
    """Try both ends of the requested type and rhythm range in nearby columns."""
    job = request.job
    style = style_for(job)
    current = resolve(job, style).content_columns
    sizes = dict.fromkeys(((budget.type_min, budget.gap_min), (budget.type_max, budget.gap_max)))
    options = []
    for columns in sorted({3, 4, 5, current}):
        for body, gap in sizes:
            trial = replace(job, content=replace(job.content, columns=columns, body_size_pt=body, para_gap_mm=gap))
            geom = resolve(trial, style)
            if geom.content_columns != columns:
                continue
            pages, _ = pipeline.count_logical_pages(trial, request.source, style=style, max_chars=0)
            pages += int(bool(trial.sheet.cover_page))
            sheets = impose.build_plan(pages, geom, trial).sheet_count
            options.append((sheets, pages, columns, body, gap))
    return budget.sheets, sorted(options, key=lambda row: (max(0, row[0] - budget.sheets), -row[3], row[0]))
