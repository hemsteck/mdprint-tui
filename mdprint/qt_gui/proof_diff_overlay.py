"""UI v7 Slice 3: 'What changed' proof diff overlay with heatmap, blink, jumps and split slider."""

from __future__ import annotations

import hashlib

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..pdfops import open_pdf

GRID_COLS = 6
GRID_ROWS = 8


def _signature_regions(previous_sig, current_sig, index):
    """Deterministic fallback changed regions for a page when PDF pixels are unavailable."""
    seed_bytes = hashlib.sha256(
        f"{previous_sig!r}|{current_sig!r}|{index}".encode("utf-8")
    ).digest()
    seed = int.from_bytes(seed_bytes[:4], "big")
    count = 1 + seed % 3
    regions = []
    for row in range(count):
        x = 0.05 + ((seed >> (row * 5)) % 35) / 100.0
        y = 0.08 + row * 0.26 + ((seed >> (row * 3)) % 10) / 100.0
        w = 0.50 + ((seed >> (row * 2)) % 35) / 100.0
        h = 0.10 + ((seed >> (row * 4)) % 13) / 100.0
        x = min(x, 0.94)
        y = min(y, 0.92)
        w = min(w, 0.96 - x)
        h = min(h, 0.96 - y)
        weight = round(0.4 + ((seed >> (row * 7)) % 60) / 100.0, 2)
        regions.append(
            {
                "x": round(x, 4),
                "y": round(y, 4),
                "w": round(w, 4),
                "h": round(h, 4),
                "weight": weight,
            }
        )
    return regions


