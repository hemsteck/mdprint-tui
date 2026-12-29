"""Responsive layout helpers for the Qt workbench (narrow windows)."""
from __future__ import annotations

NARROW_WIDTH = 1050
MIN_WIDTH = 760
NARROW_SETTINGS_WIDTH = 360
COMPACT_DOCUMENTS_WIDTH = 155
COMPACT_SETTINGS_WIDTH = 245
COMPACT_LOG_HEIGHT = 80


def _resize_docks(window, sizes: list[tuple[object, int]]) -> None:
    docks, widths = [], []
    for dock, width in sizes:
        if dock is not None and not dock.isHidden():
            docks.append(dock)
            widths.append(max(1, int(width)))
    if len(docks) >= 2 and hasattr(window, "resizeDocks"):
        from PySide6.QtCore import Qt
        window.resizeDocks(docks, widths, Qt.Orientation.Horizontal)


def apply_compact(window, enabled: bool) -> bool:
    """Toggle compact workspace mode: shorter sidebar labels and narrow sidebars."""
    window.compact_mode = bool(enabled)
    for widget, full, short in getattr(window, "_compact_buttons", ()) or ():
        widget.setText(short if enabled else full)
    documents = getattr(window, "documents_panel", None)
    settings = getattr(window, "settings", None)
    design = getattr(window, "design_settings", None)
    log = getattr(window, "log", None)
    limit = 190 if enabled else 16777215
    if documents is not None and hasattr(documents, "setMaximumWidth"):
        documents.setMaximumWidth(limit)
    for panel in (settings, design):
        if panel is not None and hasattr(panel, "setMaximumWidth"):
            panel.setMaximumWidth(320 if enabled else 16777215)
    if log is not None and hasattr(log, "setMaximumHeight"):
        log.setMaximumHeight(COMPACT_LOG_HEIGHT if enabled else 120)
    action = getattr(window, "show_documents", None)
    if enabled and getattr(window, "_responsive_hid_documents", False):
        if getattr(window, "documents_dock", None) is not None:
            window.documents_dock.setVisible(True)
        elif action is not None:
            action.setChecked(True)
        window._responsive_hid_documents = False
    apply_responsive(window, window.width())
    return window.compact_mode


def apply_responsive(window, width: int) -> str:
    """Return ``"narrow"`` or ``"wide"`` and adapt the panel layout safely.

    On a narrow window the documents panel is collapsed automatically; widening restores
    it only if the responsive helper hid it (a user-hidden panel stays hidden). In compact
    mode the sidebars stay visible but narrow, with shorter labels.
    """
    width = int(width)
    narrow = width < NARROW_WIDTH
    compact = bool(getattr(window, "compact_mode", False))
    panels = getattr(window, "panels", None)
    documents = getattr(window, "documents_panel", None)
    settings = getattr(window, "settings", None)
    design = getattr(window, "design_settings", None)
    documents_dock = getattr(window, "documents_dock", None)
    proof_dock = getattr(window, "proof_dock", None)
    settings_dock = getattr(window, "settings_dock", None)
    design_dock = getattr(window, "design_dock", None)
    dock_mode = documents_dock is not None and proof_dock is not None and settings_dock is not None
    if dock_mode:
        if compact:
            if documents_dock.isHidden():
                documents_dock.setVisible(True)
            window._responsive_hid_documents = False
            if design_dock is not None:
                side = max(190, min(COMPACT_SETTINGS_WIDTH, width // 5))
                design_side = max(220, min(320, width // 4))
                left = min(COMPACT_DOCUMENTS_WIDTH, max(120, width // 7))
                _resize_docks(window, [
                    (documents_dock, left),
                    (proof_dock, max(240, width - left - side - design_side)),
                    (settings_dock, side), (design_dock, design_side)])
                if settings is not None and hasattr(settings, "setMinimumWidth"):
                    settings.setMinimumWidth(190)
                if design is not None and hasattr(design, "setMinimumWidth"):
                    design.setMinimumWidth(200)
            else:
                side = max(220, min(COMPACT_SETTINGS_WIDTH, width // 4))
                left = min(COMPACT_DOCUMENTS_WIDTH, max(120, width // 6))
                _resize_docks(window, [(documents_dock, left),
                                       (proof_dock, max(260, width - left - side)),
                                       (settings_dock, side)])
                if settings is not None and hasattr(settings, "setMinimumWidth"):
                    settings.setMinimumWidth(210)
            return "narrow" if narrow else "wide"
        if narrow:
            if not documents_dock.isHidden() and not getattr(window, "_responsive_hid_documents", False):
                documents_dock.setVisible(False)
                window._responsive_hid_documents = True
            if design_dock is not None:
                side = min(240, max(170, int(width * 0.20)))
                design_side = min(300, max(200, int(width * 0.28)))
                _resize_docks(window, [
                    (proof_dock, max(240, width - side - design_side)),
                    (settings_dock, side), (design_dock, design_side)])
                if settings is not None and hasattr(settings, "setMinimumWidth"):
                    settings.setMinimumWidth(170)
                if design is not None and hasattr(design, "setMinimumWidth"):
                    design.setMinimumWidth(190)
            else:
                side = min(NARROW_SETTINGS_WIDTH, max(260, int(width * 0.40)))
                _resize_docks(window, [(proof_dock, max(260, width - side)),
                                       (settings_dock, side)])
                if settings is not None and hasattr(settings, "setMinimumWidth"):
                    settings.setMinimumWidth(220)
            return "narrow"
        if getattr(window, "_responsive_hid_documents", False):
            documents_dock.setVisible(True)
            window._responsive_hid_documents = False
        if design_dock is not None:
            _resize_docks(window, [(documents_dock, 195),
                                   (proof_dock, max(360, width - 790)),
                                   (settings_dock, 235), (design_dock, 360)])
            if design is not None and hasattr(design, "setMinimumWidth"):
                design.setMinimumWidth(0)
        else:
            _resize_docks(window, [(documents_dock, 205),
                                   (proof_dock, max(420, width - 550)),
                                   (settings_dock, 345)])
        if settings is not None and hasattr(settings, "setMinimumWidth"):
            settings.setMinimumWidth(0)
        return "wide"
    if compact:
        if documents is not None and not documents.isVisible():
            documents.setVisible(True)
        window._responsive_hid_documents = False
        if panels is not None and hasattr(panels, "setSizes"):
            total = max(width, 320)
            side = max(220, min(COMPACT_SETTINGS_WIDTH, total // 4))
            left = min(COMPACT_DOCUMENTS_WIDTH, max(120, total // 6))
            panels.setSizes([left, max(240, total - left - side), side])
        if settings is not None and hasattr(settings, "setMinimumWidth"):
            settings.setMinimumWidth(210)
        return "narrow" if narrow else "wide"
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


__all__ = ["COMPACT_DOCUMENTS_WIDTH", "COMPACT_LOG_HEIGHT", "COMPACT_SETTINGS_WIDTH",
           "MIN_WIDTH", "NARROW_SETTINGS_WIDTH", "NARROW_WIDTH", "apply_compact",
           "apply_responsive"]
