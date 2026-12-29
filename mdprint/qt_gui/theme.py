"""Qt workbench theme, density, tab size, UI scale, palettes and named tokens."""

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
DEFAULT_ACCENT = "#176354"
DEFAULT_UI_SCALE = 100
MIN_UI_SCALE = 75
MAX_UI_SCALE = 150
THEME_CHOICES = (
    ("light", "Light"),
    ("dark", "Dark"),
    ("high_contrast", "High contrast"),
    ("color_blind", "Colour-blind (Okabe-Ito)"),
)
THEME_TOKENS = ("bg", "surface", "ink", "line", "accent", "warning", "dark")

PALETTES = {
    "light": {
        "bg": "#edf2f5",
        "surface": "#ffffff",
        "ink": "#192b38",
        "line": "#c5d2dc",
        "accent": DEFAULT_ACCENT,
        "warning": "#a3302e",
        "dark": "#293844",
    },
    "dark": {
        "bg": "#18212a",
        "surface": "#222e3a",
        "ink": "#edf3f7",
        "line": "#3e4c59",
        "accent": DEFAULT_ACCENT,
        "warning": "#ffb5a7",
        "dark": "#293844",
    },
    "high_contrast": {
        "bg": "#000000",
        "surface": "#111111",
        "ink": "#ffffff",
        "line": "#ffffff",
        "accent": "#00e5ff",
        "warning": "#ffdd00",
        "dark": "#000000",
    },
    "color_blind": {
        "bg": "#f7f7f5",
        "surface": "#ffffff",
        "ink": "#1a1a1a",
        "line": "#8c8c8c",
        "accent": "#0072B2",
        "warning": "#D55E00",
        "dark": "#332288",
    },
}


def normalise_tab_size(tab_size=None) -> str:
    name = str(tab_size or "").strip().lower()
    return name if name in TAB_SIZES else DEFAULT_TAB_SIZE


def normalise_theme(theme=None) -> str:
    name = str(theme or "").strip().lower().replace("-", "_").replace(" ", "_")
    if name == "dark":
        return "dark"
    if name in {"high_contrast", "highcontrast", "contrast", "hc"}:
        return "high_contrast"
    if name in {"color_blind", "colour_blind", "colorblind", "colourblind", "cb"}:
        return "color_blind"
    return "light"


def normalise_ui_scale(scale=None) -> int:
    try:
        value = int(round(float(scale if scale is not None else DEFAULT_UI_SCALE)))
    except (TypeError, ValueError):
        value = DEFAULT_UI_SCALE
    return max(MIN_UI_SCALE, min(MAX_UI_SCALE, value))


def normalise_tokens(tokens=None) -> dict:
    if not isinstance(tokens, dict):
        return {}
    out = {}
    for key in THEME_TOKENS:
        value = tokens.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
    return out


def _scaled(value, scale):
    return max(1, int(round(float(value) * scale / 100.0)))


def _stylesheet(theme: str, m, tab_size: str = DEFAULT_TAB_SIZE, scale: int = 100, pal=None) -> str:
    pal = pal or PALETTES[normalise_theme(theme)]
    ink, line = pal["ink"], pal["line"]
    accent, warning = pal["accent"], pal["warning"]
    tabs = TAB_SIZES[normalise_tab_size(tab_size)]
    heading_px = _scaled(m.heading_px, scale)
    base_padding_v = _scaled(m.primary_padding_v, scale)
    base_padding_h = _scaled(m.primary_padding_h, scale)
    tab_px = _scaled(tabs["px"], scale)
    tab_pad_v = _scaled(tabs["pad_v"], scale)
    tab_pad_h = _scaled(tabs["pad_h"], scale)
    tab_min_h = _scaled(tabs["min_h"], scale)
    return (
        f"QMainWindow::separator {{ background: {line}; width: 4px; height: 4px; }}"
        f" QMainWindow::separator:hover {{ background: {accent}; }}"
        f" QSplitter::handle {{ background: {line}; }}"
        f" QSplitter::handle:hover {{ background: {accent}; }}"
        f" QLabel#heading {{ font-size: {heading_px}px; font-weight: 700; padding-right: 6px; }}"
        f" QLabel#fieldError {{ color: {warning}; }}"
        f" QPushButton#primary {{ background-color: {accent}; color: white; font-weight: 600;"
        f" padding: {base_padding_v}px {base_padding_h}px; border-radius: 3px; }}"
        f" QPushButton#primary:disabled {{ background-color: {line}; color: {ink}; }}"
        f' QLineEdit[invalid="true"] {{ border: 1px solid {warning}; }}'
        f" QTabBar::tab {{ padding: {tab_pad_v}px {tab_pad_h}px;"
        f" font-size: {tab_px}px; min-height: {tab_min_h}px; }}"
        f" QDockWidget::close-button, QDockWidget::float-button {{ border: none; padding: 0px; width: 12px; height: 12px; }}"
    )


