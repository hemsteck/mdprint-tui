"""Inspect planned columns and extracted PDF text without modifying the proof."""
import pymupdf as fitz
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..units import PT_PER_MM

MODES = {
    "Columns": "Planned type area and column boundaries.",
    "Text blocks": "Outlines show text blocks extracted from the PDF.",
    "PDF text order": "Numbers follow the PDF’s extracted text sequence on this page.",
    "Gaps": "Shaded bands have no detected text or images. Some gaps are intentional.",
}
ACCENT = QColor("#007d83")


def planned_columns(page, geometry):
    if geometry is None or page.rotation:
        return []
    width, height = (geometry.page_w_mm * PT_PER_MM, geometry.page_h_mm * PT_PER_MM)
    if abs(page.rect.width - width) > 2 or abs(page.rect.height - height) > 2:
        return []
    top, _, bottom, left = (margin * PT_PER_MM for margin in geometry.margins)
    column = geometry.column_w_mm * PT_PER_MM
    pitch = column + geometry.column_gap_mm * PT_PER_MM
    return [fitz.Rect(x, top, x + column, height - bottom)
            for x in (left + pitch * i for i in range(geometry.content_columns))]


def text_regions(page):
    """Return block boxes in extraction order and individual line boxes for coverage."""
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    rotation = page.rotation_matrix
    blocks, lines = [], []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        rectangles = [fitz.Rect(line["bbox"]) * rotation & page.rect for line in block.get("lines", ())
                      if any(span["text"].strip() for span in line["spans"])]
        rectangles = [rect for rect in rectangles if not rect.is_empty]
        if rectangles:
            bounds = fitz.Rect(rectangles[0])
            for rect in rectangles[1:]:
                bounds.include_rect(rect)
            blocks.append(bounds)
            lines.extend(rectangles)
    return blocks, lines


def empty_bands(columns, occupied):
    gaps = []
    for column in columns:
        bottom = column.y0
        bands = sorted((rect.y0, rect.y1) for box in occupied
                       if not (rect := column & box).is_empty)
        for start, end in [*bands, (column.y1, column.y1)]:
            if start - bottom >= 14:
                gaps.append(fitz.Rect(column.x0, bottom, column.x1, start))
            bottom = max(bottom, end)
    return gaps


class FlowCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setAccessibleName("Reading proof with text flow overlay")
        self.image = QImage()
        self.page_rect = fitz.Rect()
        self.columns = self.blocks = self.gaps = []
        self.mode = "Columns"
        self.scale = 0

    def load(self, page, geometry):
        size = min(2, 2200 / max(page.rect.width, page.rect.height))
        pixmap = page.get_pixmap(matrix=fitz.Matrix(size, size), colorspace=fitz.csRGB)
        self.image = QImage(pixmap.samples, pixmap.width, pixmap.height, pixmap.stride,
                            QImage.Format.Format_RGB888).copy()
        self.page_rect = page.rect
        self.columns = planned_columns(page, geometry)
        self.blocks, lines = text_regions(page)
        images = [fitz.Rect(image["bbox"]) * page.rotation_matrix for image in page.get_image_info()]
        self.gaps = empty_bands(self.columns, lines + images)
        self.set_scale(self.scale)

    def set_scale(self, scale):
        self.scale = scale
        self.setMinimumSize(round(self.page_rect.width * scale), round(self.page_rect.height * scale))
        self.update()

    def paintEvent(self, _event):
        if self.image.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        scale = self.scale or min(self.width() / self.page_rect.width, self.height() / self.page_rect.height)
        width, height = self.page_rect.width * scale, self.page_rect.height * scale
        painter.translate((self.width() - width) / 2, (self.height() - height) / 2)
        painter.scale(scale, scale)
        page = QRectF(0, 0, self.page_rect.width, self.page_rect.height)
        painter.setClipRect(page)
        painter.drawImage(page, self.image)
        pen = QPen(ACCENT, 1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setFont(QFont("Sans Serif", 8))
        regions = {"Columns": self.columns, "Gaps": self.gaps}.get(self.mode, self.blocks)
        for index, box in enumerate(regions, start=1):
            rect = QRectF(box.x0, box.y0, box.width, box.height)
            painter.setBrush(QColor(246, 184, 70, 105) if self.mode == "Gaps" else Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
            if self.mode == "PDF text order":
                text = str(index)
                label_width = painter.fontMetrics().horizontalAdvance(text) + 6
                label = QRectF(max(0, box.x0 - label_width - 1), max(0, box.y0 - 4), label_width, 13)
                painter.fillRect(label, ACCENT)
                painter.setPen(Qt.GlobalColor.white)
                painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
                painter.setPen(pen)
        painter.end()


class FlowPreview(QDialog):
    def __init__(self, parent, pdf, geometry, page=0):
        super().__init__(parent)
        self.setWindowTitle("Text flow")
        self.resize(930, 780)
        self.pdf, self.geometry = pdf, geometry
        self.canvas = FlowCanvas()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(self.canvas)
        self.page = QSpinBox(minimum=1, maximum=len(pdf), value=min(max(1, page + 1), len(pdf)))
        self.mode = QComboBox()
        self.mode.addItems(list(MODES))
        self.mode.setAccessibleName("Text flow overlay")
        self.zoom = QComboBox()
        for label, scale in (("Fit page", 0), ("100%", 1), ("150%", 1.5), ("200%", 2)):
            self.zoom.addItem(label, scale)
        self.zoom.setAccessibleName("Text flow zoom")
        self.status = QLabel(wordWrap=True)
        controls = QHBoxLayout()
        page_label = QLabel("Reading page")
        page_label.setBuddy(self.page)
        for widget in (page_label, self.page, self.mode, self.zoom):
            controls.addWidget(widget)
        controls.addStretch()
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.status)
        layout.addWidget(scroll, 1)
        layout.addWidget(close)
        self.page.valueChanged.connect(self._load_page)
        self.mode.currentTextChanged.connect(self._update_mode)
        self.zoom.currentIndexChanged.connect(lambda _: self.canvas.set_scale(self.zoom.currentData()))
        self._load_page()

    def _load_page(self):
        self.canvas.load(self.pdf[self.page.value() - 1], self.geometry)
        self._update_mode()

    def _update_mode(self):
        mode = self.canvas.mode = self.mode.currentText()
        text = MODES[mode]
        if mode in {"Columns", "Gaps"} and not self.canvas.columns:
            text = "Column geometry is unavailable for this proof page. Text block and order views are available."
        elif mode in {"Text blocks", "PDF text order"} and not self.canvas.blocks:
            text = "This proof page has no extractable text."
        self.status.setText(text)
        self.canvas.update()
