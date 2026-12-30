"""Workbench v10 panels: dense-table planner UI (122), source inbox (131), worksheet generator (133)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import table_continuation as tc
from .. import v10_tools
from .v10_overlays import LayoutInspectorOverlay, ProofLoupe, StoryboardPanel


def _dock(host, attr):
    return getattr(host, attr, None)


class DenseTablePlannerPanel(QWidget):
    """Item 122: visual dense-table chunk editor with undo/history."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.undo_stack = []
        self.redo_stack = []
        self.setObjectName("denseTablePlannerPanel")
        self.setAccessibleName("Dense-table continuation planner UI")
        root = QVBoxLayout(self)
        root.addWidget(QLabel("Dense-table continuation planner"))
        row = QHBoxLayout()
        self.rows_spin = QSpinBox()
        self.rows_spin.setRange(1, 100)
        self.rows_spin.setValue(12)
        self.rows_spin.setAccessibleName("Rows per continuation chunk")
        self.rows_spin.valueChanged.connect(self.refresh)
        self.prose_edit = QLineEdit("{marker} — rows {start}–{end} of {total}.")
        self.prose_edit.setAccessibleName("Companion prose template")
        self.prose_edit.textChanged.connect(self.refresh)
        row.addWidget(QLabel("Rows"))
        row.addWidget(self.rows_spin)
        row.addWidget(QLabel("Prose"))
        row.addWidget(self.prose_edit, 1)
        root.addLayout(row)
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setAccessibleName("Repeated header and companion prose preview")
        root.addWidget(self.preview, 1)
        buttons = QHBoxLayout()
        self.apply_button = QPushButton("Apply to Markdown")
        self.apply_button.setAccessibleName("Apply dense table chunks to Markdown")
        self.apply_button.clicked.connect(self.apply_to_markdown)
        self.undo_button = QPushButton("Undo")
        self.undo_button.setAccessibleName("Undo dense-table rewrite")
        self.undo_button.clicked.connect(self.undo)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.undo_button)
        buttons.addStretch(1)
        root.addLayout(buttons)
        self.status = QLabel("Open a Markdown file to plan dense-table continuations.")
        root.addWidget(self.status)
        self.refresh()

    def source_path(self):
        source = self.host.source() if callable(getattr(self.host, "source", None)) else ""
        return Path(source) if source else None

    def _source_text(self):
        path = self.source_path()
        return path.read_text(encoding="utf-8") if path and path.is_file() else ""

    def _plan(self, text=None):
        text = self._source_text() if text is None else text
        plan = tc.plan_dense_tables(text, rows_per_page=self.rows_spin.value())
        template = self.prose_edit.text()
        for item in plan["continuations"]:
            try:
                item["companion_prose"] = template.format(
                    marker=item["marker"],
                    table=item["table_index"],
                    start=item["start_row"] + 1,
                    end=item["end_row"] + 1,
                    total=plan["tables"][item["table_index"] - 1]["total_rows"],
                    caption=plan["tables"][item["table_index"] - 1]["caption"],
                )
            except (KeyError, IndexError, ValueError):
                item["companion_prose"] = item["companion_prose"]
        return plan

    def refresh(self):
        text = self._source_text()
        plan = self._plan(text)
        chunks = sum(len(t["chunks"]) for t in plan["tables"])
        self.preview.setPlainText(
            "Mixed-width bands: "
            + ", ".join(
                f"#{t['index']} ({', '.join(str(b['columns']) for b in t['bands'])})"
                for t in plan["tables"]
                if t["mixed_width"]
            )
            + "\n"
            + "Dense tables: "
            + ", ".join(f"#{i}" for i in plan["dense_tables"])
            + "\n"
            + "Chunks: "
            + str(chunks)
            + " · markers: "
            + str(plan["marker_count"])
            + "\n\n"
            + "\n".join(
                c.get("companion_prose") or c.get("marker")
                for t in plan["tables"]
                for c in t["chunks"]
                if c.get("marker")
            )
        )
        self.status.setText(
            tc.continuation_summary(plan) + f" · {len(self.undo_stack)} undo step(s)"
        )
        return plan

    def preview_text(self, text):
        return tc.rewrite_dense_tables(text, self._plan(text))

    def apply_to_markdown(self):
        path = self.source_path()
        if path is None or not path.is_file():
            self.status.setText("Open a Markdown file first.")
            return False
        original = path.read_text(encoding="utf-8")
        rewritten = self.preview_text(original)
        if rewritten == original:
            self.status.setText("No dense tables to rewrite.")
            return False
        self.undo_stack.append(original)
        path.write_text(rewritten, encoding="utf-8")
        self.refresh()
        self.status.setText(f"Applied dense-table chunks to {path.name} · undo available")
        if hasattr(self.host, "record_activity"):
            self.host.record_activity(
                "table", "Dense-table continuation", f"{self.rows_spin.value()} rows per chunk"
            )
        return True

    def undo(self):
        path = self.source_path()
        if not self.undo_stack or path is None:
            self.status.setText("Nothing to undo.")
            return False
        text = self.undo_stack.pop()
        path.write_text(text, encoding="utf-8")
        self.refresh()
        self.status.setText(f"Undid dense-table rewrite for {path.name}")
        return True


