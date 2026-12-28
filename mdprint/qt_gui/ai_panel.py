"""AI style proposals inside the main window: three preview cards + comparison table."""
from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import ai_providers, ai_styles, fontinstall, preset_scope, presets
from .quick_style import color_hex


class _GenerateThread(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, generator, description, kwargs, parent=None):
        super().__init__(parent)
        self.generator = generator
        self.description = description
        self.kwargs = kwargs

    def run(self):
        try:
            self.done.emit(self.generator(self.description, count=3, **self.kwargs))
        except Exception as error:  # noqa: BLE001 - reported to the panel status
            self.failed.emit(str(error))


class StylePreviewCard(QFrame):
    """One AI style proposal with a visual typography/colour preview."""

    apply_requested = Signal(object)
    save_requested = Signal(object)
    install_requested = Signal(object, str)

    def __init__(self, candidate: dict, parent=None):
        super().__init__(parent)
        self.candidate = candidate
        self.settings = candidate.get("settings") or {}
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setMinimumWidth(250)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        self.title = QLabel(candidate.get("name") or "AI style")
        font = self.title.font()
        font.setBold(True)
        font.setPointSize(max(font.pointSize(), 1) + 2)
        self.title.setFont(font)
        self.title.setWordWrap(True)
        self.description = QLabel(candidate.get("description") or candidate.get("rationale") or "")
        self.description.setWordWrap(True)
        self.preview = QLabel("Aa Heading\nBody text preview 123")
        self.preview.setMinimumHeight(70)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.preview.setWordWrap(True)
        self._style_preview()
        count = len(self.settings)
        self.details = QLabel(self._summary(count))
        self.details.setWordWrap(True)
        self.missing_label = QLabel()
        self.missing_label.setWordWrap(True)
        self.install_button = QPushButton("Install suggested font…")
        self.install_button.clicked.connect(self._install)
        self.missing_row = QHBoxLayout()
        self.missing_row.addWidget(self.missing_label, 1)
        self.missing_row.addWidget(self.install_button)
        buttons = QHBoxLayout()
        self.apply_button = QPushButton("Apply")
        self.apply_button.clicked.connect(lambda: self.apply_requested.emit(self.candidate))
        self.save_button = QPushButton("Save preset…")
        self.save_button.clicked.connect(lambda: self.save_requested.emit(self.candidate))
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.save_button)
        buttons.addStretch(1)
        for widget in (self.title, self.description, self.preview, self.details):
            layout.addWidget(widget)
        layout.addLayout(self.missing_row)
        layout.addLayout(buttons)
        self.refresh_missing(self.missing_fonts())

    def _family(self) -> str:
        for key in ("content.body_font", "css.var.mdp-body-font", "content.heading_font"):
            family = fontinstall.primary_family(str(self.settings.get(key) or ""))
            if family:
                return family
        return ""

    def _style_preview(self):
        ink = ""
        for key in ("content.ink_color", "css.var.mdp-ink", "content.heading_color"):
            ink = color_hex(str(self.settings.get(key) or ""))
            if ink:
                break
        accent = ""
        for key in ("content.accent_color", "css.var.mdp-accent", "content.heading_color"):
            accent = color_hex(str(self.settings.get(key) or ""))
            if accent:
                break
        font = QFont(self._family() or self.font().family())
        try:
            size = float(self.settings.get("content.body_size_pt") or 0)
            if 3 <= size <= 16:
                font.setPointSizeF(max(9.0, min(20.0, size * 2.0)))
        except (TypeError, ValueError):
            pass
        self.preview.setFont(font)
        border = accent or "#8a8a8a"
        color = ink or ""
        self.preview.setStyleSheet(
            f"border-left:4px solid {border}; padding:6px; color:{color or 'inherit'};")

    def _summary(self, count: int) -> str:
        parts = [f"{count} style setting(s)"]
        fam = self._family()
        if fam:
            parts.append(f"font: {fam}")
        size = self.settings.get("content.body_size_pt")
        if size not in (None, ""):
            parts.append(f"size: {size} pt")
        accent = self.settings.get("content.accent_color") or self.settings.get("css.var.mdp-accent")
        if accent not in (None, ""):
            parts.append(f"accent: {accent}")
        rationale = candidate_text(self.candidate.get("rationale"))
        if rationale:
            parts.append(rationale)
        return " · ".join(parts)

    def missing_fonts(self) -> list[str]:
        return fontinstall.suggested_families(self.settings)

    def refresh_missing(self, missing: list[str]):
        self.missing = list(missing)
        visible = bool(self.missing)
        self.missing_label.setVisible(visible)
        self.install_button.setVisible(visible)
        if visible:
            self.missing_label.setText("Font not installed: " + ", ".join(self.missing))
            self.install_button.setToolTip(
                "Download and install the suggested font into the portable app and Windows")

    def _install(self):
        if getattr(self, "missing", None):
            self.install_requested.emit(self.candidate, self.missing[0])


