"""Workbench v8 Slice 5: AI style copilot and AI block-layout assistant."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import ai_styles, fields, presets
from ..spec import Job
from .ai_block_assistant import (
    AIBlockLayoutAssistantPanel,
    LayoutThumbnail,
    extract_blocks,
    suggest_block_layouts,
)
from .module_composer import build_sample_html

TEAL = '#5fe0bd'
INK = '#d8e8e4'


def _num(pattern, text, default=0.0):
    match = re.search(pattern, text)
    if not match:
        return default
    try:
        return float(match.group(1))
    except (TypeError, ValueError):
        return default


def propose_style_changes(message, history, job):
    """Turn a plain-language refinement into a validated style proposal (offline, explainable)."""
    text = str(message or '').strip()
    lowered = text.lower()
    base = job or presets.default_job()
    changes = {}
    why = {}

    def current(key, default):
        try:
            value = fields.get_value(base, key)
        except (AttributeError, KeyError, TypeError, ValueError):
            value = default
        return default if value in (None, '') else value

    body = float(current('content.body_size_pt', 9.5) or 9.5)
    if re.search(r'body[^.]*?(?:to|=|:)?\s*(\d+(?:\.\d+)?)\s*pt', lowered):
        size = _num(r'body[^.]*?(?:to|=|:)?\s*(\d+(?:\.\d+)?)\s*pt', lowered, body)
        changes['content.body_size_pt'] = round(max(4.0, min(32.0, size)), 1)
        why['content.body_size_pt'] = f'Set body text to {changes["content.body_size_pt"]} pt as requested.'
    elif any(term in lowered for term in ('bigger body', 'larger body', 'bigger text', 'larger text', 'increase body')):
        changes['content.body_size_pt'] = round(min(32.0, body * 1.2), 1)
        why['content.body_size_pt'] = f'Increase body size 20% from {body} pt for readability.'
    elif any(term in lowered for term in ('smaller body', 'smaller text', 'decrease body', 'reduce body')):
        changes['content.body_size_pt'] = round(max(4.0, body * 0.85), 1)
        why['content.body_size_pt'] = f'Reduce body size 15% from {body} pt to fit more text.'
    headings = float(current('content.headings_scale', 1.0) or 1.0)
    if re.search(r'headings?[^.]*?(\d+(?:\.\d+)?)\s*(?:x|scale)', lowered):
        scale = _num(r'headings?[^.]*?(\d+(?:\.\d+)?)\s*(?:x|scale)', lowered, headings)
    elif any(term in lowered for term in ('bigger headings', 'larger headings', 'stronger hierarchy', 'stronger headings')):
        scale = headings * 1.25
    elif any(term in lowered for term in ('smaller headings', 'weaker headings', 'less heading')):
        scale = headings * 0.82
    else:
        scale = None
    if scale is not None:
        changes['content.headings_scale'] = round(max(0.5, min(3.0, scale)), 2)
        why['content.headings_scale'] = f'Heading scale {changes["content.headings_scale"]}× sharpens hierarchy.'

    if re.search(r'\b(two|2)[- ]columns?\b', lowered):
        changes['content.columns'] = 2
        why['content.columns'] = 'Use two columns for a denser handout layout.'
    elif re.search(r'\b(three|3)[- ]columns?\b', lowered):
        changes['content.columns'] = 3
        why['content.columns'] = 'Use three columns for a compact reference layout.'
    elif re.search(r'\b(single|one|1)[- ]columns?\b', lowered):
        changes['content.columns'] = 1
        why['content.columns'] = 'Use a single column for linear reading.'

    gap = float(current('content.para_gap_mm', 0.8) or 0.8)
    if any(term in lowered for term in ('tighter spacing', 'compact spacing', 'tighter paragraphs', 'less spacing')):
        changes['content.para_gap_mm'] = round(max(0.0, gap * 0.65), 2)
        why['content.para_gap_mm'] = f'Reduce paragraph gap to {changes["content.para_gap_mm"]} mm for a tighter rhythm.'
    elif any(term in lowered for term in ('looser spacing', 'more spacing', 'airier', 'airy paragraphs')):
        changes['content.para_gap_mm'] = round(min(12.0, gap * 1.45), 2)
        why['content.para_gap_mm'] = f'Increase paragraph gap to {changes["content.para_gap_mm"]} mm for more air.'
    if 'justify' in lowered or 'justified' in lowered:
        changes['content.justify'] = True
        why['content.justify'] = 'Justify text on both edges for a formal book look.'
    if any(term in lowered for term in ('left align', 'ragged right', 'ragged', 'unjustify')):
        changes['content.justify'] = False
        why['content.justify'] = 'Use ragged-right text for easier scanning.'
    if 'no hyphen' in lowered or 'disable hyphen' in lowered or 'without hyphen' in lowered:
        changes['content.hyphenate'] = False
        why['content.hyphenate'] = 'Disable hyphenation to keep words whole.'
    elif 'hyphenate' in lowered:
        changes['content.hyphenate'] = True
        why['content.hyphenate'] = 'Enable hyphenation to tighten ragged lines.'
    if 'no first-line indent' in lowered or 'no indent' in lowered:
        changes['content.first_line_indent_mm'] = 0.0
        why['content.first_line_indent_mm'] = 'Remove first-line indentation in favour of paragraph spacing.'
    elif 'first-line indent' in lowered or 'first line indent' in lowered or 'indent paragraphs' in lowered:
        changes['content.first_line_indent_mm'] = 6.0
        why['content.first_line_indent_mm'] = 'Indent first lines 6 mm for a classic book style.'

    prior = [item.get('message', '') for item in (history or []) if item.get('role') == 'user']
    memory = f'Building on your earlier request “{prior[-1][:42]}”, ' if prior else ''
    if not changes:
        reply = memory + 'I can adjust body size, heading scale, columns, paragraph spacing, justification, hyphenation or first-line indent — for example “larger body, two columns and tighter spacing”.'
        return {
            'message': text, 'reply': reply,
            'changes': {}, 'explanations': {}, 'candidate': Job.from_dict(base.to_dict()), 'warnings': [], 'recognized': False,
        }
    try:
        candidate, applied, warnings = ai_styles.apply_ai_settings(base, changes)
    except (ai_styles.AIResponseError, ValueError) as error:
        return {'message': text, 'reply': f'I could not apply that proposal: {error}', 'changes': {}, 'explanations': {}, 'candidate': Job.from_dict(base.to_dict()), 'warnings': [], 'recognized': False}
    kept = {key: value for key, value in applied.items() if key in changes}
    reply = memory + 'Proposed ' + ', '.join(f'{key.split(".")[-1]} = {value}' for key, value in kept.items()) + ' — review each change, then apply the accepted ones.'
    return {'message': text, 'reply': reply, 'changes': kept, 'explanations': why, 'candidate': candidate, 'warnings': warnings, 'recognized': bool(kept)}


def revert_proposal_change(job, proposal, key):
    """Return a copy of *job* with only the accepted proposal keys (excluding *key*) applied."""
    changes = {name: value for name, value in (proposal.get('changes') or {}).items() if name != key}
    if not changes:
        return Job.from_dict(job.to_dict())
    try:
        candidate, _applied, _warnings = ai_styles.apply_ai_settings(job, changes)
        return candidate
    except (ai_styles.AIResponseError, ValueError):
        return Job.from_dict(job.to_dict())


def build_candidate(job, proposal, accepted_keys):
    changes = {name: value for name, value in (proposal.get('changes') or {}).items() if name in set(accepted_keys)}
    if not changes:
        return Job.from_dict(job.to_dict())
    try:
        candidate, _applied, _warnings = ai_styles.apply_ai_settings(job, changes)
        return candidate
    except (ai_styles.AIResponseError, ValueError):
        return Job.from_dict(job.to_dict())


class AIStyleCopilotPanel(QWidget):
    """Multi-turn assistant for style tweaks with before/after previews and per-change accept/revert."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.history = []
        self.pending = None
        self.accepted = set()
        self._last_before = None
        self.setObjectName('aiStyleCopilotPanel')
        self.setAccessibleName('AI style copilot')
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        root.addWidget(QLabel('AI style copilot · refine the look turn by turn'))
        self.transcript = QTextBrowser()
        self.transcript.setObjectName('aiCopilotTranscript')
        self.transcript.setAccessibleName('AI style copilot conversation')
        self.transcript.setMaximumHeight(150)
        root.addWidget(self.transcript)
        entry = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText('e.g. larger body, two columns, tighter spacing')
        self.input.setAccessibleName('Style copilot instruction')
        self.input.returnPressed.connect(self.send_message)
        self.send_button = QPushButton('Send')
        self.send_button.setAccessibleName('Send style copilot message')
        self.send_button.clicked.connect(self.send_message)
        entry.addWidget(self.input, 1)
        entry.addWidget(self.send_button)
        root.addLayout(entry)
        self.diff_table = QTableWidget(0, 5)
        self.diff_table.setHorizontalHeaderLabels(['Accept', 'Setting', 'Before', 'After', 'Explanation'])
        self.diff_table.setAccessibleName('AI style proposal changes with accept checkboxes')
        self.diff_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.diff_table.verticalHeader().setVisible(False)
        self.diff_table.horizontalHeader().setStretchLastSection(True)
        self.diff_table.setMaximumHeight(130)
        self.diff_table.itemChanged.connect(self._table_changed)
        root.addWidget(self.diff_table)
        change_row = QHBoxLayout()
        self.accept_button = QPushButton('Accept selected change')
        self.accept_button.setAccessibleName('Accept selected style change')
        self.accept_button.clicked.connect(lambda: self._set_selected(True))
        self.revert_button = QPushButton('Revert selected change')
        self.revert_button.setAccessibleName('Revert selected style change')
        self.revert_button.clicked.connect(lambda: self._set_selected(False))
        change_row.addWidget(self.accept_button)
        change_row.addWidget(self.revert_button)
        root.addLayout(change_row)
        previews = QHBoxLayout()
        before_box = QVBoxLayout()
        before_box.addWidget(QLabel('Current'))
        self.preview_before = QTextBrowser()
        self.preview_before.setAccessibleName('Current style preview')
        self.preview_before.setMinimumHeight(110)
        before_box.addWidget(self.preview_before)
        after_box = QVBoxLayout()
        after_box.addWidget(QLabel('AI candidate'))
        self.preview_after = QTextBrowser()
        self.preview_after.setAccessibleName('AI candidate style preview')
        self.preview_after.setMinimumHeight(110)
        after_box.addWidget(self.preview_after)
        previews.addLayout(before_box, 1)
        previews.addLayout(after_box, 1)
        root.addLayout(previews, 1)
        action_row = QHBoxLayout()
        self.apply_button = QPushButton('Apply accepted changes')
        self.apply_button.setAccessibleName('Apply accepted AI style changes')
        self.apply_button.clicked.connect(self.apply_accepted)
        self.revert_last_button = QPushButton('Revert last applied')
        self.revert_last_button.setAccessibleName('Revert last applied AI style turn')
        self.revert_last_button.clicked.connect(self.revert_last_applied)
        action_row.addWidget(self.apply_button)
        action_row.addWidget(self.revert_last_button)
        action_row.addStretch(1)
        root.addLayout(action_row)
        self.status = QLabel('Describe a style refinement; proposals can be reviewed per change before applying.')
        self.status.setObjectName('aiStyleCopilotStatus')
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self._refresh_previews()

    def current_job(self):
        return getattr(self.host, 'job', None) or presets.default_job()

    def _append_transcript(self, role, text):
        self.transcript.append(f'<b>{role}</b> · {text}')
        self.transcript.verticalScrollBar().setValue(self.transcript.verticalScrollBar().maximum())

    def send_message(self, message=None):
        text = str(message if message is not None else self.input.text()).strip()
        if not text:
            self.status.setText('Type an instruction first.')
            return None
        self.input.clear()
        proposal = propose_style_changes(text, self.history, self.current_job())
        turn = {'role': 'assistant', 'message': text, 'reply': proposal['reply'], 'changes': proposal.get('changes', {}), 'recognized': proposal.get('recognized', False)}
        self.history.append({'role': 'user', 'message': text})
        self.history.append(turn)
        self._append_transcript('You', text)
        self._append_transcript('Copilot', proposal['reply'])
        if not proposal.get('recognized'):
            self.pending = None
            self.accepted = set()
            self.diff_table.setRowCount(0)
            self._refresh_previews()
            self.status.setText(proposal['reply'])
            return proposal
        self.pending = proposal
        self.accepted = set(proposal['changes'].keys())
        self._render_proposal()
        self.status.setText(f"Proposal ready · {len(self.accepted)} change(s) accepted — tick or untick before applying.")
        return proposal

    def candidate_job(self):
        if self.pending is None:
            return self.current_job()
        return build_candidate(self.current_job(), self.pending, self.accepted)

    def _render_proposal(self):
        self.diff_table.blockSignals(True)
        try:
            proposal = self.pending
            changes = proposal.get('changes', {}) if proposal else {}
            self.diff_table.setRowCount(len(changes))
            for row, (key, value) in enumerate(changes.items()):
                before = fields.get_value(self.current_job(), key) if key in fields.FIELDS_BY_KEY else ''
                check_item = QTableWidgetItem()
                check_item.setFlags(check_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                check_item.setCheckState(Qt.CheckState.Checked if key in self.accepted else Qt.CheckState.Unchecked)
                check_item.setData(Qt.ItemDataRole.UserRole, key)
                self.diff_table.setItem(row, 0, check_item)
                label = fields.FIELDS_BY_KEY[key].label if key in fields.FIELDS_BY_KEY else key
                self.diff_table.setItem(row, 1, QTableWidgetItem(label))
                self.diff_table.setItem(row, 2, QTableWidgetItem(str(before)))
                self.diff_table.setItem(row, 3, QTableWidgetItem(str(value)))
                self.diff_table.setItem(row, 4, QTableWidgetItem((proposal.get('explanations') or {}).get(key, '')))
        finally:
            self.diff_table.blockSignals(False)
        self._refresh_previews()

    def _refresh_previews(self):
        current = self.current_job()
        candidate = self.candidate_job()
        self.preview_before.setHtml(build_sample_html(current, []))
        self.preview_after.setHtml(build_sample_html(candidate, []))

    def _table_changed(self, item):
        if item.column() != 0:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(key, str):
            if item.checkState() == Qt.CheckState.Checked:
                self.accepted.add(key)
            else:
                self.accepted.discard(key)
            self._refresh_previews()

    def _set_selected(self, accept):
        row = self.diff_table.currentRow()
        if row < 0:
            self.status.setText('Select a change row first.')
            return False
        item = self.diff_table.item(row, 0)
        if item is None:
            return False
        key = item.data(Qt.ItemDataRole.UserRole)
        self.diff_table.blockSignals(True)
        item.setCheckState(Qt.CheckState.Checked if accept else Qt.CheckState.Unchecked)
        self.diff_table.blockSignals(False)
        if accept:
            self.accepted.add(key)
        else:
            self.accepted.discard(key)
        self._refresh_previews()
        self.status.setText(f"{'Accepted' if accept else 'Reverted'} {key} in the candidate preview.")
        return True

    def set_change_accepted(self, key, accept):
        if key not in (self.pending or {}).get('changes', {}):
            return False
        if accept:
            self.accepted.add(key)
        else:
            self.accepted.discard(key)
        self._render_proposal()
        return True

    def apply_accepted(self):
        if self.pending is None or not self.accepted:
            self.status.setText('No accepted changes to apply.')
            return False
        candidate = self.candidate_job()
        if str(candidate.to_dict()) == str(self.current_job().to_dict()):
            self.status.setText('No accepted changes remain; revert is complete.')
            return False
        self._last_before = Job.from_dict(self.current_job().to_dict())
        style_dock = getattr(self.host, 'style_dock', None)
        if style_dock is not None and hasattr(style_dock, 'ai_job'):
            style_dock.ai_job.emit(candidate)
        else:
            self.host.job = Job.from_dict(candidate.to_dict())
        self._append_transcript('Copilot', f'Applied {len(self.accepted)} accepted change(s).')
        if hasattr(self.host, 'record_activity'):
            self.host.record_activity('ai', 'AI style copilot', ', '.join(sorted(self.accepted)))
        self.status.setText(f'Applied {len(self.accepted)} accepted change(s).')
        self.pending = None
        self.accepted = set()
        self.diff_table.setRowCount(0)
        self._refresh_previews()
        return True

    def revert_last_applied(self):
        if self._last_before is None:
            self.status.setText('No applied copilot turn to revert.')
            return False
        style_dock = getattr(self.host, 'style_dock', None)
        if style_dock is not None and hasattr(style_dock, 'ai_job'):
            style_dock.ai_job.emit(Job.from_dict(self._last_before.to_dict()))
        else:
            self.host.job = Job.from_dict(self._last_before.to_dict())
        self._last_before = None
        self._append_transcript('Copilot', 'Reverted the last applied turn.')
        self._refresh_previews()
        self.status.setText('Reverted the last applied style turn.')
        return True


class AICopilotMixin:
    """Adds AI style copilot and AI block-layout assistant docks."""

    def _init_ai_copilot(self):
        self.ai_copilot_panel = AIStyleCopilotPanel(self)
        self.ai_copilot = self.ai_copilot_panel
        self.ai_block_panel = AIBlockLayoutAssistantPanel(self)
        self.ai_block_assistant = self.ai_block_panel
        for attr, panel, title, obj, tip in (
            ('ai_copilot', self.ai_copilot_panel, 'AI style copilot', 'ai_copilot_dock', 'Multi-turn style refinement with previews and accept/revert'),
            ('ai_block', self.ai_block_panel, 'AI block layouts', 'ai_block_dock', 'AI block-layout suggestions with thumbnails and one-click apply'),
        ):
            box = QDockWidget(title, self)
            box.setObjectName(obj)
            box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
            box.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
            box.setWidget(panel)
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
            target = getattr(self, 'settings_dock', None) or getattr(self, 'contextual_dock', None)
            if target is not None:
                self.tabifyDockWidget(target, box)
            box.hide()
            setattr(self, f'{attr}_dock', box)
            action = box.toggleViewAction()
            action.setText(title)
            action.setToolTip(tip)
            action.setObjectName(f'{attr}Action')
            setattr(self, f'{attr}_action', action)
            if attr == 'ai_block':
                action.triggered.connect(lambda _checked=False: self.ai_block_panel.scan_blocks())
                panel = self.ai_block_panel
            else:
                action.triggered.connect(lambda _checked=False: self.ai_copilot_panel._refresh_previews())
            view_menu = None
            for menu_action in self.menuBar().actions():
                menu = menu_action.menu()
                if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                    view_menu = menu
                    break
            if view_menu is not None:
                view_menu.addAction(action)


__all__ = ['AICopilotMixin', 'AIBlockLayoutAssistantPanel', 'AIStyleCopilotPanel', 'LayoutThumbnail', 'build_candidate', 'extract_blocks', 'propose_style_changes', 'revert_proposal_change', 'suggest_block_layouts']
