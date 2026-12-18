"""Linked PDF panes for comparing build history and layout candidates."""
from itertools import zip_longest
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .preview import PdfPane


class ProofComparison(QSplitter):
    def __init__(self):
        super().__init__()
        self.panes = PdfPane(), PdfPane()
        self.titles = tuple(QLabel(wordWrap=True) for _ in self.panes)
        self.loading = False
        for title, pane in zip(self.titles, self.panes):
            title.setTextFormat(Qt.TextFormat.PlainText)
            column = QWidget()
            layout = QVBoxLayout(column)
            layout.setContentsMargins(2, 0, 2, 0)
            layout.addWidget(title)
            layout.addWidget(pane, 1)
            self.addWidget(column)
        self.setSizes([600, 600])
        for source, target in zip(self.panes, reversed(self.panes)):
            source.nav.currentPageChanged.connect(lambda index, other=target: self._jump(other, index))
            source.zoom.currentIndexChanged.connect(lambda index, other=target: self._zoom(other, index))

    def open(self, left, right, labels=("", ""), page=0):
        self.loading = True
        try:
            for pane, path, title, label in zip(self.panes, (left, right), self.titles, labels):
                title.setText(label)
                title.setVisible(bool(label))
                pane.open(path)
                pane.jump(page)
        finally:
            self.loading = False

    def close_documents(self):
        self.open(None, None)

    def jump(self, page):
        self.loading = True
        try:
            for pane in self.panes:
                pane.jump(page)
        finally:
            self.loading = False

    def _jump(self, target, page):
        if not self.loading and 0 <= page < target.doc.pageCount() and target.nav.currentPage() != page:
            target.jump(page)

    @staticmethod
    def _zoom(target, index):
        with QSignalBlocker(target.zoom):
            target.zoom.setCurrentIndex(index)
        target.set_zoom(index)


class Comparison(QDialog):
    def __init__(self, parent, previous, current, page=0):
        super().__init__(parent)
        self.setWindowTitle("Compare builds")
        self.resize(1200, 780)
        proofs = ProofComparison()
        proofs.open(previous, current,
                    (f"Previous · {Path(previous).name}", f"Current · {Path(current).name}"), page)
        QVBoxLayout(self).addWidget(proofs)


def changed_pages(left, right):
    return [(number, "Only in right" if first is None else "Only in left" if second is None else "Changed")
            for number, (first, second) in enumerate(zip_longest(left, right)) if first != second]


class StyleProofReview(QDialog):
    def __init__(self, parent, versions, module):
        super().__init__(parent)
        self.setWindowTitle("Compare style module proofs")
        self.resize(1200, 780)
        self.versions = versions
        self.module = module
        self.display = QComboBox()
        self.display.addItems(["Reading pages", "Imposed faces"])
        self.display.setAccessibleName("PDF view")
        self.changes = QComboBox()
        self.changes.setAccessibleName("Changed pages")
        self.proofs = ProofComparison()
        tools = QHBoxLayout()
        tools.addWidget(self.display)
        tools.addWidget(self.changes)
        tools.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(tools)
        layout.addWidget(self.proofs, 1)
        layout.addWidget(buttons)
        self.display.currentIndexChanged.connect(self._select)
        self.changes.currentIndexChanged.connect(self._jump)
        self._select()

    def _select(self):
        imposed = self.display.currentIndex() == 1
        noun = "face" if imposed else "page"
        paths, signatures, labels = [], [], []
        for label, version in (("Current style", self.versions.current), (self.module, self.versions.proposed)):
            result = version.proof.result
            paths.append(result.print_pdf if imposed else result.reader_pdf or result.print_pdf)
            signatures.append(version.faces if imposed else version.reading)
            labels.append(f"{label} · {len(signatures[-1])} {noun}{'s' if len(signatures[-1]) != 1 else ''}"
                          f" · {result.sheets} {'sheet' if result.sheets == 1 else 'sheets'}")
        with QSignalBlocker(self.changes):
            self.changes.clear()
            changes = changed_pages(*signatures)
            self.changes.addItem("Jump to a changed " + noun if changes else "No changes at preview resolution", None)
            for index, description in changes:
                status = {"Only in right": "Added", "Only in left": "Removed"}.get(description, description)
                self.changes.addItem(f"{noun.capitalize()} {index + 1} · {status}", index)
        self.changes.setEnabled(bool(changes))
        self.proofs.open(*paths, labels=labels, page=self.proofs.panes[0].nav.currentPage())

    def _jump(self):
        page = self.changes.currentData()
        if page is not None:
            self.proofs.jump(page)


