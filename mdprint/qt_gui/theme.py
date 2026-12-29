"""Qt workbench theme and density application.

The palette carries colour semantics; a deliberately small stylesheet carries
only compact density metrics and the few state colours Fusion cannot derive.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from .density import DEFAULT_DENSITY, metrics, normalise_density


def _stylesheet(theme: str, m) -> str:
    dark = theme == 'dark'
    ink, line = ('#edf3f7', '#3e4c59') if dark else ('#192b38', '#c5d2dc')
    accent = '#176354'
    warning = '#ffb5a7' if dark else '#a3302e'
    return f'\n        QMainWindow::separator {{ background: {line}; width: 4px; height: 4px; }}\n        QMainWindow::separator:hover {{ background: {accent}; }}\n        QSplitter::handle {{ background: {line}; }}\n        QSplitter::handle:hover {{ background: {accent}; }}\n        QLabel#heading {{ font-size: {m.heading_px}px; font-weight: 700; padding-right: 6px; }}\n        QLabel#document {{ font-weight: 600; }}\n        QLabel#status {{ border-top: 1px solid {line}; padding: {m.status_padding_top}px 0 0; }}\n        QLabel#fieldError {{ color: {warning}; }}\n        QPushButton#primary {{ background-color: {accent}; color: white; font-weight: 600;\n                               padding: {m.primary_padding_v}px {m.primary_padding_h}px;\n                               border-radius: 3px; }}\n        QPushButton#primary:disabled {{ background-color: {line}; color: {ink}; }}\n        QLineEdit[invalid="true"] {{ border: 1px solid {warning}; }}\n        QTabBar::tab {{ padding: {m.tab_padding_v}px {m.tab_padding_h}px; }}\n        QDockWidget::title {{ padding: 1px 4px; text-align: left; }}\n        QDockWidget::close-button, QDockWidget::float-button {{ border: none; padding: 0px; width: 12px; height: 12px; }}\n    '

def apply_theme(app, theme: str, density: str=DEFAULT_DENSITY) -> str:
    """Apply palette, base font and compact stylesheet; returns normalised density."""
    theme = 'dark' if str(theme or '').lower() == 'dark' else 'light'
    density = normalise_density(density)
    m = metrics(density)
    style_name = app.style().objectName().lower() if app.style() is not None else ''
    if style_name != 'fusion':
        app.setStyle('Fusion')
    dark = theme == 'dark'
    bg, surface, ink, line = ('#18212a', '#222e3a', '#edf3f7', '#3e4c59') if dark else ('#edf2f5', '#ffffff', '#192b38', '#c5d2dc')
    accent = '#176354'
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in ((roles.Window, bg), (roles.Base, surface), (roles.AlternateBase, bg), (roles.Text, ink), (roles.WindowText, ink), (roles.Button, surface), (roles.ButtonText, ink), (roles.Highlight, accent), (roles.HighlightedText, '#ffffff'), (roles.Dark, '#293844')):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    font = QFont(app.font())
    font.setPixelSize(m.base_px)
    app.setFont(font)
    app.setProperty('mdprint_theme', theme)
    app.setProperty('mdprint_density', density)
    app.setStyleSheet(_stylesheet(theme, m))
    return density

def set_density(density=None, app=None) -> str:
    """Switch density immediately while preserving the active theme."""
    app = app or QApplication.instance()
    if app is None:
        return normalise_density(density)
    theme = app.property('mdprint_theme') or 'light'
    return apply_theme(app, theme, density or DEFAULT_DENSITY)
__all__ = ['apply_theme', 'set_density']
