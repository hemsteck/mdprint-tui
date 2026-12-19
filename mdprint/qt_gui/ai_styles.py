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
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import ai_styles, presets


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
            f"{len(self.candidates)} candidates; highlighted rows differ between them."))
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
        self.base_url = QLineEdit(config["base_url"])
        self.base_url.setClearButtonEnabled(True)
        self.model = QLineEdit(config["model"])
        self.model.setClearButtonEnabled(True)
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText(
            "Using environment key" if config["api_key"] else
            "Optional for local Ollama; or set MDPRINT_AI_API_KEY / OPENAI_API_KEY")
        form = QFormLayout()
        form.addRow("Endpoint", self.base_url)
        form.addRow("Model", self.model)
        form.addRow("API key", self.api_key)
        self.generate_button = QPushButton("Generate style")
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
        self.alternatives_button = QPushButton("Compare candidates")
        self.alternatives_button.setToolTip(
            "Generate several alternative styles and compare them side by side")
        self.alternatives_button.clicked.connect(self.generate_candidates)
        self.candidate_count = QSpinBox(minimum=2, maximum=ai_styles.MAX_CANDIDATES, value=2)
        self.candidate_count.setAccessibleName("Number of candidates")
        alternative_row = QHBoxLayout()
        alternative_row.addWidget(self.alternatives_button)
        alternative_row.addWidget(QLabel("Count"))
        alternative_row.addWidget(self.candidate_count)
        alternative_row.addStretch(1)
        self.preview = QPlainTextEdit(readOnly=True)
        self.preview.setPlaceholderText(
            "Generated settings and rationale appear here before anything is saved.")
        self.status = QLabel("Describe a look and press Generate style. Nothing is saved yet.")
        self.status.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        self.prompt_choice = QComboBox()
        self.prompt_choice.addItem("Choose a prompt preset…", "")
        for preset in ai_styles.prompt_presets():
            self.prompt_choice.addItem(preset["name"], preset["description"])
        self.prompt_choice.setAccessibleName("Prompt presets")
        self.prompt_choice.currentIndexChanged.connect(self._preset_chosen)
        self.history_button = QPushButton("History…")
        self.history_button.setToolTip("Reuse a previous AI style generation")
        self.history_button.clicked.connect(self.open_history)
        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Prompt preset"))
        preset_row.addWidget(self.prompt_choice, 1)
        preset_row.addWidget(self.history_button)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Look description"))
        layout.addLayout(preset_row)
        layout.addWidget(self.description)
        layout.addLayout(form)
        layout.addLayout(actions)
        layout.addLayout(refine_row)
        layout.addLayout(alternative_row)
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.status)
        layout.addWidget(buttons)

    def _preset_chosen(self):
        brief = self.prompt_choice.currentData()
        if brief:
            self.description.setPlainText(brief)
            self.status.setText("Prompt preset loaded. Edit it or press Generate style.")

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
        self.status.setText("Asking the AI endpoint for a style…")
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = ai_styles.generate_style_preset(
                description, base_job=self.base_job,
                base_url=self.base_url.text().strip(),
                model=self.model.text().strip(),
                api_key=self.api_key.text().strip())
        except (ai_styles.AIUnavailable, ai_styles.AIResponseError, ValueError, OSError) as error:
            self.status.setText(str(error))
        else:
            self.generated = result
            self._remember(result)
            self.preset_name.setText(result.get("name", "AI style"))
            self.preview.setPlainText(ai_styles.describe_result(result))
            self.save_button.setEnabled(True)
            self.refine_button.setEnabled(True)
            count = len(result.get("settings", {}))
            self.status.setText(
                f"Generated {count} settings with {result.get('model', 'the model')}. "
                "Review them, then name and save the style preset.")
        finally:
            QApplication.restoreOverrideCursor()
            self.generate_button.setEnabled(True)

    def generate_candidates(self):
        description = self.description.toPlainText().strip()
        if len(description) < 3:
            self.status.setText("Describe the look you want in a few words.")
            return
        self.generate_button.setEnabled(False)
        self.alternatives_button.setEnabled(False)
        self.status.setText("Asking the AI endpoint for style candidates…")
        QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            candidates = ai_styles.generate_style_candidates(
                description, count=self.candidate_count.value(), base_job=self.base_job,
                base_url=self.base_url.text().strip(),
                model=self.model.text().strip(),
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
                    "Selected candidate is ready to refine or save as a style preset.")
        finally:
            QApplication.restoreOverrideCursor()
            self.generate_button.setEnabled(True)
            self.alternatives_button.setEnabled(True)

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
                model=self.model.text().strip(),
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
            path = presets.save_preset(name, self.generated["job"], kind="format")
        except (OSError, ValueError, KeyError) as error:
            self.status.setText(str(error))
            QMessageBox.warning(self, "Could not save style preset", str(error))
            return
        self.saved_name = name
        self.saved_path = str(path)
        self.accept()