class BudgetReview(QDialog):
    def __init__(self, parent, trials):
        super().__init__(parent)
        self.setWindowTitle(f"Compare layout proofs · target {trials.target} {'sheet' if trials.target == 1 else 'sheets'}")
        self.resize(1260, 820)
        self.trials = trials
        self.chosen = None
        self.left = QComboBox()
        self.right = QComboBox()
        self.left.setAccessibleName("Left layout")
        self.right.setAccessibleName("Right layout")
        for selector in (self.left, self.right):
            selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            selector.setMinimumContentsLength(28)
            for option in trials.options:
                selector.addItem(option.label(trials.target))
        current = next((index for index, option in enumerate(trials.options) if option.current), 0)
        self.left.setCurrentIndex(current)
        self.right.setCurrentIndex(next((i for i in range(len(trials.options)) if i != current), current))

        self.display = QComboBox()
        self.display.addItems(["Reading pages", "Imposed faces"])
        self.display.setAccessibleName("PDF view")
        self.changes = QComboBox()
        self.changes.setAccessibleName("Changed pages")
        self.status = QLabel(wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.proofs = ProofComparison()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        left_button = buttons.addButton("Apply left layout", QDialogButtonBox.ButtonRole.ActionRole)
        right_button = buttons.addButton("Apply right layout", QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)
        left_button.clicked.connect(lambda: self._apply(self.left))
        right_button.clicked.connect(lambda: self._apply(self.right))
        left_form, right_form = QFormLayout(), QFormLayout()
        left_form.addRow("Left", self.left)
        right_form.addRow("Right", self.right)
        choices = QHBoxLayout()
        choices.addLayout(left_form, 1)
        choices.addLayout(right_form, 1)
        tools = QHBoxLayout()
        tools.addWidget(self.display)
        tools.addWidget(self.changes)
        tools.addStretch()
        layout = QVBoxLayout(self)
        layout.addLayout(choices)
        layout.addLayout(tools)
        layout.addWidget(self.status)
        layout.addWidget(self.proofs, 1)
        layout.addWidget(buttons)
        for selector in (self.left, self.right, self.display):
            selector.currentIndexChanged.connect(self._select)
        self.changes.currentIndexChanged.connect(self._jump)
        self._select()

    def _option(self, selector):
        return self.trials.options[selector.currentIndex()]

    def _select(self):
        left, right = self._option(self.left), self._option(self.right)
        imposed = self.display.currentIndex() == 1
        paths, pages, findings = [], [], []
        for label, option in (("Left", left), ("Right", right)):
            result = option.proof.result
            paths.append(result.print_pdf if imposed else result.reader_pdf or result.print_pdf)
            pages.append(option.sheet_faces if imposed else option.reader_pages)
            if result.content_findings:
                findings.append(f"{label} · " + " · ".join(message for _, message in result.content_findings))
        changes = changed_pages(*pages)
        self.proofs.open(*paths, page=self.proofs.panes[0].nav.currentPage())
        noun = "Face" if imposed else "Page"
        with QSignalBlocker(self.changes):
            self.changes.clear()
            self.changes.addItem("Jump to a changed page" if changes else "No changes at preview resolution", None)
            for index, description in changes:
                self.changes.addItem(f"{noun} {index + 1} · {description}", index)
        self.changes.setEnabled(bool(changes))
        noun = noun.lower() if len(changes) == 1 else noun.lower() + "s"
        notes = [f"{len(changes)} changed {noun}"]
        if self.trials.failures:
            notes.append(f"{len(self.trials.failures)} layout trials failed")
        if findings:
            notes.append(f"Content findings in {len(findings)} {'proof' if len(findings) == 1 else 'proofs'}. See tooltip.")
        self.status.setText(" · ".join(notes))
        self.status.setToolTip("\n".join([*findings, *self.trials.failures]))

    def _jump(self, _index):
        page = self.changes.currentData()
        if page is not None:
            self.proofs.jump(page)

    def _apply(self, selector):
        candidate = self._option(selector)
        if candidate.tighter:
            answer = QMessageBox.question(
                self, "Apply tighter layout?",
                f"Apply {candidate.body:g} pt type and {candidate.gap:g} mm paragraph spacing? "
                "This layout goes below the requested limits.",
                defaultButton=QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.chosen = candidate
        self.accept()