def candidate_text(value) -> str:
    return " ".join(str(value or "").split())[:160]


class AIProposalsPanel(QWidget):
    apply_requested = Signal(object)        # candidate job
    preset_saved = Signal(str)              # saved preset name
    message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.job = None
        self.candidates: list[dict] = []
        self.generator = ai_styles.generate_style_candidates
        self.confirm_install = self._ask_install
        self.cards: list[StylePreviewCard] = []
        self._thread = None
        self.description = QPlainTextEdit()
        self.description.setAccessibleName("Style brief")
        self.description.setPlaceholderText(
            "Describe three styles to propose, e.g. 'warm academic handout: elegant serif body, "
            "restrained navy accents, compact tables'")
        self.description.setMaximumHeight(58)
        self.prompt_choice = QComboBox()
        self.prompt_choice.setAccessibleName("Prompt presets")
        self.prompt_choice.addItem("Choose a prompt preset…", "")
        for preset in ai_styles.prompt_presets():
            self.prompt_choice.addItem(preset["name"], preset)
        self.prompt_choice.currentIndexChanged.connect(self._prompt_chosen)
        self.provider = QComboBox()
        self.provider.setAccessibleName("AI provider")
        self.provider.currentIndexChanged.connect(self._provider_chosen)
        self.base_url = QLineEdit()
        self.base_url.setAccessibleName("AI endpoint")
        self.base_url.setClearButtonEnabled(True)
        self.base_url.setPlaceholderText("Endpoint, e.g. https://api.openai.com/v1")
        self.model = QComboBox()
        self.model.setAccessibleName("AI model")
        self.model.setEditable(True)
        self.api_key = QLineEdit()
        self.api_key.setAccessibleName("AI API key")
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("API key (not saved unless you save a provider)")
        self.generate_button = QPushButton("Generate 3 styles")
        self.generate_button.setObjectName("primary")
        self.generate_button.setToolTip("Ask the AI endpoint for three distinct style proposals")
        self.generate_button.clicked.connect(self.generate)
        self.status = QLabel("Three AI proposals appear as preview cards; nothing is applied until you choose one.")
        self.status.setWordWrap(True)
        self.compare_toggle = QToolButton()
        self.compare_toggle.setText("Show comparison table")
        self.compare_toggle.setCheckable(True)
        self.compare_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.compare_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.compare_toggle.toggled.connect(self._toggle_comparison)
        self.comparison = QTableWidget(0, 1)
        self.comparison.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.comparison.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.comparison.setMaximumHeight(180)
        self.comparison.hide()
        self.compare_toggle.hide()
        self.cards_host = QWidget()
        self.cards_layout = QHBoxLayout(self.cards_host)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_scroll = QScrollArea(widgetResizable=True)
        self.cards_scroll.setWidget(self.cards_host)
        self.cards_scroll.setMinimumHeight(210)
        self.save_prompt_button = QPushButton("Save prompt…")
        self.save_prompt_button.setAccessibleName("Save prompt preset")
        self.save_prompt_button.clicked.connect(self.save_prompt)
        self.module_choice = QComboBox()
        self.module_choice.setAccessibleName("AI module scope")
        self.module_choice.addItem("Full style (all scopes)", "")
        for key, (label, _tabs) in preset_scope.STYLE_MODULES.items():
            self.module_choice.addItem(f"{label} module", key)
        top = QHBoxLayout()
        top.addWidget(QLabel("Prompt preset"))
        top.addWidget(self.prompt_choice, 1)
        top.addWidget(QLabel("Scope"))
        top.addWidget(self.module_choice)
        top.addWidget(self.save_prompt_button)
        top.addWidget(QLabel("Provider"))
        top.addWidget(self.provider, 1)
        config_row = QHBoxLayout()
        config_row.addWidget(QLabel("Endpoint"))
        config_row.addWidget(self.base_url, 2)
        config_row.addWidget(QLabel("Model"))
        config_row.addWidget(self.model, 1)
        config_row.addWidget(QLabel("API key"))
        config_row.addWidget(self.api_key, 1)
        generate_row = QHBoxLayout()
        generate_row.addWidget(self.generate_button)
        generate_row.addWidget(self.status, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.addWidget(self.description)
        layout.addLayout(top)
        layout.addLayout(config_row)
        layout.addLayout(generate_row)
        layout.addWidget(self.compare_toggle)
        layout.addWidget(self.comparison)
        layout.addWidget(self.cards_scroll, 1)
        self._load_providers()

    def _ask_install(self, family: str) -> bool:
        answer = QMessageBox.question(
            self, "Install AI-suggested font?",
            f"“{family}” is not installed. Download it into the portable app's fonts folder "
            "and install it for the current Windows user so other apps can use it?",
            defaultButton=QMessageBox.StandardButton.Yes)
        return answer == QMessageBox.StandardButton.Yes

    def sync_job(self, job):
        self.job = job

    def _load_providers(self, select=None):
        self.provider.blockSignals(True)
        self.provider.clear()
        self.provider.addItem("Custom / unsaved", "")
        names = []
        for item in ai_providers.list_providers():
            name = item["name"]
            names.append(name)
            label = f"{name} (key saved)" if item.get("has_key") else name
            self.provider.addItem(label, name)
        active = select or ai_providers.active_provider()
        if active in names:
            self.provider.setCurrentIndex(names.index(active) + 1)
            profile = ai_providers.get_provider(active)
            if profile:
                self.base_url.setText(profile.get("base_url", ""))
                self.model.setCurrentText(profile.get("model", ""))
                self.api_key.setText(profile.get("api_key", ""))
        elif not self.base_url.text():
            config = ai_styles.ai_config()
            self.base_url.setText(config["base_url"])
            self.model.setCurrentText(config["model"])
        self.provider.blockSignals(False)

    def _provider_chosen(self, *_):
        name = self.provider.currentData()
        if not name:
            return
        profile = ai_providers.get_provider(name)
        if profile:
            self.base_url.setText(profile.get("base_url", ""))
            self.model.setCurrentText(profile.get("model", ""))
            self.api_key.setText(profile.get("api_key", ""))
            self.status.setText(f"Loaded provider “{name}”.")

    def _prompt_chosen(self, *_):
        data = self.prompt_choice.currentData()
        text = data.get("description", "") if isinstance(data, dict) else data
        if text:
            self.description.setPlainText(text)

    def _restore_prompt_choices(self):
        self.prompt_choice.blockSignals(True)
        self.prompt_choice.clear()
        self.prompt_choice.addItem("Choose a prompt preset…", "")
        for preset in ai_styles.prompt_presets():
            self.prompt_choice.addItem(preset["name"], preset)
        self.prompt_choice.blockSignals(False)

    def save_prompt(self) -> str:
        brief = self.description.toPlainText().strip()
        if len(brief) < 8:
            self.status.setText("Describe the look first, then save it as a prompt preset.")
            return ""
        name, ok = QInputDialog.getText(self, "Save prompt preset", "Preset name:")
        name = str(name or "").strip()
        if not ok or not name:
            return ""
        try:
            saved = ai_styles.save_custom_preset(name, brief)
        except (OSError, ValueError) as error:
            self.status.setText(f"Could not save prompt preset: {error}")
            return ""
        self._restore_prompt_choices()
        index = self.prompt_choice.findText(saved["name"])
        if index >= 0:
            self.prompt_choice.setCurrentIndex(index)
        self.status.setText(f"Saved prompt preset: {saved['name']}")
        return saved["id"]

    def generate(self):
        text = self.description.toPlainText().strip()
        if len(text) < 3:
            self.status.setText("Describe the look you want in a few words first.")
            return
        kwargs = {
            "base_job": self.job,
            "base_url": self.base_url.text().strip(),
            "model": self.model.currentText().strip(),
            "api_key": self.api_key.text().strip(),
        }
        self.generate_button.setEnabled(False)
        self.status.setText("Generating three style proposals…")
        module = self.module_choice.currentData() or ""
        if module:
            generator = lambda description, count=3, _module=module, **kw: (  # noqa: E731
                ai_styles.generate_module_candidates(_module, description, count=count, **kw))
        else:
            generator = self.generator
        self._thread = _GenerateThread(generator, text, kwargs, self)
        self._thread.done.connect(self.show_candidates)
        self._thread.failed.connect(self._generation_failed)
        self._thread.finished.connect(lambda: self.generate_button.setEnabled(True))
        self._thread.start()

    def _generation_failed(self, error: str):
        self.status.setText(f"AI proposal failed · {error}")

    def show_candidates(self, candidates):
        self.candidates = list(candidates or [])
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.cards = []
        for candidate in self.candidates[:3]:
            card = StylePreviewCard(candidate)
            card.apply_requested.connect(self.apply_candidate)
            card.save_requested.connect(self.save_candidate)
            card.install_requested.connect(self.install_font)
            self.cards_layout.addWidget(card, 1)
            self.cards.append(card)
        self.cards_layout.addStretch(1)
        self._fill_comparison()
        self.compare_toggle.setVisible(len(self.candidates) > 1)
        if len(self.candidates) <= 1:
            self.compare_toggle.setChecked(False)
            self.comparison.hide()
        self.generate_button.setEnabled(True)
        self.status.setText(
            f"{len(self.candidates)} AI style proposal(s) ready · pick Apply or Save preset")

    def _fill_comparison(self):
        rows = ai_styles.comparison_rows(self.candidates) if self.candidates else []
        headers = ["Setting"] + [
            f"{index + 1}. {candidate.get('name', 'AI style')}"
            for index, candidate in enumerate(self.candidates)]
        self.comparison.setColumnCount(len(headers))
        self.comparison.setHorizontalHeaderLabels(headers)
        self.comparison.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            self.comparison.setItem(row_index, 0, QTableWidgetItem(
                f"{row['label']}\n{row['key']}"))
            for column, value in enumerate(row["values"], start=1):
                item = QTableWidgetItem(value)
                if row["differs"]:
                    item.setBackground(QColor("#ffecb3"))
                self.comparison.setItem(row_index, column, item)

    def _toggle_comparison(self, checked: bool):
        self.comparison.setVisible(checked)
        self.compare_toggle.setArrowType(
            Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
        self.compare_toggle.setText(
            "Hide comparison table" if checked else "Show comparison table")

    def install_font(self, candidate, family):
        if not family:
            return
        if not self.confirm_install(family):
            self.status.setText(f"Skipped installing “{family}”.")
            return
        try:
            result = fontinstall.install_family(
                family, candidate.get("job"), destination=None, install_system=True)
        except (OSError, ValueError, RuntimeError) as error:
            self.status.setText(f"Could not install “{family}” · {error}")
            self.message.emit(self.status.text())
            return
        candidate.setdefault("installed_fonts", []).append(result["family"])
        candidate.setdefault("installed_files", []).extend(
            item["path"] for item in result.get("files", []))
        message = (
            f"Installed “{result['family']}” · {len(result.get('system_paths', []))} system file(s) · "
            f"{len(result.get('files', []))} portable file(s)")
        self.show_candidates(self.candidates)
        self.status.setText(message)
        self.message.emit(message)

    def _ensure_fonts(self, candidate) -> None:
        for family in candidate_fonts(candidate):
            if family not in (candidate.get("installed_fonts") or []):
                if self.confirm_install(family):
                    try:
                        result = fontinstall.install_family(
                            family, candidate.get("job"), destination=None, install_system=True)
                        candidate.setdefault("installed_fonts", []).append(result["family"])
                    except (OSError, ValueError, RuntimeError) as error:
                        self.status.setText(f"Could not install “{family}” · {error}")

    def apply_candidate(self, candidate: dict):
        self._ensure_fonts(candidate)
        job = candidate.get("job")
        if job is None:
            self.status.setText("This proposal has no job to apply.")
            return
        self.status.setText(f"Applied AI style · {candidate.get('name', 'AI style')}")
        self.apply_requested.emit(job)

    def save_candidate(self, candidate: dict):
        job = candidate.get("job")
        if job is None:
            return
        base_name = candidate_text(candidate.get("name")) or "AI style"
        base_name = base_name[:48]
        name = base_name
        existing = presets.all_presets()
        suffix = 2
        while name in existing:
            name = f"{base_name} {suffix}"
            suffix += 1
        try:
            path = presets.save_preset(name, job, "format",
                                       module=candidate.get("module", ""))
        except (OSError, ValueError, KeyError) as error:
            self.status.setText(f"Could not save preset · {error}")
            return
        self.status.setText(f"Saved AI style preset · {name} ({path.name})")
        self.preset_saved.emit(name)
        self.message.emit(self.status.text())


def candidate_fonts(candidate: dict) -> list[str]:
    installed = set(candidate.get("installed_fonts") or [])
    return [family for family in fontinstall.suggested_families(candidate.get("settings"))
            if family not in installed]
