"""Responsive layout helpers for the Qt workbench (narrow windows)."""
from __future__ import annotations

NARROW_WIDTH = 1050
MIN_WIDTH = 760
NARROW_SETTINGS_WIDTH = 310


def apply_responsive(window, width: int) -> str:
    """Return ``"narrow"`` or ``"wide"`` and adapt the panel splitter safely.

    On a narrow window the documents panel is collapsed automatically; widening restores
    it only if the responsive helper hid it (a user-hidden panel stays hidden).
    """
    narrow = int(width) < NARROW_WIDTH
    panels = getattr(window, "panels", None)
    documents = getattr(window, "documents_panel", None)
    settings = getattr(window, "settings", None)
    if narrow:
        if documents is not None and documents.isVisible() and not getattr(
                window, "_responsive_hid_documents", False):
            documents.setVisible(False)
            window._responsive_hid_documents = True
        if panels is not None and hasattr(panels, "setSizes"):
            total = max(int(width), 320)
            side = min(NARROW_SETTINGS_WIDTH, max(240, total // 3))
            panels.setSizes([0, max(280, total - side), side])
        if settings is not None and hasattr(settings, "setMinimumWidth"):
            settings.setMinimumWidth(240)
        return "narrow"
    if getattr(window, "_responsive_hid_documents", False) and documents is not None:
        documents.setVisible(True)
        window._responsive_hid_documents = False
    if panels is not None and hasattr(panels, "setSizes"):
        total = max(int(width), 900)
        panels.setSizes([205, max(420, total - 550), 345])
    if settings is not None and hasattr(settings, "setMinimumWidth"):
        settings.setMinimumWidth(0)
    return "wide"


__all__ = ["MIN_WIDTH", "NARROW_SETTINGS_WIDTH", "NARROW_WIDTH", "apply_responsive"]
