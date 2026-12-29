"""UI v7 Slice 1: layout block palette shelf with thumbnails, drag/drop and styling."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

BLOCK_TEMPLATES = {
    "callout": {
        "title": "Callout box",
        "description": "Accent-bordered note box with title and body.",
        "marker": ".mdp-callout",
        "markdown": ("> [!NOTE]\n> **Callout title**\n> Callout body text with the key message.\n"),
        "css": (
            ".mdp-callout { border-left: 3mm solid var(--mdp-accent, #176354); "
            "padding: 3mm 4mm; background: #f4f8f7; }\n"
        ),
    },
    "compare": {
        "title": "Two-column compare",
        "description": "Side-by-side comparison table with two headings.",
        "marker": ".mdp-compare",
        "markdown": (
            '<table class="mdp-compare">\n'
            "<thead><tr><th>Option A</th><th>Option B</th></tr></thead>\n"
            "<tbody><tr><td>First point for A</td><td>First point for B</td></tr>\n"
            "<tr><td>Second point for A</td><td>Second point for B</td></tr></tbody>\n"
            "</table>\n"
        ),
        "css": (
            ".mdp-compare { width: 100%; border-collapse: collapse; }\n"
            ".mdp-compare th, .mdp-compare td { border-bottom: 0.3mm solid var(--mdp-line, #c5d2dc); "
            "padding: 2mm; text-align: left; vertical-align: top; }\n"
        ),
    },
    "gallery": {
        "title": "Gallery grid",
        "description": "Three-column figure grid with captions.",
        "marker": ".mdp-gallery",
        "markdown": (
            '<div class="mdp-gallery">\n'
            '<figure><img src="image-1.jpg" alt="Image 1"><figcaption>Caption 1</figcaption></figure>\n'
            '<figure><img src="image-2.jpg" alt="Image 2"><figcaption>Caption 2</figcaption></figure>\n'
            '<figure><img src="image-3.jpg" alt="Image 3"><figcaption>Caption 3</figcaption></figure>\n'
            "</div>\n"
        ),
        "css": (
            ".mdp-gallery { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4mm; }\n"
            ".mdp-gallery figure { margin: 0; }\n"
            ".mdp-gallery img { width: 100%; height: auto; }\n"
            ".mdp-gallery figcaption { font-size: 0.85em; opacity: 0.8; }\n"
        ),
    },
    "ledger": {
        "title": "Ledger table",
        "description": "Tabular-nums ledger with date, description and amount.",
        "marker": ".mdp-ledger",
        "markdown": (
            '<table class="mdp-ledger">\n'
            "<thead><tr><th>Date</th><th>Description</th><th>Amount</th></tr></thead>\n"
            "<tbody><tr><td>2026-01-01</td><td>Item description</td><td>0.00</td></tr>\n"
            "<tr><td>2026-01-02</td><td>Second entry</td><td>0.00</td></tr></tbody>\n"
            "</table>\n"
        ),
        "css": (
            ".mdp-ledger { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }\n"
            ".mdp-ledger th { border-bottom: 0.5mm solid var(--mdp-ink, #192b38); text-align: left; }\n"
            ".mdp-ledger td, .mdp-ledger th { padding: 1.5mm 2mm; }\n"
            ".mdp-ledger td:last-child, .mdp-ledger th:last-child { text-align: right; }\n"
        ),
    },
    "quote": {
        "title": "Quote band",
        "description": "Wide pull quote with accent rule and attribution.",
        "marker": ".mdp-quote",
        "markdown": (
            '<blockquote class="mdp-quote">\n'
            "<p>“Pull quote goes here and carries the key message.”</p>\n"
            "<p>— Attribution</p>\n"
            "</blockquote>\n"
        ),
        "css": (
            ".mdp-quote { border-top: 0.6mm solid var(--mdp-accent, #176354); "
            "border-bottom: 0.6mm solid var(--mdp-accent, #176354); padding: 4mm; "
            "font-style: italic; }\n"
            ".mdp-quote p:last-child { font-style: normal; text-align: right; opacity: 0.8; }\n"
        ),
    },
}
TEMPLATE_MIME = "application/x-mdprint-block-template"
DROP_TARGETS = ("outline", "proof")


def template_thumbnail(template_id):
    """Draw a live miniature preview of the block template layout."""
    palette = {
        "callout": ("#176354", "#eef5f3"),
        "compare": ("#3e5563", "#ffffff"),
        "gallery": ("#3e5563", "#dbe7e4"),
        "ledger": ("#192b38", "#ffffff"),
        "quote": ("#176354", "#f7f7f5"),
    }
    accent, fill = palette.get(template_id, ("#176354", "#ffffff"))
    pix = QPixmap(132, 78)
    pix.fill(QColor("#22343f"))
    painter = QPainter(pix)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        page = pix.rect().adjusted(8, 6, -8, -6)
        painter.setPen(QPen(QColor("#c5d2dc"), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(page, 2, 2)
        ink = QColor("#192b38")
        if template_id == "callout":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(accent))
            painter.drawRect(page.left(), page.top(), 5, page.height())
            painter.setPen(ink)
            painter.drawText(
                page.adjusted(12, 6, -6, -6),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                "NOTE\nBody text…",
            )
        elif template_id == "compare":
            painter.setPen(QPen(QColor(accent), 1))
            mid = page.center().x()
            painter.drawLine(mid, page.top() + 4, mid, page.bottom() - 4)
            painter.setPen(ink)
            painter.drawText(
                page.adjusted(5, 6, 0, -4),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                "A\nrow 1\nrow 2",
            )
            painter.drawText(
                page.adjusted(10, 6, -4, -4),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                "B\nrow 1\nrow 2",
            )
        elif template_id == "gallery":
            gap = 4
            width = (page.width() - gap * 2) // 3
            painter.setPen(QPen(QColor(accent), 1))
            for index in range(3):
                x = page.left() + index * (width + gap)
                painter.setBrush(QColor("#ffffff"))
                painter.drawRect(x, page.top() + 5, width, page.height() // 2)
                painter.drawLine(x, page.bottom() - 10, x + width, page.bottom() - 10)
        elif template_id == "ledger":
            painter.setPen(QPen(QColor(accent), 2))
            painter.drawLine(page.left() + 4, page.top() + 9, page.right() - 4, page.top() + 9)
            painter.setPen(QPen(QColor(accent), 1))
            for row in range(1, 4):
                y = page.top() + 9 + row * 11
                painter.drawLine(page.left() + 4, y, page.right() - 4, y)
            painter.drawLine(
                page.left() + page.width() // 2,
                page.top() + 4,
                page.left() + page.width() // 2,
                page.bottom() - 4,
            )
        elif template_id == "quote":
            painter.setPen(QPen(QColor(accent), 2))
            painter.drawLine(page.left() + 4, page.top() + 3, page.right() - 4, page.top() + 3)
            painter.drawLine(
                page.left() + 4, page.bottom() - 3, page.right() - 4, page.bottom() - 3
            )
            painter.setPen(ink)
            painter.drawText(
                page.adjusted(4, 6, -4, -6), Qt.AlignmentFlag.AlignCenter, "“Quote”\n— Attribution"
            )
    finally:
        painter.end()
    return pix


class BlockTemplateCard(QFrame):
    """Draggable/clickable template card with its live thumbnail."""

    clicked = Signal(str)

    def __init__(self, panel, template_id):
        super().__init__()
        self.panel = panel
        self.template_id = template_id
        self._press_pos = None
        spec = BLOCK_TEMPLATES[template_id]
        self.setObjectName("blockTemplateCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName(f"Block template {spec['title']}")
        self.setToolTip(f"{spec['description']} Click to insert or drag onto Outline / Proof.")
        self.setStyleSheet(
            "QFrame#blockTemplateCard { background-color: rgba(29, 51, 64, 180); "
            "border: 1px solid #3e5563; border-radius: 5px; }"
            "QFrame#blockTemplateCard:hover { border: 1px solid #5fe0bd; }"
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 3, 5, 3)
        layout.setSpacing(6)
        self.thumb = QLabel()
        self.thumb.setObjectName("blockTemplateThumb")
        self.thumb.setFixedSize(132, 78)
        self.thumb.setPixmap(template_thumbnail(template_id))
        self.thumb.setAccessibleName(f"{spec['title']} thumbnail")
        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self.title_label = QLabel(spec["title"])
        self.title_label.setObjectName("blockTemplateTitle")
        self.desc_label = QLabel(spec["description"])
        self.desc_label.setObjectName("blockTemplateDesc")
        self.desc_label.setWordWrap(True)
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.desc_label)
        text_col.addStretch(1)
        layout.addWidget(self.thumb)
        layout.addLayout(text_col, 1)

    def drag_data(self):
        data = QMimeData()
        data.setData(TEMPLATE_MIME, self.template_id.encode("utf-8"))
        return data

    def click(self, target="shelf"):
        return self.panel.insert(self.template_id, target)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._press_pos is not None:
            self._press_pos = None
            self.clicked.emit(self.template_id)
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.position().toPoint() - self._press_pos).manhattanLength() < 8:
            return
        drag = QDrag(self)
        drag.setMimeData(self.drag_data())
        drag.setPixmap(
            self.thumb.pixmap().scaled(QSize(100, 60), Qt.AspectRatioMode.KeepAspectRatio)
        )
        drag.exec(Qt.DropAction.CopyAction)
        self._press_pos = None


class BlockShelfPanel(QWidget):
    """Searchable shelf of block templates."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.cards = {}
        self.templates = BLOCK_TEMPLATES
        self.setObjectName("blockShelfPanel")
        self.setAccessibleName("Layout block palette shelf")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        self.title = QLabel("Block palette · drag onto Outline or Proof")
        self.title.setObjectName("blockShelfTitle")
        root.addWidget(self.title)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search block templates")
        self.search.setPlaceholderText("Filter block templates…")
        self.search.textChanged.connect(lambda _text: self.apply_filter())
        root.addWidget(self.search)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(4)
        for template_id in BLOCK_TEMPLATES:
            card = BlockTemplateCard(self, template_id)
            card.clicked.connect(lambda tid: self.insert(tid, "shelf"))
            self.cards[template_id] = card
            self.list_layout.addWidget(card)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, 1)
        self.count_label = QLabel(f"{len(self.cards)} block template(s)")
        self.count_label.setObjectName("blockShelfCount")
        root.addWidget(self.count_label)
        self.status = QLabel(
            "Click a block to insert at the end of the open Markdown file, or drag it onto Outline / Proof."
        )
        self.status.setObjectName("blockShelfStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)

    def visible_cards(self):
        return [card for card in self.cards.values() if not card.isHidden()]

    def apply_filter(self):
        needle = self.search.text().strip().casefold()
        for template_id, card in self.cards.items():
            spec = BLOCK_TEMPLATES[template_id]
            haystack = f"{spec['title']} {spec['description']} {template_id}".casefold()
            card.setVisible(not needle or needle in haystack)
        self.count_label.setText(
            f"{len(self.visible_cards())} / {len(self.cards)} block template(s)"
        )

    def insert(self, template_id, target="shelf"):
        if template_id not in self.cards:
            return False
        allowed = ("shelf",) + DROP_TARGETS
        target_name = target if target in allowed else "shelf"
        result = self.host.insert_block_template(template_id, target=target_name)
        if result:
            self.status.setText(
                f"Inserted {BLOCK_TEMPLATES[template_id]['title']} · {target_name} · styled with .{BLOCK_TEMPLATES[template_id]['marker'].lstrip('.')}"
            )
        return result


class BlockTemplateDropFilter(QWidget):
    """Event filter accepting block-template drags on Outline and Proof targets."""

    def __init__(self, host, target_name, target_widget):
        super().__init__(target_widget)
        self.host = host
        self.target_name = target_name
        self.target_widget = target_widget
        self.setObjectName(f"blockShelfDropFilter_{target_name}")
        self.setAcceptDrops(True)
        target_widget.setAcceptDrops(True)
        target_widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        event_type = event.type()
        if obj is self.target_widget and event_type in (
            QEvent.Type.DragEnter,
            QEvent.Type.DragMove,
            QEvent.Type.Drop,
        ):
            mime = event.mimeData()
            if mime is not None and mime.hasFormat(TEMPLATE_MIME):
                if event_type == QEvent.Type.Drop:
                    template_id = bytes(mime.data(TEMPLATE_MIME)).decode("utf-8")
                    self.host.insert_block_template(template_id, target=self.target_name)
                event.acceptProposedAction()
                return True
        return super().eventFilter(obj, event)


class BlockShelfMixin:
    """Creates the Block palette dock, drop targets and source/CSS insertion."""

    def _init_block_shelf(self):
        self.block_shelf_panel = BlockShelfPanel(self)
        self.block_shelf = self.block_shelf_panel
        box = QDockWidget("Block palette", self)
        box.setObjectName("block_shelf_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.block_shelf_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.block_shelf_dock = box
        self.block_shelf_action = box.toggleViewAction()
        self.block_shelf_action.setText("Block palette shelf")
        self.block_shelf_action.setToolTip("Prebuilt layout block templates with live thumbnails")
        self.block_shelf_action.setObjectName("blockShelfAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.block_shelf_action)
        self.block_drop_filters = {}
        outline_panel = None
        if hasattr(self, "extra_panels"):
            outline_panel = self.extra_panels.get("outline")
        proof_target = getattr(self, "proof_dock", None) or getattr(self, "preview", None)
        for name, widget in (("outline", outline_panel), ("proof", proof_target)):
            if widget is not None:
                self.block_drop_filters[name] = BlockTemplateDropFilter(self, name, widget)

    def insert_block_template(self, template_id, apply_style=True, target="shelf"):
        spec = BLOCK_TEMPLATES.get(template_id)
        if spec is None:
            return False
        source = self.source() if hasattr(self, "source") else ""
        if not source:
            if hasattr(self, "_report"):
                self._report("Open a Markdown file before inserting a block template.")
            return False
        path = Path(source)
        try:
            existing = path.read_text(encoding="utf-8") if path.exists() else ""
            separator = "" if not existing else ("\n\n" if not existing.endswith("\n\n") else "")
            path.write_text(existing + separator + spec["markdown"], encoding="utf-8")
        except OSError as error:
            if hasattr(self, "_report"):
                self._report(f"Could not insert block template: {error}")
            return False
        styled = False
        if apply_style:
            settings = getattr(self, "settings", None)
            if settings is not None:
                extra = str(getattr(getattr(settings, "job", None), "css", None).extra_css or "")
                if spec["marker"] not in extra:
                    merged = (extra.rstrip() + "\n\n" if extra.strip() else "") + spec["css"]
                    settings._edit("css.extra_css", merged)
                    styled = True
        if hasattr(self, "record_activity"):
            self.record_activity(
                "block",
                f"Inserted block · {spec['title']}",
                f"{spec['marker']} · target {target}",
            )
        if hasattr(self, "block_shelf_panel"):
            self.block_shelf_panel.status.setText(
                f"Inserted {spec['title']} into {path.name} · target {target}"
                + (" · style applied" if styled else "")
            )
        if hasattr(self, "_report"):
            self._report(
                f"Inserted block template · {spec['title']}" + (f" ({target})" if target else "")
            )
        return True


__all__ = [
    "BLOCK_TEMPLATES",
    "BlockShelfMixin",
    "BlockShelfPanel",
    "BlockTemplateCard",
    "BlockTemplateDropFilter",
    "TEMPLATE_MIME",
    "template_thumbnail",
]