class SourceInboxPanel(QWidget):
    """Item 131: clip web/PDF/local sources into a Markdown inbox."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setObjectName("sourceInboxPanel")
        self.setAccessibleName("Web clipper and source inbox")
        root = QVBoxLayout(self)
        self.input = QLineEdit()
        self.input.setPlaceholderText("URL, HTML/text file, or PDF path")
        self.input.setAccessibleName("Web clip source URL or file path")
        root.addWidget(self.input)
        row = QHBoxLayout()
        self.clip_button = QPushButton("Clip to inbox")
        self.clip_button.setAccessibleName("Clip source into Markdown inbox")
        self.clip_button.clicked.connect(self.clip)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        self.import_button = QPushButton("Import to job")
        self.import_button.setAccessibleName("Import selected inbox items into job")
        self.import_button.clicked.connect(self.import_selected)
        for widget in (self.clip_button, self.refresh_button, self.import_button):
            row.addWidget(widget)
        root.addLayout(row)
        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.list.setAccessibleName("Inbox items")
        root.addWidget(self.list, 1)
        self.status = QLabel("Inbox: no items yet.")
        root.addWidget(self.status)
        self.refresh()

    def inbox_dir(self):
        source = self.host.source() if callable(getattr(self.host, "source", None)) else ""
        base = Path(source).parent if source else Path.cwd()
        return base / ".mdprint-inbox"

    def clip(self, source=None, opener=None):
        value = str(source if source is not None else self.input.text()).strip()
        if not value:
            self.status.setText("Enter a URL or file path.")
            return None
        name = Path(value.split("?")[0]).stem or "clip"
        if value.startswith(("http://", "https://")):
            from urllib.parse import urlparse

            parsed = urlparse(value)
            name = (parsed.netloc + parsed.path).strip("/").replace("/", "-") or "clip"
        target = self.inbox_dir() / (
            "".join(ch for ch in name if ch.isalnum() or ch in "-_ .").strip() or "clip"
        )
        if target.suffix.lower() != ".md":
            target = target.with_suffix(".md")
        result = v10_tools.clip_source(value, target, opener=opener)
        self.refresh()
        self.status.setText(f"Clipped {result['title'] or target.name} · {target.name}")
        self.input.clear()
        return result

    def refresh(self):
        self.list.clear()
        items = v10_tools.inbox_items(self.inbox_dir())
        for item in items:
            entry = QListWidgetItem(
                f"{item['title']} · {item['date'] or 'no date'} · {item['words']} words"
            )
            entry.setData(Qt.ItemDataRole.UserRole, item["path"])
            entry.setToolTip(item["url"])
            self.list.addItem(entry)
        self.status.setText(f"{len(items)} inbox item(s) · {self.inbox_dir()}")
        return items

    def import_selected(self):
        paths = [item.data(Qt.ItemDataRole.UserRole) for item in self.list.selectedItems()]
        if not paths:
            self.status.setText("Select one or more inbox items first.")
            return []
        added = v10_tools.import_inbox_items(self.host.job, paths)
        self.status.setText(f"Imported {len(added)} inbox item(s) into job inputs.")
        if hasattr(self.host, "settings") and hasattr(self.host.settings, "job_changed"):
            self.host.settings.job_changed.emit()
        return added


class WorksheetGeneratorPanel(QWidget):
    """Item 133: worksheet/quiz/card template generator with answer keys."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setObjectName("worksheetGeneratorPanel")
        self.setAccessibleName("Worksheet, quiz and fold-card generator")
        root = QVBoxLayout(self)
        root.addWidget(QLabel("Worksheet / quiz / fold-card generator"))
        row = QHBoxLayout()
        self.template = QComboBox()
        self.template.addItems(v10_tools.worksheet_templates())
        self.template.setAccessibleName("Worksheet template")
        self.title_edit = QLineEdit("Worksheet")
        self.title_edit.setAccessibleName("Worksheet title")
        self.questions = QSpinBox()
        self.questions.setRange(1, 80)
        self.questions.setValue(6)
        self.questions.setAccessibleName("Question count")
        self.answers = QCheckBox("Answer key")
        self.answers.setAccessibleName("Include answer key edition")
        row.addWidget(self.template)
        row.addWidget(self.title_edit, 1)
        row.addWidget(self.questions)
        row.addWidget(self.answers)
        root.addLayout(row)
        self.preview = QTextBrowser()
        self.preview.setAccessibleName("Worksheet Markdown preview")
        root.addWidget(self.preview, 1)
        buttons = QHBoxLayout()
        self.generate_button = QPushButton("Generate preview")
        self.generate_button.clicked.connect(self.generate)
        self.save_button = QPushButton("Save .md")
        self.save_button.setAccessibleName("Save worksheet Markdown")
        self.save_button.clicked.connect(self.save)
        buttons.addWidget(self.generate_button)
        buttons.addWidget(self.save_button)
        buttons.addStretch(1)
        root.addLayout(buttons)
        self.status = QLabel("Choose a template and generate a print-ready Markdown worksheet.")
        root.addWidget(self.status)
        self.generated = ""
        self.generate()

    def generate(self):
        self.generated = v10_tools.worksheet_markdown(
            self.template.currentText(),
            title=self.title_edit.text().strip() or "Worksheet",
            questions=self.questions.value(),
            include_answers=self.answers.isChecked(),
            page_break_every=5,
        )
        self.preview.setPlainText(self.generated)
        self.status.setText(f"{len(self.generated)} chars · {self.template.currentText()} template")
        return self.generated

    def save(self):
        source = self.host.source() if callable(getattr(self.host, "source", None)) else ""
        target_dir = Path(source).parent if source else Path.cwd()
        slug = (
            "".join(ch for ch in self.title_edit.text().lower() if ch.isalnum() or ch in "-_ ")
            .strip()
            .replace(" ", "-")
            or "worksheet"
        )
        target = target_dir / f"{slug}.md"
        text = self.generate()
        target.write_text(text, encoding="utf-8")
        self.status.setText(f"Saved {target.name}")
        return target


