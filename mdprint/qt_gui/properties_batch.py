"""UI v5 Slice 2: Quick tray pinning and batch apply for Contextual Properties."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import fields, stylebot
from ..validation import parse_entry


class QuickTray(QWidget):
    """Pinned contextual fields shown as compact quick editors."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.host = panel.host
        self._pins = self._read_pins()
        self.editors = {}
        self.setObjectName("contextualQuickTray")
        self.setAccessibleName("Pinned Quick tray")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 2)
        root.setSpacing(2)
        self.title = QLabel("Quick tray")
        self.title.setObjectName("quickTrayTitle")
        root.addWidget(self.title)
        self.rows_host = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(2)
        root.addWidget(self.rows_host)
        self.hint = QLabel("No pinned fields — use Pin field.")
        self.hint.setObjectName("quickTrayHint")
        root.addWidget(self.hint)
        self.refresh()

    def _read_pins(self):
        raw = self.host.preferences.value("contextual/pinned", [])
        if isinstance(raw, list):
            return [str(token) for token in raw if token]
        if isinstance(raw, str) and raw:
            return [part for part in raw.split("\u001f") if part]
        return []

    def _write_pins(self):
        self.host.preferences.setValue("contextual/pinned", list(self._pins))
        self.host.preferences.sync()

    def tokens(self):
        return list(self._pins)

    def is_pinned(self, token):
        return str(token) in self._pins

    def toggle(self, token):
        token = str(token)
        if token in self._pins:
            self._pins.remove(token)
            pinned = False
        else:
            self._pins.append(token)
            pinned = True
        self._write_pins()
        self.refresh()
        return pinned

    def set_pin(self, token, on):
        token = str(token)
        if on and token not in self._pins:
            self._pins.append(token)
        elif not on and token in self._pins:
            self._pins.remove(token)
        else:
            return self.is_pinned(token)
        self._write_pins()
        self.refresh()
        return self.is_pinned(token)

    def _clear_rows(self):
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _make_editor(self, token):
        host = self.host
        settings = getattr(host, "settings", None)
        if token.startswith("setting:"):
            key = token.split(":", 1)[1]
            row = getattr(settings, "rows", {}).get(key) if settings is not None else None
            if row is None:
                return None, None
            value = fields.get_value(settings.job, key)
            editor = self.panel._make_setting_editor(row.field, value, key)
            editor.setAccessibleName(f"Quick tray {row.field.label}")
            label = row.field.label
        elif token.startswith("variable:"):
            name = token.split(":", 1)[1]
            label = name
            editor = QLineEdit(str(getattr(host.job.css, "variables", {}).get(name, "")))
            editor.setAccessibleName(f"Quick tray CSS variable {name}")
            editor.setPlaceholderText("empty removes override")
            editor.editingFinished.connect(
                lambda n=name, e=editor: self.panel._apply_variable(n, e.text())
            )
        elif token.startswith("block|"):
            parts = token.split("|", 2)
            if len(parts) != 3:
                return None, None
            _prefix, selector, prop = parts
            label = f"{selector} · {prop}"
            try:
                values = stylebot.read_block(host.job.css.extra_css, selector)
            except (ValueError, KeyError):
                values = {}
            editor = QLineEdit(str(values.get(prop, "")))
            editor.setAccessibleName(f"Quick tray block field {selector} {prop}")
            editor.editingFinished.connect(
                lambda s=selector, p=prop, e=editor: self.panel._apply_quick_block(s, p, e.text())
            )
        else:
            return None, None
        return label, editor

    def refresh(self):
        self._clear_rows()
        self.editors = {}
        for token in self._pins:
            label, editor = self._make_editor(token)
            if editor is None:
                continue
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            name_label = QLabel(str(label))
            name_label.setMinimumWidth(70)
            name_label.setWordWrap(True)
            unpin = QPushButton("×")
            unpin.setFixedWidth(24)
            unpin.setToolTip("Unpin from Quick tray")
            unpin.setAccessibleName(f"Unpin {label} from Quick tray")
            unpin.clicked.connect(lambda _checked=False, t=token: self._unpin(t))
            row.addWidget(name_label)
            row.addWidget(editor, 1)
            row.addWidget(unpin)
            self.rows_layout.addWidget(holder)
            self.editors[token] = editor
        self.hint.setVisible(not self.editors)

    def _unpin(self, token):
        if token in self._pins:
            self._pins.remove(token)
            self._write_pins()
            self.refresh()
            if hasattr(self.panel, "_sync_pin_button"):
                self.panel._sync_pin_button()
                self.panel._sync_block_pin_buttons()

    def sync_values(self):
        host = self.host
        settings = getattr(host, "settings", None)
        for token, editor in self.editors.items():
            editor.blockSignals(True)
            try:
                if token.startswith("setting:") and settings is not None:
                    key = token.split(":", 1)[1]
                    value = fields.get_value(settings.job, key)
                    if isinstance(editor, QCheckBox):
                        editor.setChecked(bool(value))
                    elif isinstance(editor, QComboBox):
                        editor.setCurrentText("" if value is None else str(value))
                    elif isinstance(editor, QLineEdit):
                        editor.setText("" if value is None else str(value))
                elif token.startswith("variable:"):
                    name = token.split(":", 1)[1]
                    editor.setText(str(getattr(host.job.css, "variables", {}).get(name, "")))
                elif token.startswith("block|"):
                    _prefix, selector, prop = token.split("|", 2)
                    try:
                        values = stylebot.read_block(host.job.css.extra_css, selector)
                    except (ValueError, KeyError):
                        values = {}
                    editor.setText(str(values.get(prop, "")))
            finally:
                editor.blockSignals(False)


