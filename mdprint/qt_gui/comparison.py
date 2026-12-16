"""Side-by-side proof of successive imposed PDFs."""
from pathlib import Path

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QDialog, QLabel, QSplitter, QVBoxLayout, QWidget

from .preview import PdfPane


class Comparison(QDialog):
    def __init__(self, parent, previous, current, page=0):
        super().__init__(parent)
        self.setWindowTitle("Compare builds")
        self.resize(1200, 780)
        splitter = QSplitter()
        panes = []
        for label, path in (("Previous", previous), ("Current", current)):
            column = QWidget()
            layout = QVBoxLayout(column)
            layout.setContentsMargins(2, 0, 2, 0)
            title = QLabel(f"{label} · {Path(path).name}")
            title.setWordWrap(True)
            layout.addWidget(title)
            pane = PdfPane()
            pane.open(path)
            pane.jump(page)
            layout.addWidget(pane, 1)
            splitter.addWidget(column)
            panes.append(pane)
        splitter.setSizes([600, 600])
        for source, target in (panes, panes[::-1]):
            source.nav.currentPageChanged.connect(lambda index, other=target: self._jump(other, index))
            source.zoom.currentIndexChanged.connect(lambda index, other=target: self._zoom(other, index))
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

    @staticmethod
    def _jump(target, page):
        if page < target.doc.pageCount() and target.nav.currentPage() != page:
            target.jump(page)

    @staticmethod
    def _zoom(target, index):
        with QSignalBlocker(target.zoom):
            target.zoom.setCurrentIndex(index)
        target.set_zoom(index)
