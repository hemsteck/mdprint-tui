"""Linked PDF panes for comparing build history and layout candidates."""
from itertools import zip_longest
from pathlib import Path

from PySide6.QtCore import QRect, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSpinBox,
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


def _tile_differs(a, b, stride, x, end, y, bottom, tolerance):
    if tolerance <= 0:
        return any(a[row * stride + 4 * x:row * stride + 4 * end] !=
                   b[row * stride + 4 * x:row * stride + 4 * end]
                   for row in range(y, bottom))
    limit = int(tolerance)
    for row in range(y, bottom):
        offset = row * stride + 4 * x
        finish = row * stride + 4 * end
        for pos in range(offset, finish, 4):
            if (abs(a[pos] - b[pos]) > limit or abs(a[pos + 1] - b[pos + 1]) > limit
                    or abs(a[pos + 2] - b[pos + 2]) > limit
                    or abs(a[pos + 3] - b[pos + 3]) > limit):
                return True
    return False


def changed_regions(left, right, tile=16, tolerance=0):
    """Return horizontal runs of differing tiles in equal-size proof thumbnails.

    ``tolerance`` is the largest per-channel difference (0-255) allowed before a pixel
    counts as changed; 0 reproduces exact byte comparison.
    """
    width, height = left.width(), left.height()
    first, second = (image.convertToFormat(QImage.Format.Format_RGBA8888) for image in (left, right))
    a, b = first.constBits(), second.constBits()
    stride = first.bytesPerLine()
    regions = []
    for y in range(0, height, tile):
        bottom = min(y + tile, height)
        run = None
        for x in range(0, width, tile):
            end = min(x + tile, width)
            different = _tile_differs(a, b, stride, x, end, y, bottom, tolerance)
            if different and run is None:
                run = x
            if not different and run is not None:
                regions.append(QRect(run, y, x - run, bottom - y))
                run = None
        if run is not None:
            regions.append(QRect(run, y, width - run, bottom - y))
    return regions


