"""Real square live sample rendered directly from CSS variables (no layout pass)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class LiveSquarePane(QWidget):
    """Fixed square sample styled straight from job style variables."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('live_square_pane')
        self.setAccessibleName('Live square direct CSS sample')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        self.square = QLabel('Aa')
        self.square.setObjectName('liveSquare')
        self.square.setAccessibleName('Live CSS square')
        self.square.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.square.setFixedSize(168, 168)
        self.caption = QLabel('Live square · direct CSS · no layout pass')
        self.caption.setObjectName('liveSquareCaption')
        layout.addWidget(self.square, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.caption, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)

    def refresh(self, job=None):
        if job is None:
            return
        css = getattr(job, 'css', None)
        variables = dict(getattr(css, 'variables', {}) or {})
        content = getattr(job, 'content', None)
        body = float(getattr(content, 'body_size_pt', 11) or 11)
        ink = variables.get('--mdp-ink', '#192b38')
        paper = variables.get('--mdp-paper', '#ffffff')
        accent = variables.get('--mdp-accent', '#176354')
        body_px = max(9, min(42, round(body * 1.333)))
        stylesheet = (
            f'#liveSquare {{ background: {paper}; color: {ink}; border: 4px solid {accent}; '
            f'border-radius: 6px; font-size: {body_px}px; font-weight: 700; padding: 4px; }}'
        )
        self.setStyleSheet(stylesheet)
        self.square.setText('Aa\n' + f'{body:g} pt')
        self.square.setToolTip(f'ink {ink} · paper {paper} · accent {accent} · body {body:g} pt')
        self.caption.setText(f'Live square · direct CSS · {body:g} pt')
        return stylesheet


__all__ = ['LiveSquarePane']
