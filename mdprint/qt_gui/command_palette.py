"""Slice 4: Ctrl+K command palette across panels, settings, variants and actions."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout

from .shortcuts import action_entries
from .workspace_center import WORKSPACE_ITEMS


def fuzzy_score(query, text):
    query = str(query or "").strip().casefold()
    if not query:
        return 0
    target = str(text or "").casefold()
    if query in target:
        bonus = 250 if target.startswith(query) else 0
        return 1200 + bonus - target.index(query) * 2
    position = 0
    last = -1
    score = 0
    for char in query:
        found = target.find(char, position)
        if found < 0:
            return None
        if found == last + 1:
            score += 14
        else:
            score += max(1, 7 - (found - last - 1))
        if found == 0 or target[found - 1] in " -_/·:":
            score += 8
        last = found
        position = found + 1
    return score


class CommandPalette(QDialog):
    """Searchable command/panel/setting/workspace switcher."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.setObjectName("commandPalette")
        self.setAccessibleName("Command palette")
        self.setWindowTitle("Command palette")
        self.setModal(False)
        self.resize(680, 460)
        self.search = QLineEdit()
        self.search.setObjectName("commandPaletteSearch")
        self.search.setAccessibleName("Search commands and settings")
        self.search.setPlaceholderText(
            "Search panels, settings, workspace layouts and actions… (Ctrl+K)"
        )
        self.search.textChanged.connect(self.refresh_results)
        self.search.installEventFilter(self)
        self.results = QListWidget()
        self.results.setObjectName("commandPaletteResults")
        self.results.setAccessibleName("Command palette results")
        self.results.installEventFilter(self)
        self.results.itemActivated.connect(lambda _item: self.run_selected())
        self.results.itemClicked.connect(lambda _item: self.run_selected())
        self.status = QLabel("Type to search · ↑↓ navigate · Enter run · Esc close")
        self.status.setObjectName("commandPaletteStatus")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.search)
        layout.addWidget(self.results, 1)
        layout.addWidget(self.status)
        self._entries = []
        self._recent = []

    def open_for(self, host=None):
        self.host = host or self.host
        self._recent = self._read_recent()
        self._entries = self._build_entries()
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.refresh_results("")
        parent = self.host
        if parent is not None:
            geo = parent.frameGeometry()
            self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus()

    def _read_recent(self):
        raw = self.host.preferences.value("command_palette/recent", [])
        if isinstance(raw, list):
            return [str(item) for item in raw if item]
        if isinstance(raw, str) and raw:
            return [part for part in raw.split("\u001f") if part]
        return []

    def _write_recent(self, command_id):
        recent = [command_id] + [item for item in self._recent if item != command_id]
        self._recent = recent[:12]
        self.host.preferences.setValue("command_palette/recent", self._recent)
        self.host.preferences.sync()

    def _add_entry(self, entries, command_id, kind, title, category, run):
        entries.append(
            {
                "id": command_id,
                "kind": kind,
                "title": str(title),
                "category": str(category),
                "run": run,
                "label": f"{kind} · {title}  —  {category}",
            }
        )

    def _build_entries(self):
        entries = []
        host = self.host
        seen_panels = set()
        for key, panel in getattr(host, "extra_panels", {}).items():
            dock = getattr(host, "extra_docks", {}).get(key)
            title = dock.windowTitle() if dock is not None else key
            title = title.replace("⚑ ", "").replace("★ ", "")
            if title in seen_panels:
                continue
            seen_panels.add(title)
            self._add_entry(
                entries,
                f"panel:{key}",
                "Open",
                title,
                "Panel",
                lambda k=key: host.show_extra_panel(k, True),
            )
        for key, dock in getattr(host, "workspace_docks", {}).items():
            title = dock.windowTitle().replace("⚑ ", "")
            if title in seen_panels or not title:
                continue
            seen_panels.add(title)
            self._add_entry(
                entries,
                f"panel:{key}",
                "Open",
                title,
                "Panel",
                lambda d=dock: (d.show(), d.raise_()),
            )
        if hasattr(host, 'contextual_dock'):
            self._add_entry(
                entries, 'panel:contextual_properties', 'Open', 'Properties', 'Panel',
                lambda: (host.contextual_dock.show(), host.contextual_dock.raise_()),
            )
        if hasattr(host, 'recent_dock'):
            self._add_entry(
                entries, 'panel:recent_changes', 'Open', 'Recently changed', 'Panel',
                lambda: (host.recent_dock.show(), host.recent_dock.raise_()),
            )
        if hasattr(host, 'theme_studio_dock'):
            self._add_entry(
                entries, 'panel:theme_studio', 'Open', 'Theme studio', 'Panel',
                lambda: (host.theme_studio_dock.show(), host.theme_studio_dock.raise_()),
            )
        if hasattr(host, 'tab_stacks_dock'):
            self._add_entry(
                entries, 'panel:tab_stacks', 'Open', 'Tab stacks', 'Panel',
                lambda: (host.tab_stacks_dock.show(), host.tab_stacks_dock.raise_()),
            )
        if hasattr(host, 'activity_timeline_dock'):
            self._add_entry(
                entries, 'panel:activity_timeline', 'Open', 'Activity timeline', 'Panel',
                lambda: (host.activity_timeline_dock.show(), host.activity_timeline_dock.raise_()),
            )
        if hasattr(host, 'time_machine_dock'):
            self._add_entry(
                entries, 'panel:time_machine', 'Open', 'Time machine', 'Panel',
                lambda: (host.time_machine_dock.show(), host.time_machine_dock.raise_()),
            )
        if hasattr(host, 'metrics_dashboard_dock'):
            self._add_entry(
                entries, 'panel:metric_dashboard', 'Open', 'Metric dashboard', 'Panel',
                lambda: (host.metrics_dashboard_dock.show(), host.metrics_dashboard_dock.raise_()),
            )
        if hasattr(host, 'block_shelf_dock'):
            self._add_entry(
                entries, 'panel:block_shelf', 'Open', 'Block palette', 'Panel',
                lambda: (host.block_shelf_dock.show(), host.block_shelf_dock.raise_()),
            )
        if hasattr(host, 'proof_page_rail_dock'):
            self._add_entry(
                entries, 'panel:proof_page_rail', 'Open', 'Proof page rail', 'Panel',
                lambda: (host.proof_page_rail_dock.show(), host.proof_page_rail_dock.raise_()),
            )
        if hasattr(host, 'proof_diff_dock'):
            self._add_entry(
                entries, 'panel:proof_diff', 'Open', 'Proof diff overlay', 'Panel',
                lambda: (host.proof_diff_dock.show(), host.proof_diff_dock.raise_()),
            )
        if hasattr(host, 'reference_studio_dock'):
            self._add_entry(
                entries, 'panel:reference_studio', 'Open', 'Reference studio', 'Panel',
                lambda: (host.reference_studio_dock.show(), host.reference_studio_dock.raise_()),
            )
        if hasattr(host, 'merge_planner_dock'):
            self._add_entry(
                entries, 'panel:merge_planner', 'Open', 'Merge planner', 'Panel',
                lambda: (host.merge_planner_dock.show(), host.merge_planner_dock.raise_()),
            )
        if hasattr(host, 'module_composer_dock'):
            self._add_entry(
                entries, 'panel:module_composer', 'Open', 'Module composer', 'Panel',
                lambda: (host.module_composer_dock.show(), host.module_composer_dock.raise_()),
            )
        if hasattr(host, 'ai_copilot_dock'):
            self._add_entry(
                entries, 'panel:ai_copilot', 'Open', 'AI style copilot', 'Panel',
                lambda: (host.ai_copilot_dock.show(), host.ai_copilot_dock.raise_()),
            )
        if hasattr(host, 'ai_block_dock'):
            self._add_entry(
                entries, 'panel:ai_block', 'Open', 'AI block layouts', 'Panel',
                lambda: (host.ai_block_dock.show(), host.ai_block_dock.raise_()),
            )
        if hasattr(host, 'layout_variants_dock'):
            self._add_entry(
                entries, 'panel:layout_variants', 'Open', 'Layout variants', 'Panel',
                lambda: (host.layout_variants_dock.show(), host.layout_variants_dock.raise_()),
            )
        for name in WORKSPACE_ITEMS:
            self._add_entry(
                entries,
                f"workspace:{name}",
                "Switch",
                name,
                "Workspace",
                lambda n=name: host.select_workspace(n),
            )
        rows = getattr(getattr(host, "settings", None), "rows", {})
        for key, row in rows.items():
            label = row.title_label.text() if hasattr(row, "title_label") else key
            self._add_entry(
                entries,
                f"setting:{key}",
                "Go",
                label,
                f"Setting · {key}",
                lambda k=key: self._run_setting(k),
            )
        for entry in action_entries(host):
            action = entry.get("action")
            if action is None or not entry.get("label"):
                continue
            menu = str(entry.get("menu", "Action"))
            self._add_entry(
                entries,
                f"action:{menu}:{entry['label']}",
                "Run",
                entry["label"],
                menu,
                action.trigger,
            )
        return entries

    def _run_setting(self, key):
        host = self.host
        if hasattr(host, "show_extra_panel"):
            host.show_extra_panel("css_workspace", False)
        settings = getattr(host, "settings", None)
        dock = getattr(host, "settings_dock", None)
        if dock is not None:
            dock.show()
            dock.raise_()
        if settings is not None and hasattr(settings, "focus_field"):
            settings.focus_field(key)

    def filter_entries(self, query):
        query = str(query or "").strip()
        if not query:
            by_id = {entry["id"]: entry for entry in self._entries}
            recent = [by_id[item] for item in self._recent if item in by_id]
            rest = [entry for entry in self._entries if entry not in recent]
            return (recent + rest)[:60]
        scored = []
        for index, entry in enumerate(self._entries):
            haystack = f"{entry['kind']} {entry['title']} {entry['category']}"
            score = fuzzy_score(query, haystack)
            if score is None:
                continue
            title_bonus = 400 if entry["title"].casefold().startswith(query.casefold()) else 0
            scored.append((score + title_bonus, -index, entry))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [entry for _score, _order, entry in scored[:60]]

    def refresh_results(self, query=""):
        matches = self.filter_entries(query)
        self.results.clear()
        for entry in matches:
            item = QListWidgetItem(entry["label"])
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(entry["label"])
            self.results.addItem(item)
        if matches:
            self.results.setCurrentRow(0)
        self.status.setText(f"{len(matches)} result(s) · ↑↓ navigate · Enter run · Esc close")

    def selected_entry(self):
        item = self.results.currentItem()
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def move_selection(self, delta):
        count = self.results.count()
        if not count:
            return
        row = self.results.currentRow()
        row = max(0, min(count - 1, row + delta)) if row >= 0 else 0
        self.results.setCurrentRow(row)

    def run_selected(self):
        entry = self.selected_entry()
        if not entry:
            return False
        self._write_recent(entry["id"])
        self.accept()
        entry["run"]()
        return True

    def eventFilter(self, obj, event):
        if obj in (self.search, self.results) and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                self.move_selection(1 if key == Qt.Key.Key_Down else -1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.run_selected()
                return True
            if key == Qt.Key.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(obj, event)


class CommandPaletteMixin:
    """Ctrl+K command palette wiring."""

    def _init_command_palette(self):
        self.command_palette = CommandPalette(self)
        self.command_palette_action = QAction("Command palette…", self)
        self.command_palette_action.setObjectName("commandPaletteAction")
        self.command_palette_action.setShortcut("Ctrl+K")
        self.command_palette_action.setToolTip(
            "Search panels, settings, workspace layouts and actions (Ctrl+K)"
        )
        self.command_palette_action.triggered.connect(self.show_command_palette)
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.command_palette_action)
        self.addAction(self.command_palette_action)

    def show_command_palette(self):
        self.command_palette.open_for(self)
        return self.command_palette


__all__ = ["CommandPalette", "CommandPaletteMixin", "fuzzy_score"]