class CandidateProofReview(QDialog):
    def __init__(self, parent, versions, label, title, *, current_label="Current job", apply_label=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(1200, 780)
        self.versions = versions
        self.label = label
        self.current_label = current_label
        self.block_key = getattr(parent, "block_key", "")
        self.highlight_page = 0
        self.display = QComboBox()
        self.display.addItems(["Reading pages", "Imposed faces"])
        self.display.setAccessibleName("PDF view")
        self.changes = QComboBox()
        self.changes.setAccessibleName("Changed pages")
        self.regions = QCheckBox("Highlight changed regions")
        self.resolution = QComboBox()
        self.resolution.setAccessibleName("Difference resolution")
        for label, size in (("Low · 120 px", 120), ("Preview · 240 px", 240),
                            ("High · 480 px", 480), ("Fine · 720 px", 720)):
            self.resolution.addItem(label, size)
        self.resolution.setCurrentIndex(1)
        self.tolerance = QSpinBox(minimum=0, maximum=64, value=0, suffix=" levels")
        self.tolerance.setAccessibleName("Colour tolerance")
        self.tolerance.setToolTip("Largest per-channel colour difference ignored when finding changed regions")
        self.thumbnails = tuple(QLabel(alignment=Qt.AlignmentFlag.AlignCenter) for _ in range(2))
        self.thumbnail_row = QWidget()
        thumbnails = QHBoxLayout(self.thumbnail_row)
        thumbnails.setContentsMargins(0, 0, 0, 0)
        for label, thumb in zip(("Current", "Proposed"), self.thumbnails):
            thumb.setAccessibleName(f"{label} proof with changed regions")
            thumbnails.addWidget(thumb, 1)
        self.proofs = ProofComparison()
        tools = QHBoxLayout()
        tools.addWidget(self.display)
        tools.addWidget(self.changes)
        tools.addWidget(self.resolution)
        tools.addWidget(self.tolerance)
        tools.addWidget(self.regions)
        tools.addStretch()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        if apply_label:
            apply = buttons.addButton(apply_label, QDialogButtonBox.ButtonRole.AcceptRole)
            apply.setAutoDefault(False)
            buttons.button(QDialogButtonBox.StandardButton.Close).setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(tools)
        layout.addWidget(self.thumbnail_row)
        layout.addWidget(self.proofs, 1)
        layout.addWidget(buttons)
        self.display.currentIndexChanged.connect(self._select)
        self.changes.currentIndexChanged.connect(self._jump)
        self.regions.toggled.connect(lambda: self._show_regions(self.highlight_page))
        self.resolution.currentIndexChanged.connect(lambda: self._show_regions(self.highlight_page))
        self.tolerance.valueChanged.connect(lambda: self._show_regions(self.highlight_page))
        for pane in self.proofs.panes:
            pane.nav.currentPageChanged.connect(self._page_changed)
        self._select()
        if self.block_key and self.changes.count() > 1:
            self.changes.setCurrentIndex(1)

    def _select(self):
        imposed = self.display.currentIndex() == 1
        noun = "face" if imposed else "page"
        paths, signatures, labels = [], [], []
        for label, version, title in zip((self.current_label, self.label),
                                         (self.versions.current, self.versions.proposed), self.proofs.titles):
            result = version.proof.result
            paths.append(result.print_pdf if imposed else result.reader_pdf or result.print_pdf)
            signatures.append(version.faces if imposed else version.reading)
            count = len(result.content_findings)
            warnings = f" · {count} content finding{'s' if count != 1 else ''}" if count else ""
            labels.append(f"{label} · {len(signatures[-1])} {noun}{'s' if len(signatures[-1]) != 1 else ''}"
                          f" · {result.sheets} {'sheet' if result.sheets == 1 else 'sheets'}{warnings}")
            if self.block_key:
                plans = [row for row in result.stats.get("block_layouts", ()) if row["key"] == self.block_key]
                if plans:
                    spans = ", ".join(dict.fromkeys(str(row["span"]) for row in plans))
                    plan = plans[0]
                    labels[-1] += f"\nPlanned span {spans} · {plan['width_pt']:g} pt wide · {plan['size_pt']:g} pt type"
                    if len(plans) > 1:
                        labels[-1] += f" · {len(plans)} panels"
            title.setToolTip("\n".join(message for _, message in result.content_findings))
        with QSignalBlocker(self.changes):
            self.changes.clear()
            changes = changed_pages(*signatures)
            self.changes.addItem("Jump to a changed " + noun if changes else "No changes at preview resolution", None)
            for index, description in changes:
                status = {"Only in right": "Added", "Only in left": "Removed"}.get(description, description)
                self.changes.addItem(f"{noun.capitalize()} {index + 1} · {status}", index)
        self.changes.setEnabled(bool(changes))
        self.proofs.open(*paths, labels=labels, page=self.proofs.panes[0].nav.currentPage())
        self._show_regions(self.proofs.panes[0].nav.currentPage())

    def _jump(self):
        page = self.changes.currentData()
        if page is not None:
            self.proofs.jump(page)
            self._show_regions(page)

    def _page_changed(self, page):
        if not self.proofs.loading:
            self._show_regions(page)

    def _show_regions(self, page):
        self.highlight_page = page
        visible = self.regions.isChecked()
        self.thumbnail_row.setVisible(visible)
        if not visible:
            return
        panes = self.proofs.panes
        max_size = int(self.resolution.currentData() or 240)
        tolerance = int(self.tolerance.value())
        sizes = [pane.doc.pagePointSize(page) if 0 <= page < pane.doc.pageCount() else None for pane in panes]
        images = [pane.doc.render(page, size.toSize().scaled(
                      QSize(max_size, round(max_size * 13 / 12)),
                      Qt.AspectRatioMode.KeepAspectRatio))
                  if size else QImage() for pane, size in zip(panes, sizes)]
        if all(not image.isNull() for image in images) and sizes[0] == sizes[1]:
            regions = changed_regions(*images, tolerance=tolerance)
            level = f" · tolerance {tolerance}" if tolerance else ""
            message = (f"Changed tiles at {max_size} px{level}" if regions
                       else f"No changes at {max_size} px{level}")
            outlines = (regions, regions)
        else:
            message = "Page size changed" if all(sizes) else "Page added or removed"
            outlines = ([image.rect().adjusted(1, 1, -2, -2)] for image in images)
        for thumb, image, regions in zip(self.thumbnails, images, outlines):
            thumb.setToolTip(message)
            if image.isNull():
                thumb.setText("Page unavailable")
                continue
            with QPainter(image) as painter:
                painter.setBrush(QColor(246, 145, 44, 80))
                painter.setPen(QPen(QColor("#9a4900"), 1))
                for region in regions:
                    painter.drawRect(region)
            thumb.setPixmap(QPixmap.fromImage(image).scaledToHeight(135, Qt.TransformationMode.SmoothTransformation))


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
