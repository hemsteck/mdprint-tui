"""Qt dialog for generating a style preset from a plain-language description."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import ai_providers, ai_styles, preset_scope, presets


class AICandidateDialog(QDialog):
    """Compare generated style candidates setting by setting and pick one."""

    def __init__(self, parent, candidates):
        super().__init__(parent)
        self.setWindowTitle("AI style candidates")
        self.resize(860, 620)
        self.candidates = list(candidates)
        self.chosen = self.candidates[0] if self.candidates else None
        rows = ai_styles.comparison_rows(self.candidates)
        headers = ["Setting"] + [
            f"Candidate {index + 1}: {item.get('name', 'AI style')}"
            for index, item in enumerate(self.candidates)]
        self.table = QTableWidget(len(rows), len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        difference = QColor(255, 236, 179)
        for row_index, row in enumerate(rows):
            self.table.setItem(row_index, 0, QTableWidgetItem(
                f"{row['label']}\n{row['key']}"))
            for column, value in enumerate(row["values"], start=1):
                item = QTableWidgetItem(value)
                if row["differs"]:
                    item.setBackground(difference)
                self.table.setItem(row_index, column, item)
        self.picker = QComboBox()
        for index, candidate in enumerate(self.candidates):
            self.picker.addItem(f"{index + 1}. {candidate.get('name', 'AI style')}", index)
        self.picker.currentIndexChanged.connect(self._show_candidate)
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setMaximumHeight(170)
        pick_row = QHBoxLayout()
        pick_row.addWidget(QLabel("Use candidate"))
        pick_row.addWidget(self.picker)
        pick_row.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Use selected candidate")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"{len(self.candidates)} versions; highlighted rows differ between them."))
        layout.addWidget(self.table, 1)
        layout.addLayout(pick_row)
        layout.addWidget(self.preview)
        layout.addWidget(buttons)
        self._show_candidate()

    def selected_candidate(self):
        return self.chosen

    def _show_candidate(self):
        index = self.picker.currentIndex()
        if 0 <= index < len(self.candidates):
            self.chosen = self.candidates[index]
            self.preview.setPlainText(ai_styles.describe_result(self.chosen))


class AIStyleDialog(QDialog):
    """Describe a look, let an AI endpoint propose settings, then save a style preset."""

    def __init__(self, parent, base_job):
        super().__init__(parent)
        self.setWindowTitle("AI style preset")
        self.resize(680, 640)
        self.base_job = base_job
        self.generated = None
        self.saved_name = ""
        self.saved_path = ""
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText(
            "Describe the look, e.g. 'warm academic handout: elegant serif body, generous "
            "leading, restrained navy accents, compact tables and narrow margins'")
        self.description.setMaximumHeight(90)
        config = ai_styles.ai_config()
        self.provider = QComboBox()
        self.provider.setAccessibleName("AI provider")
        self.provider.currentIndexChanged.connect(self._provider_chosen)
        self.provider_name = QLineEdit(placeholderText="Provider name")
        self.provider_name.setClearButtonEnabled(True)
        self.save_provider_button = QPushButton("Save provider")
        self.save_provider_button.setToolTip("Save endpoint, model and API key for reuse")
        self.save_provider_button.clicked.connect(self.save_provider)
        provider_save_row = QHBoxLayout()
        provider_save_row.addWidget(self.provider_name, 1)
        provider_save_row.addWidget(self.save_provider_button)
        self.base_url = QLineEdit(config["base_url"])
        self.base_url.setClearButtonEnabled(True)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setCurrentText(config["model"])
        self.model.setAccessibleName("AI model")
        self.fetch_models_button = QPushButton("Fetch models")
        self.fetch_models_button.setToolTip("Load model names from the configured endpoint")
        self.fetch_models_button.clicked.connect(self.fetch_models)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model, 1)
        model_row.addWidget(self.fetch_models_button)
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText(
            "Using environment key" if config["api_key"] else
            "Optional for local Ollama; or set MDPRINT_AI_API_KEY / OPENAI_API_KEY")
        form = QFormLayout()
        form.addRow("Provider", self.provider)
        form.addRow("Endpoint", self.base_url)
        form.addRow("Model", model_row)
        form.addRow("API key", self.api_key)
        form.addRow("Save as", provider_save_row)
        self.generate_button = QPushButton("Generate 3 versions")
        self.generate_button.clicked.connect(self.generate)
        self.preset_name = QLineEdit(placeholderText="Preset name")
        self.preset_name.setClearButtonEnabled(True)
        self.save_button = QPushButton("Save preset")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_preset)
        actions = QHBoxLayout()
        actions.addWidget(self.generate_button)
        actions.addStretch(1)
        actions.addWidget(QLabel("Name"))
        actions.addWidget(self.preset_name, 1)
        actions.addWidget(self.save_button)
        self.feedback = QLineEdit()
        self.feedback.setPlaceholderText(
            "Follow-up feedback, e.g. 'use warmer accents and tighter tables'")
        self.feedback.setClearButtonEnabled(True)
        self.refine_button = QPushButton("Refine style")
        self.refine_button.setEnabled(False)
        self.refine_button.clicked.connect(self.refine)
        refine_row = QHBoxLayout()
        refine_row.addWidget(QLabel("Refine"))
        refine_row.addWidget(self.feedback, 1)
        refine_row.addWidget(self.refine_button)
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setPlaceholderText(
            "Three generated versions open in a comparison with preview; "
            "the chosen one appears here before saving.")
        self.status = QLabel(
            "Describe a look and press Generate 3 versions. Nothing is saved yet.")
        self.status.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        self.prompt_choice = QComboBox()
        self.prompt_choice.addItem("Choose a prompt preset…", "")
        for preset in ai_styles.prompt_presets():
            self.prompt_choice.addItem(preset["name"], preset)
        self.prompt_choice.setAccessibleName("Prompt presets")
        self.prompt_choice.currentIndexChanged.connect(self._preset_chosen)
        self.history_button = QPushButton("History…")
        self.history_button.setToolTip("Reuse a previous AI style generation")
        self.history_button.clicked.connect(self.open_history)
        self.save_prompt_button = QPushButton("Save prompt…")
        self.save_prompt_button.setToolTip("Save the current brief as a reusable prompt preset")
        self.save_prompt_button.clicked.connect(self.save_prompt)
        self.module_choice = QComboBox()
        self.module_choice.setAccessibleName("AI module scope")
        self.module_choice.addItem("Full style (all scopes)", "")
        for key, (label, _tabs) in preset_scope.STYLE_MODULES.items():
            self.module_choice.addItem(f"{label} module", key)
        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Prompt preset"))
        preset_row.addWidget(self.prompt_choice, 1)
        preset_row.addWidget(QLabel("Scope"))
        preset_row.addWidget(self.module_choice)
        preset_row.addWidget(self.save_prompt_button)
        preset_row.addWidget(self.history_button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Look description"))
        layout.addLayout(preset_row)
        layout.addWidget(self.description)
        layout.addLayout(form)
        layout.addLayout(actions)
        layout.addLayout(refine_row)
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.status)
        layout.addWidget(buttons)
        self._load_providers()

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
                self.provider_name.setText(active)
                self.base_url.setText(profile.get("base_url", ""))
                self.model.setCurrentText(profile.get("model", ""))
                self.api_key.setText(profile.get("api_key", ""))
        self.provider.blockSignals(False)

    def _provider_chosen(self, *_args):
        name = self.provider.currentData()
        if not name:
            return
        profile = ai_providers.get_provider(name)
        if not profile:
            return
        self.provider_name.setText(name)
        self.base_url.setText(profile.get("base_url", ""))
        self.model.setCurrentText(profile.get("model", ""))
        self.api_key.setText(profile.get("api_key", ""))
        self.status.setText(f"Loaded provider “{name}”.")

    def fetch_models(self):
        self.fetch_models_button.setEnabled(False)
        self.status.setText("Fetching models from the endpoint…")
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            models = ai_styles.list_models(
                base_url=self.base_url.text().strip(),
                model=self.model.currentText().strip(),
                api_key=self.api_key.text().strip())
        except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
            self.status.setText(str(error))
        else:
            current = self.model.currentText().strip()
            self.model.clear()
            self.model.addItems(models)
            self.model.setCurrentText(current if current in models else models[0])
            self.status.setText(
                f"Fetched {len(models)} model(s) from {self.base_url.text().strip()}; choose one.")
        finally:
            QApplication.restoreOverrideCursor()
            self.fetch_models_button.setEnabled(True)

    def save_provider(self):
        name = self.provider_name.text().strip() or str(self.provider.currentData() or "")
        if not name:
            self.status.setText("Enter a provider name before saving it.")
            return
        try:
            path = ai_providers.save_provider(
                name, self.base_url.text().strip(), self.model.currentText().strip(),
                self.api_key.text().strip() or None)
        except (OSError, ValueError) as error:
            self.status.setText(f"Could not save provider: {error}")
            return
        self._load_providers(select=name)
        self.status.setText(f"Saved provider “{name}” locally ({path.name}).")

    def _restore_prompt_choices(self):
        self.prompt_choice.blockSignals(True)
        self.prompt_choice.clear()
        self.prompt_choice.addItem("Choose a prompt preset…", "")
        for preset in ai_styles.prompt_presets():
            self.prompt_choice.addItem(preset["name"], preset)
        self.prompt_choice.blockSignals(False)

    def _preset_chosen(self):
        data = self.prompt_choice.currentData()
        brief = data.get("description", "") if isinstance(data, dict) else data
        if brief:
            self.description.setPlainText(brief)
            self.status.setText("Prompt preset loaded. Edit it or press Generate style.")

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

    def _remember(self, result):
        try:
            ai_styles.record_history(result)
        except OSError:
            pass

    def open_history(self):
        from .ai_history import AIHistoryDialog

        dialog = AIHistoryDialog(self)
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            restored = dialog.selected_result()
        finally:
            dialog.deleteLater()
        if not accepted or restored is None:
            return
        self.generated = restored
        self.preset_name.setText(restored.get("name", "AI style"))
        self.preview.setPlainText(ai_styles.describe_result(restored))
        self.save_button.setEnabled(True)
        self.refine_button.setEnabled(True)
        self.status.setText("Restored a previous generation; refine or save it.")

    def generate(self):
        description = self.description.toPlainText().strip()
        if len(description) < 3:
            self.status.setText("Describe the look you want in a few words.")
            return
        self.generate_button.setEnabled(False)
        self.status.setText("Generating 3 style versions with preview…")
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        module = self.module_choice.currentData() or ""
        try:
            if module:
                candidates = ai_styles.generate_module_candidates(
                    module, description, count=ai_styles.CANDIDATE_COUNT,
                    base_job=self.base_job,
                    base_url=self.base_url.text().strip(),
                    model=self.model.currentText().strip(),
                    api_key=self.api_key.text().strip())
            else:
                candidates = ai_styles.generate_style_candidates(
                    description, count=ai_styles.CANDIDATE_COUNT, base_job=self.base_job,
                    base_url=self.base_url.text().strip(),
                    model=self.model.currentText().strip(),
                    api_key=self.api_key.text().strip())
        except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
            self.status.setText(str(error))
        else:
            dialog = AICandidateDialog(self, candidates)
            try:
                accepted = dialog.exec() == QDialog.DialogCode.Accepted
                selected = dialog.selected_candidate()
            finally:
                dialog.deleteLater()
            if accepted and selected is not None:
                self.generated = selected
                self._remember(selected)
                self.preset_name.setText(selected.get("name", "AI style"))
                self.preview.setPlainText(ai_styles.describe_result(selected))
                self.save_button.setEnabled(True)
                self.refine_button.setEnabled(True)
                self.status.setText(
                    "Selected version is ready to refine or save as a style preset.")
        finally:
            QApplication.restoreOverrideCursor()
            self.generate_button.setEnabled(True)

    def refine(self):
        if self.generated is None:
            self.status.setText("Generate a style first, then refine it.")
            return
        feedback = self.feedback.text().strip()
        if len(feedback) < 3:
            self.status.setText("Describe the refinement you want in a few words.")
            return
        self.refine_button.setEnabled(False)
        self.status.setText("Asking the AI endpoint to refine the style…")
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = ai_styles.refine_style_preset(
                self.generated, feedback, base_job=self.base_job,
                base_url=self.base_url.text().strip(),
                model=self.model.currentText().strip(),
                api_key=self.api_key.text().strip())
        except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
            self.status.setText(str(error))
        else:
            self.generated = result
            self._remember(result)
            self.preset_name.setText(result.get("name", "AI style"))
            self.preview.setPlainText(ai_styles.describe_result(result))
            self.save_button.setEnabled(True)
            count = len(result.get("settings", {}))
            self.status.setText(
                f"Refined to {count} settings (revision {result.get('revision', 1)}). "
                "Review the changes, then save the style preset.")
            self.feedback.clear()
        finally:
            QApplication.restoreOverrideCursor()
            self.refine_button.setEnabled(True)

    def save_preset(self):
        if self.generated is None:
            return
        name = self.preset_name.text().strip()
        if not name:
            self.status.setText("Enter a preset name before saving.")
            return
        if name in presets.all_presets():
            yes = QMessageBox.StandardButton.Yes
            if QMessageBox.question(self, "Replace preset?", f"Save over “{name}”?") != yes:
                return
        try:
            path = presets.save_preset(name, self.generated["job"], kind="format",
                                       module=self.generated.get("module", ""))
        except (OSError, ValueError, KeyError) as error:
            self.status.setText(str(error))
            QMessageBox.warning(self, "Could not save style preset", str(error))
            return
        self.saved_name = name
        self.saved_path = str(path)
        self.accept()
