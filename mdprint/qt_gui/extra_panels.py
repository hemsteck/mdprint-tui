"""First-class auxiliary panels added in UI v3 Slice 1."""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import presets, printlog
from ..preset_scope import STYLE_MODULES
from .patterns_panel import PatternsPanel
from .preflight_panel import PreflightPanel


class CssWorkspacePanel(QWidget):
    """Own-panel CSS Workspace: Variables · Inline CSS · StyleBot."""

    inline_changed = Signal(str)
    stylebot_requested = Signal()
    variable_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("css_workspace_panel")
        self.setAccessibleName("CSS Workspace")
        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("CSS Workspace tabs")
        self.table = QTableWidget(0, 3)
        self.table.setAccessibleName("CSS Workspace variables")
        self.table.setHorizontalHeaderLabels(["Variable", "Value", "Source"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._variable_changed)
        self.inline = QPlainTextEdit()
        self.inline.setAccessibleName("Inline CSS editor")
        self.apply_inline = QPushButton("Apply inline CSS")
        self.apply_inline.clicked.connect(
            lambda: self.inline_changed.emit(self.inline.toPlainText())
        )
        inline_page = QWidget()
        layout = QVBoxLayout(inline_page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.inline, 1)
        layout.addWidget(self.apply_inline)
        self.stylebot_status = QLabel("StyleBot edits the current job CSS with guarded changes.")
        self.stylebot_button = QPushButton("Open AI styles")
        self.stylebot_button.clicked.connect(self.stylebot_requested.emit)
        bot_page = QWidget()
        bl = QVBoxLayout(bot_page)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.addWidget(self.stylebot_status)
        bl.addWidget(self.stylebot_button)
        bl.addStretch(1)
        self.tabs.addTab(self.table, "Variables")
        self.tabs.addTab(inline_page, "Inline CSS")
        self.tabs.addTab(bot_page, "StyleBot")
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.addWidget(self.tabs)

    def _variable_changed(self):
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        if item is not None and item.text():
            self.variable_selected.emit(item.text())

    def refresh(self, job=None):
        if job is None:
            return
        variables = dict(getattr(job.css, "variables", {}) or {})
        self.table.setRowCount(len(variables))
        for row, (name, value) in enumerate(sorted(variables.items())):
            self.table.setItem(row, 0, QTableWidgetItem(str(name)))
            self.table.setItem(row, 1, QTableWidgetItem(str(value)))
            self.table.setItem(row, 2, QTableWidgetItem("Job override"))
        self.inline.setPlainText(str(getattr(job.css, "extra_css", "") or ""))
        self.stylebot_status.setText(f"{len(variables)} CSS variable override(s) in job.")


class OutlinePanel(QWidget):
    page_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("outline_panel")
        self.setAccessibleName("Outline and Pages")
        self.search = QLineEdit(placeholderText="Search headings…")
        self.search.setAccessibleName("Search outline headings")
        self.search.textChanged.connect(self.filter)
        self.items = QListWidget()
        self.items.setAccessibleName("Document headings and pages")
        self.items.itemClicked.connect(self._jump)
        self.status = QLabel("Open Markdown to see headings.")
        self.status.setObjectName("outlineStatus")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.search)
        layout.addWidget(self.items, 1)
        layout.addWidget(self.status)
        self._entries = []

    def refresh(self, job=None):
        self._entries = []
        self.items.clear()
        if job is None:
            return
        page = 1
        for raw in getattr(job, "inputs", []) or []:
            try:
                lines = Path(str(raw)).read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                lines = []
            for number, line in enumerate(lines):
                if line.startswith("#"):
                    text = line.lstrip("#").strip()
                    if text:
                        self._entries.append((len(self._entries) + 1, text, page + number // 45))
                        item = QListWidgetItem(
                            f"{'  ' * (len(line) - len(line.lstrip('#')) - 1)}{text}  · p.{page + number // 45}"
                        )
                        self.items.addItem(item)
        self.status.setText(
            f"{len(self._entries)} heading(s)" if self._entries else "No headings found."
        )

    def filter(self, text=""):
        needle = str(text).strip().casefold()
        for row in range(self.items.count()):
            item = self.items.item(row)
            item.setHidden(bool(needle and needle not in item.text().casefold()))

    def _jump(self, item):
        row = self.items.row(item)
        if 0 <= row < len(self._entries):
            self.page_requested.emit(max(1, int(self._entries[row][2])))


class HistoryPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("history_panel")
        self.setAccessibleName("Build History")
        self.table = QTableWidget(0, 4)
        self.table.setAccessibleName("Build history table")
        self.table.setHorizontalHeaderLabels(["Time", "Kind", "Document", "Summary"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.status = QLabel("Build and print history")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.status)

    def refresh(self, job=None):
        try:
            records = [r for r in printlog.read_with_notes() if isinstance(r, dict)]
        except (OSError, TypeError, ValueError):
            records = []
        records = list(reversed(records))[-30:]
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            values = (
                str(record.get("timestamp", "")),
                str(record.get("kind", "")),
                Path(str(record.get("input", "") or "")).name,
                str(record.get("mode", "") or record.get("printer", "")),
            )
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.status.setText(
            f"{len(records)} recent build(s)" if records else "No build history yet."
        )


class SwatchesPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("swatches_panel")
        self.setAccessibleName("Swatches and CSS Variables")
        self.list = QListWidget()
        self.list.setAccessibleName("CSS colour swatches")
        self.hint = QLabel("Click a swatch to copy its variable name.")
        self.list.itemClicked.connect(lambda item: self.hint.setText(item.text()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.hint)

    def refresh(self, job=None):
        variables = (
            dict(getattr(getattr(job, "css", None), "variables", {}) or {})
            if job is not None
            else {}
        )
        defaults = {
            "--mdp-ink": "#192b38",
            "--mdp-accent": "#176354",
            "--mdp-muted": "#5c6a75",
            "--mdp-paper": "#ffffff",
            "--mdp-tint": "#f2f0e8",
            "--mdp-rule": "#c5d2dc",
        }
        data = {**defaults, **{k: str(v) for k, v in variables.items()}}
        self.list.clear()
        for name, value in sorted(data.items()):
            item = QListWidgetItem(f"{name}  ·  {value}")
            self.list.addItem(item)


class NotesPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("notes_panel")
        self.setAccessibleName("Notes and Annotations")
        self.entry = QLineEdit(placeholderText="Add a note linked to the current document…")
        self.entry.setAccessibleName("New note text")
        self.add = QPushButton("Add note")
        self.add.clicked.connect(self.add_note)
        self.entry.returnPressed.connect(self.add_note)
        self.items = QListWidget()
        self.items.setAccessibleName("Document notes")
        self.remove = QPushButton("Delete selected")
        self.remove.clicked.connect(self.remove_note)
        row = QHBoxLayout()
        row.addWidget(self.entry, 1)
        row.addWidget(self.add)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(row)
        layout.addWidget(self.items, 1)
        layout.addWidget(self.remove)

    def add_note(self):
        text = self.entry.text().strip()
        if text:
            self.items.addItem(QListWidgetItem(text))
            self.entry.clear()

    def remove_note(self):
        row = self.items.currentRow()
        if row >= 0:
            self.items.takeItem(row)


class AIPromptsPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ai_prompts_panel")
        self.setAccessibleName("AI Prompts and Generations")
        self.prompt = QPlainTextEdit(placeholderText="Describe the look you want…")
        self.prompt.setAccessibleName("AI style prompt")
        self.history = QListWidget()
        self.history.setAccessibleName("AI prompt history")
        self.apply = QPushButton("Apply selected candidate")
        self.apply.setEnabled(False)
        self.save = QPushButton("Save preset")
        self.save.setEnabled(False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(
            QLabel("Prompt history and candidates — use Workbench → AI styles to generate.")
        )
        layout.addWidget(self.prompt)
        layout.addWidget(self.history, 1)
        layout.addWidget(self.apply)
        layout.addWidget(self.save)
        self.append_entry("Warm academic booklet — teal accents", "candidate ready")
        self.append_entry("Compact table-heavy report", "candidate ready")

    def append_entry(self, text, state):
        self.history.addItem(QListWidgetItem(f"{text}  ·  {state}"))


class FontsPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("fonts_panel")
        self.setAccessibleName("Fonts and Assets")
        self.list = QListWidget()
        self.list.setAccessibleName("Bundled and job fonts")
        self.status = QLabel("Bundled fonts and job font stacks")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.status)

    def refresh(self, job=None):
        names = ["Default body stack", "Default heading stack"]
        content = getattr(job, "content", None) if job is not None else None
        for attr in ("body_font", "heading_font", "code_font"):
            value = str(getattr(content, attr, "") or "").strip()
            if value:
                names.append(f"{attr.replace('_', ' ').title()} — {value}")
        self.list.clear()
        for name in dict.fromkeys(names):
            self.list.addItem(f"Aa  {name}")
        self.status.setText(f"{self.list.count()} font entr(y/ies)")


class PresetsLibraryPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("presets_library_panel")
        self.setAccessibleName("Presets Library")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Scope / preset", "Kind"])
        self.tree.setAccessibleName("Style presets by scope")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(QLabel("Module presets grouped by scope, style presets and recipes"))
        layout.addWidget(self.tree, 1)
        self.refresh()

    def refresh(self, job=None):
        self.tree.clear()
        groups = {}
        for name, recipe in presets.all_presets().items():
            scope = presets.style_module(recipe)
            if scope:
                groups.setdefault(scope, []).append(name)
        for scope, names in sorted(groups.items()):
            label = STYLE_MODULES.get(scope, (scope, ()))[0]
            parent = QTreeWidgetItem([label, f"{len(names)} preset(s)"])
            for name in sorted(names):
                parent.addChild(QTreeWidgetItem([name, "module"]))
            self.tree.addTopLevelItem(parent)
        parent = QTreeWidgetItem(["All presets", f"{len(presets.all_presets())} total"])
        for name in sorted(presets.all_presets()):
            parent.addChild(QTreeWidgetItem([name, "preset"]))
        self.tree.addTopLevelItem(parent)
        self.tree.expandToDepth(0)


class CalculatorPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("calculator_panel")
        self.setAccessibleName("Paper and Sheet Calculator")
        self.output = QLabel("Open a job to calculate sheets and paper use.")
        self.output.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.output)
        layout.addStretch(1)

    def refresh(self, job=None):
        if job is None:
            return
        sheet = getattr(job, "sheet", None)
        paper = str(getattr(sheet, "paper", "A4"))
        per = max(1, int(getattr(sheet, "pages_per_sheet_preview", 4) or 4))
        pages = max(1, len(getattr(job, "inputs", []) or []) * 8)
        sheets = max(1, math.ceil(pages / per))
        bleed = float(getattr(sheet, "bleed_mm", 0) or 0)
        self.output.setText(
            f"Paper: {paper}\nPages / sheet: {per}\nEstimated pages: {pages}\nEstimated sheets: {sheets}\nBleed: {bleed:g} mm\nFiles: {len(getattr(job, 'inputs', []) or [])}"
        )


class PrintQueuePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("print_queue_panel")
        self.setAccessibleName("Print and Output Queue")
        self.list = QListWidget()
        self.list.setAccessibleName("Print history entries")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(QLabel("Output folder and recent print jobs"))
        layout.addWidget(self.list, 1)

    def refresh(self, job=None):
        self.list.clear()
        if job is not None:
            outdir = str(
                getattr(job, "output_dir", "") or getattr(job.sheet, "output_dir", "") or ""
            )
            if outdir:
                self.list.addItem(f"Output folder: {outdir}")
        try:
            for record in reversed(
                [
                    r
                    for r in printlog.read_with_notes()
                    if isinstance(r, dict) and r.get("kind") == "print"
                ][-10:]
            ):
                self.list.addItem(
                    f"{record.get('timestamp', '')} · {Path(str(record.get('pdf', '') or '')).name} → {record.get('printer', '?')}"
                )
        except (OSError, TypeError, ValueError):
            pass


class HelpPanel(QWidget):
    def __init__(self, callbacks, parent=None):
        super().__init__(parent)
        self.setObjectName("help_panel")
        self.setAccessibleName("Diagnostics and Help")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(QLabel("Diagnostics, reports and accessibility"))
        for label, callback in callbacks:
            button = QPushButton(label)
            button.setAccessibleName(label)
            button.clicked.connect(callback)
            layout.addWidget(button)
        layout.addStretch(1)


class ExtraPanelsMixin:
    """Register the 13 auxiliary Slice 1 panels as dock widgets."""

    EXTRA_TITLES = (
        ("css_workspace", "CSS Workspace"),
        ("outline", "Outline & Pages"),
        ("findings", "Preflight & Findings"),
        ("history", "Build History"),
        ("swatches", "Swatches & CSS Variables"),
        ("notes", "Notes & Annotations"),
        ("ai_prompts", "AI Prompts & Generations"),
        ("patterns", "Patterns"),
        ("fonts", "Fonts & Assets"),
        ("presets", "Presets Library"),
        ("calculator", "Paper & Sheet Calculator"),
        ("print_queue", "Print & Output Queue"),
        ("diagnostics", "Diagnostics & Help"),
    )

    def _init_extra_panels(self):
        self.extra_panels = {}
        self.extra_docks = {}
        panels = {
            "css_workspace": CssWorkspacePanel(self),
            "outline": OutlinePanel(self),
            "findings": PreflightPanel(
                self._open_finding, self.settings.focus_field, self._open_table_finding
            ),
            "history": HistoryPanel(self),
            "swatches": SwatchesPanel(self),
            "notes": NotesPanel(self),
            "ai_prompts": AIPromptsPanel(self),
            "patterns": PatternsPanel(self),
            "fonts": FontsPanel(self),
            "presets": PresetsLibraryPanel(self),
            "calculator": CalculatorPanel(self),
            "print_queue": PrintQueuePanel(self),
            "diagnostics": HelpPanel(
                [
                    ("Renderer support and PDF fonts…", self.show_capabilities),
                    ("Diagnostics report…", self.show_diagnostics_report),
                    ("Keyboard shortcuts…", self.show_shortcuts),
                    ("Accessibility check…", self.show_accessibility),
                    ("Markdown feature report…", self.show_markdown_report),
                ],
                self,
            ),
        }
        self.extra_panels.update(panels)
        view = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view = menu
                break
        submenu = view.addMenu("Panels") if view is not None else None
        for key, title in self.EXTRA_TITLES:
            box = QDockWidget(title, self)
            box.setObjectName(f"extra_{key}_dock")
            box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
            box.setFeatures(
                QDockWidget.DockWidgetFeature.DockWidgetClosable
                | QDockWidget.DockWidgetFeature.DockWidgetMovable
                | QDockWidget.DockWidgetFeature.DockWidgetFloatable
            )
            box.setWidget(panels[key])
            box.hide()
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
            if hasattr(self, "settings_dock"):
                self.tabifyDockWidget(self.settings_dock, box)
            self.extra_docks[key] = box
            self.workspace_docks[key] = box
            if submenu is not None:
                action = box.toggleViewAction()
                action.setText(title)
                submenu.addAction(action)
                action.triggered.connect(
                    lambda checked=False, k=key: self.show_extra_panel(k, bool(checked))
                )
        ws = self.extra_panels["css_workspace"]
        ws.inline_changed.connect(self._style_inline_changed)
        ws.stylebot_requested.connect(lambda: self.show_extra_panel("ai_prompts", True))
        self.extra_panels["outline"].page_requested.connect(
            lambda _page: self.preview.setCurrentWidget(self.reader)
        )
        self.settings.job_changed.connect(self._refresh_extra_panels)
        self._refresh_extra_panels()

    def show_extra_panel(self, key: str, visible: bool = True):
        box = self.extra_docks.get(key)
        if box is None:
            return None
        if not visible:
            box.hide()
            return box
        anchor = getattr(self, "settings_dock", None)
        if anchor is not None and box not in self.tabifiedDockWidgets(anchor):
            self.tabifyDockWidget(anchor, box)
        box.show()
        box.raise_()
        return box

    def _refresh_extra_panels(self):
        job = getattr(self, "job", None)
        if job is None:
            return
        for key, panel in getattr(self, "extra_panels", {}).items():
            if key == "findings" and hasattr(panel, "show_findings"):
                try:
                    panel.show_findings(job)
                except (RuntimeError, TypeError, ValueError):
                    pass
            elif hasattr(panel, "refresh"):
                try:
                    panel.refresh(job)
                except (RuntimeError, OSError, ValueError, TypeError):
                    pass


__all__ = [
    "AIPromptsPanel",
    "CalculatorPanel",
    "CssWorkspacePanel",
    "ExtraPanelsMixin",
    "FontsPanel",
    "HelpPanel",
    "HistoryPanel",
    "NotesPanel",
    "OutlinePanel",
    "PresetsLibraryPanel",
    "PrintQueuePanel",
    "SwatchesPanel",
]
