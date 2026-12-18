"""Jump from a proof finding to the affected face or setting."""
from collections import defaultdict, deque
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import planinfo, preflight, printout
from ..source_map import TableCell


@dataclass(frozen=True)
class Finding:
    level: str
    text: str
    face: int | None = None
    field: str = "mode"
    region: tuple[float, float, float, float] | None = None
    table_cell: TableCell | None = None


def findings(job, geometry, result):
    rows = []
    report = result.proof_report if result else None
    if report:
        if report.error:
            rows.append(Finding("Review", f"Could not inspect the PDF. {report.error}"))
        for side, message in printout.oversized_faces(report.media_mm, job.sheet.paper):
            rows.append(Finding("Stock", message, side - 1))
        for face in report.missing:
            rows.append(Finding("Font", preflight.font_line(face),
                                face.pages[0] - 1 if face.pages else None, "content.body_font"))
        for image in report.soft:
            rows.append(Finding("Image", preflight.image_line(image), image.page - 1,
                                region=image.region))
        for note in result.font_notes:
            if note.startswith("headings"):
                field = "content.heading_font"
            elif note.startswith("code"):
                field = "content.mono_font"
            else:
                field = "content.body_font"
            rows.append(Finding("Font", note, field=field))
    if geometry:
        rows.extend(Finding("Layout", note) for note in geometry.notes)
        rows.extend(Finding("Bleed", note, 0 if result else None, "sheet.bleed_mm")
                    for note in planinfo.bleed_notes(job, geometry))
    if result and result.plan:
        rows.extend(Finding("Layout", note) for note in result.plan.notes)
    if result:
        locations = defaultdict(deque)
        for issue in result.table_findings:
            locations[issue.message()].append(issue.cell)
        for page, message in result.content_findings:
            cell = locations[message].popleft() if locations[message] else None
            rows.append(Finding("Table" if cell else "Content", message, page, table_cell=cell))
    return list(dict.fromkeys(rows))


class PreflightPanel(QWidget):
    def __init__(self, open_finding, focus_field, open_source):
        super().__init__()
        self.open_finding = open_finding
        self.focus_field = focus_field
        self.open_source = open_source
        self.status = QLabel("Build & preview to inspect the print PDF.", wordWrap=True)
        self.items = QListWidget(wordWrap=True)
        self.items.setAccessibleName("Preflight issues")
        self.items.itemClicked.connect(self._activate)
        self.items.itemActivated.connect(self._activate)
        self.items.currentItemChanged.connect(self._selection_changed)
        self.source_button = QPushButton("Open source row…", enabled=False)
        self.source_button.clicked.connect(self._activate_source)
        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.items, 1)
        layout.addWidget(self.source_button)

    def show_findings(self, job=None, geometry=None, result=None, error="", field="mode"):
        rows = [Finding("Layout", error, field=field)] if error else findings(job, geometry, result)
        self.items.clear()
        for finding in rows:
            item = QListWidgetItem(f"{finding.level} · {finding.text}")
            item.setData(Qt.ItemDataRole.UserRole, finding)
            self.items.addItem(item)
        self.status.setText("Select an issue to review its PDF face, source, or setting." if rows else
                            "No preflight issues found." if result and result.proof_report else
                            "Build & preview to inspect the print PDF.")
        return len(rows)

    def _activate(self, item):
        finding = item.data(Qt.ItemDataRole.UserRole)
        if finding.face is not None:
            self.open_finding(finding)
        elif finding.table_cell is not None:
            self.open_source(finding.table_cell)
        else:
            self.focus_field(finding.field)

    def _selection_changed(self, current, _previous):
        self.source_button.setEnabled(bool(current and current.data(Qt.ItemDataRole.UserRole).table_cell))

    def _activate_source(self):
        current = self.items.currentItem()
        if current and (cell := current.data(Qt.ItemDataRole.UserRole).table_cell):
            self.open_source(cell)