class BatchPanel(QWidget):
    """Multi-select target list, shared value preview and one-click apply/undo."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.host = panel.host
        self.targets = []
        self._last_count = 0
        self.setObjectName("contextualBatchPanel")
        self.setAccessibleName("Batch properties editor")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 2)
        root.setSpacing(2)
        self.title = QLabel("Batch · multi-select")
        self.title.setObjectName("batchTitle")
        root.addWidget(self.title)
        self.list = QListWidget()
        self.list.setAccessibleName("Batch property targets")
        self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.list.setMaximumHeight(88)
        self.list.itemSelectionChanged.connect(self.update_preview)
        root.addWidget(self.list)
        self.value = QLineEdit()
        self.value.setAccessibleName("Shared batch value")
        self.value.setPlaceholderText("Shared value for selected properties")
        self.value.textChanged.connect(lambda _text: self.update_preview())
        root.addWidget(self.value)
        self.preview_label = QLabel("Affected: 0")
        self.preview_label.setObjectName("batchPreview")
        self.preview_label.setWordWrap(True)
        root.addWidget(self.preview_label)
        buttons = QHBoxLayout()
        buttons.setSpacing(2)
        self.preview_button = QPushButton("Preview")
        self.preview_button.setAccessibleName("Preview batch affected properties")
        self.preview_button.clicked.connect(self.update_preview)
        self.apply_button = QPushButton("Apply")
        self.apply_button.setAccessibleName("Apply batch to selected properties")
        self.apply_button.clicked.connect(self.apply)
        self.undo_button = QPushButton("Undo")
        self.undo_button.setAccessibleName("Undo last batch apply")
        self.undo_button.clicked.connect(self.undo)
        self.remove_button = QPushButton("Remove")
        self.remove_button.setAccessibleName("Remove selected batch targets")
        self.remove_button.clicked.connect(self.remove_selected)
        buttons.addWidget(self.preview_button)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.undo_button)
        buttons.addWidget(self.remove_button)
        root.addLayout(buttons)

    def add_tokens(self, tokens):
        added = 0
        for token in tokens:
            token = str(token)
            if token and token not in self.targets:
                self.targets.append(token)
                self.list.addItem(QListWidgetItem(token))
                added += 1
        if added:
            self.list.selectAll()
        self.update_preview()
        return added

    def add_current(self):
        return self.add_tokens(self.panel.current_batch_tokens())

    def selected_tokens(self):
        selected = [item.text() for item in self.list.selectedItems()]
        return selected or list(self.targets)

    def remove_selected(self):
        selected = {item.text() for item in self.list.selectedItems()}
        if not selected:
            return
        self.targets = [token for token in self.targets if token not in selected]
        for row in range(self.list.count() - 1, -1, -1):
            if self.list.item(row).text() in selected:
                self.list.takeItem(row)
        self.update_preview()

    def _describe(self, token, raw):
        host = self.host
        settings = getattr(host, "settings", None)
        if token.startswith("setting:"):
            key = token.split(":", 1)[1]
            row = getattr(settings, "rows", {}).get(key) if settings is not None else None
            if row is None:
                return None
            old = fields.get_value(settings.job, key)
            try:
                new = parse_entry(row.field, raw)
            except (ValueError, TypeError) as error:
                return {"token": token, "key": key, "old": old, "new": raw, "error": str(error)}
            return {"token": token, "key": key, "old": old, "new": new, "error": ""}
        if token.startswith("variable:"):
            name = token.split(":", 1)[1]
            old = getattr(host.job.css, "variables", {}).get(name, "")
            new = str(raw or "").strip()
            return {"token": token, "key": name, "old": old, "new": new or "(removed)", "error": ""}
        if token.startswith("block|"):
            parts = token.split("|", 2)
            if len(parts) != 3:
                return None
            _prefix, selector, prop = parts
            try:
                values = stylebot.read_block(host.job.css.extra_css, selector)
            except (ValueError, KeyError):
                values = {}
            key = f"{selector}:{prop}"
            return {
                "token": token,
                "key": key,
                "old": values.get(prop, ""),
                "new": raw,
                "error": "",
            }
        return None

    def preview(self):
        raw = self.value.text().strip()
        items = []
        errors = []
        for token in self.selected_tokens():
            described = self._describe(token, raw)
            if described is None:
                continue
            items.append(described)
            if described.get("error"):
                errors.append(f"{described['key']}: {described['error']}")
        return {"count": len(items), "items": items, "errors": errors, "value": raw}

    def update_preview(self):
        preview = self.preview()
        if preview["count"] == 0:
            self.preview_label.setText("Affected: 0 · add properties to the batch")
            return preview
        if preview["errors"]:
            self.preview_label.setText(
                f"Affected: {preview['count']} · errors: {'; '.join(preview['errors'][:2])}"
            )
            return preview
        sample = " · ".join(
            f"{item['key']}: {item['old']} → {item['new']}" for item in preview["items"][:3]
        )
        self.preview_label.setText(f"Affected: {preview['count']} · {sample}")
        return preview

    def apply(self):
        preview = self.update_preview()
        if not preview["count"]:
            self.panel.status.setText("Batch: no targets selected.")
            return 0
        if preview["errors"]:
            self.panel.status.setText(f"Batch blocked: {preview['errors'][0]}")
            return 0
        settings = getattr(self.host, "settings", None)
        if settings is None:
            return 0
        before = settings._capture_state()
        raw = preview["value"]
        applied = 0
        block_groups = {}
        for item in preview["items"]:
            token = item["token"]
            if token.startswith("setting:"):
                key = item["key"]
                row = settings.rows[key]
                try:
                    value = parse_entry(row.field, raw)
                except (ValueError, TypeError) as error:
                    settings.errors[key] = str(error)
                    row.set_error(str(error))
                    continue
                settings.errors.pop(key, None)
                old_value = item.get("old")
                fields.set_value(settings.job, key, value)
                new_value = fields.get_value(settings.job, key)
                settings.record_override(key, new_value)
                row.set_value(new_value, key in settings.locks)
                row.set_error("")
                if new_value != old_value and hasattr(settings, "setting_changed"):
                    settings.setting_changed.emit(key, old_value, new_value)
                applied += 1
            elif token.startswith("variable:"):
                name = item["key"]
                if raw:
                    self.host.job.css.variables[name] = raw
                else:
                    self.host.job.css.variables.pop(name, None)
                applied += 1
            elif token.startswith("block|"):
                _prefix, selector, prop = token.split("|", 2)
                block_groups.setdefault(selector, {})[prop] = raw
        for selector, changes in block_groups.items():
            try:
                values = stylebot.read_block(self.host.job.css.extra_css, selector)
                values.update({name: value for name, value in changes.items() if value})
                for name, value in changes.items():
                    if not value:
                        values.pop(name, None)
                stylebot.apply_to_job(self.host.job, selector, values)
                applied += len(changes)
            except (ValueError, KeyError):
                continue
        if applied:
            settings._update_comparisons()
            settings._push_history(before)
            settings.job_changed.emit()
            self._last_count = applied
            self.panel.refresh_from_job()
        self.panel.status.setText(f"Batch applied · {applied} affected")
        self.update_preview()
        return applied

    def undo(self):
        settings = getattr(self.host, "settings", None)
        if settings is None:
            return False
        if settings.undo():
            self.panel.status.setText(f"Undid batch · {self._last_count} affected")
            self.panel.refresh_from_job()
            self.update_preview()
            return True
        self.panel.status.setText("Nothing to undo in batch.")
        return False


__all__ = ["BatchPanel", "QuickTray"]
