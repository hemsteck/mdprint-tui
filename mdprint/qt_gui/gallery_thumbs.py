"""Lightweight style swatch thumbnails for the style gallery."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap

_BG_KEYS = ('--mdp-paper', '--mdp-page-bg', '--mdp-bg', '--mdp-paper-bg')
_INK_KEYS = ('--mdp-ink', '--mdp-text', '--mdp-ink-1')
_ACCENT_KEYS = ('--mdp-accent', '--mdp-accent-1', '--mdp-link-color')
_MUTED_KEYS = ('--mdp-muted', '--mdp-ink-2', '--mdp-shade')


def _colour(variables: dict, keys: tuple[str, ...], fallback: str) -> QColor:
    for key in keys:
        raw = str(variables.get(key, '') or '').strip()
        if not raw:
            continue
        token = raw.split('!')[0].strip().split()[0]
        color = QColor(token)
        if color.isValid():
            return color
    return QColor(fallback)


def style_thumbnail(style, size: tuple[int, int] = (168, 112)) -> QPixmap:
    """Paint a compact paper/swatch preview from a style's CSS variables."""
    variables = getattr(style, 'variables', {}) or {}
    bg = _colour(variables, _BG_KEYS, '#ffffff')
    ink = _colour(variables, _INK_KEYS, '#222222')
    accent = _colour(variables, _ACCENT_KEYS, '#355c7d')
    muted = _colour(variables, _MUTED_KEYS, '#8a8a8a')
    width, height = size
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    page = QRect(6, 5, width - 12, height - 10)
    painter.fillRect(page, bg)
    painter.setPen(QPen(muted, 1))
    painter.drawRect(page)
    painter.fillRect(QRect(page.x() + 8, page.y() + 8, max(20, page.width() // 3), 8), accent)
    painter.setPen(QPen(ink, 1))
    font = QFont(str(getattr(style, 'face', '') or '').split(',')[0].strip() or 'Segoe UI', 7)
    painter.setFont(font)
    painter.drawText(QRect(page.x() + 8, page.y() + 19, page.width() - 16, 12), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(getattr(style, 'name', ''))[:18])
    columns = max(1, min(4, int(getattr(style, 'default_columns', 1) or 1)))
    gap = 4
    usable = page.width() - 16 - gap * (columns - 1)
    column_width = max(4, usable // columns)
    for column in range(columns):
        x = page.x() + 8 + column * (column_width + gap)
        y = page.y() + 38
        rows = 4 if columns == 1 else 6
        for row in range(rows):
            line_width = column_width - (0 if row < rows - 1 else 8)
            painter.fillRect(QRect(x, y, max(3, line_width), 2), ink if row % 3 else muted)
            y += 6
    painter.fillRect(QRect(page.x() + 8, page.bottom() - 12, 26, 3), accent)
    painter.fillRect(QRect(page.x() + 38, page.bottom() - 12, 14, 3), muted)
    painter.end()
    return pixmap


__all__ = ['style_thumbnail']
