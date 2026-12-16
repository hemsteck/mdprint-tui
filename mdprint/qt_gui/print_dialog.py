"""Review the file and printer parameters before submitting an imposed PDF."""
from pathlib import Path

from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from .. import printout


class PrintConfirmation(QDialog):
    def __init__(self, parent, target, job):
        super().__init__(parent)
        self.setWindowTitle("Confirm print")
        self.available = printout.available()
        self.printer = QComboBox(editable=True)
        self.printer.addItem("System default printer")
        self.printer.addItems(QPrinterInfo.availablePrinterNames())
        self.copies = QSpinBox(minimum=1, maximum=999)
        controls_paper = bool(self.available["sumatrapdf"] or self.available["lp"])
        self.printer.setEnabled(controls_paper)
        self.copies.setEnabled(controls_paper)
        paper = printout.PAPER_NAMES.get(job.sheet.paper.upper(), "A4")
        scaling = "100% actual size" if controls_paper else "PDF viewer and printer defaults"
        form = QFormLayout()
        form.addRow("PDF", QLabel(Path(target).name))
        form.addRow("Printer", self.printer)
        form.addRow("Paper", QLabel(paper if controls_paper else f"{paper} in PDF"))
        form.addRow("Copies", self.copies)
        form.addRow("Scaling", QLabel(scaling))
        if not controls_paper and self.available["shell"]:
            form.addRow(QLabel("Install SumatraPDF to set the paper, copies and scaling."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        send = buttons.addButton("Print", QDialogButtonBox.ButtonRole.AcceptRole)
        send.setEnabled(any(self.available.values()))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        if not send.isEnabled():
            layout.addWidget(QLabel("Install a print backend to send this PDF."))
        layout.addWidget(buttons)

    def values(self):
        name = self.printer.currentText().strip()
        return (name if name and name != self.printer.itemText(0) else None, self.copies.value())
