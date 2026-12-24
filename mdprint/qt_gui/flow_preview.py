"""Inspect columns, text flow, and elements without modifying the proof."""
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import gaps, gaptrials
from ..source_map import TableCell
from ..units import PT_PER_MM

MODES = {
    "Columns": "Planned type area and column boundaries.",
    "Text blocks": "Outlines show text blocks extracted from the PDF.",
    "PDF text order": "Numbers follow the PDF’s extracted text sequence on this page.",
    "Gaps": "Shaded bands have no detected text or images. Some gaps are intentional.",
    "Inspect element": "Select text or an image on the PDF. Use the arrow keys to browse elements.",
}
ACCENT = QColor("#007d83")


@dataclass(frozen=True)
class PageElement:
    box: fitz.Rect
    description: str
    table_cell: TableCell | None = None

    def details(self):
        x, y = self.box.x0 / PT_PER_MM, self.box.y0 / PT_PER_MM
        width, height = self.box.width / PT_PER_MM, self.box.height / PT_PER_MM
        return (f"{self.description}\n"
                f"From page top-left · x {x:.1f} mm · y {y:.1f} mm · {width:.1f} × {height:.1f} mm")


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
    """Return block and line boxes plus inspectable PDF text runs."""
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    rotation = page.rotation_matrix
    blocks, lines, elements = [], [], []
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
        for line in block.get("lines", ()):
            for span in line["spans"]:
                value = span["text"].strip()
                box = fitz.Rect(span["bbox"]) * rotation & page.rect
                if value and not box.is_empty:
                    font, size, color = span["font"], span["size"], span["color"]
                    elements.append(PageElement(box, f"PDF text · {font} · {size:.2f} pt · #{color:06x}\n{value[:160]}"))
    return blocks, lines, elements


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


def show_table_source(parent, cell):
    text = Path(cell.path).read_text(encoding="utf-8-sig")
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"{Path(cell.path).name} · line {cell.line}")
    dialog.resize(780, 520)
    edit = QPlainTextEdit(text, readOnly=True)
    edit.setAccessibleName("Markdown source with the table row selected")
    edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    cursor = edit.textCursor()
    block = edit.document().findBlockByNumber(cell.line - 1)
    if block.isValid():
        cursor.setPosition(block.position())
        cursor.movePosition(cursor.MoveOperation.EndOfBlock, cursor.MoveMode.KeepAnchor)
        edit.setTextCursor(cursor)
        edit.centerCursor()
    close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    close.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(f"Markdown line {cell.line} · table column {cell.column}"))
    layout.addWidget(edit, 1)
    layout.addWidget(close)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()


