"""Item 136: batch sheet-nesting optimizer panel."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import nesting


class BatchNestingPanel(QWidget):
    """Item 136: batch sheet-nesting optimizer UI."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.report = None
        self.setObjectName("batchNestingPanel")
        self.setAccessibleName("Batch sheet-nesting optimizer")
        root = QVBoxLayout(self)
        root.addWidget(QLabel("Jobs (one per line: name, pages, width_mm, height_mm)"))
        self.jobs_edit = QPlainTextEdit(
            "Booklet, 6, 148, 210\nFlyer, 4, 105, 148\nCards, 8, 85, 55"
        )
        self.jobs_edit.setAccessibleName("Jobs to nest on shared sheets")
        root.addWidget(self.jobs_edit)
        row = QHBoxLayout()
        self.sheet_w = QSpinBox()
        self.sheet_w.setRange(50, 2000)
        self.sheet_w.setValue(320)
        self.sheet_w.setAccessibleName("Sheet width mm")
        self.sheet_h = QSpinBox()
        self.sheet_h.setRange(50, 2000)
        self.sheet_h.setValue(450)
        self.sheet_h.setAccessibleName("Sheet height mm")
        self.margin = QSpinBox()
        self.margin.setRange(0, 100)
        self.margin.setValue(8)
        self.margin.setAccessibleName("Sheet margin mm")
        self.gutter = QSpinBox()
        self.gutter.setRange(0, 50)
        self.gutter.setValue(4)
        self.gutter.setAccessibleName("Gutter mm")
        self.bleed = QSpinBox()
        self.bleed.setRange(0, 20)
        self.bleed.setValue(3)
        self.bleed.setAccessibleName("Bleed mm")
        self.cost = QSpinBox()
        self.cost.setRange(0, 1000)
        self.cost.setValue(1)
        self.cost.setAccessibleName("Cost per sheet cents")
        self.duplex = QCheckBox("Duplex")
        self.duplex.setChecked(True)
        self.duplex.setAccessibleName("Duplex sides")
        for label, widget in (
            ("W", self.sheet_w),
            ("H", self.sheet_h),
            ("Margin", self.margin),
            ("Gutter", self.gutter),
            ("Bleed", self.bleed),
            ("Cost", self.cost),
        ):
            row.addWidget(QLabel(label))
            row.addWidget(widget)
        row.addWidget(self.duplex)
        root.addLayout(row)
        self.optimize_button = QPushButton("Optimize nesting")
        self.optimize_button.setAccessibleName("Optimize batch sheet nesting")
        self.optimize_button.clicked.connect(self.optimize)
        root.addWidget(self.optimize_button)
        self.result_view = QTextBrowser()
        self.result_view.setAccessibleName("Nesting before/after report")
        root.addWidget(self.result_view, 1)
        self.status = QLabel("Enter short jobs and optimize shared sheets.")
        root.addWidget(self.status)

    def parse_jobs(self):
        jobs = []
        for raw in self.jobs_edit.toPlainText().splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) < 4:
                raise ValueError(f"Expected name, pages, width_mm, height_mm: {line}")
            jobs.append(
                {
                    "job": parts[0],
                    "pages": int(parts[1]),
                    "width_mm": float(parts[2]),
                    "height_mm": float(parts[3]),
                }
            )
        return jobs

    def optimize(self):
        try:
            jobs = self.parse_jobs()
            if not jobs:
                self.status.setText("Enter at least one job.")
                return None
            report = nesting.nest_batch(
                jobs,
                sheet_width_mm=self.sheet_w.value(),
                sheet_height_mm=self.sheet_h.value(),
                margin_mm=self.margin.value(),
                gutter_mm=self.gutter.value(),
                bleed_mm=self.bleed.value(),
                duplex=self.duplex.isChecked(),
                cost_per_sheet=self.cost.value(),
            )
        except (ValueError, TypeError) as error:
            self.status.setText(f"Nesting error: {error}")
            return None
        self.report = report
        lines = [nesting.nesting_summary(report), ""]
        for sheet in report.sheets:
            lines.append(f"Sheet {sheet.index + 1}:")
            for side in sheet.sides:
                lines.append(
                    f"  {side.side}: "
                    + ", ".join(
                        f"{p.job}#{p.page} [{p.width_mm:.1f}×{p.height_mm:.1f} @ {p.x_mm:.1f},{p.y_mm:.1f}{' rot' if p.rotated else ''}]"
                        for p in side.placements
                    )
                )
        self.result_view.setPlainText("\n".join(lines))
        self.status.setText(nesting.nesting_summary(report))
        if hasattr(self.host, "_report"):
            self.host._report("Batch nesting · " + nesting.nesting_summary(report))
        return report


__all__ = ["BatchNestingPanel"]