def apply_theme(
    app,
    theme: str = "light",
    density: str = DEFAULT_DENSITY,
    tab_size: str | None = None,
    ui_scale: int | None = None,
    accent: str | None = None,
    tokens: dict | None = None,
) -> str:
    """Apply palette, scale, tokens and compact stylesheet; returns normalised density."""
    theme = normalise_theme(theme)
    density = normalise_density(density)
    m = metrics(density)
    if tab_size is None:
        tab_size = app.property("mdprint_tab_size") or DEFAULT_TAB_SIZE
    tab_size = normalise_tab_size(tab_size)
    if ui_scale is None:
        ui_scale = app.property("mdprint_ui_scale") or DEFAULT_UI_SCALE
    ui_scale = normalise_ui_scale(ui_scale)
    if accent is None:
        accent = app.property("mdprint_accent") or ""
    accent = str(accent or "").strip() or PALETTES[theme]["accent"]
    if tokens is None:
        tokens = app.property("mdprint_tokens") or {}
    tokens = normalise_tokens(tokens)
    style_name = app.style().objectName().lower() if app.style() is not None else ""
    if style_name != "fusion":
        app.setStyle("Fusion")
    palette_values = dict(PALETTES[theme])
    for key, value in tokens.items():
        if key in palette_values:
            palette_values[key] = value
    palette_values["accent"] = accent
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in (
        (roles.Window, palette_values["bg"]),
        (roles.Base, palette_values["surface"]),
        (roles.AlternateBase, palette_values["bg"]),
        (roles.Text, palette_values["ink"]),
        (roles.WindowText, palette_values["ink"]),
        (roles.Button, palette_values["surface"]),
        (roles.ButtonText, palette_values["ink"]),
        (roles.Highlight, accent),
        (roles.HighlightedText, "#ffffff"),
        (roles.Dark, palette_values["dark"]),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    font = QFont(app.font())
    font.setPixelSize(_scaled(m.base_px, ui_scale))
    app.setFont(font)
    app.setProperty("mdprint_theme", theme)
    app.setProperty("mdprint_density", density)
    app.setProperty("mdprint_tab_size", tab_size)
    app.setProperty("mdprint_ui_scale", ui_scale)
    app.setProperty("mdprint_accent", accent)
    app.setProperty("mdprint_tokens", tokens)
    app.setStyleSheet(_stylesheet(theme, m, tab_size, ui_scale, palette_values))
    return density


def set_density(density=None, app=None) -> str:
    """Switch density immediately while preserving theme, scale, tokens and tab size."""
    app = app or QApplication.instance()
    if app is None:
        return normalise_density(density)
    theme = app.property("mdprint_theme") or "light"
    tab_size = app.property("mdprint_tab_size") or DEFAULT_TAB_SIZE
    return apply_theme(
        app,
        theme,
        density or DEFAULT_DENSITY,
        tab_size,
        app.property("mdprint_ui_scale") or DEFAULT_UI_SCALE,
        app.property("mdprint_accent") or "",
        app.property("mdprint_tokens") or {},
    )


def set_tab_size(tab_size=None, app=None) -> str:
    """Switch independent tab size immediately while preserving theme, scale and tokens."""
    app = app or QApplication.instance()
    name = normalise_tab_size(tab_size)
    if app is None:
        return name
    theme = app.property("mdprint_theme") or "light"
    density = app.property("mdprint_density") or DEFAULT_DENSITY
    apply_theme(
        app,
        theme,
        density,
        name,
        app.property("mdprint_ui_scale") or DEFAULT_UI_SCALE,
        app.property("mdprint_accent") or "",
        app.property("mdprint_tokens") or {},
    )
    return name


def theme_profile(app) -> dict:
    """Serialisable snapshot of the current theme studio state."""
    return {
        "theme": normalise_theme(app.property("mdprint_theme") or "light"),
        "density": normalise_density(app.property("mdprint_density") or DEFAULT_DENSITY),
        "tab_size": normalise_tab_size(app.property("mdprint_tab_size") or DEFAULT_TAB_SIZE),
        "ui_scale": normalise_ui_scale(app.property("mdprint_ui_scale") or DEFAULT_UI_SCALE),
        "accent": str(
            app.property("mdprint_accent")
            or PALETTES[normalise_theme(app.property("mdprint_theme") or "light")]["accent"]
        ),
        "tokens": normalise_tokens(app.property("mdprint_tokens") or {}),
    }


__all__ = [
    "DEFAULT_ACCENT",
    "DEFAULT_TAB_SIZE",
    "DEFAULT_UI_SCALE",
    "MAX_UI_SCALE",
    "MIN_UI_SCALE",
    "PALETTES",
    "TAB_SIZES",
    "THEME_CHOICES",
    "THEME_TOKENS",
    "apply_theme",
    "normalise_theme",
    "normalise_tab_size",
    "normalise_tokens",
    "normalise_ui_scale",
    "set_density",
    "set_tab_size",
    "theme_profile",
]
