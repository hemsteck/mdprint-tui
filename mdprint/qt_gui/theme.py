"""Qt workbench theme, density and independent tab-size application."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from .density import DEFAULT_DENSITY, metrics, normalise_density

TAB_SIZES = {
    "compact": {"px": 10, "pad_v": 2, "pad_h": 7, "min_h": 16},
    "comfortable": {"px": 12, "pad_v": 5, "pad_h": 10, "min_h": 22},
    "large": {"px": 15, "pad_v": 8, "pad_h": 15, "min_h": 28},
}
DEFAULT_TAB_SIZE = "comfortable"


def normalise_tab_size(tab_size=None) -> str:
    name = str(tab_size or "").strip().lower()
    return name if name in TAB_SIZES else DEFAULT_TAB_SIZE


def _stylesheet(theme: str, m, tab_size: str = DEFAULT_TAB_SIZE) -> str:
    dark = theme == "dark"
    ink, line = ("#edf3f7", "#3e4c59") if dark else ("#192b38", "#c5d2dc")
    accent = "#176354"
    warning = "#ffb5a7" if dark else "#a3302e"
    tabs = TAB_SIZES[normalise_tab_size(tab_size)]
    return (
        f"QMainWindow::separator {{ background: {line}; width: 4px; height: 4px; }}"
        f" QMainWindow::separator:hover {{ background: {accent}; }}"
        f" QSplitter::handle {{ background: {line}; }}"
        f" QSplitter::handle:hover {{ background: {accent}; }}"
        f" QLabel#heading {{ font-size: {m.heading_px}px; font-weight: 700; padding-right: 6px; }}"
        f" QLabel#fieldError {{ color: {warning}; }}"
        f" QPushButton#primary {{ background-color: {accent}; color: white; font-weight: 600;"
        f" padding: {m.primary_padding_v}px {m.primary_padding_h}px; border-radius: 3px; }}"
        f" QPushButton#primary:disabled {{ background-color: {line}; color: {ink}; }}"
        f' QLineEdit[invalid="true"] {{ border: 1px solid {warning}; }}'
        f" QTabBar::tab {{ padding: {tabs['pad_v']}px {tabs['pad_h']}px;"
        f" font-size: {tabs['px']}px; min-height: {tabs['min_h']}px; }}"
        f" QDockWidget::close-button, QDockWidget::float-button {{ border: none; padding: 0px; width: 12px; height: 12px; }}"
    )


def apply_theme(
    app, theme: str, density: str = DEFAULT_DENSITY, tab_size: str | None = None
) -> str:
    """Apply palette, base font and compact stylesheet; returns normalised density."""
    theme = "dark" if str(theme or "").lower() == "dark" else "light"
    density = normalise_density(density)
    m = metrics(density)
    if tab_size is None:
        tab_size = app.property("mdprint_tab_size") or DEFAULT_TAB_SIZE
    tab_size = normalise_tab_size(tab_size)
    style_name = app.style().objectName().lower() if app.style() is not None else ""
    if style_name != "fusion":
        app.setStyle("Fusion")
    dark = theme == "dark"
    bg, surface, ink, line = (
        ("#18212a", "#222e3a", "#edf3f7", "#3e4c59")
        if dark
        else ("#edf2f5", "#ffffff", "#192b38", "#c5d2dc")
    )
    accent = "#176354"
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in (
        (roles.Window, bg),
        (roles.Base, surface),
        (roles.AlternateBase, bg),
        (roles.Text, ink),
        (roles.WindowText, ink),
        (roles.Button, surface),
        (roles.ButtonText, ink),
        (roles.Highlight, accent),
        (roles.HighlightedText, "#ffffff"),
        (roles.Dark, "#293844"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    font = QFont(app.font())
    font.setPixelSize(m.base_px)
    app.setFont(font)
    app.setProperty("mdprint_theme", theme)
    app.setProperty("mdprint_density", density)
    app.setProperty("mdprint_tab_size", tab_size)
    app.setStyleSheet(_stylesheet(theme, m, tab_size))
    return density


def set_density(density=None, app=None) -> str:
    """Switch density immediately while preserving active theme and tab size."""
    app = app or QApplication.instance()
    if app is None:
        return normalise_density(density)
    theme = app.property("mdprint_theme") or "light"
    tab_size = app.property("mdprint_tab_size") or DEFAULT_TAB_SIZE
    return apply_theme(app, theme, density or DEFAULT_DENSITY, tab_size)


def set_tab_size(tab_size=None, app=None) -> str:
    """Switch independent tab size immediately while preserving theme and row density."""
    app = app or QApplication.instance()
    name = normalise_tab_size(tab_size)
    if app is None:
        return name
    theme = app.property("mdprint_theme") or "light"
    density = app.property("mdprint_density") or DEFAULT_DENSITY
    apply_theme(app, theme, density, name)
    return name


__all__ = [
    "DEFAULT_TAB_SIZE",
    "TAB_SIZES",
    "apply_theme",
    "normalise_tab_size",
    "set_density",
    "set_tab_size",
]
