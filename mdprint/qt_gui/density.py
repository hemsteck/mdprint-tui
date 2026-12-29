"""UI density metrics for the Qt workbench.

Compact is the default; comfortable restores the roomier legacy spacing.  Keeping
the numbers in one table lets global typography, settings rows, section chrome and
the styling dock scale from a single persisted preference.
"""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_DENSITY = 'compact'
DENSITY_CHOICES = ('compact', 'comfortable')

@dataclass(frozen=True)
class DensityMetrics:
    name: str
    base_px: int
    heading_px: int
    status_padding_top: int
    row_padding_v: int
    row_spacing: int
    layout_spacing: int
    label_width: int
    pin_size: int
    slider_width: int
    path_width: int
    section_body_bottom: int
    section_header_h: int
    section_header_v: int
    frame_margin_h: int
    frame_margin_top: int
    frame_margin_bottom: int
    frame_spacing: int
    preset_margin_h: int
    preset_margin_v: int
    style_dock_min_height: int
    primary_padding_v: int
    primary_padding_h: int
    tab_padding_v: int
    tab_padding_h: int
DENSITIES: dict[str, DensityMetrics] = {'compact': DensityMetrics(name='compact', base_px=10, heading_px=14, status_padding_top=1, row_padding_v=0, row_spacing=0, layout_spacing=2, label_width=104, pin_size=14, slider_width=52, path_width=16, section_body_bottom=1, section_header_h=2, section_header_v=0, frame_margin_h=2, frame_margin_top=0, frame_margin_bottom=2, frame_spacing=1, preset_margin_h=2, preset_margin_v=0, style_dock_min_height=120, primary_padding_v=2, primary_padding_h=6, tab_padding_v=1, tab_padding_h=5), 'comfortable': DensityMetrics(name='comfortable', base_px=12, heading_px=18, status_padding_top=4, row_padding_v=1, row_spacing=1, layout_spacing=3, label_width=120, pin_size=16, slider_width=64, path_width=20, section_body_bottom=2, section_header_h=3, section_header_v=1, frame_margin_h=4, frame_margin_top=1, frame_margin_bottom=3, frame_spacing=1, preset_margin_h=3, preset_margin_v=1, style_dock_min_height=140, primary_padding_v=4, primary_padding_h=8, tab_padding_v=2, tab_padding_h=7)}

def normalise_density(value) -> str:
    """Return a supported density name, falling back to compact."""
    name = str(value or '').strip().lower()
    return name if name in DENSITIES else DEFAULT_DENSITY

def metrics(value=None) -> DensityMetrics:
    """Metrics for a density name (or compact when none is supplied)."""
    return DENSITIES[normalise_density(value)]

def current_metrics(app=None) -> DensityMetrics:
    """Metrics for the density active on the running QApplication."""
    if app is None:
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
        except Exception:
            app = None
    value = app.property('mdprint_density') if app is not None else None
    return metrics(value)
LABEL_WIDTH = metrics().label_width
PIN_SIZE = metrics().pin_size
SLIDER_FIELD_WIDTH = metrics().slider_width
__all__ = ['DEFAULT_DENSITY', 'DENSITY_CHOICES', 'DENSITIES', 'DensityMetrics', 'LABEL_WIDTH', 'PIN_SIZE', 'SLIDER_FIELD_WIDTH', 'current_metrics', 'metrics', 'normalise_density']