class FlowCanvas(QWidget):
    element_selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Reading proof with text flow overlay")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.image = QImage()
        self.page_rect = fitz.Rect()
        self.columns = self.blocks = self.gaps = []
        self.elements = []
        self.selected = None
        self.mode = "Columns"
        self.scale = 0

    def load(self, page, geometry, table_hits=()):
        size = min(2, 2200 / max(page.rect.width, page.rect.height))
        pixmap = page.get_pixmap(matrix=fitz.Matrix(size, size), colorspace=fitz.csRGB)
        self.image = QImage(pixmap.samples, pixmap.width, pixmap.height, pixmap.stride,
                            QImage.Format.Format_RGB888).copy()
        self.page_rect = page.rect
        self.columns = planned_columns(page, geometry)
        self.blocks, lines, self.elements = text_regions(page)
        images = []
        for image in page.get_image_info():
            box = fitz.Rect(image["bbox"]) * page.rotation_matrix & page.rect
            if not box.is_empty:
                images.append(box)
                self.elements.append(PageElement(box, f"PDF image · {image['width']} × {image['height']} px"))
        for hit in table_hits:
            cell = hit.cell
            text = f"Table cell · column {cell.column}\n{Path(cell.path).name} · line {cell.line}"
            self.elements.append(PageElement(fitz.Rect(hit.box), text, cell))
        self.gaps = empty_bands(self.columns, lines + images)
        self._select(None)
        self.set_scale(self.scale)

    def set_scale(self, scale):
        self.scale = scale
        self.setMinimumSize(round(self.page_rect.width * scale), round(self.page_rect.height * scale))
        self.update()

    def page_transform(self):
        scale = self.scale or min(self.width() / self.page_rect.width, self.height() / self.page_rect.height)
        width, height = self.page_rect.width * scale, self.page_rect.height * scale
        return QPointF((self.width() - width) / 2, (self.height() - height) / 2), scale

    def _select(self, index):
        self.selected = index
        self.element_selected.emit(self.elements[index].details() if index is not None else "")
        self.update()

    def mousePressEvent(self, event):
        if self.mode == "Inspect element" and not self.image.isNull() and event.button() == Qt.MouseButton.LeftButton:
            offset, scale = self.page_transform()
            point = (event.position() - offset) / scale
            hit = fitz.Point(point.x(), point.y())
            matches = [index for index, element in enumerate(self.elements)
                       if hit in element.box]
            self._select(min(matches, key=lambda index: (self.elements[index].table_cell is None,
                                                        self.elements[index].box.get_area())) if matches else None)
            self.setFocus()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        steps = {Qt.Key.Key_Left: -1, Qt.Key.Key_Up: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Down: 1}
        if self.mode == "Inspect element" and self.elements and event.key() in steps:
            step = steps[event.key()]
            index = self.selected if self.selected is not None else (-1 if step > 0 else 0)
            self._select((index + step) % len(self.elements))
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event):
        if self.image.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        offset, scale = self.page_transform()
        painter.translate(offset)
        painter.scale(scale, scale)
        page = QRectF(0, 0, self.page_rect.width, self.page_rect.height)
        painter.setClipRect(page)
        painter.drawImage(page, self.image)
        pen = QPen(ACCENT, 1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setFont(QFont("Sans Serif", 8))
        regions = {"Columns": self.columns, "Gaps": self.gaps}.get(self.mode, self.blocks)
        if self.mode == "Inspect element":
            regions = [] if self.selected is None else [self.elements[self.selected].box]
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
    def __init__(self, parent, pdf, geometry, page=0, mode="Columns", *, table_hits=(),
                 sources_current=None, job=None, apply_fix=None,
                 inspect_resolver=None, apply_override=None, remove_override=None):
        super().__init__(parent)
        self.setWindowTitle("Text flow")
        self.resize(1240, 780)
        self.pdf, self.geometry = pdf, geometry
        self.table_hits = {}
        for hit in table_hits:
            self.table_hits.setdefault(hit.page, []).append(hit)
        self.sources_current = sources_current
        self.job = job
        self.apply_fix = apply_fix
        self.inspect_resolver = inspect_resolver
        self.apply_override = apply_override
        self.remove_override = remove_override
        self.fix_bar = QWidget()
        self.fix_layout = QHBoxLayout(self.fix_bar)
        self.fix_layout.setContentsMargins(0, 0, 0, 0)
        self.fix_bar.hide()
        self.canvas = FlowCanvas()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(self.canvas)
        self.gap_list = QListWidget()
        self.gap_list.setAccessibleName("Ranked gap fixes")
        self.gap_list.setMaximumWidth(310)
        self.gap_list.hide()
        self.gap_list.itemClicked.connect(self._gap_clicked)
        self.gap_findings = []
        self._gaps_ready = False
        from .inspector_dock import InspectorDock

        self.inspector = InspectorDock()
        self.inspector.override_requested.connect(self._request_override)
        self.inspector.remove_requested.connect(self._request_remove)
        self.inspector.hide()
        self.page = QSpinBox(minimum=1, maximum=len(pdf), value=min(max(1, page + 1), len(pdf)))
        self.mode = QComboBox()
        self.mode.addItems(list(MODES))
        self.mode.setCurrentText(mode)
        self.mode.setAccessibleName("Text flow overlay")
        self.zoom = QComboBox()
        for label, scale in (("Fit page", 0), ("100%", 1), ("150%", 1.5), ("200%", 2)):
            self.zoom.addItem(label, scale)
        self.zoom.setAccessibleName("Text flow zoom")
        self.status = QLabel(wordWrap=True)
        self.details = QLabel(wordWrap=True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.canvas.element_selected.connect(self._element_selected)
        controls = self.controls = QHBoxLayout()
        page_label = QLabel("Reading page")
        page_label.setBuddy(self.page)
        for widget in (page_label, self.page, self.mode, self.zoom):
            controls.addWidget(widget)
        self.open_row = QPushButton("Open source row…", enabled=False)
        self.open_row.clicked.connect(self._open_source_row)
        controls.addWidget(self.open_row)
        controls.addStretch()
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.status)
        body = QHBoxLayout()
        body.addWidget(scroll, 1)
        body.addWidget(self.gap_list)
        body.addWidget(self.inspector)
        layout.addLayout(body, 1)
        layout.addWidget(self.details)
        layout.addWidget(self.fix_bar)
        layout.addWidget(close)
        self.page.valueChanged.connect(self._load_page)
        self.mode.currentTextChanged.connect(self._update_mode)
        self.zoom.currentIndexChanged.connect(lambda _: self.canvas.set_scale(self.zoom.currentData()))
        self._load_page()

    def add_inspector_action(self, label, action):
        button = QPushButton(label)
        button.clicked.connect(action)
        self.controls.insertWidget(self.controls.count() - 1, button)

    def _load_page(self):
        index = self.page.value() - 1
        self.canvas.load(self.pdf[index], self.geometry, self.table_hits.get(index, ()))
        self._update_mode()

    def _element_selected(self, details):
        self.details.setText(details)
        index = self.canvas.selected
        self.open_row.setEnabled(index is not None and self.canvas.elements[index].table_cell is not None)
        if self.mode.currentText() != "Inspect element":
            return
        if index is None:
            self.inspector.clear()
            return
        element = self.canvas.elements[index]
        try:
            if self.inspect_resolver is not None:
                payload = self.inspect_resolver(element)
            elif self.job is not None:
                from ..proof_inspection import element_payload

                payload = element_payload(self.job, element)
            else:
                from ..proof_inspection import element_details

                payload = element_details(element)
        except (OSError, ValueError, KeyError, RuntimeError) as error:
            self.status.setText(f"Inspector unavailable · {error}")
            return
        self.inspector.show_element(payload)

    def _request_override(self, name: str, value: str) -> None:
        if self.apply_override is None:
            self.inspector.message.setText("Applying overrides needs the main window.")
            return
        try:
            self.apply_override(name, value)
        except (KeyError, ValueError, OSError) as error:
            self.inspector.message.setText(f"Could not apply override · {error}")
            return
        self.status.setText(f"Applied {name}: {value}")

    def _request_remove(self, name: str) -> None:
        if self.apply_override is None:
            return
        try:
            self.apply_override(name, "")
        except (KeyError, ValueError, OSError):
            return
        self.status.setText(f"Removed override {name}")

    def _open_source_row(self):
        index = self.canvas.selected
        cell = self.canvas.elements[index].table_cell if index is not None else None
        if cell is None:
            return
        if self.sources_current and not self.sources_current():
            self.status.setText("The proof or its source changed. Refresh the proof to use original row locations.")
            return
        try:
            show_table_source(self, cell)
        except (OSError, UnicodeError) as error:
            self.status.setText(f"Could not open the table source · {error}")

    def _populate_gaps(self):
        if self._gaps_ready:
            return
        self._gaps_ready = True
        self.gap_findings = gaps.analyze_pdf(self.pdf, self.geometry)
        self.gap_list.clear()
        if not self.gap_findings:
            item = QListWidgetItem("No empty bands of 14 pt or more were detected in the column grid.")
            item.setData(Qt.ItemDataRole.UserRole, -1)
            self.gap_list.addItem(item)
            return
        for index, finding in enumerate(self.gap_findings):
            item = QListWidgetItem(f"{index + 1}. {finding.summary()}\n   {finding.suggestion}")
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.gap_list.addItem(item)

    def _clear_fix_buttons(self):
        while self.fix_layout.count():
            item = self.fix_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.fix_bar.hide()

    def _gap_clicked(self, item):
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None or index < 0 or index >= len(self.gap_findings):
            self._clear_fix_buttons()
            return
        finding = self.gap_findings[index]
        self.details.setText(finding.detail())
        self.details.setVisible(True)
        if self.page.value() != finding.page:
            self.page.setValue(finding.page)
        self._show_fix_buttons(finding)

    def _show_fix_buttons(self, finding):
        self._clear_fix_buttons()
        if self.job is None or self.apply_fix is None:
            return
        fixes = gaptrials.candidate_fixes(finding, self.job)
        if not fixes:
            return
        self.fix_layout.addWidget(QLabel("Try a fix:"))
        for fix in fixes:
            button = QPushButton(fix.label)
            button.setToolTip(gaptrials.describe_gap_fix(finding, fix))
            button.clicked.connect(
                lambda _checked=False, chosen=fix: self._apply_gap_fix(chosen, finding))
            self.fix_layout.addWidget(button)
        self.fix_layout.addStretch(1)
        self.fix_bar.show()

    def _apply_gap_fix(self, fix, finding):
        if self.apply_fix is None:
            self.status.setText("Applying a fix needs the main window.")
            return
        try:
            message = self.apply_fix(fix, finding)
        except (KeyError, ValueError, OSError) as error:
            self.status.setText(f"Could not apply the gap fix · {error}")
            return
        if message:
            self.status.setText(str(message))
            self.accept()

    def _update_mode(self):
        mode = self.canvas.mode = self.mode.currentText()
        text = MODES[mode]
        self.gap_list.setVisible(mode == "Gaps")
        if mode != "Gaps":
            self._clear_fix_buttons()
        if mode == "Gaps":
            self._populate_gaps()
            if self.gap_findings:
                text += f" {len(self.gap_findings)} ranked gap(s) by wasted area; select one."
            else:
                text += " No usable empty bands were detected."
        if mode in {"Columns", "Gaps"} and not self.canvas.columns:
            text = "Column geometry is unavailable for this proof page. Text block and order views are available."
        elif mode in {"Text blocks", "PDF text order"} and not self.canvas.blocks:
            text = "This proof page has no extractable text."
        self.status.setText(text)
        self.details.setVisible(mode == "Inspect element")
        self.open_row.setVisible(mode == "Inspect element" and bool(self.table_hits))
        self.inspector.setVisible(mode == "Inspect element")
        if mode == "Inspect element" and self.canvas.selected is not None:
            self._element_selected(self.canvas.elements[self.canvas.selected].details())
        else:
            self.inspector.clear()
        self.canvas.update()
