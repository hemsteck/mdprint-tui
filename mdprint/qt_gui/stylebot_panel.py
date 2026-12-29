"""StyleBot panel and PDF preview block picker.

The panel edits one CSS selector's marked StyleBot block (margin, padding,
border, background, size, typography) and can pick a block by hovering/clicking
the Live type PDF preview.  It lives in the bottom CSS workbench tab.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRubberBand,
    QVBoxLayout,
    QWidget,
)

from .. import geometry, stylebot
from ..styles import get_style
from .css_inspection import proof_selector


def resolve_block_selector(job, source, block) -> str:
    """Map a picked PDF block back to a stable draft HTML selector."""
    if not source:
        return ""
    from ..typesetting import Document

    try:
        style = get_style(job.effective_style_id(), job.css.style_dir or None)
        geom = geometry.resolve(job, style)
        document = Document(job, Path(source), style, geom)
        html, _stats = document.typeset()
        return proof_selector(document, html, block) or ""
    except (OSError, ValueError, KeyError, RuntimeError):
        return ""


class PdfBlockPicker(QObject):
    """Hover outline and click selection over a QPdfView PDF preview."""

    block_picked = Signal(object)
    hover_changed = Signal(object)

    def __init__(self, pane, parent=None):
        super().__init__(parent)
        self.pane = pane
        self.enabled = False
        self.blocks = []
        self.page_size = (1.0, 1.0)
        self._cache_key = None
        self._hover = None
        self.rubber = QRubberBand(QRubberBand.Shape.Rectangle, pane.view.viewport())
        self.rubber.hide()
        viewport = pane.view.viewport()
        viewport.installEventFilter(self)
        pane.nav.currentPageChanged.connect(lambda _page: self._clear_page())

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        viewport = self.pane.view.viewport()
        viewport.setMouseTracking(self.enabled)
        viewport.setCursor(Qt.CursorShape.CrossCursor if self.enabled
                            else Qt.CursorShape.ArrowCursor)
        if self.enabled:
            self._ensure_blocks()
        else:
            self.rubber.hide()
            self._hover = None
            self.hover_changed.emit(None)

    def _clear_page(self) -> None:
        self._cache_key = None
        self.rubber.hide()
        self._hover = None
        self.blocks = []

    def _ensure_blocks(self):
        path = getattr(self.pane, "path", None)
        page_number = int(self.pane.nav.currentPage())
        key = (str(path or ""), page_number)
        if not path or key == self._cache_key:
            return self.blocks
        if not Path(path).is_file():
            self.blocks, self.page_size = [], (1.0, 1.0)
            self._cache_key = key
            return self.blocks
        try:
            import pymupdf as fitz

            with fitz.open(str(path)) as doc:
                if not 0 <= page_number < doc.page_count:
                    self.blocks, self.page_size = [], (1.0, 1.0)
                else:
                    page = doc[page_number]
                    self.blocks = stylebot.page_blocks(page)
                    self.page_size = (page.rect.width, page.rect.height)
        except (OSError, RuntimeError, ValueError):
            self.blocks, self.page_size = [], (1.0, 1.0)
        self._cache_key = key
        return self.blocks

    def _transform(self) -> stylebot.ViewTransform:
        view = self.pane.view
        viewport = view.viewport()
        mode_enum = view.zoomMode()
        mode = ("fit" if mode_enum == type(view).ZoomMode.FitInView
                else "width" if mode_enum == type(view).ZoomMode.FitToWidth
                else "custom")
        scroll = (view.horizontalScrollBar().value(), view.verticalScrollBar().value())
        return stylebot.view_transform(
            (viewport.width(), viewport.height()), self.page_size,
            mode=mode, zoom=float(view.zoomFactor()), scroll=scroll)

    def _block_at(self, pos):
        if not self._ensure_blocks():
            return None, None
        transform = self._transform()
        x, y = transform.to_page(float(pos.x()), float(pos.y()))
        return stylebot.block_at(self.blocks, x, y), transform

    def eventFilter(self, watched, event):
        try:
            viewport = self.pane.view.viewport()
        except RuntimeError:
            return False
        if watched is viewport and self.enabled:
            if event.type() == QEvent.Type.MouseMove:
                block, transform = self._block_at(event.position())
                if block is None:
                    self.rubber.hide()
                    if self._hover is not None:
                        self._hover = None
                        self.hover_changed.emit(None)
                else:
                    x0, y0, x1, y1 = transform.rect_px(block.box)
                    self.rubber.setGeometry(int(x0) - 1, int(y0) - 1,
                                            max(1, int(x1 - x0) + 2),
                                            max(1, int(y1 - y0) + 2))
                    self.rubber.show()
                    if block != self._hover:
                        self._hover = block
                        self.hover_changed.emit(block)
                return False
            if (event.type() == QEvent.Type.MouseButtonPress
                    and event.button() == Qt.MouseButton.LeftButton):
                block, transform = self._block_at(event.position())
                if block is not None:
                    x0, y0, x1, y1 = transform.rect_px(block.box)
                    self.rubber.setGeometry(int(x0) - 1, int(y0) - 1,
                                            max(1, int(x1 - x0) + 2),
                                            max(1, int(y1 - y0) + 2))
                    self.rubber.show()
                    self._hover = block
                    self.block_picked.emit(block)
                return False
            if event.type() == QEvent.Type.Leave:
                self.rubber.hide()
                return False
        return super().eventFilter(watched, event)


class StyleBotPanel(QWidget):
    """StyleBot-like controls for one CSS selector."""

    pick_toggled = Signal(bool)
    rule_applied = Signal(str, object)
    rule_reset = Signal(str)
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.job = None
        self.entries: dict[str, QLineEdit] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 4, 6, 4)
        self.selector = QLineEdit(placeholderText="Pick a block or type a CSS selector")
        self.selector.setAccessibleName("StyleBot selector")
        self.selector.setClearButtonEnabled(True)
        self.selector.editingFinished.connect(self._load_selector)
        self.pick_button = QPushButton("Pick block in Live type")
        self.pick_button.setCheckable(True)
        self.pick_button.setAccessibleName("Pick a block in the Live type preview")
        self.pick_button.setToolTip(
            "Hover and click a printed block in Live type (1:1); Esc or uncheck to stop.")
        self.pick_button.toggled.connect(self.pick_toggled.emit)
        self.reset_button = QPushButton("Reset block")
        self.reset_button.setAccessibleName("Reset StyleBot block")
        self.reset_button.clicked.connect(self._reset)
        self.apply_button = QPushButton("Apply block style")
        self.apply_button.setAccessibleName("Apply StyleBot block style")
        self.apply_button.clicked.connect(self._apply)
        selector_row = QHBoxLayout()
        selector_row.addWidget(QLabel("Selector"))
        selector_row.addWidget(self.selector, 1)
        selector_row.addWidget(self.pick_button)
        root.addLayout(selector_row)
        self.status = QLabel("Pick a block in Live type or enter a selector, then edit values.")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        for title, rows in stylebot.GROUPS:
            box = QGroupBox(title)
            box.setAccessibleName(f"StyleBot {title} options")
            form = QFormLayout(box)
            form.setContentsMargins(6, 4, 6, 4)
            form.setVerticalSpacing(2)
            for name, label in rows:
                edit = QLineEdit(placeholderText="inherit")
                edit.setAccessibleName(f"StyleBot {label}")
                edit.setToolTip(f"{label} · e.g. "
                                + ("#1f3a5f" if name in stylebot.COLOR_PROPS else "2mm"))
                self.entries[name] = edit
                form.addRow(label, edit)
            root.addWidget(box)
        buttons = QHBoxLayout()
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.reset_button)
        buttons.addStretch(1)
        root.addLayout(buttons)
        root.addStretch(1)

    def _load_selector(self):
        if self.job is not None and self.selector.text().strip():
            self.set_values(stylebot.read_block(self.job.css.extra_css, self.selector.text()))
        else:
            self.set_values({})

    def values(self) -> dict[str, str]:
        return {name: edit.text().strip() for name, edit in self.entries.items()
                if edit.text().strip()}

    def set_values(self, values: dict) -> None:
        values = dict(values or {})
        for name, edit in self.entries.items():
            edit.blockSignals(True)
            edit.setText(str(values.get(name, "")))
            edit.blockSignals(False)

    def select_block(self, selector: str, description: str = "") -> None:
        self.selector.setText(str(selector or ""))
        self._load_selector()
        detail = description.splitlines()[0] if description else selector
        self.status.setText(f"Selected · {detail}"
                            if selector else "Could not resolve a selector for that block.")

    def sync(self, job) -> None:
        self.job = job
        if job is not None and self.selector.text().strip():
            self.set_values(stylebot.read_block(job.css.extra_css, self.selector.text()))

    def _apply(self):
        selector = self.selector.text().strip()
        if not selector:
            self.status.setText("Pick a block or enter a CSS selector first.")
            return
        values = self.values()
        if self.job is not None:
            try:
                stylebot.upsert_block(self.job.css.extra_css, selector, values)
            except (ValueError, KeyError) as error:
                self.status.setText(str(error))
                self.message.emit(str(error))
                return
        self.rule_applied.emit(selector, values)
        count = len(values)
        self.status.setText(f"Applied {count} declaration(s) to {selector}."
                            if count else f"Cleared declarations for {selector}.")

    def _reset(self):
        selector = self.selector.text().strip()
        if not selector:
            self.status.setText("No block selected to reset.")
            return
        self.set_values({})
        self.rule_reset.emit(selector)
        self.status.setText(f"Reset StyleBot block for {selector}.")


__all__ = ["PdfBlockPicker", "StyleBotPanel", "resolve_block_selector"]
