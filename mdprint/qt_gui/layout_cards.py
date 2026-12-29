"""Layout preset cards with painted previews for the Layout settings panel."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QWidget

LAYOUT_CARDS: tuple[tuple[str, str, str], ...] = (
    ('a4-1sheet', 'Single column', 'A4 single-column pages'),
    ('a4-2column', 'Two columns', 'A4 two-column reading layout'),
    ('a4-3column', 'Three columns', 'A4 three-column reading layout'),
    ('a4-4column', 'Four columns', 'A4 four-column reading layout'),
    ('a7-booklet-a4', 'Booklet', 'A7 booklet bowed on A4 sheets'),
    ('nup-4-handout', 'N-up 4', 'Four logical pages per sheet'),
    ('zine-a4', 'Zine', 'One-sheet folded zine / PocketMod'),
    ('pocketfold-a4', 'Pocketfold', 'Gate-fold leaflet with pocket'),
)


def layout_thumbnail(name: str, size: tuple[int, int] = (120, 72)) -> QPixmap:
    """Paint a small layout diagram for a preset id."""
    width, height = size
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    ink = QColor('#36424f')
    faint = QColor('#d7dee6')
    accent = QColor('#3a6ea5')
    painter.setPen(QPen(ink, 1))
    page = QRect(5, 4, width - 10, height - 8)
    painter.fillRect(page, QColor('#ffffff'))
    painter.drawRect(page)
    if 'booklet' in name or 'zine' in name or 'pocketfold' in name:
        if 'booklet' in name:
            painter.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
            painter.drawLine(page.center().x(), page.y() + 4, page.center().x(), page.bottom() - 4)
            halves = [QRect(page.x() + 6, page.y() + 10, page.width() // 2 - 10, height - 20), QRect(page.center().x() + 4, page.y() + 10, page.width() // 2 - 10, height - 20)]
        elif 'zine' in name:
            painter.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
            painter.drawLine(page.center().x(), page.y() + 3, page.center().x(), page.bottom() - 3)
            painter.drawLine(page.x() + 3, page.center().y(), page.right() - 3, page.center().y())
            halves = [QRect(page.x() + 6, page.y() + 6, page.width() // 2 - 12, page.height() // 2 - 10), QRect(page.center().x() + 4, page.center().y() + 2, page.width() // 2 - 12, page.height() // 2 - 10)]
        else:
            painter.setPen(QPen(accent, 1, Qt.PenStyle.DashLine))
            painter.drawLine(page.x() + page.width() // 4, page.y() + 4, page.x() + page.width() // 4, page.bottom() - 4)
            painter.drawLine(page.x() + 3 * page.width() // 4, page.y() + 4, page.x() + 3 * page.width() // 4, page.bottom() - 4)
            halves = [QRect(page.x() + 6, page.y() + 8, page.width() // 4 - 8, height - 20), QRect(page.x() + page.width() // 2 - 2, page.y() + 8, page.width() // 4 - 6, height - 20)]
        for rect in halves:
            painter.fillRect(rect, faint)
    elif 'nup' in name:
        cell_w = page.width() // 2 - 6
        cell_h = page.height() // 2 - 5
        for row in range(2):
            for column in range(2):
                painter.fillRect(QRect(page.x() + 4 + column * (cell_w + 2), page.y() + 4 + row * (cell_h + 2), cell_w, cell_h), faint)
    else:
        columns = 1 if '1sheet' in name else 4 if '4column' in name else 3 if '3column' in name else 2
        gap = 3
        usable = page.width() - 10 - gap * (columns - 1)
        column_width = max(3, usable // columns)
        for column in range(columns):
            x = page.x() + 5 + column * (column_width + gap)
            painter.fillRect(QRect(x, page.y() + 7, column_width, 3), accent)
            for row in range(3):
                painter.fillRect(QRect(x, page.y() + 15 + row * 8, column_width - 2, 2), faint)
    painter.end()
    return pixmap


class LayoutPresetCards(QWidget):
    """Grid of clickable layout preset cards with mini diagrams."""

    preset_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('layout_preset_cards')
        self.setAccessibleName('Layout preset cards')
        layout = QGridLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        title = QLabel('Layout presets')
        title.setObjectName('layout_cards_title')
        layout.addWidget(title, 0, 0, 1, 2)
        self.buttons: dict[str, QPushButton] = {}
        for index, (name, label, tooltip) in enumerate(LAYOUT_CARDS):
            button = QPushButton(label, self)
            button.setObjectName(f'layout_card_{name}')
            button.setIcon(QIcon(layout_thumbnail(name)))
            button.setIconSize(QSize(84, 50))
            button.setAccessibleName(f'{label} layout preset')
            button.setToolTip(tooltip)
            button.clicked.connect(lambda _checked=False, value=name: self.preset_requested.emit(value))
            layout.addWidget(button, 1 + index // 2, index % 2)
            self.buttons[name] = button


__all__ = ['LAYOUT_CARDS', 'LayoutPresetCards', 'layout_thumbnail']
