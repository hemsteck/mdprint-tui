"""UI v6 Slice 2: customizable Workbench action ribbon with groups and workspace profiles."""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QWidget,
    QWidgetAction,
)

from .. import fields

RIBBON_ITEMS = {
    "action:build": ("Build proof", "Build or show proof", "action"),
    "action:print": ("Print…", "Print the current job", "action"),
    "action:save": ("Save job…", "Save the current job", "action"),
    "action:undo": ("Undo", "Undo the last setting edit", "action"),
    "action:redo": ("Redo", "Redo the last undone setting edit", "action"),
    "action:css": ("CSS", "Open the dedicated CSS Workspace panel", "action"),
    "action:save_layout": ("Save layout", "Save the current workspace layout", "action"),
    "action:show_all": ("All panels", "Show all panels (maximum information)", "action"),
    "action:focus": ("Proof focus", "Toggle proof focus mode", "action"),
    "action:palette": ("Commands", "Open the command palette", "action"),
    "action:timeline": ("Timeline", "Open the activity timeline", "action"),
    "toggle:lock": ("Lock", "Lock or unlock dock layout", "toggle"),
    "toggle:compact": ("Compact", "Toggle compact layout", "toggle"),
    "field:content.body_size_pt": ("Body size", "Body size in points", "field"),
    "field:content.block_gap_mm": ("Block gap", "Gap between blocks in millimetres", "field"),
    "field:content.columns": ("Columns", "Column count", "field"),
}
DEFAULT_ENTRIES = [
    "action:build",
    "action:print",
    "action:save",
    "toggle:lock",
    "field:content.body_size_pt",
]
FIELD_SPECS = {
    "content.body_size_pt": (4.0, 30.0, 0.5, "pt", True),
    "content.block_gap_mm": (0.0, 12.0, 0.1, "mm", True),
    "content.columns": (1, 12, 1, "", False),
}


def _item_label(item_id):
    meta = RIBBON_ITEMS.get(item_id)
    return meta[0] if meta else item_id


def encode_entries(entries):
    parts = []
    for entry in entries or []:
        if isinstance(entry, dict):
            parts.append(
                "@" + str(entry.get("group", "Menu")) + ":" + ",".join(entry.get("items", []))
            )
        else:
            parts.append(str(entry))
    return "\u001f".join(parts)


def decode_entries(raw):
    entries = []
    for part in str(raw or "").split("\u001f"):
        part = part.strip()
        if not part:
            continue
        if part.startswith("@") and ":" in part:
            name, items = part[1:].split(":", 1)
            entries.append(
                {
                    "group": name or "Menu",
                    "items": [item for item in items.split(",") if item in RIBBON_ITEMS],
                }
            )
        elif part in RIBBON_ITEMS:
            entries.append(part)
    return entries