class WorkbenchV10Mixin:
    """Adds item 22/31/33/122/131/133 controls and docks."""

    def _init_workbench_v10(self):
        self.layout_inspector_overlay = LayoutInspectorOverlay(self)
        self.layout_inspector_overlay.hide()
        self.layout_inspector_overlay.columnResized.connect(self._resize_column_from_inspector)
        self.layout_inspector_action = self._v10_action(
            "Layout inspector",
            "Toggle live layout inspector grid overlay",
            self.toggle_layout_inspector,
        )
        self.proof_loupe = ProofLoupe(self)
        self.proof_loupe.set_source(getattr(self.reader, "view", None))
        self.proof_loupe_action = self._v10_action(
            "Proof loupe & measure",
            "Floating magnifier, rulers and colour picker over the proof",
            self.toggle_proof_loupe,
        )
        for widget in (getattr(self.reader, "view", None), getattr(self.sheet, "view", None)):
            if widget is not None:
                widget.installEventFilter(self)
        self.storyboard_panel = StoryboardPanel(self)
        self.storyboard = self.storyboard_panel
        self.dense_table_panel = DenseTablePlannerPanel(self)
        self.dense_table = self.dense_table_panel
        self.source_inbox_panel = SourceInboxPanel(self)
        self.source_inbox = self.source_inbox_panel
        self.worksheet_panel = WorksheetGeneratorPanel(self)
        self.worksheet_generator = self.worksheet_panel
        for attr, panel, title, obj in (
            ("storyboard", self.storyboard_panel, "Storyboard", "storyboard_dock"),
            ("dense_table", self.dense_table_panel, "Dense table planner", "dense_table_dock"),
            ("source_inbox", self.source_inbox_panel, "Source inbox", "source_inbox_dock"),
            ("worksheet", self.worksheet_panel, "Worksheet generator", "worksheet_dock"),
        ):
            box = QDockWidget(title, self)
            box.setObjectName(obj)
            box.setWidget(panel)
            area = (
                Qt.DockWidgetArea.BottomDockWidgetArea
                if attr == "storyboard"
                else Qt.DockWidgetArea.RightDockWidgetArea
            )
            self.addDockWidget(area, box)
            if attr != "storyboard":
                target = getattr(self, "settings_dock", None) or getattr(
                    self, "contextual_dock", None
                )
                if target is not None:
                    self.tabifyDockWidget(target, box)
            box.hide()
            setattr(self, f"{attr}_panel_dock", box)
            action = box.toggleViewAction()
            action.setText(title)
            setattr(self, f"{attr}_v10_action", action)
            self._v10_view_menu().addAction(action)

    def _v10_view_menu(self):
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                return menu
        return self.menuBar().addMenu("View")

    def _v10_action(self, title, tip, slot):
        from PySide6.QtGui import QAction

        action = QAction(title, self)
        action.setToolTip(tip)
        action.setCheckable(True)
        action.triggered.connect(slot)
        self._v10_view_menu().addAction(action)
        return action

    def toggle_layout_inspector(self, checked=None):
        overlay = self.layout_inspector_overlay
        show = (not overlay.isVisible()) if checked is None else bool(checked)
        if show:
            overlay.setGeometry(self.rect())
            overlay.show()
            overlay.raise_()
            overlay.update()
            if hasattr(self, "_report"):
                self._report(f"Layout inspector · {len(overlay.measure())} regions")
        else:
            overlay.hide()
        self.layout_inspector_action.setChecked(show)
        return show

    def _resize_column_from_inspector(self, side, width):
        getter = getattr(self, "_sidebar_anchors", None)
        anchors = getter(side) if callable(getter) else []
        if anchors:
            from PySide6.QtCore import Qt as _Qt

            self.resizeDocks(anchors, [int(width)] * len(anchors), _Qt.Orientation.Horizontal)
        self.layout_inspector_overlay.update()
        return width

    def toggle_proof_loupe(self, checked=None):
        active = (
            (not bool(getattr(self, "_proof_loupe_active", False)))
            if checked is None
            else bool(checked)
        )
        self._proof_loupe_active = active
        if active:
            for widget in (getattr(self.reader, "view", None), getattr(self.sheet, "view", None)):
                if widget is not None:
                    self.proof_loupe.set_source(widget)
            if hasattr(self, "_report"):
                self._report("Proof loupe & measure active · move over the proof")
        else:
            self.proof_loupe.hide()
        self.proof_loupe_action.setChecked(active)
        return active

    def eventFilter(self, watched, event):
        if getattr(self, "_proof_loupe_active", False) and event.type() == QEvent.Type.MouseMove:
            if hasattr(event, "globalPosition"):
                self.proof_loupe.update_from_global(event.globalPosition().toPoint())
        return super().eventFilter(watched, event)


__all__ = [
    "DenseTablePlannerPanel",
    "LayoutInspectorOverlay",
    "ProofLoupe",
    "SourceInboxPanel",
    "StoryboardPanel",
    "WorkbenchV10Mixin",
    "WorksheetGeneratorPanel",
]


__all__ = [
    "DenseTablePlannerPanel",
    "SourceInboxPanel",
    "WorkbenchV10Mixin",
    "WorksheetGeneratorPanel",
]
