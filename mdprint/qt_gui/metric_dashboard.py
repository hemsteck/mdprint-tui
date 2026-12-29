"""UI v6 Slice 4: custom metric dashboard widgets with live values and sparklines."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen
from PySide6.QtWidgets import (
    QDockWidget,
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

DEFAULT_ORDER = [
    "pages",
    "sheets",
    "ink_coverage",
    "build_time",
    "preflight_findings",
    "proof_diff",
]
METRIC_LABELS = {
    "pages": ("Pages", "reading pages"),
    "sheets": ("Sheets", "imposed sheets"),
    "ink_coverage": ("Ink coverage", "estimated coverage"),
    "build_time": ("Build time", "last full build"),
    "preflight_findings": ("Preflight findings", "issues to review"),
    "proof_diff": ("Proof diff score", "changed vs previous"),
}


class Sparkline(QWidget):
    """Tiny line chart of recent metric values."""

    def __init__(self, metric, parent=None):
        super().__init__(parent)
        self.metric_key = metric
        self.values = []
        self.setMinimumSize(92, 26)
        self.setMaximumHeight(30)
        self.setAccessibleName(f"Sparkline for {METRIC_LABELS.get(metric, (metric,))[0]}")

    def set_values(self, values):
        self.values = [float(value) for value in values][-40:]
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = self.rect().adjusted(2, 3, -2, -3)
            painter.setPen(QPen(QColor("#3e5563"), 1))
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
            if len(self.values) < 1:
                return
            values = self.values
            low = min(values)
            high = max(values)
            span = high - low if high != low else 1.0
            count = max(1, len(values) - 1)
            pen = QPen(QColor("#5fe0bd"), 1.6)
            painter.setPen(pen)
            previous = None
            for index, value in enumerate(values):
                x = rect.left() + (rect.width() * (index / count if count else 0))
                y = rect.bottom() - ((value - low) / span) * max(1, rect.height())
                point = QPoint(int(round(x)), int(round(y)))
                if previous is not None:
                    painter.drawLine(previous, point)
                else:
                    painter.drawPoint(point)
                previous = point
        finally:
            painter.end()


class MetricCard(QFrame):
    """Clickable, draggable mini-card for one live workbench metric."""

    clicked = Signal(str)

    def __init__(self, panel, metric):
        super().__init__()
        self.panel = panel
        self.metric_key = metric
        self._press_pos = None
        self.setObjectName("metricCard")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to jump to the relevant panel · drag to rearrange")
        self.setStyleSheet(
            "QFrame#metricCard { background-color: rgba(29, 51, 64, 180); border: 1px solid #3e5563; border-radius: 5px; }"
            "QFrame#metricCard:hover { border: 1px solid #5fe0bd; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(1)
        self.title_label = QLabel(METRIC_LABELS.get(metric, (metric, ""))[0])
        self.title_label.setObjectName("metricCardTitle")
        self.value_label = QLabel("—")
        self.value_label.setObjectName("metricCardValue")
        self.sub_label = QLabel(METRIC_LABELS.get(metric, ("", ""))[1])
        self.sub_label.setObjectName("metricCardSub")
        self.sparkline = Sparkline(metric)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.sub_label)
        layout.addWidget(self.sparkline)
        self.setMinimumWidth(150)

    def set_metric(self, text, numeric, values):
        self.value_label.setText(text)
        self.sparkline.set_values(values)
        self.setAccessibleName(f"Metric card {self.title_label.text()}: {text}")

    def click(self):
        self.clicked.emit(self.metric_key)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.metric_key)
        super().mouseReleaseEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press_pos is None or not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if (event.position().toPoint() - self._press_pos).manhattanLength() < 8:
            return
        drag = QDrag(self)
        mime = getattr(self.panel, "MIME_TYPE", "application/x-mdprint-metric")
        from PySide6.QtCore import QMimeData

        data = QMimeData()
        data.setData(mime, self.metric_key.encode("utf-8"))
        drag.setMimeData(data)
        drag.exec(Qt.DropAction.MoveAction)
        self._press_pos = None


class MetricDashboardPanel(QWidget):
    """Dockable grid of live metric cards; reorder by drag or move_card and persist."""

    MIME_TYPE = "application/x-mdprint-metric"

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.cards = {}
        self.metrics = {}
        self.histories = {key: [] for key in DEFAULT_ORDER}
        self.order = list(DEFAULT_ORDER)
        self._updating = False
        self.setObjectName("metricDashboardPanel")
        self.setAccessibleName("Metric dashboard widgets")
        self.setAcceptDrops(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(3)
        self.title = QLabel("Metric dashboard · live workbench signals")
        self.title.setObjectName("metricDashboardTitle")
        root.addWidget(self.title)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(2, 2, 2, 2)
        self.grid.setSpacing(4)
        self.scroll.setWidget(self.grid_host)
        root.addWidget(self.scroll, 1)
        self.status = QLabel("Click a card to jump to its panel; drag cards to arrange.")
        self.status.setObjectName("metricDashboardStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self._load_order()
        self._build_cards()
        self.refresh_metrics()

    def _order_key(self):
        return "metric_dashboard/order"

    def _load_order(self):
        raw = (
            str(self.host.preferences.value(self._order_key(), "") or "")
            if hasattr(self.host, "preferences")
            else ""
        )
        saved = [part for part in raw.split(",") if part in DEFAULT_ORDER]
        self.order = (
            saved + [key for key in DEFAULT_ORDER if key not in saved]
            if saved
            else list(DEFAULT_ORDER)
        )

    def _persist_order(self):
        if hasattr(self.host, "preferences"):
            self.host.preferences.setValue(self._order_key(), ",".join(self.order))
            self.host.preferences.sync()

    def _build_cards(self):
        self.cards = {}
        for key in DEFAULT_ORDER:
            card = MetricCard(self, key)
            card.clicked.connect(self.jump_to)
            self.cards[key] = card
        self._apply_order()

    def _apply_order(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        columns = 2
        for index, key in enumerate(self.order):
            card = self.cards.get(key)
            if card is None:
                continue
            self.grid.addWidget(card, index // columns, index % columns)
            card.show()

    def move_card(self, key, index):
        if key not in self.order:
            return False
        current = self.order.index(key)
        target = max(0, min(len(self.order) - 1, int(index)))
        if current == target:
            return True
        self.order.pop(current)
        self.order.insert(target, key)
        self._apply_order()
        self._persist_order()
        self.status.setText(f"Moved metric card · {METRIC_LABELS[key][0]} to position {target + 1}")
        return True

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(self.MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(self.MIME_TYPE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if not event.mimeData().hasFormat(self.MIME_TYPE):
            event.ignore()
            return
        key = bytes(event.mimeData().data(self.MIME_TYPE)).decode("utf-8")
        if key not in self.order:
            event.ignore()
            return
        position = event.position().toPoint() if hasattr(event, "position") else event.pos()
        target_index = len(self.order) - 1
        for index, candidate in enumerate(self.order):
            card = self.cards.get(candidate)
            if card is None:
                continue
            center = card.geometry().center()
            if position.y() < center.y() or (
                abs(position.y() - center.y()) < 30 and position.x() < center.x()
            ):
                target_index = index
                break
        self.move_card(key, target_index)
        event.acceptProposedAction()

    def _pages(self):
        host = self.host
        try:
            item = host._current() if hasattr(host, "_current") else None
        except (AttributeError, KeyError, RuntimeError):
            item = None
        if item is not None and getattr(item, "result", None) is not None:
            pages = getattr(item.result, "logical_pages", None)
            if pages:
                return int(pages)
        plan = getattr(getattr(host, "map", None), "plan", None)
        if plan is not None:
            pages = getattr(plan, "logical_pages", None)
            if pages:
                return int(pages)
            pages = getattr(plan, "pages", None)
            if pages:
                return len(pages)
        reader = getattr(host, "reader", None)
        doc = getattr(reader, "doc", None)
        if doc is not None and hasattr(doc, "pageCount"):
            try:
                return int(doc.pageCount())
            except RuntimeError:
                return 0
        return 0

    def _sheets(self):
        host = self.host
        try:
            item = host._current() if hasattr(host, "_current") else None
        except (AttributeError, KeyError, RuntimeError):
            item = None
        if item is not None and getattr(item, "result", None) is not None:
            sheets = getattr(item.result, "sheets", None)
            if sheets:
                return int(sheets)
        plan = getattr(getattr(host, "map", None), "plan", None)
        if plan is not None:
            sheets = getattr(plan, "sheets", None)
            if sheets is not None:
                try:
                    return len(sheets)
                except TypeError:
                    return int(sheets or 0)
        return 0

    def _ink_coverage(self):
        host = self.host
        try:
            item = host._current() if hasattr(host, "_current") else None
        except (AttributeError, KeyError, RuntimeError):
            item = None
        stats = getattr(getattr(item, "result", None), "stats", None) if item is not None else None
        if isinstance(stats, dict):
            for key in ("ink_coverage", "ink_coverage_percent", "coverage"):
                value = stats.get(key)
                if isinstance(value, (int, float)):
                    return max(0.0, min(100.0, float(value)))
        job = getattr(host, "job", None)
        if job is None:
            return 0.0
        content = getattr(job, "content", None)
        body = float(getattr(content, "body_size_pt", None) or 7.5)
        columns = int(getattr(content, "columns", None) or 1)
        gap = float(getattr(content, "block_gap_mm", None) or 0.9)
        estimate = 5.0 + body * 0.55 + columns * 0.9 + min(4.0, gap * 0.6)
        extra = len(str(getattr(getattr(job, "css", None), "extra_css", "") or ""))
        estimate += min(8.0, extra / 180.0)
        return round(max(0.5, min(95.0, estimate)), 1)

    def _build_seconds(self):
        return getattr(self.host, "last_build_seconds", None)

    def _findings(self):
        preflight = getattr(self.host, "preflight", None)
        items = getattr(preflight, "items", None)
        if items is not None and hasattr(items, "count"):
            try:
                return int(items.count())
            except RuntimeError:
                return 0
        return 0

    def _proof_diff(self):
        host = self.host
        try:
            current = host._current() if hasattr(host, "_current") else None
            previous_map = getattr(host, "previous", {}) or {}
            previous = previous_map.get(host.source()) if hasattr(host, "source") else None
        except (AttributeError, KeyError, RuntimeError):
            return 0
        if current is None or previous is None:
            return 0
        reading = tuple(getattr(current, "reading", ()) or ())
        old = tuple(getattr(previous, "reading", ()) or ())
        if not reading or not old:
            return 0
        length = max(len(reading), len(old))
        changed = sum(
            1
            for index in range(length)
            if (reading[index] if index < len(reading) else None)
            != (old[index] if index < len(old) else None)
        )
        return int(round((changed / length) * 100))

    def _display(self, key, value):
        if key == "pages":
            return f"{int(value)}"
        if key == "sheets":
            return f"{int(value)}"
        if key == "ink_coverage":
            return f"{float(value):.1f}%"
        if key == "build_time":
            return "—" if value is None else f"{float(value):.1f} s"
        if key == "preflight_findings":
            return f"{int(value)}"
        if key == "proof_diff":
            return f"{int(value)}%"
        return str(value)

    def _numeric(self, key, value):
        if key == "build_time":
            return float(value) if value is not None else 0.0
        if key in ("pages", "sheets", "preflight_findings", "proof_diff"):
            return float(int(value))
        return float(value)

    def refresh_metrics(self):
        if self._updating:
            return self.metrics
        self._updating = True
        try:
            values = {
                "pages": self._pages(),
                "sheets": self._sheets(),
                "ink_coverage": self._ink_coverage(),
                "build_time": self._build_seconds(),
                "preflight_findings": self._findings(),
                "proof_diff": self._proof_diff(),
            }
            self.metrics = values
            for key in DEFAULT_ORDER:
                value = values.get(key)
                numeric = self._numeric(key, value)
                history = self.histories.setdefault(key, [])
                if not history or history[-1] != numeric:
                    history.append(numeric)
                    if len(history) > 40:
                        del history[:-40]
                card = self.cards.get(key)
                if card is not None:
                    card.set_metric(self._display(key, value), numeric, history)
        finally:
            self._updating = False
        return self.metrics

    def jump_to(self, metric):
        host = self.host
        if metric in ("pages", "sheets", "proof_diff"):
            dock = getattr(host, "proof_dock", None)
            if dock is not None:
                dock.show()
                dock.raise_()
        elif metric == "ink_coverage":
            dock = getattr(host, "style_settings_dock", None) or getattr(host, "style_dock", None)
            if dock is not None:
                dock.show()
                dock.raise_()
        elif metric == "build_time":
            dock = getattr(host, "console_dock", None)
            if dock is not None:
                dock.show()
                dock.raise_()
        elif metric == "preflight_findings":
            preflight = getattr(host, "preflight", None)
            preview = getattr(host, "preview", None)
            if preflight is not None and preview is not None:
                preview.setCurrentWidget(preflight)
        self.status.setText(
            f"Jumped · {METRIC_LABELS.get(metric, (metric,))[0]} ({self._display(metric, self.metrics.get(metric))})"
        )
        if hasattr(host, "_report"):
            host._report(f"Metric dashboard · jumped to {METRIC_LABELS.get(metric, (metric,))[0]}")
        return True


class MetricDashboardMixin:
    """Adds the dockable Metric dashboard and keeps cards live."""

    def _init_metric_dashboard(self):
        self.last_build_seconds = None
        self.metric_dashboard_panel = MetricDashboardPanel(self)
        self.metric_dashboard = self.metric_dashboard_panel
        box = QDockWidget("Metric dashboard", self)
        box.setObjectName("metrics_dashboard_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.metric_dashboard_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        box.visibilityChanged.connect(
            lambda visible: self.metric_dashboard_panel.refresh_metrics() if visible else None
        )
        self.metrics_dashboard_dock = box
        self.metric_dashboard_action = box.toggleViewAction()
        self.metric_dashboard_action.setText("Metric dashboard")
        self.metric_dashboard_action.setToolTip(
            "Dockable metric cards with live values and sparklines"
        )
        self.metric_dashboard_action.setObjectName("metricDashboardAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.metric_dashboard_action)
        settings = getattr(self, "settings", None)
        if settings is not None and hasattr(settings, "job_changed"):
            settings.job_changed.connect(lambda: self.metric_dashboard_panel.refresh_metrics())


__all__ = [
    "DEFAULT_ORDER",
    "METRIC_LABELS",
    "MetricCard",
    "MetricDashboardMixin",
    "MetricDashboardPanel",
    "Sparkline",
]
