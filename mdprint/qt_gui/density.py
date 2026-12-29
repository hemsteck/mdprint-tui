"""UI density metrics for the Qt workbench.

Compact is the default; comfortable restores the roomier legacy spacing.  Keeping
the numbers in one table lets global typography, settings rows, section chrome and
the styling dock scale from a single persisted preference.
"""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_DENSITY = "compact"
DENSITY_CHOICES = ("compact", "comfortable")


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


DENSITIES: dict[str, DensityMetrics] = {
    "compact": DensityMetrics(
        name="compact",
        base_px=12,
        heading_px=18,
        status_padding_top=3,
        row_padding_v=1,
        row_spacing=1,
        layout_spacing=3,
        label_width=132,
        pin_size=18,
        slider_width=70,
        path_width=22,
        section_body_bottom=2,
        section_header_h=4,
        section_header_v=1,
        frame_margin_h=4,
        frame_margin_top=1,
        frame_margin_bottom=4,
        frame_spacing=1,
        preset_margin_h=4,
        preset_margin_v=1,
        style_dock_min_height=180,
        primary_padding_v=4,
        primary_padding_h=9,
        tab_padding_v=3,
        tab_padding_h=8,
    ),
    "comfortable": DensityMetrics(
        name="comfortable",
        base_px=13,
        heading_px=22,
        status_padding_top=7,
        row_padding_v=2,
        row_spacing=2,
        layout_spacing=4,
        label_width=150,
        pin_size=22,
        slider_width=82,
        path_width=26,
        section_body_bottom=4,
        section_header_h=4,
        section_header_v=2,
        frame_margin_h=6,
        frame_margin_top=2,
        frame_margin_bottom=6,
        frame_spacing=2,
        preset_margin_h=4,
        preset_margin_v=2,
        style_dock_min_height=230,
        primary_padding_v=7,
        primary_padding_h=13,
        tab_padding_v=6,
        tab_padding_h=12,
    ),
}


def normalise_density(value) -> str:
    """Return a supported density name, falling back to compact."""
    name = str(value or "").strip().lower()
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
        except Exception:  # pragma: no cover - Qt absent / test stubs
            app = None
    value = app.property("mdprint_density") if app is not None else None
    return metrics(value)


# Backwards-compatible names imported by older callers/tests.  They describe the
# default compact layout; live rows read current_metrics().
LABEL_WIDTH = metrics().label_width
PIN_SIZE = metrics().pin_size
SLIDER_FIELD_WIDTH = metrics().slider_width


__all__ = ["DEFAULT_DENSITY", "DENSITY_CHOICES", "DENSITIES", "DensityMetrics",
           "LABEL_WIDTH", "PIN_SIZE", "SLIDER_FIELD_WIDTH", "current_metrics", "metrics",
           "normalise_density"]