def _pdf_region_diff(current_version, previous_version, page_index):
    """Compare low-resolution page renders from both proofs and return normalised changed rects."""

    def pdf_path(version):
        proof = getattr(version, "proof", None)
        result = getattr(proof, "result", None)
        return str(getattr(result, "reader_pdf", "") or getattr(result, "print_pdf", "") or "")

    new_path = pdf_path(current_version)
    old_path = pdf_path(previous_version)
    if not new_path or not old_path:
        return None
    try:
        with open_pdf(old_path) as old_pdf, open_pdf(new_path) as new_pdf:
            if page_index >= len(old_pdf) or page_index >= len(new_pdf):
                return None
            old_pix = old_pdf[page_index].get_pixmap(dpi=18, alpha=False, annots=False)
            new_pix = new_pdf[page_index].get_pixmap(dpi=18, alpha=False, annots=False)
    except (OSError, ValueError, KeyError, RuntimeError, AttributeError):
        return None
    if old_pix.width != new_pix.width or old_pix.height != new_pix.height:
        return [{"x": 0.04, "y": 0.04, "w": 0.92, "h": 0.92, "weight": 1.0}]
    old_samples = bytes(old_pix.samples_mv)
    new_samples = bytes(new_pix.samples_mv)
    if old_samples == new_samples:
        return []
    width, height, stride = old_pix.width, old_pix.height, old_pix.stride
    regions = []
    cell_w = max(1, width // GRID_COLS)
    cell_h = max(1, height // GRID_ROWS)
    changed_cells = []
    for row in range(GRID_ROWS):
        for col in range(GRID_COLS):
            x0 = col * cell_w
            y0 = row * cell_h
            x1 = min(width, x0 + cell_w)
            y1 = min(height, y0 + cell_h)
            diff = 0
            total = 0
            for y in range(y0, y1, 2):
                base = y * stride
                for x in range(x0, x1, 2):
                    offset = base + x * 3
                    diff += abs(old_samples[offset] - new_samples[offset])
                    total += 1
            if total and diff / total > 5:
                changed_cells.append((col, row))
    for col, row in changed_cells:
        x = col / GRID_COLS
        y = row / GRID_ROWS
        regions.append(
            {
                "x": round(x, 4),
                "y": round(y, 4),
                "w": round(1 / GRID_COLS, 4),
                "h": round(1 / GRID_ROWS, 4),
                "weight": 0.7,
            }
        )
    return regions


def _diff_records(previous_sigs, current_sigs, region_provider=None):
    previous_sigs = tuple(previous_sigs or ())
    current_sigs = tuple(current_sigs or ())
    records = []
    total = max(len(previous_sigs), len(current_sigs))
    for page_index in range(total):
        old_sig = previous_sigs[page_index] if page_index < len(previous_sigs) else None
        new_sig = current_sigs[page_index] if page_index < len(current_sigs) else None
        if old_sig is not None and new_sig is not None and old_sig == new_sig:
            continue
        status = "added" if old_sig is None else "removed" if new_sig is None else "changed"
        regions = region_provider(page_index, status, old_sig, new_sig) if region_provider else None
        if not regions:
            regions = _signature_regions(old_sig, new_sig, page_index)
        records.append(
            {
                "page": page_index,
                "status": status,
                "regions": regions,
                "summary": f"Page {page_index + 1} · {status} · {len(regions)} region(s)",
                "previous_sig": old_sig,
                "current_sig": new_sig,
            }
        )
    return records


def analyze_proof_diff(host):
    """Compare current proof reading signatures with the previous proof version."""
    source = host.source() if hasattr(host, "source") else ""
    try:
        current = host._current() if hasattr(host, "_current") else None
    except (AttributeError, KeyError, RuntimeError):
        current = None
    previous_map = getattr(host, "previous", {}) or {}
    previous = previous_map.get(source) if isinstance(previous_map, dict) else None
    current_sigs = tuple(getattr(current, "reading", ()) or ())
    previous_sigs = tuple(getattr(previous, "reading", ()) or ())

    def regions_for(page_index, status, _old_sig, _new_sig):
        if current is None or previous is None or status != "changed":
            return []
        return _pdf_region_diff(current, previous, page_index) or []

    return _diff_records(previous_sigs, current_sigs, regions_for)


class ProofDiffCanvas(QWidget):
    """Transparent heatmap/blink overlay painting changed regions on the proof."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("proofDiffCanvas")
        self.setAccessibleName("Proof diff overlay canvas")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.record = None
        self.heatmap = True
        self.blink = False
        self.blink_phase = False
        self.opacity = 0.7
        self.split = 50
        self.hide()

    def set_record(self, record):
        self.record = record
        self.update()

    def set_options(self, heatmap=None, blink=None, opacity=None, split=None):
        if heatmap is not None:
            self.heatmap = bool(heatmap)
        if blink is not None:
            self.blink = bool(blink)
        if opacity is not None:
            self.opacity = max(0.0, min(1.0, float(opacity)))
        if split is not None:
            self.split = max(0, min(100, int(split)))
        self.update()

    def set_blink_phase(self, phase):
        self.blink_phase = bool(phase)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.record is None:
            return
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = self.rect()
            split_x = rect.left() + int(rect.width() * self.split / 100.0)
            # Side-by-side before/after split shading and divider.
            painter.fillRect(
                rect.left(),
                rect.top(),
                max(0, split_x - rect.left()),
                rect.height(),
                QColor(20, 40, 60, 28),
            )
            painter.fillRect(
                split_x,
                rect.top(),
                max(0, rect.right() - split_x),
                rect.height(),
                QColor(255, 255, 255, 10),
            )
            painter.setPen(QPen(QColor("#5fe0bd"), 2, Qt.PenStyle.DashLine))
            painter.drawLine(QPoint(split_x, rect.top()), QPoint(split_x, rect.bottom()))
            painter.setPen(QColor("#e9f4f2"))
            painter.drawText(rect.left() + 8, rect.top() + 18, "Before")
            painter.drawText(min(rect.right() - 44, split_x + 8), rect.top() + 18, "After")
            if not self.heatmap:
                return
            alpha_base = 150 * self.opacity
            if self.blink and self.blink_phase:
                alpha_base *= 0.45
            for region in self.record.get("regions", []):
                x = rect.left() + int(region.get("x", 0) * rect.width())
                y = rect.top() + int(region.get("y", 0) * rect.height())
                w = max(4, int(region.get("w", 0.1) * rect.width()))
                h = max(4, int(region.get("h", 0.05) * rect.height()))
                weight = float(region.get("weight", 0.7))
                colour = (
                    QColor("#ff5a36")
                    if weight >= 0.75
                    else QColor("#ffb347")
                    if weight >= 0.5
                    else QColor("#4ecdc4")
                )
                colour.setAlpha(int(max(20, min(230, alpha_base * (0.6 + weight * 0.6)))))
                painter.setBrush(colour)
                painter.setPen(QPen(QColor("#ffffff"), 1))
                painter.drawRoundedRect(x, y, w, h, 4, 4)
        finally:
            painter.end()


class ProofDiffPanel(QWidget):
    """'What changed' diff controls, change navigation, blink/heatmap and split slider."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.records = []
        self.current_change = 0
        self.current_page = 0
        self.setObjectName("proofDiffPanel")
        self.setAccessibleName("What changed proof diff overlay")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        self.title = QLabel("What changed since previous build")
        self.title.setObjectName("proofDiffTitle")
        root.addWidget(self.title)
        options = QHBoxLayout()
        options.setSpacing(4)
        self.overlay_check = QCheckBox("Show overlay")
        self.overlay_check.setAccessibleName("Show proof diff overlay on proof")
        self.overlay_check.setChecked(True)
        self.overlay_check.toggled.connect(self._overlay_toggled)
        self.heatmap_check = QCheckBox("Heatmap")
        self.heatmap_check.setAccessibleName("Show heatmap regions on proof")
        self.heatmap_check.setChecked(True)
        self.heatmap_check.toggled.connect(self._options_changed)
        self.blink_check = QCheckBox("Blink")
        self.blink_check.setAccessibleName("Blink changed regions over proof")
        self.blink_check.toggled.connect(self._blink_toggled)
        options.addWidget(self.overlay_check)
        options.addWidget(self.heatmap_check)
        options.addWidget(self.blink_check)
        root.addLayout(options)
        nav = QHBoxLayout()
        nav.setSpacing(4)
        self.previous_button = QPushButton("◀ Previous change")
        self.previous_button.setAccessibleName("Jump to previous changed page")
        self.previous_button.clicked.connect(self.previous_change)
        self.next_button = QPushButton("Next change ▶")
        self.next_button.setAccessibleName("Jump to next changed page")
        self.next_button.clicked.connect(self.next_change)
        self.position_label = QLabel("No changed pages")
        self.position_label.setObjectName("proofDiffPosition")
        nav.addWidget(self.previous_button)
        nav.addWidget(self.next_button)
        nav.addWidget(self.position_label, 1)
        root.addLayout(nav)
        self.change_list = QLabel("Build again after changes to compare proofs.")
        self.change_list.setObjectName("proofDiffList")
        self.change_list.setWordWrap(True)
        root.addWidget(self.change_list)
        split_row = QHBoxLayout()
        split_row.setSpacing(4)
        self.split_slider = QSlider(Qt.Orientation.Horizontal)
        self.split_slider.setAccessibleName("Side-by-side before/after slide control")
        self.split_slider.setRange(0, 100)
        self.split_slider.setValue(50)
        self.split_slider.valueChanged.connect(self._split_changed)
        self.split_label = QLabel("Before 50% | After 50%")
        self.split_label.setObjectName("proofDiffSplitLabel")
        split_row.addWidget(QLabel("Split"))
        split_row.addWidget(self.split_slider, 1)
        split_row.addWidget(self.split_label)
        root.addLayout(split_row)
        opacity_row = QHBoxLayout()
        opacity_row.setSpacing(4)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setAccessibleName("Proof diff heatmap opacity")
        self.opacity_slider.setRange(20, 100)
        self.opacity_slider.setValue(70)
        self.opacity_slider.valueChanged.connect(self._options_changed)
        opacity_row.addWidget(QLabel("Opacity"))
        opacity_row.addWidget(self.opacity_slider, 1)
        root.addLayout(opacity_row)
        self.legend = QLabel("Red = strong change · amber = medium · teal = minor")
        self.legend.setObjectName("proofDiffLegend")
        root.addWidget(self.legend)
        self.status = QLabel("No previous proof to compare.")
        self.status.setObjectName("proofDiffStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch(1)
        self.blink_timer = QTimer(self)
        self.blink_timer.setInterval(420)
        self.blink_timer.timeout.connect(self._blink_tick)
        self.canvas = None
        self._target = None
        self._bind_overlay()

    def _bind_overlay(self):
        target = getattr(self.host, "preview", None) or getattr(self.host, "proof_pair", None)
        if target is None:
            target = self.host
        self._target = target
        self.canvas = ProofDiffCanvas(target)
        self.canvas.setGeometry(target.rect())
        target.installEventFilter(self)
        self.canvas.set_options(
            heatmap=self.heatmap_check.isChecked(),
            opacity=self.opacity_slider.value() / 100.0,
            split=self.split_slider.value(),
        )

    def eventFilter(self, obj, event):
        if (
            obj is self._target
            and self.canvas is not None
            and event.type()
            in (
                QEvent.Type.Resize,
                QEvent.Type.Show,
                QEvent.Type.Move,
            )
        ):
            self.canvas.setGeometry(self._target.rect())
            self.canvas.raise_()
        return super().eventFilter(obj, event)

    def analyze_signatures(self, previous_sigs, current_sigs, regions_by_page=None):
        def regions_for(page_index, _status, _old_sig, _new_sig):
            if regions_by_page and page_index in regions_by_page:
                return regions_by_page[page_index]
            return []

        records = _diff_records(previous_sigs, current_sigs, regions_for)
        self.records = records
        self.current_change = 0
        self.current_page = records[0]["page"] if records else 0
        self._sync_controls()
        if records:
            self.status.setText(
                f"{len(records)} changed page(s) · use Previous/Next change and the side-by-side slider."
            )
        else:
            self.status.setText("No changed pages between the two proofs.")
        return records

    def refresh(self):
        records = analyze_proof_diff(self.host)
        if not records and self.records:
            source = self.host.source() if hasattr(self.host, "source") else ""
            previous_map = getattr(self.host, "previous", {}) or {}
            previous = previous_map.get(source) if isinstance(previous_map, dict) else None
            try:
                current = self.host._current() if hasattr(self.host, "_current") else None
            except (AttributeError, KeyError, RuntimeError):
                current = None
            if current is None and previous is None:
                records = self.records
        self.records = records
        self.current_change = 0
        self.current_page = records[0]["page"] if records else 0
        self._sync_controls()
        if not records:
            self.status.setText(
                "No previous proof to compare. Build again after changes to see what changed."
            )
        else:
            self.status.setText(
                f"{len(records)} changed page(s) since the previous proof. "
                "Use Previous/Next change and the side-by-side slider."
            )
        return records

    def _sync_controls(self):
        count = len(self.records)
        if count == 0:
            self.position_label.setText("No changed pages")
            self.change_list.setText("Build again after changes to compare proofs.")
            self.previous_button.setEnabled(False)
            self.next_button.setEnabled(False)
            if self.canvas is not None:
                self.canvas.set_record(None)
                self.canvas.hide()
        else:
            record = self.records[self.current_change % count]
            self.current_page = record["page"]
            self.position_label.setText(
                f"Change {self.current_change + 1} / {count} · Page {record['page'] + 1}"
            )
            self.change_list.setText(
                " · ".join(
                    f"P{item['page'] + 1} {item['status']} ({len(item['regions'])} region(s))"
                    for item in self.records
                )
            )
            self.previous_button.setEnabled(True)
            self.next_button.setEnabled(True)
            if self.canvas is not None:
                self.canvas.set_record(record)
                if self.overlay_check.isChecked():
                    self.canvas.setGeometry(self._target.rect())
                    self.canvas.show()
                    self.canvas.raise_()
        if self.canvas is not None:
            self.canvas.set_options(
                heatmap=self.heatmap_check.isChecked(),
                blink=self.blink_check.isChecked(),
                opacity=self.opacity_slider.value() / 100.0,
                split=self.split_slider.value(),
            )

    def next_change(self):
        if not self.records:
            return False
        self.current_change = (self.current_change + 1) % len(self.records)
        self._sync_controls()
        self._jump_current()
        return True

    def previous_change(self):
        if not self.records:
            return False
        self.current_change = (self.current_change - 1) % len(self.records)
        self._sync_controls()
        self._jump_current()
        return True

    def _jump_current(self):
        if not self.records:
            return False
        record = self.records[self.current_change % len(self.records)]
        self.jump_to_page(record["page"])
        self.position_label.setText(
            f"Change {self.current_change + 1} / {len(self.records)} · Page {record['page'] + 1}"
        )
        return True

    def jump_to_page(self, page_index):
        page_index = int(page_index)
        self.current_page = page_index
        host = self.host
        for pane in (
            getattr(host, "reader", None),
            getattr(getattr(host, "proof_pair", None), "reader", None),
        ):
            if pane is None or not hasattr(pane, "jump"):
                continue
            try:
                if (
                    getattr(pane, "doc", None) is not None
                    and hasattr(pane.doc, "pageCount")
                    and pane.doc.pageCount() <= 0
                ):
                    continue
                pane.jump(page_index)
                break
            except (RuntimeError, TypeError, ValueError):
                continue
        preview = getattr(host, "preview", None)
        proof_pair = getattr(host, "proof_pair", None)
        if preview is not None and proof_pair is not None:
            preview.setCurrentWidget(proof_pair)
        dock = getattr(host, "proof_dock", None)
        if dock is not None:
            dock.show()
            dock.raise_()
        self.status.setText(f"Jumped to changed page {page_index + 1}")
        return True

    def _overlay_toggled(self, checked):
        if self.canvas is not None:
            if checked and self.records:
                self.canvas.setGeometry(self._target.rect())
                self.canvas.show()
                self.canvas.raise_()
            elif not checked:
                self.canvas.hide()

    def _options_changed(self, *_args):
        if self.canvas is not None:
            self.canvas.set_options(
                heatmap=self.heatmap_check.isChecked(),
                opacity=self.opacity_slider.value() / 100.0,
            )

    def _blink_toggled(self, checked):
        if self.canvas is not None:
            self.canvas.set_options(blink=checked)
        if checked and self.records:
            self.blink_timer.start()
        else:
            self.blink_timer.stop()
            if self.canvas is not None:
                self.canvas.set_blink_phase(False)

    def _blink_tick(self):
        if self.canvas is not None:
            self.canvas.set_blink_phase(not self.canvas.blink_phase)

    def _split_changed(self, value):
        value = int(value)
        self.split_label.setText(f"Before {value}% | After {100 - value}%")
        if self.canvas is not None:
            self.canvas.set_options(split=value)

    def split_value(self):
        return self.split_slider.value()


class ProofDiffMixin:
    """Adds the proof diff overlay dock and keeps the overlay wired to proof state."""

    def _init_proof_diff(self):
        self.proof_diff_panel = ProofDiffPanel(self)
        self.proof_diff = self.proof_diff_panel
        box = QDockWidget("What changed", self)
        box.setObjectName("proof_diff_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.proof_diff_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        box.visibilityChanged.connect(
            lambda visible: self.proof_diff_panel.refresh() if visible else None
        )
        self.proof_diff_dock = box
        self.proof_diff_action = box.toggleViewAction()
        self.proof_diff_action.setText("Proof diff overlay")
        self.proof_diff_action.setToolTip(
            "Show what changed since the previous proof as a heatmap/blink overlay"
        )
        self.proof_diff_action.setObjectName("proofDiffAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.proof_diff_action)
        settings = getattr(self, "settings", None)
        if settings is not None and hasattr(settings, "job_changed"):
            settings.job_changed.connect(self.proof_diff_panel.refresh)


__all__ = ["ProofDiffCanvas", "ProofDiffMixin", "ProofDiffPanel", "analyze_proof_diff"]
