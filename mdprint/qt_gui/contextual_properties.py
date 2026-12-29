"""UI v5 Slice 1: Contextual Properties / Quick Edit sidebar.

Follows the focused setting, a picked proof block or a selected CSS variable,
shows relevant fields/CSS variables/overrides and offers a jump to CSS Workspace.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import fields, stylebot
from .properties_batch import BatchPanel, QuickTray


class ContextualPropertiesPanel(QWidget):
    """Selection/focus-aware properties editor for one setting, block or CSS variable."""

    contextChanged = Signal(str, str)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.context_kind = "none"
        self.context_key = ""
        self.context_detail = ""
        self.editors = {}
        self.block_editors = {}
        self.block_pin_buttons = {}
        self.variable_editor = None
        self._updating = False
        self.setObjectName("contextualPropertiesPanel")
        self.setAccessibleName("Contextual Properties and Quick Edit")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(3)
        self.kind_label = QLabel("Context")
        self.kind_label.setObjectName("contextKind")
        self.title_label = QLabel("No selection")
        self.title_label.setObjectName("contextTitle")
        self.title_label.setAccessibleName("Contextual properties context")
        self.title_label.setWordWrap(True)
        self.detail_label = QLabel("Focus a setting, pick a proof block, or select a CSS variable.")
        self.detail_label.setObjectName("contextDetail")
        self.detail_label.setWordWrap(True)
        root.addWidget(self.kind_label)
        root.addWidget(self.title_label)
        root.addWidget(self.detail_label)
        action_row = QHBoxLayout()
        action_row.setSpacing(3)
        self.pin_button = QPushButton("Pin field")
        self.pin_button.setCheckable(True)
        self.pin_button.setAccessibleName("Pin current field to Quick tray")
        self.pin_button.toggled.connect(self._toggle_pin)
        self.batch_add_button = QPushButton("Add to batch")
        self.batch_add_button.setAccessibleName("Add current properties to batch")
        self.batch_add_button.clicked.connect(lambda: self.batch.add_current())
        action_row.addWidget(self.pin_button)
        action_row.addWidget(self.batch_add_button)
        root.addLayout(action_row)
        self.quick_tray = QuickTray(self)
        self.batch = BatchPanel(self)
        root.addWidget(self.quick_tray)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.fields_host = QWidget()
        self.fields_layout = QVBoxLayout(self.fields_host)
        self.fields_layout.setContentsMargins(2, 2, 2, 2)
        self.fields_layout.setSpacing(3)
        self.form = QFormLayout()
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setVerticalSpacing(3)
        self.fields_layout.addLayout(self.form)
        self.block_actions = QWidget()
        self.block_actions_layout = QVBoxLayout(self.block_actions)
        self.block_actions_layout.setContentsMargins(0, 0, 0, 0)
        self.apply_block_button = QPushButton("Apply block style")
        self.apply_block_button.setAccessibleName("Apply contextual block style")
        self.apply_block_button.clicked.connect(self._apply_block)
        self.reset_block_button = QPushButton("Reset block")
        self.reset_block_button.setAccessibleName("Reset contextual block style")
        self.reset_block_button.clicked.connect(self._reset_block)
        self.block_actions_layout.addWidget(self.apply_block_button)
        self.block_actions_layout.addWidget(self.reset_block_button)
        self.block_actions.setVisible(False)
        self.fields_layout.addWidget(self.block_actions)
        self.variables_label = QLabel("CSS variables")
        self.variables_label.setObjectName("contextVariablesLabel")
        self.variables_list = QListWidget()
        self.variables_list.setAccessibleName("Contextual CSS variables")
        self.variables_list.setMaximumHeight(120)
        self.variables_list.itemDoubleClicked.connect(self._variable_activated)
        self.overrides_label = QLabel("Job overrides: 0")
        self.overrides_label.setObjectName("contextOverrides")
        self.overrides_label.setWordWrap(True)
        self.fields_layout.addWidget(self.variables_label)
        self.fields_layout.addWidget(self.variables_list)
        self.fields_layout.addWidget(self.overrides_label)
        self.fields_layout.addStretch(1)
        self.scroll.setWidget(self.fields_host)
        root.addWidget(self.scroll, 1)
        root.addWidget(self.batch)
        buttons = QVBoxLayout()
        buttons.setSpacing(3)
        self.jump_css_button = QPushButton("Jump to CSS Workspace")
        self.jump_css_button.setAccessibleName("Jump to CSS Workspace from contextual properties")
        self.jump_css_button.clicked.connect(self._jump_css)
        self.clear_button = QPushButton("Clear context")
        self.clear_button.setAccessibleName("Clear contextual properties context")
        self.clear_button.clicked.connect(self.clear_context)
        buttons.addWidget(self.jump_css_button)
        buttons.addWidget(self.clear_button)
        root.addLayout(buttons)
        self.status = QLabel("Quick edits apply to the current job.")
        self.status.setObjectName("contextStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.refresh_from_job()

    def _clear_form(self):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.editors = {}
        self.block_editors = {}
        self.block_pin_buttons = {}
        self.variable_editor = None
        self.block_actions.setVisible(False)

    def _add_editor_row(self, label, editor):
        self.form.addRow(label, editor)
        return editor

    def _set_header(self, kind, title, detail):
        self.context_kind = kind
        self.kind_label.setText(
            {
                "setting": "Setting",
                "block": "Proof block",
                "css_variable": "CSS variable",
            }.get(kind, "Context")
        )
        self.title_label.setText(title)
        self.context_detail = detail
        self.detail_label.setText(detail)
        self.contextChanged.emit(kind, title)

    def show_setting_context(self, key):
        rows = getattr(getattr(self.host, "settings", None), "rows", {})
        row = rows.get(key)
        if row is None:
            return False
        self._clear_form()
        self._updating = True
        field = row.field
        value = fields.get_value(self.host.settings.job, key)
        label = field.label or key
        editor = self._make_setting_editor(field, value, key)
        self._add_editor_row(label, editor)
        key_label = QLabel(key)
        key_label.setObjectName("contextFieldKey")
        key_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._add_editor_row("Setting key", key_label)
        self.editors[key] = editor
        self._updating = False
        self._set_header("setting", label, f"{key} · {field.group} · {field.help}")
        self.context_key = key
        self.block_actions.setVisible(False)
        self.refresh_from_job()
        self.status.setText(f"Quick edit · {key}")
        self._sync_pin_button()
        return True

    def follow_setting(self, key):
        return self.show_setting_context(key)

    def _make_setting_editor(self, field, value, key):
        if field.kind == "bool":
            editor = QCheckBox()
            editor.setChecked(bool(value))
            editor.setAccessibleName(f"Quick edit {field.label}")
            editor.toggled.connect(lambda checked, k=key: self._apply_setting(k, checked))
            return editor
        if field.kind == "enum":
            editor = QComboBox()
            editor.addItems([str(choice) for choice in field.choices])
            editor.setCurrentText("" if value is None else str(value))
            editor.setAccessibleName(f"Quick edit {field.label}")
            editor.currentTextChanged.connect(lambda text, k=key: self._apply_setting(k, text))
            return editor
        if field.kind == "multiline":
            editor = QPlainTextEdit()
            editor.setMaximumHeight(90)
            editor.setPlainText("" if value is None else str(value))
            editor.setAccessibleName(f"Quick edit {field.label}")
            editor.textChanged.connect(
                lambda e=editor, k=key: self._apply_setting(k, e.toPlainText())
            )
            return editor
        editor = QLineEdit("" if value is None else str(value))
        editor.setAccessibleName(f"Quick edit {field.label}")
        editor.textChanged.connect(lambda text, k=key: self._apply_setting(k, text))
        return editor

    def _apply_setting(self, key, raw):
        if self._updating:
            return
        settings = getattr(self.host, "settings", None)
        if settings is None or key not in settings.rows:
            return
        row = settings.rows[key]
        row.changed.emit(key, raw)
        error = settings.errors.get(key, "")
        if error:
            self.status.setText(f"Could not apply {key}: {error}")
            return
        if key not in settings.errors:
            row.set_value(fields.get_value(settings.job, key), key in settings.locks)
        self.status.setText(f"Applied · {key}")
        self.refresh_from_job()
        if hasattr(self.host, "_report"):
            self.host._report(f"Contextual quick edit · {key}")

    def show_block_context(self, selector="", description=""):
        self._clear_form()
        self._updating = True
        selector = str(selector or "")
        self.block_selector = QLineEdit(selector)
        self.block_selector.setAccessibleName("Contextual block CSS selector")
        self.block_selector.setPlaceholderText("CSS selector or pick a block in the proof")
        self.block_selector.editingFinished.connect(self._block_selector_changed)
        self._add_editor_row("Selector", self.block_selector)
        values = {}
        if selector:
            try:
                values = stylebot.read_block(self.host.job.css.extra_css, selector)
            except (ValueError, KeyError):
                values = {}
        for title, rows in stylebot.GROUPS:
            heading = QLabel(title)
            heading.setObjectName("contextGroupHeading")
            self._add_editor_row(heading, QLabel(""))
            for name, label in rows:
                editor = QLineEdit(str(values.get(name, "")))
                editor.setPlaceholderText("inherit")
                editor.setAccessibleName(f"Contextual block {label}")
                editor.editingFinished.connect(self._apply_block)
                self.block_editors[name] = editor
                holder = QWidget()
                row_layout = QHBoxLayout(holder)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(2)
                pin = QPushButton("📌")
                pin.setCheckable(True)
                pin.setFixedWidth(26)
                pin.setToolTip(f"Pin block field {label} to Quick tray")
                pin.setAccessibleName(f"Pin block field {label}")
                pin.toggled.connect(
                    lambda checked, prop=name: self._toggle_block_field_pin(prop, checked)
                )
                self.block_pin_buttons[name] = pin
                row_layout.addWidget(editor, 1)
                row_layout.addWidget(pin)
                self._add_editor_row(label, holder)
        self._updating = False
        detail = description or selector or "No block selected yet"
        self._set_header("block", selector or "Proof block", detail)
        self.context_key = selector
        self.block_actions.setVisible(bool(selector))
        self.refresh_from_job()
        self.status.setText(
            "Edit StyleBot declarations for the selected block."
            if selector
            else "Pick a block in the Reading PDF."
        )
        self._sync_pin_button()
        self._sync_block_pin_buttons()
        return True

    def _block_selector_changed(self):
        if self._updating:
            return
        selector = self.block_selector.text().strip()
        self.context_key = selector
        panel = getattr(getattr(self.host, "style_dock", None), "css", None)
        stylebot_panel = getattr(panel, "stylebot", None) if panel is not None else None
        if stylebot_panel is not None and selector:
            stylebot_panel.select_block(selector, self.context_detail)
        self.block_actions.setVisible(bool(selector))
        self.status.setText(f"Block selector · {selector}" if selector else "No block selector.")

    def _block_values(self):
        return {
            name: editor.text().strip()
            for name, editor in self.block_editors.items()
            if editor.text().strip()
        }

    def _apply_block(self):
        if self._updating:
            return
        selector = self.block_selector.text().strip() if hasattr(self, "block_selector") else ""
        if not selector:
            self.status.setText("Pick a block or enter a CSS selector first.")
            return
        if hasattr(self.host, "_stylebot_apply"):
            self.host._stylebot_apply(selector, self._block_values())
            self.status.setText(f"Applied StyleBot block · {selector}")
            self.refresh_from_job()

    def _reset_block(self):
        selector = self.block_selector.text().strip() if hasattr(self, "block_selector") else ""
        if selector and hasattr(self.host, "_stylebot_apply"):
            self.host._stylebot_apply(selector, {}, reset=True)
            for editor in self.block_editors.values():
                editor.setText("")
            self.status.setText(f"Reset StyleBot block · {selector}")

    def _variable_activated(self, item):
        text = item.text()
        if " = " in text:
            self.show_css_context(text.split(" = ", 1)[0])

    def show_css_context(self, name):
        name = str(name or "").strip()
        if not name:
            return False
        variables = dict(getattr(self.host.job.css, "variables", {}) or {})
        value = variables.get(name, "")
        self._clear_form()
        self._updating = True
        name_edit = QLineEdit(name)
        name_edit.setReadOnly(True)
        name_edit.setAccessibleName("Contextual CSS variable name")
        self._add_editor_row("Variable", name_edit)
        editor = QLineEdit(str(value))
        editor.setAccessibleName("Contextual CSS variable value")
        editor.setPlaceholderText("empty removes the override")
        editor.textChanged.connect(lambda text, n=name: self._apply_variable(n, text))
        self.variable_editor = editor
        self._add_editor_row("Value", editor)
        self._updating = False
        self._set_header(
            "css_variable", name, f"Job CSS variable override · {value or '(not set)'}"
        )
        self.context_key = name
        self.block_actions.setVisible(False)
        self.refresh_from_job()
        self.status.setText(f"Quick edit CSS variable · {name}")
        self._sync_pin_button()
        return True

    def _apply_variable(self, name, value):
        if self._updating:
            return
        settings = getattr(self.host, "settings", None)
        before = (
            settings._capture_state()
            if settings is not None and hasattr(settings, "_capture_state")
            else None
        )
        variables = self.host.job.css.variables
        previous = str(variables.get(name, "") or "")
        if str(value).strip():
            variables[name] = str(value).strip()
        else:
            variables.pop(name, None)
        current = str(variables.get(name, "") or "")
        if settings is not None:
            if before is not None and hasattr(settings, "_push_history"):
                settings._push_history(before)
            if hasattr(settings, "job_changed"):
                settings.job_changed.emit()
        self.detail_label.setText(f"Job CSS variable override · {variables.get(name, '(not set)')}")
        self.status.setText(f"Applied CSS variable · {name}")
        self.refresh_from_job()
        if hasattr(self.host, "record_activity"):
            self.host.record_activity(
                "css", f"CSS variable {name}", f"{previous or '(empty)'} → {current or '(removed)'}"
            )

    def _jump_css(self):
        if not hasattr(self.host, "show_extra_panel"):
            return
        dock = self.host.show_extra_panel("css_workspace", True)
        if dock is not None:
            dock.show()
            dock.raise_()
        panel = getattr(self.host, "extra_panels", {}).get("css_workspace")
        if panel is not None and hasattr(panel, "tabs"):
            panel.tabs.setCurrentIndex(2 if self.context_kind == "block" else 0)
        self.status.setText("Opened CSS Workspace")

    def refresh_from_job(self):
        job = getattr(self.host, "job", None)
        if job is None:
            return
        variables = dict(getattr(job.css, "variables", {}) or {})
        current = (
            self.variables_list.currentItem().text()
            if self.variables_list.currentItem() is not None
            else ""
        )
        self.variables_list.blockSignals(True)
        self.variables_list.clear()
        for name, value in sorted(variables.items()):
            self.variables_list.addItem(f"{name} = {value}")
        if current:
            matches = self.variables_list.findItems(current, Qt.MatchFlag.MatchExactly)
            if matches:
                self.variables_list.setCurrentItem(matches[0])
        self.variables_list.blockSignals(False)
        extra = str(getattr(job.css, "extra_css", "") or "")
        self.overrides_label.setText(
            f"Job overrides: {len(variables)} CSS variable(s) · inline CSS {len(extra)} char(s)"
        )

    def current_pin_token(self):
        if self.context_kind == "setting" and self.context_key:
            return f"setting:{self.context_key}"
        if self.context_kind == "css_variable" and self.context_key:
            return f"variable:{self.context_key}"
        return ""

    def current_batch_tokens(self):
        if self.context_kind == "setting" and self.context_key:
            return [f"setting:{self.context_key}"]
        if self.context_kind == "css_variable" and self.context_key:
            return [f"variable:{self.context_key}"]
        if self.context_kind == "block" and self.context_key:
            return [
                f"block|{self.context_key}|{name}"
                for name, editor in self.block_editors.items()
                if editor.text().strip()
            ]
        return []

    def _toggle_pin(self, checked):
        token = self.current_pin_token()
        if not token:
            self._sync_pin_button()
            return
        self.quick_tray.set_pin(token, bool(checked))
        self._sync_pin_button()
        self.status.setText(f"Pinned · {token}" if checked else f"Unpinned · {token}")

    def _sync_pin_button(self):
        if not hasattr(self, "pin_button"):
            return
        token = self.current_pin_token()
        pinned = bool(token and self.quick_tray.is_pinned(token))
        self.pin_button.blockSignals(True)
        self.pin_button.setEnabled(bool(token))
        self.pin_button.setChecked(pinned)
        self.pin_button.setText("Pinned ✓" if pinned else "Pin field")
        self.pin_button.blockSignals(False)

    def _sync_block_pin_buttons(self):
        selector = self.context_key if self.context_kind == "block" else ""
        for name, button in self.block_pin_buttons.items():
            token = f"block|{selector}|{name}" if selector else ""
            pinned = bool(token and self.quick_tray.is_pinned(token))
            button.blockSignals(True)
            button.setEnabled(bool(token))
            button.setChecked(pinned)
            button.blockSignals(False)

    def _toggle_block_field_pin(self, prop, checked):
        if self.context_kind != "block" or not self.context_key:
            self._sync_block_pin_buttons()
            return
        token = f"block|{self.context_key}|{prop}"
        self.quick_tray.set_pin(token, bool(checked))
        self._sync_block_pin_buttons()
        self.status.setText(
            f"Pinned block field · {token}" if checked else f"Unpinned block field · {token}"
        )

    def _apply_quick_block(self, selector, prop, value):
        try:
            values = stylebot.read_block(self.host.job.css.extra_css, selector)
        except (ValueError, KeyError):
            values = {}
        if str(value).strip():
            values[prop] = str(value).strip()
        else:
            values.pop(prop, None)
        if hasattr(self.host, "_stylebot_apply"):
            self.host._stylebot_apply(selector, values)
            self.status.setText(f"Applied quick block field · {selector} {prop}")
            self.refresh_from_job()

    def clear_context(self):
        self._clear_form()
        self._set_header(
            "none", "No selection", "Focus a setting, pick a proof block, or select a CSS variable."
        )
        self.context_key = ""
        self.status.setText("Context cleared.")
        self.refresh_from_job()
        self._sync_pin_button()


class ContextualPropertiesMixin:
    """Creates and wires the Contextual Properties / Quick Edit sidebar."""

    def _init_contextual_properties(self):
        self.contextual_panel = ContextualPropertiesPanel(self)
        box = QDockWidget("Properties", self)
        box.setObjectName("contextual_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.contextual_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "inspect_dock", None) or getattr(self, "settings_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.contextual_dock = box
        self.contextual_action = box.toggleViewAction()
        self.contextual_action.setText("Properties")
        self.contextual_action.setToolTip("Contextual Properties / Quick Edit sidebar")
        self.contextual_action.setObjectName("contextualPropertiesAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.contextual_action)
        settings = getattr(self, "settings", None)
        if settings is not None:
            for key, row in getattr(settings, "rows", {}).items():
                control = getattr(row, "control", None)
                if control is not None:
                    control.installEventFilter(self)
                    control.setProperty("contextualSettingKey", key)
            if hasattr(settings, "job_changed"):
                settings.job_changed.connect(self._refresh_contextual_properties)
        panels = getattr(self, "extra_panels", {})
        css_panel = panels.get("css_workspace")
        if css_panel is not None and hasattr(css_panel, "variable_selected"):
            css_panel.variable_selected.connect(self.contextual_panel.show_css_context)

    def _refresh_contextual_properties(self):
        if hasattr(self, "contextual_panel"):
            self.contextual_panel.refresh_from_job()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.FocusIn, QEvent.Type.MouseButtonPress):
            key = obj.property("contextualSettingKey") if hasattr(obj, "property") else None
            if key and hasattr(self, "contextual_panel"):
                self.contextual_panel.show_setting_context(str(key))
        if hasattr(super(), "eventFilter"):
            return super().eventFilter(obj, event)
        return False


__all__ = ["ContextualPropertiesMixin", "ContextualPropertiesPanel"]