class WorkbenchRibbon(QWidget):
    """Customizable action/field/toggle strip embedded in the bottom Workbench bar."""

    def __init__(self, host):
        super().__init__()
        self.host = host
        self.entries = []
        self.item_widgets = []
        self.menu_buttons = {}
        self.toggle_widgets = {}
        self.field_widgets = {}
        self.action_buttons = {}
        self._updating = False
        self.setObjectName("workbenchRibbon")
        self.setAccessibleName("Customizable Workbench action ribbon")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.layout_row = QHBoxLayout(self)
        self.layout_row.setContentsMargins(2, 0, 2, 0)
        self.layout_row.setSpacing(2)
        self.load_for_workspace()

    def minimumSizeHint(self):
        return QSize(0, 24)

    def _profile_key(self, workspace=None):
        name = str(
            workspace
            if workspace is not None
            else (
                self.host.workspace_combo.currentText()
                if hasattr(self.host, "workspace_combo")
                else "Standard"
            )
        )
        safe = "".join(char if char.isalnum() or char in "-_" else "_" for char in name)
        return f"workbench_ribbon/{safe}"

    def workspace(self):
        return (
            self.host.workspace_combo.currentText()
            if hasattr(self.host, "workspace_combo") and self.host.workspace_combo.currentText()
            else (getattr(self.host, "active_variant", None) or "Standard")
        )

    def load_for_workspace(self, workspace=None):
        raw = (
            self.host.preferences.value(self._profile_key(workspace), "")
            if hasattr(self.host, "preferences")
            else ""
        )
        entries = decode_entries(raw) if raw else list(DEFAULT_ENTRIES)
        self.set_entries(entries, save=False)
        return entries

    def persist(self):
        if hasattr(self.host, "preferences"):
            self.host.preferences.setValue(self._profile_key(), encode_entries(self.entries))
            self.host.preferences.sync()

    def set_entries(self, entries, save=True):
        cleaned = []
        for entry in entries or []:
            if isinstance(entry, dict):
                items = [item for item in entry.get("items", []) if item in RIBBON_ITEMS]
                if items:
                    cleaned.append({"group": str(entry.get("group") or "Menu"), "items": items})
            elif entry in RIBBON_ITEMS:
                cleaned.append(entry)
        self.entries = cleaned
        self._rebuild()
        if save:
            self.persist()
        return self.entries

    def add_item(self, item_id):
        if item_id not in RIBBON_ITEMS:
            return False
        self.entries.append(item_id)
        self._rebuild()
        self.persist()
        return True

    def remove_entry(self, index):
        if 0 <= index < len(self.entries):
            self.entries.pop(index)
            self._rebuild()
            self.persist()
            return True
        return False

    def remove_item(self, item_id):
        changed = False
        for entry in list(self.entries):
            if isinstance(entry, dict) and item_id in entry["items"]:
                entry["items"].remove(item_id)
                if not entry["items"]:
                    self.entries.remove(entry)
                changed = True
            elif entry == item_id:
                self.entries.remove(entry)
                changed = True
        if changed:
            self._rebuild()
            self.persist()
        return changed

    def move_entry(self, old, new):
        if not (0 <= old < len(self.entries)) or not (0 <= new < len(self.entries)):
            return False
        entry = self.entries.pop(old)
        self.entries.insert(new, entry)
        self._rebuild()
        self.persist()
        return True

    def group_items(self, name, item_ids):
        wanted = [item for item in item_ids if any(entry == item for entry in self.entries)]
        if not wanted:
            return False
        remaining = [
            entry for entry in self.entries if not (isinstance(entry, str) and entry in wanted)
        ]
        remaining.append({"group": str(name or "Menu"), "items": wanted})
        self.entries = remaining
        self._rebuild()
        self.persist()
        return True

    def reset_default(self):
        self.set_entries(list(DEFAULT_ENTRIES), save=True)
        return self.entries

    def _rebuild(self):
        self._updating = True
        try:
            while self.layout_row.count():
                item = self.layout_row.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
                    widget.deleteLater()
            self.item_widgets = []
            self.menu_buttons = {}
            self.toggle_widgets = {}
            self.field_widgets = {}
            self.action_buttons = {}
            for index, entry in enumerate(self.entries):
                if isinstance(entry, dict):
                    widget = self._build_group(entry)
                else:
                    widget = self._build_item(entry)
                if widget is not None:
                    self.layout_row.addWidget(widget)
                    self.item_widgets.append(widget)
                    widget.show()
            self.layout_row.addStretch(1)
        finally:
            self._updating = False
        self.sync_values()

    def _run_action(self, item_id):
        host = self.host
        callbacks = {
            "action:build": lambda: host.build(),
            "action:print": lambda: host.print_current(),
            "action:save": lambda: host.save_job(),
            "action:undo": lambda: host.undo(),
            "action:redo": lambda: host.redo(),
            "action:css": lambda: host.open_css_workspace(),
            "action:save_layout": lambda: host.save_workspace_layout(),
            "action:show_all": lambda: host._show_all_panels(),
            "action:focus": lambda: host._toggle_proof_focus(),
            "action:palette": lambda: host.command_palette_action.trigger(),
            "action:timeline": lambda: host.activity_timeline_action.trigger(),
        }
        callback = callbacks.get(item_id)
        if callback is not None:
            callback()

    def _build_item(self, item_id):
        meta = RIBBON_ITEMS.get(item_id)
        if meta is None:
            return None
        label, tip, kind = meta
        if kind == "field":
            return self._build_field(item_id, label, tip)
        button = QToolButton()
        button.setText(label)
        button.setToolTip(tip)
        button.setAccessibleName(f"Workbench ribbon · {tip}")
        button.setAutoRaise(True)
        if kind == "toggle":
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked, item=item_id: self._toggle_clicked(item, checked)
            )
            self.toggle_widgets[item_id] = button
        else:
            button.clicked.connect(lambda _checked=False, item=item_id: self._run_action(item))
            self.action_buttons[item_id] = button
        return button

    def _build_field(self, item_id, label, tip):
        key = item_id.split(":", 1)[1]
        spec = FIELD_SPECS.get(key)
        if spec is None:
            return None
        minimum, maximum, step, suffix, is_float = spec
        if is_float:
            spin = QDoubleSpinBox()
            spin.setDecimals(1)
        else:
            spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setSingleStep(step)
        if suffix:
            spin.setSuffix(f" {suffix}")
        spin.setAccessibleName(f"Workbench ribbon · {tip}")
        spin.setToolTip(tip)
        spin.setMaximumWidth(90 if is_float else 62)
        spin.setKeyboardTracking(False)
        spin.valueChanged.connect(lambda value, k=key: self._field_changed(k, value))
        holder = QWidget()
        holder.setObjectName("ribbonField")
        row = QHBoxLayout(holder)
        row.setContentsMargins(1, 0, 1, 0)
        row.setSpacing(2)
        caption = QLabel(label)
        caption.setObjectName("ribbonFieldLabel")
        row.addWidget(caption)
        row.addWidget(spin)
        self.field_widgets[key] = spin
        return holder

    def _build_group(self, entry):
        name = entry["group"]
        button = QToolButton()
        button.setText(name)
        button.setToolTip(f"Compact menu group · {name}")
        button.setAccessibleName(f"Workbench ribbon menu {name}")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button.setAutoRaise(True)
        menu = QMenu(button)
        menu.setObjectName("ribbonGroupMenu")
        for item_id in entry.get("items", []):
            meta = RIBBON_ITEMS.get(item_id)
            if meta is None:
                continue
            label, tip, kind = meta
            if kind == "field":
                key = item_id.split(":", 1)[1]
                spec = FIELD_SPECS.get(key)
                if spec is None:
                    continue
                minimum, maximum, step, suffix, is_float = spec
                spin = QDoubleSpinBox() if is_float else QSpinBox()
                if is_float:
                    spin.setDecimals(1)
                spin.setRange(minimum, maximum)
                spin.setSingleStep(step)
                if suffix:
                    spin.setSuffix(f" {suffix}")
                spin.setAccessibleName(f"Ribbon menu {name} · {tip}")
                raw_value = fields.get_value(self.host.job, key)
                spin.setValue(
                    float(raw_value) if isinstance(spin, QDoubleSpinBox) else int(raw_value)
                )
                spin.valueChanged.connect(lambda value, k=key: self._field_changed(k, value))
                widget_action = QWidgetAction(menu)
                holder = QWidget()
                holder_row = QHBoxLayout(holder)
                holder_row.setContentsMargins(6, 2, 6, 2)
                caption = QLabel(label)
                caption.setObjectName("ribbonMenuLabel")
                holder_row.addWidget(caption)
                holder_row.addWidget(spin)
                widget_action.setDefaultWidget(holder)
                menu.addAction(widget_action)
                self.field_widgets[f"{name}:{key}"] = spin
            elif kind == "toggle":
                action = QAction(label, menu)
                action.setToolTip(tip)
                action.setCheckable(True)
                action.setChecked(self._toggle_state(item_id))
                action.triggered.connect(
                    lambda checked, item=item_id: self._toggle_clicked(item, checked)
                )
                menu.addAction(action)
                self.toggle_widgets[f"{name}:{item_id}"] = action
            else:
                action = QAction(label, menu)
                action.setToolTip(tip)
                action.triggered.connect(
                    lambda _checked=False, item=item_id: self._run_action(item)
                )
                menu.addAction(action)
        button.setMenu(menu)
        self.menu_buttons[name] = button
        return button

    def _toggle_state(self, item_id):
        if item_id == "toggle:lock":
            action = getattr(self.host, "lock_layout_action", None)
            return bool(action.isChecked()) if action is not None else False
        if item_id == "toggle:compact":
            action = getattr(self.host, "compact_action", None)
            return bool(action.isChecked()) if action is not None else False
        return False

    def _toggle_clicked(self, item_id, checked):
        if self._updating:
            return
        if item_id == "toggle:lock":
            action = getattr(self.host, "lock_layout_action", None)
            if action is not None:
                action.setChecked(bool(checked))
        elif item_id == "toggle:compact":
            action = getattr(self.host, "compact_action", None)
            if action is not None:
                action.setChecked(bool(checked))
        self.sync_values()

    def _field_changed(self, key, value):
        if self._updating:
            return
        settings = getattr(self.host, "settings", None)
        if settings is None:
            return
        raw = str(value)
        settings._edit(key, raw)
        self.sync_values()

    def sync_values(self):
        previous = self._updating
        self._updating = True
        try:
            for item_id, button in self.toggle_widgets.items():
                if not hasattr(button, "setChecked"):
                    continue
                state = self._toggle_state(
                    item_id if item_id in RIBBON_ITEMS else item_id.split(":", 1)[-1]
                )
                if button.isCheckable():
                    button.blockSignals(True)
                    button.setChecked(state)
                    button.blockSignals(False)
            for key, spin in self.field_widgets.items():
                plain_key = key.split(":")[-1]
                try:
                    value = fields.get_value(self.host.job, plain_key)
                except (AttributeError, KeyError, TypeError):
                    continue
                spin.blockSignals(True)
                spin.setValue(float(value) if isinstance(spin, QDoubleSpinBox) else int(value))
                spin.blockSignals(False)
        finally:
            self._updating = previous


