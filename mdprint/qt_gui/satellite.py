"""Item 42: multi-window satellite panels and proof tear-off with saved placement."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QLabel,
    QMainWindow,
    QSplitter,
    QVBoxLayout,
    QWidget,
)


class SatelliteWindow(QMainWindow):
    """Separate top-level window hosting a live panel/proof widget."""

    def __init__(self, title, on_close=None):
        super().__init__()
        self.setObjectName("satelliteWindow")
        self.setWindowTitle(f"Satellite · {title}")
        self.setAccessibleName(f"Satellite window: {title}")
        self._on_close = on_close
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

    def closeEvent(self, event):
        if callable(self._on_close):
            self._on_close()
        event.accept()


class SatelliteMixin:
    """Adds tear-off, synchronized satellite windows, placement persistence and snap-back."""

    def _init_satellites(self):
        if getattr(self, "_satellites_ready", False):
            return
        self._satellites_ready = True
        self._satellites = {}
        menu = (
            self._v10_view_menu()
            if hasattr(self, "_v10_view_menu")
            else self.menuBar().addMenu("View")
        )
        self.tear_off_proof_action = QAction("Tear off proof to satellite window", self)
        self.tear_off_proof_action.setObjectName("tearOffProofAction")
        self.tear_off_proof_action.setToolTip(
            "Move the proof into a live satellite window on another monitor"
        )
        self.tear_off_proof_action.triggered.connect(lambda: self.tear_off_proof())
        self.tear_off_panel_action = QAction("Tear off active panel", self)
        self.tear_off_panel_action.setObjectName("tearOffPanelAction")
        self.tear_off_panel_action.setToolTip(
            "Tear off a visible dock panel into a synchronized satellite window"
        )
        self.tear_off_panel_action.triggered.connect(lambda: self.tear_off_active_panel())
        self.snap_back_action = QAction("Snap back all satellite windows", self)
        self.snap_back_action.setObjectName("snapBackSatellitesAction")
        self.snap_back_action.triggered.connect(lambda: self.snap_back_all())
        menu.addAction(self.tear_off_proof_action)
        menu.addAction(self.tear_off_panel_action)
        menu.addAction(self.snap_back_action)
        for dock in self.findChildren(QDockWidget):
            self._install_satellite_menu(dock)

    def _install_satellite_menu(self, dock):
        if dock is None or dock.property("satelliteMenuInstalled"):
            return
        dock.setProperty("satelliteMenuInstalled", True)
        dock.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        def show_menu(pos, dock=dock):
            from PySide6.QtWidgets import QMenu

            menu = QMenu(dock)
            menu.addAction(
                f"Tear off “{dock.windowTitle()}” to satellite window",
                lambda: self.tear_off_dock(dock),
            )
            if self._sat_key(dock) in self._satellites:
                menu.addAction("Snap back to dock", lambda: self.snap_back(self._sat_key(dock)))
            menu.exec(dock.mapToGlobal(pos))

        dock.customContextMenuRequested.connect(show_menu)

    def _sat_key(self, dock):
        return "dock:" + (dock.objectName() or dock.windowTitle() or f"dock-{id(dock)}")

    def _pref(self, key, value=None):
        prefs = getattr(self, "preferences", None)
        if prefs is None:
            return None if value is None else True
        if value is None:
            return prefs.value(key, "")
        prefs.setValue(key, value)
        prefs.sync()
        return True

    def _screens(self):
        try:
            return list(QApplication.screens())
        except (RuntimeError, AttributeError):
            return []

    def _place_satellite(self, key, window, screen_index=None):
        screens = self._screens()
        screen = None
        saved_screen = str(self._pref(f"satellite/{key}/screen") or "")
        saved_geometry = self._pref(f"satellite/{key}/geometry")
        for candidate in screens:
            if candidate.name() == saved_screen:
                screen = candidate
                break
        if screen is None and screens:
            index = (
                screen_index
                if screen_index is not None
                else self._pref(f"satellite/{key}/screen_index")
            )
            try:
                index = int(index) if index not in (None, "") else (1 if len(screens) > 1 else 0)
            except (TypeError, ValueError):
                index = 0
            screen = screens[max(0, min(len(screens) - 1, index))]
        restored = False
        if saved_geometry:
            try:
                data = QByteArray.fromBase64(str(saved_geometry).encode("ascii"))
                restored = window.restoreGeometry(data)
            except (ValueError, TypeError):
                restored = False
        if not restored:
            window.resize(720, 620)
            if screen is not None:
                area = screen.availableGeometry()
                window.move(area.x() + 40, area.y() + 40)
        window.show()
        window.raise_()
        window.activateWindow()
        if screen is not None:
            self._pref(f"satellite/{key}/screen", screen.name())
            self._pref(f"satellite/{key}/screen_index", str(max(0, screens.index(screen))))
        return window

    def _save_satellite_placement(self, key, window):
        geometry = bytes(window.saveGeometry().toBase64()).decode("ascii")
        self._pref(f"satellite/{key}/geometry", geometry)
        screen = window.screen() if hasattr(window, "screen") else None
        if screen is not None:
            self._pref(f"satellite/{key}/screen", screen.name())
            screens = self._screens()
            if screen in screens:
                self._pref(f"satellite/{key}/screen_index", str(screens.index(screen)))

    def tear_off_dock(self, dock, screen_index=None, title=None):
        """Move a dock's widget into a live satellite window; the dock keeps a snap-back placeholder."""
        if not isinstance(dock, QDockWidget) or self._sat_key(dock) in self._satellites:
            return None
        widget = dock.widget()
        if widget is None:
            return None
        key = self._sat_key(dock)
        placeholder = QLabel(
            f"“{dock.windowTitle()}” is open in a satellite window · use Snap back all satellite windows to dock it again."
        )
        placeholder.setObjectName("satellitePlaceholder")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setWordWrap(True)
        title_text = title or dock.windowTitle() or "Panel"
        entry = {
            "kind": "dock",
            "dock": dock,
            "widget": widget,
            "placeholder": placeholder,
            "title": title_text,
        }
        window = SatelliteWindow(title_text, on_close=lambda: self.snap_back(key))
        entry["window"] = window
        self._satellites[key] = entry
        dock.setWidget(placeholder)
        window.setCentralWidget(widget)
        widget.show()
        self._place_satellite(key, window, screen_index)
        if hasattr(self, "_report"):
            self._report(f"Satellite · tore off {title_text}")
        return window

    def tear_off_proof(self, screen_index=None):
        """Tear off the proof surface into a live satellite window, preserving its slot in the main layout."""
        key = "proof"
        if key in self._satellites:
            return self._satellites[key]["window"]
        widget = getattr(self, "preview", None)
        if widget is None:
            return None
        placeholder = QWidget()
        placeholder.setObjectName("satelliteProofPlaceholder")
        layout = QVBoxLayout(placeholder)
        label = QLabel(
            "Proof is open in a satellite window · use Snap back all satellite windows to restore."
        )
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        layout.addWidget(label)
        parent = widget.parentWidget()
        splitter = parent if isinstance(parent, QSplitter) else None
        parent_layout = (
            None if splitter is not None else (parent.layout() if parent is not None else None)
        )
        index = (
            splitter.indexOf(widget)
            if splitter is not None
            else (parent_layout.indexOf(widget) if parent_layout is not None else -1)
        )
        entry = {
            "kind": "proof",
            "widget": widget,
            "placeholder": placeholder,
            "splitter": splitter,
            "layout": parent_layout,
            "index": index,
            "title": "Proof",
        }
        window = SatelliteWindow("Proof", on_close=lambda: self.snap_back(key))
        entry["window"] = window
        self._satellites[key] = entry
        if splitter is not None:
            splitter.replaceWidget(index, placeholder)
        elif parent_layout is not None:
            parent_layout.removeWidget(widget)
            parent_layout.insertWidget(max(0, index), placeholder)
        else:
            widget.hide()
        window.setCentralWidget(widget)
        widget.show()
        self._place_satellite(key, window, screen_index)
        if hasattr(self, "_report"):
            self._report("Satellite · tore off Proof")
        return window

    def tear_off_active_panel(self, screen_index=None):
        """Tear off the dock containing focus, or the first visible dock."""
        focus = QApplication.focusWidget()
        while focus is not None:
            if (
                isinstance(focus, QDockWidget)
                and focus.widget() is not None
                and self._sat_key(focus) not in self._satellites
            ):
                return self.tear_off_dock(focus, screen_index=screen_index)
            if isinstance(focus, QDockWidget):
                break
            focus = focus.parentWidget()
        for dock in self.findChildren(QDockWidget):
            if (
                dock.isVisible()
                and dock.widget() is not None
                and self._sat_key(dock) not in self._satellites
            ):
                return self.tear_off_dock(dock, screen_index=screen_index)
        if hasattr(self, "_report"):
            self._report("Satellite · no visible panel to tear off")
        return None

    def snap_back(self, key):
        entry = self._satellites.get(key)
        if entry is None:
            return False
        window = entry["window"]
        widget = entry["widget"]
        self._save_satellite_placement(key, window)
        if entry["kind"] == "dock":
            dock = entry["dock"]
            dock.setWidget(widget)
            widget.show()
        else:
            splitter = entry.get("splitter")
            parent_layout = entry.get("layout")
            placeholder = entry.get("placeholder")
            index = max(0, int(entry.get("index", 0)))
            if splitter is not None:
                splitter.replaceWidget(splitter.indexOf(placeholder), widget)
            elif parent_layout is not None:
                parent_layout.removeWidget(placeholder)
                parent_layout.insertWidget(index, widget)
            else:
                widget.show()
            widget.show()
        window._on_close = None
        window.setCentralWidget(None)
        window.close()
        window.deleteLater()
        self._satellites.pop(key, None)
        if hasattr(self, "_report"):
            self._report(f"Satellite · snapped back {entry['title']}")
        return True

    def snap_back_all(self):
        keys = list(self._satellites)
        for key in keys:
            self.snap_back(key)
        return len(keys)

    def satellite_keys(self):
        return list(self._satellites)


__all__ = ["SatelliteMixin", "SatelliteWindow"]
