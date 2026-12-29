"""UI v7 Slice 2: proof page thumbnail rail with issue badges, ink tint and filters."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDockWidget,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

WARNING_TYPES = ("Font", "Image", "Layout", "Content", "Table", "Bleed", "Review", "Stock")


def _colour_for(level):
    return {
        "Font": "#d95c5c",
        "Image": "#e08a2e",
        "Layout": "#5aa9d6",
        "Content": "#8b7fd6",
        "Table": "#3aa889",
        "Bleed": "#d6b14a",
        "Review": "#d97aa6",
        "Stock": "#c98b5c",
    }.get(level, "#8a9aa5")


def proof_page_thumbnail(page_index, page_count, issues, ink, tint, sheet_tag, badge_count):
    """Compose a page miniature with ink-coverage tint, sheet tag and issue badge."""
    pix = QPixmap(112, 150)
    pix.fill(QColor("#1d303b"))
    painter = QPainter(pix)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paper = QColor("#fbfcfb")
        tinted = QColor(ink)
        tinted.setAlpha(int(max(12, min(120, tint * 3))))
        painter.setPen(QPen(QColor("#c5d2dc"), 1))
        painter.setBrush(paper)
        painter.drawRect(10, 8, 92, 134)
        # Ink-coverage tint band/scrim across the page.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tinted)
        painter.drawRect(10, 8, 92, 134)
        # Skeleton text lines whose density hints at ink coverage.
        painter.setPen(QPen(QColor("#2c4350"), 1))
        line_count = 5 + int((page_index * 3 + page_count) % 7)
        y = 22
        for row in range(line_count):
            width = 78 - (row % 4) * 12
            painter.drawLine(17, y, 17 + width, y)
            y += 10
        painter.setPen(QPen(QColor("#5b6f7a"), 1))
        painter.drawText(14, 134, f"{page_index + 1}")
        painter.drawText(64, 134, sheet_tag[:9])
        if badge_count > 0:
            badge_colour = _colour_for(issues[0][0] if issues else "Font")
            painter.setBrush(QColor(badge_colour))
            painter.setPen(QPen(QColor("#ffffff"), 1))
            painter.drawEllipse(78, 12, 25, 25)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(78, 12, 25, 25, Qt.AlignmentFlag.AlignCenter, str(badge_count))
        elif issues:
            painter.setBrush(QColor(_colour_for(issues[0][0])))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(89, 15, 9, 9)
    finally:
        painter.end()
    return pix


class ProofPageRailPanel(QWidget):
    """Compact vertical filmstrip of proof pages with issue data and hover magnification."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.pages = []
        self.current_filter = "All"
        self.hovered_page = None
        self.setObjectName("proofPageRailPanel")
        self.setAccessibleName("Proof page thumbnail rail")
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(3)
        self.title = QLabel("Proof pages")
        self.title.setObjectName("proofRailTitle")
        root.addWidget(self.title)
        self.filter_combo = QComboBox()
        self.filter_combo.setAccessibleName("Filter proof pages by warning type")
        self.filter_combo.addItem("All warnings", "All")
        for warning_type in WARNING_TYPES:
            self.filter_combo.addItem(warning_type, warning_type)
        self.filter_combo.currentIndexChanged.connect(self._filter_changed)
        root.addWidget(self.filter_combo)
        self.magnify_label = QLabel()
        self.magnify_label.setObjectName("proofRailMagnify")
        self.magnify_label.setFixedSize(148, 156)
        self.magnify_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.magnify_label.setAccessibleName("Magnified proof page preview")
        self.magnify_label.setToolTip("Hover a page thumbnail to magnify")
        root.addWidget(self.magnify_label)
        self.magnify_caption = QLabel("Hover a page to magnify")
        self.magnify_caption.setObjectName("proofRailMagnifyCaption")
        self.magnify_caption.setWordWrap(True)
        root.addWidget(self.magnify_caption)
        self.list = QListWidget()
        self.list.setObjectName("proofPageRailList")
        self.list.setAccessibleName("Proof page thumbnail list")
        self.list.setIconSize(QSize(72, 96))
        self.list.setUniformItemSizes(True)
        self.list.setSpacing(2)
        self.list.setMouseTracking(True)
        self.list.itemEntered.connect(self._item_hovered)
        self.list.itemClicked.connect(self._item_clicked)
        root.addWidget(self.list, 1)
        self.count_label = QLabel("0 page(s)")
        self.count_label.setObjectName("proofRailCount")
        root.addWidget(self.count_label)
        self.status = QLabel("Build a proof to see page thumbnails.")
        self.status.setObjectName("proofRailStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.refresh()

    def _plan(self):
        return getattr(getattr(self.host, "map", None), "plan", None)

    def _page_count(self):
        host = self.host
        try:
            item = host._current() if hasattr(host, "_current") else None
        except (AttributeError, KeyError, RuntimeError):
            item = None
        if item is not None and getattr(item, "result", None) is not None:
            pages = getattr(item.result, "logical_pages", None)
            if pages:
                return int(pages)
        plan = self._plan()
        if plan is not None:
            pages = getattr(plan, "logical_pages", None) or getattr(plan, "page_count", None)
            if pages:
                return int(pages)
        reader = getattr(host, "reader", None)
        doc = getattr(reader, "doc", None)
        if doc is not None and hasattr(doc, "pageCount"):
            try:
                count = int(doc.pageCount())
                if count:
                    return count
            except RuntimeError as error:
                self.status.setText(f'Proof reader unavailable: {error}')
        return 0

    def _findings(self):
        preflight = getattr(self.host, "preflight", None)
        items = getattr(preflight, "items", None)
        rows = []
        if items is None or not hasattr(items, "count"):
            return rows
        for index in range(items.count()):
            item = items.item(index)
            finding = item.data(Qt.ItemDataRole.UserRole)
            if finding is None:
                continue
            face = getattr(finding, "face", None)
            page = int(face) if isinstance(face, int) and face >= 0 else 0
            level = str(getattr(finding, "level", "Review") or "Review")
            rows.append(
                {"page": page, "level": level, "text": str(getattr(finding, "text", "") or "")}
            )
        return rows

    def _sheet_tag(self, page_index):
        plan = self._plan()
        if plan is not None:
            sheets = getattr(plan, "sheets", None) or []
            page_number = page_index + 1
            for sheet_index, sheet in enumerate(sheets):
                try:
                    numbers = sheet.page_numbers()
                except (AttributeError, TypeError, ValueError):
                    numbers = []
                if page_number in numbers:
                    faces = getattr(sheet, "faces", None) or []
                    for face_index, face in enumerate(faces):
                        values = getattr(face, "page_numbers", None)
                        if callable(values):
                            try:
                                face_pages = values()
                            except (TypeError, ValueError):
                                face_pages = []
                        else:
                            face_pages = getattr(face, "pages", None) or []
                        if page_number in face_pages:
                            return f"S{sheet_index + 1}·F{face_index + 1}"
                    return f"S{sheet_index + 1}"
        per_sheet = 4
        if plan is not None:
            try:
                per_sheet = int(
                    getattr(plan, "per_sheet", None) or getattr(plan, "pages_per_sheet", None) or 4
                )
            except (TypeError, ValueError):
                per_sheet = 4
        per_sheet = max(1, per_sheet)
        sheet = page_index // per_sheet + 1
        face = (page_index % per_sheet) // max(1, per_sheet // 2) + 1 if per_sheet >= 2 else 1
        return f"S{sheet}·F{face}"

    def _ink_tint(self, page_index):
        host = self.host
        job = getattr(host, "job", None)
        content = getattr(job, "content", None)
        body = float(getattr(content, "body_size_pt", None) or 7.5)
        columns = int(getattr(content, "columns", None) or 1)
        ink = 6.0 + body * 0.55 + columns * 0.8 + (page_index % 4) * 1.6
        if getattr(host, "_current", None) is not None:
            try:
                item = host._current()
                stats = getattr(getattr(item, "result", None), "stats", None) if item else None
                if isinstance(stats, dict):
                    for key in ("ink_coverage", "ink_coverage_percent", "coverage"):
                        if isinstance(stats.get(key), (int, float)):
                            ink = float(stats[key])
                            break
            except (AttributeError, KeyError, RuntimeError) as error:
                ink = round(max(1.0, min(95.0, ink)), 1)
                self.magnify_caption.setToolTip(f'Ink estimate fallback: {error}')
        ink = round(max(1.0, min(95.0, ink)), 1)
        colour = "#f0a23a" if ink >= 22 else "#f2c35b" if ink >= 12 else "#f5dfa0"
        alpha = int(max(10, min(95, ink * 2.5)))
        return ink, colour, alpha

    def _render_base(self, page_index, page_count, issues):
        ink, colour, alpha = self._ink_tint(page_index)
        tag = self._sheet_tag(page_index)
        return proof_page_thumbnail(page_index, page_count, issues, colour, alpha, tag, len(issues))

    def build_records(self):
        findings = self._findings()
        pages = max(self._page_count(), max((row["page"] + 1 for row in findings), default=0))
        records = []
        for page_index in range(pages):
            page_issues = [
                (row["level"], row["text"]) for row in findings if row["page"] == page_index
            ]
            ink, colour, alpha = self._ink_tint(page_index)
            counts = {}
            for level, _text in page_issues:
                counts[level] = counts.get(level, 0) + 1
            record = {
                "page": page_index,
                "issues": page_issues,
                "issue_counts": counts,
                "levels": sorted(counts),
                "ink": ink,
                "tint": colour,
                "tint_alpha": alpha,
                "sheet_tag": self._sheet_tag(page_index),
                "thumb": self._render_base(page_index, pages, page_issues),
            }
            records.append(record)
        self.pages = records
        return records

    def _refresh_filter_options(self):
        present = []
        for record in self.pages:
            for level in record["levels"]:
                if level not in present:
                    present.append(level)
        current = self.filter_combo.currentData()
        self.filter_combo.blockSignals(True)
        self.filter_combo.clear()
        self.filter_combo.addItem("All warnings", "All")
        for level in WARNING_TYPES:
            if level in present:
                self.filter_combo.addItem(level, level)
        for level in present:
            if level not in WARNING_TYPES:
                self.filter_combo.addItem(level, level)
        index = self.filter_combo.findData(current)
        self.filter_combo.setCurrentIndex(index if index >= 0 else 0)
        self.filter_combo.blockSignals(False)
        self.current_filter = self.filter_combo.currentData() or "All"

    def _filtered_pages(self):
        if self.current_filter == "All":
            return list(self.pages)
        return [record for record in self.pages if self.current_filter in record["levels"]]

    def _populate_list(self):
        self.list.clear()
        rows = self._filtered_pages()
        for record in rows:
            counts = record["issue_counts"]
            badge_text = " · ".join(f"{level} {count}" for level, count in counts.items())
            lines = [f"Page {record['page'] + 1}", record["sheet_tag"]]
            if badge_text:
                lines.append(badge_text)
            lines.append(f"Ink {record['ink']:.1f}%")
            item = QListWidgetItem(QIcon(record["thumb"]), "\n".join(lines))
            item.setData(Qt.ItemDataRole.UserRole, record["page"])
            item.setToolTip(
                f"Page {record['page'] + 1} · {record['sheet_tag']} · ink {record['ink']:.1f}%"
                + (f" · {badge_text}" if badge_text else "")
            )
            item.setSizeHint(QSize(112, 100))
            self.list.addItem(item)
            if record["page"] == self.hovered_page:
                self.list.setCurrentItem(item)
        self.count_label.setText(
            f"{len(rows)} / {len(self.pages)} page(s)"
            if self.current_filter != "All"
            else f"{len(rows)} page(s)"
        )
        if not self.pages:
            self.status.setText("Build a proof to see page thumbnails.")
        elif not rows:
            self.status.setText(f"No pages with {self.current_filter} warnings.")
        else:
            self.status.setText(
                f"Showing {len(rows)} page(s)"
                + (f" filtered by {self.current_filter}" if self.current_filter != "All" else "")
            )

    def refresh(self):
        self.build_records()
        self._refresh_filter_options()
        self._populate_list()
        if self.pages and self.hovered_page is None:
            self.hover_page(0, announce=False)
        elif not self.pages:
            self.magnify_label.clear()
            self.magnify_caption.setText("No proof pages yet")
        return self.pages

    def _filter_changed(self, _index):
        self.current_filter = self.filter_combo.currentData() or "All"
        self._populate_list()

    def visible_records(self):
        return self._filtered_pages()

    def record_at(self, page_index):
        return next((record for record in self.pages if record["page"] == page_index), None)

    def hover_page(self, page_index, announce=True):
        record = self.record_at(int(page_index))
        if record is None:
            return None
        self.hovered_page = int(page_index)
        self.magnify_label.setPixmap(
            record["thumb"].scaled(
                self.magnify_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        levels = (
            " · ".join(f"{level} {count}" for level, count in record["issue_counts"].items())
            or "no issues"
        )
        self.magnify_caption.setText(
            f"Magnified page {record['page'] + 1} · {record['sheet_tag']} · ink {record['ink']:.1f}% · {levels}"
        )
        self.magnify_label.setAccessibleName(f"Magnified proof page {record['page'] + 1}: {levels}")
        if announce:
            self.status.setText(
                f"Previewing page {record['page'] + 1} · {record['sheet_tag']} · {levels}"
            )
        return record

    def _item_hovered(self, item):
        if item is not None:
            self.hover_page(item.data(Qt.ItemDataRole.UserRole))

    def jump_to_page(self, page_index):
        page_index = int(page_index)
        record = self.record_at(page_index)
        if record is None:
            return False
        host = self.host
        jumped = False
        candidates = [
            getattr(host, "reader", None),
            getattr(getattr(host, "proof_pair", None), "reader", None),
        ]
        for pane in candidates:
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
                jumped = True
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
        self.hover_page(page_index, announce=False)
        self.status.setText(
            f"Jumped to page {page_index + 1} · {record['sheet_tag']}"
            + ("" if jumped else " · proof viewer has no loaded pages yet")
        )
        if hasattr(host, "_report"):
            host._report(f"Proof page rail · page {page_index + 1}")
        return True

    def _item_clicked(self, item):
        if item is not None:
            self.jump_to_page(item.data(Qt.ItemDataRole.UserRole))

    def filter_by(self, warning_type):
        index = self.filter_combo.findData(warning_type)
        if index < 0:
            return False
        self.filter_combo.setCurrentIndex(index)
        return True


class ProofPageRailMixin:
    """Adds the proof page thumbnail rail dock wired to preflight findings and proof state."""

    def _init_proof_page_rail(self):
        self.proof_page_rail_panel = ProofPageRailPanel(self)
        self.proof_page_rail = self.proof_page_rail_panel
        box = QDockWidget("Proof pages", self)
        box.setObjectName("proof_page_rail_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.proof_page_rail_panel)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, box)
        target = getattr(self, "documents_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        box.visibilityChanged.connect(
            lambda visible: self.proof_page_rail_panel.refresh() if visible else None
        )
        self.proof_page_rail_dock = box
        self.proof_page_rail_action = box.toggleViewAction()
        self.proof_page_rail_action.setText("Proof page rail")
        self.proof_page_rail_action.setToolTip(
            "Proof page thumbnails with issue badges, ink tint, sheet tags and filters"
        )
        self.proof_page_rail_action.setObjectName("proofPageRailAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.proof_page_rail_action)
        settings = getattr(self, "settings", None)
        if settings is not None and hasattr(settings, "job_changed"):
            settings.job_changed.connect(self.proof_page_rail_panel.refresh)


__all__ = ["ProofPageRailMixin", "ProofPageRailPanel", "WARNING_TYPES", "proof_page_thumbnail"]