class WorkbenchRibbonMixin:
    """Embeds the customizable ribbon in the bottom Workbench strip and profiles it by workspace."""

    def _init_workbench_ribbon(self):
        self.workbench_ribbon = WorkbenchRibbon(self)
        layout = None
        if hasattr(self, "style_dock") and hasattr(self.style_dock, "strip_layout"):
            layout = self.style_dock.strip_layout
        if layout is not None:
            index = 2 if layout.count() > 1 else layout.count()
            layout.insertWidget(index, self.workbench_ribbon, 0)
        else:
            self.workbench_ribbon.setParent(self)
        settings = getattr(self, "settings", None)
        if settings is not None and hasattr(settings, "job_changed"):
            settings.job_changed.connect(self.workbench_ribbon.sync_values)
        lock_action = getattr(self, "lock_layout_action", None)
        if lock_action is not None:
            lock_action.toggled.connect(lambda _checked=False: self.workbench_ribbon.sync_values())
        compact_action = getattr(self, "compact_action", None)
        if compact_action is not None:
            compact_action.toggled.connect(
                lambda _checked=False: self.workbench_ribbon.sync_values()
            )
        self.ribbon_editor = None
        self.ribbon_editor_action = None
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            action = view_menu.addAction("Customize Workbench ribbon…")
            action.triggered.connect(self.customize_workbench_ribbon)
            self.ribbon_editor_action = action

    def customize_workbench_ribbon(self):
        if self.ribbon_editor is None:
            from .ribbon_editor import RibbonEditorDialog

            self.ribbon_editor = RibbonEditorDialog(self, self.workbench_ribbon)
        self.ribbon_editor.refresh()
        self.ribbon_editor.show()
        self.ribbon_editor.raise_()
        return self.ribbon_editor

    def select_workspace(self, name):
        result = super().select_workspace(name)
        if result is not None and hasattr(self, "workbench_ribbon"):
            self.workbench_ribbon.load_for_workspace()
        return result

    def apply_variant_layout(self, name):
        result = super().apply_variant_layout(name)
        if hasattr(self, "workbench_ribbon"):
            self.workbench_ribbon.load_for_workspace()
        return result


__all__ = [
    "DEFAULT_ENTRIES",
    "RIBBON_ITEMS",
    "WorkbenchRibbon",
    "WorkbenchRibbonMixin",
    "decode_entries",
    "encode_entries",
]
