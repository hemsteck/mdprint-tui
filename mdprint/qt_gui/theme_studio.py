"""UI v5 Slice 4: UI Scale & Theme Studio (scale, palettes, accent, tokens, import/export)."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import theme


class ThemeStudioPanel(QWidget):
    """Theme palette, UI scale, accent, named token and profile controls."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self._syncing = False
        self.setObjectName("themeStudioPanel")
        self.setAccessibleName("UI Scale and Theme Studio")
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        self.title = QLabel("UI Scale & Theme Studio")
        self.title.setObjectName("themeStudioTitle")
        root.addWidget(self.title)
        form = QFormLayout()
        form.setSpacing(4)
        self.palette_combo = QComboBox()
        self.palette_combo.setAccessibleName("Interface palette")
        for key, label in theme.THEME_CHOICES:
            self.palette_combo.addItem(label, key)
        self.palette_combo.currentIndexChanged.connect(self._palette_changed)
        form.addRow("Palette", self.palette_combo)
        scale_row = QHBoxLayout()
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(theme.MIN_UI_SCALE, theme.MAX_UI_SCALE)
        self.scale_slider.setAccessibleName("UI scale slider")
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(theme.MIN_UI_SCALE, theme.MAX_UI_SCALE)
        self.scale_spin.setSuffix("%")
        self.scale_spin.setAccessibleName("UI scale percent")
        self.scale_slider.valueChanged.connect(self._slider_moved)
        self.scale_spin.valueChanged.connect(self._scale_changed)
        scale_row.addWidget(self.scale_slider, 1)
        scale_row.addWidget(self.scale_spin)
        form.addRow("UI scale", scale_row)
        accent_row = QHBoxLayout()
        self.accent_edit = QLineEdit(theme.DEFAULT_ACCENT)
        self.accent_edit.setAccessibleName("Accent colour hex")
        self.accent_edit.editingFinished.connect(self._accent_changed)
        self.accent_button = QPushButton("Pick…")
        self.accent_button.setAccessibleName("Pick accent colour")
        self.accent_button.clicked.connect(self._pick_accent)
        accent_row.addWidget(self.accent_edit, 1)
        accent_row.addWidget(self.accent_button)
        form.addRow("Accent", accent_row)
        root.addLayout(form)
        self.tokens_label = QLabel("Named theme tokens")
        self.tokens_label.setObjectName("themeTokensLabel")
        root.addWidget(self.tokens_label)
        self.tokens_table = QTableWidget(len(theme.THEME_TOKENS), 2)
        self.tokens_table.setAccessibleName("Named theme tokens table")
        self.tokens_table.setHorizontalHeaderLabels(["Token", "Value"])
        self.tokens_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.tokens_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tokens_table.setEditTriggers(QTableWidget.EditTrigger.AllEditTriggers)
        for row, token in enumerate(theme.THEME_TOKENS):
            item = QTableWidgetItem(token)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tokens_table.setItem(row, 0, item)
            self.tokens_table.setItem(row, 1, QTableWidgetItem(""))
        self.tokens_table.setMaximumHeight(180)
        root.addWidget(self.tokens_table)
        token_buttons = QHBoxLayout()
        self.apply_tokens_button = QPushButton("Apply tokens")
        self.apply_tokens_button.setAccessibleName("Apply named theme tokens")
        self.apply_tokens_button.clicked.connect(self._apply_tokens)
        self.default_tokens_button = QPushButton("Palette defaults")
        self.default_tokens_button.setAccessibleName("Reset theme tokens to palette defaults")
        self.default_tokens_button.clicked.connect(self._default_tokens)
        token_buttons.addWidget(self.apply_tokens_button)
        token_buttons.addWidget(self.default_tokens_button)
        root.addLayout(token_buttons)
        profile_buttons = QHBoxLayout()
        self.export_button = QPushButton("Export…")
        self.export_button.setAccessibleName("Export theme profile")
        self.export_button.clicked.connect(self._export_dialog)
        self.import_button = QPushButton("Import…")
        self.import_button.setAccessibleName("Import theme profile")
        self.import_button.clicked.connect(self._import_dialog)
        self.reset_button = QPushButton("Reset studio")
        self.reset_button.setAccessibleName("Reset UI scale and theme studio")
        self.reset_button.clicked.connect(self._reset)
        profile_buttons.addWidget(self.export_button)
        profile_buttons.addWidget(self.import_button)
        profile_buttons.addWidget(self.reset_button)
        root.addLayout(profile_buttons)
        self.status = QLabel("Live preview applies immediately; reset restores light 100%.")
        self.status.setObjectName("themeStudioStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch(1)

    def sync_from_app(self):
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is None:
            return
        profile = theme.theme_profile(app)
        self._syncing = True
        try:
            index = self.palette_combo.findData(profile["theme"])
            if index >= 0:
                self.palette_combo.setCurrentIndex(index)
            self.scale_slider.setValue(profile["ui_scale"])
            self.scale_spin.setValue(profile["ui_scale"])
            self.accent_edit.setText(profile["accent"])
            base = dict(theme.PALETTES[profile["theme"]])
            base.update(profile.get("tokens", {}))
            base["accent"] = profile["accent"]
            for row, token in enumerate(theme.THEME_TOKENS):
                self.tokens_table.item(row, 1).setText(str(base.get(token, "")))
        finally:
            self._syncing = False

    def _palette_changed(self, _index):
        if self._syncing:
            return
        self.host.apply_theme_studio(palette=self.palette_combo.currentData())

    def _slider_moved(self, value):
        if self._syncing:
            return
        self.scale_spin.setValue(value)

    def _scale_changed(self, value):
        if self._syncing:
            return
        self.scale_slider.setValue(value)
        self.host.apply_theme_studio(scale=value)

    def _accent_changed(self):
        if self._syncing:
            return
        self.host.apply_theme_studio(accent=self.accent_edit.text().strip())

    def _pick_accent(self):
        initial = QColor(self.accent_edit.text().strip())
        chosen = QColorDialog.getColor(
            initial if initial.isValid() else QColor(theme.DEFAULT_ACCENT), self, "Accent colour"
        )
        if chosen.isValid():
            self.accent_edit.setText(chosen.name())
            self.host.apply_theme_studio(accent=chosen.name())

    def tokens_from_table(self):
        app = QApplication.instance()
        profile = (
            theme.theme_profile(app)
            if app is not None
            else {"theme": "light", "accent": theme.DEFAULT_ACCENT}
        )
        defaults = dict(theme.PALETTES[profile["theme"]])
        defaults["accent"] = profile["accent"]
        tokens = {}
        for row, token in enumerate(theme.THEME_TOKENS):
            item = self.tokens_table.item(row, 1)
            value = item.text().strip() if item is not None else ""
            if value and value != defaults.get(token):
                tokens[token] = value
        return tokens

    def _apply_tokens(self):
        if self._syncing:
            return
        tokens = self.tokens_from_table()
        accent = tokens.pop("accent", None)
        self.host.apply_theme_studio(accent=accent, tokens=tokens)

    def _default_tokens(self):
        self.host.apply_theme_studio(tokens={})

    def _export_dialog(self):
        path, _selected = QFileDialog.getSaveFileName(
            self, "Export theme profile", "mdprint-theme.json", "JSON (*.json)"
        )
        if path:
            self.host.export_theme(path)

    def _import_dialog(self):
        path, _selected = QFileDialog.getOpenFileName(
            self, "Import theme profile", "", "JSON (*.json)"
        )
        if path:
            self.host.import_theme(path)

    def _reset(self):
        self.host.reset_theme_studio()


class ThemeStudioMixin:
    """Owns the Theme Studio dock and persists UI scale/theme/accent/tokens."""

    def _init_theme_studio(self):
        self.theme_panel = ThemeStudioPanel(self)
        box = QDockWidget("Theme studio", self)
        box.setObjectName("theme_studio_dock")
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        box.setWidget(self.theme_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, "settings_dock", None) or getattr(self, "contextual_dock", None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        self.theme_studio_dock = box
        self.theme_studio = self.theme_panel
        self.theme_studio_action = box.toggleViewAction()
        self.theme_studio_action.setText("Theme studio")
        self.theme_studio_action.setToolTip("UI scale, palettes, accent and named theme tokens")
        self.theme_studio_action.setObjectName("themeStudioAction")
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace("&", "").lower() == "view":
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.theme_studio_action)
        saved_theme = str(self.preferences.value("ui_theme", "") or "")
        saved_scale = str(self.preferences.value("ui_scale", "") or "")
        saved_accent = str(self.preferences.value("ui_accent", "") or "")
        saved_tokens = str(self.preferences.value("ui_tokens", "") or "")
        if saved_theme or saved_scale or saved_accent or saved_tokens:
            app = QApplication.instance()
            if app is not None:
                profile = theme.theme_profile(app)
                theme_name = saved_theme or profile["theme"]
                scale = int(saved_scale) if saved_scale.isdigit() else profile["ui_scale"]
                accent = saved_accent or profile["accent"]
                tokens = self._parse_theme_tokens(saved_tokens)
                density = app.property("mdprint_density") or getattr(
                    self, "density_name", "compact"
                )
                tab_size = app.property("mdprint_tab_size") or getattr(
                    self, "tab_size_name", "comfortable"
                )
                theme.apply_theme(app, theme_name, density, tab_size, scale, accent, tokens)
        self.theme_panel.sync_from_app()

    @staticmethod
    def _parse_theme_tokens(raw):
        tokens = {}
        for part in str(raw or "").split("\u001f"):
            if "=" in part:
                key, value = part.split("=", 1)
                if key in theme.THEME_TOKENS and value:
                    tokens[key] = value
        return tokens

    @staticmethod
    def _encode_theme_tokens(tokens):
        return "\u001f".join(f"{key}={value}" for key, value in sorted((tokens or {}).items()))

    def apply_theme_studio(self, palette=None, scale=None, accent=None, tokens=None, save=True):
        app = QApplication.instance()
        if app is None:
            return None
        current = theme.theme_profile(app)
        new_theme = theme.normalise_theme(palette if palette is not None else current["theme"])
        new_scale = theme.normalise_ui_scale(scale if scale is not None else current["ui_scale"])
        if accent is None:
            if palette is not None and new_theme != current["theme"]:
                new_accent = theme.PALETTES[new_theme]["accent"]
            else:
                new_accent = current["accent"]
        else:
            new_accent = str(accent or "").strip()
            if not QColor(new_accent).isValid():
                if hasattr(self, "theme_panel"):
                    self.theme_panel.status.setText(
                        f"Invalid accent colour: {new_accent or '(empty)'}"
                    )
                return current
            new_accent = QColor(new_accent).name()
        new_tokens = theme.normalise_tokens(tokens if tokens is not None else current["tokens"])
        density = app.property("mdprint_density") or getattr(self, "density_name", "compact")
        tab_size = app.property("mdprint_tab_size") or getattr(self, "tab_size_name", "comfortable")
        theme.apply_theme(app, new_theme, density, tab_size, new_scale, new_accent, new_tokens)
        if save:
            self.preferences.setValue("ui_theme", new_theme)
            self.preferences.setValue("ui_scale", new_scale)
            self.preferences.setValue("ui_accent", new_accent)
            self.preferences.setValue("ui_tokens", self._encode_theme_tokens(new_tokens))
            self.preferences.sync()
        if hasattr(self, "theme_panel"):
            self.theme_panel.sync_from_app()
            self.theme_panel.status.setText(
                f"Theme {new_theme.replace('_', ' ')} · UI scale {new_scale}% · accent {new_accent}"
            )
        if save and hasattr(self, "_report"):
            self._report(f"Theme studio · {new_scale}% · {new_theme}")
        if save and hasattr(self, "record_activity"):
            self.record_activity(
                "theme", f"Theme {new_theme.replace('_', ' ')}", f"scale {new_scale}% · accent {new_accent}"
            )
        return new_scale

    def export_theme(self, path):
        app = QApplication.instance()
        profile = theme.theme_profile(app) if app is not None else {}
        profile["ui_scale"] = profile.get("ui_scale", 100)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(profile, handle, indent=2, sort_keys=True)
        if hasattr(self, "theme_panel"):
            self.theme_panel.status.setText(f"Exported theme profile · {path}")
        return path

    def import_theme(self, path):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as error:
            if hasattr(self, "theme_panel"):
                self.theme_panel.status.setText(f"Could not import theme: {error}")
            return None
        if not isinstance(data, dict):
            if hasattr(self, "theme_panel"):
                self.theme_panel.status.setText("Theme profile is not a JSON object.")
            return None
        if "tab_size" in data and hasattr(self, "set_tab_size"):
            self.set_tab_size(data.get("tab_size"))
        if "density" in data:
            theme.set_density(data.get("density"), QApplication.instance())
        result = self.apply_theme_studio(
            palette=data.get("theme"),
            scale=data.get("ui_scale"),
            accent=data.get("accent"),
            tokens=data.get("tokens"),
        )
        if hasattr(self, "theme_panel"):
            self.theme_panel.status.setText(f"Imported theme profile · {path}")
        return result

    def reset_theme_studio(self):
        result = self.apply_theme_studio(
            palette="light",
            scale=theme.DEFAULT_UI_SCALE,
            accent=theme.DEFAULT_ACCENT,
            tokens={},
        )
        if hasattr(self, "theme_panel"):
            self.theme_panel.status.setText("Reset to light · 100% · default accent and tokens")
        return result


__all__ = ["ThemeStudioMixin", "ThemeStudioPanel"]
