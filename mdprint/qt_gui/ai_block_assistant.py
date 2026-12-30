"""AI block-layout assistant: block extraction, deterministic layout suggestions and panel."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

TEAL = '#5fe0bd'


def _block_kind(line):
    stripped = line.strip()
    if stripped.startswith(('```', '~~~')):
        return 'code'
    if stripped.startswith('#'):
        return 'heading'
    if stripped.startswith('>'):
        return 'quote'
    if stripped.startswith('|') and stripped.count('|') >= 2:
        return 'table'
    if stripped.startswith(('![', '![')) or re.match(r'^!\[.*\]\(.*\)', stripped):
        return 'figure'
    if stripped.startswith(('- ', '* ', '+ ')) or re.match(r'^\d+[.)]\s', stripped):
        return 'list'
    return 'paragraph' if stripped else ''


def extract_blocks(markdown):
    """Lightweight blocks of a Markdown source for layout suggestions."""
    blocks = []
    in_code = False
    code_lines = []
    for raw in str(markdown or '').splitlines():
        if raw.strip().startswith(('```', '~~~')):
            if in_code:
                blocks.append({'kind': 'code', 'preview': ' / '.join(code_lines[:2])[:60] or 'code block'})
                code_lines = []
            in_code = not in_code
            continue
        if in_code:
            code_lines.append(raw.strip())
            continue
        kind = _block_kind(raw)
        if kind:
            preview = raw.strip()[:70]
            blocks.append({'kind': kind, 'preview': preview})
    if in_code and code_lines:
        blocks.append({'kind': 'code', 'preview': ' / '.join(code_lines[:2])[:60]})
    return blocks


def suggest_block_layouts(blocks, prompt=''):
    """Deterministic layout suggestions tailored to the selected block kinds."""
    kinds = {str(block.get('kind')) for block in blocks or [] if block.get('kind')}
    labels = {
        'heading': 'Heading', 'paragraph': 'Paragraph', 'table': 'Table', 'figure': 'Figure',
        'quote': 'Quote', 'code': 'Code', 'list': 'List',
    }
    chosen = ', '.join(labels.get(kind, kind.title()) for kind in sorted(kinds)) or 'selected blocks'
    suggestions = []
    if 'table' in kinds:
        suggestions.append({
            'id': 'wide-table', 'name': 'Wide table feature', 'score': 0.95,
            'description': 'Span the table across the full measure with a tinted header band.',
            'markup': '<!-- mdp-layout:wide-table -->\n<div class="mdp-layout-wide-table">\n\n| Item | Detail |\n| --- | --- |\n| Sample | Replace with table rows |\n\n</div>\n',
            'css': '.mdp-layout-wide-table table { width: 100%; border-collapse: collapse; }\n.mdp-layout-wide-table th { background: var(--mdp-accent); color: #fff; padding: 4px 6px; }\n.mdp-layout-wide-table td { border-bottom: 0.4pt solid var(--mdp-rule); padding: 3px 6px; }',
            'kind': 'wide-table', 'blocks': chosen,
        })
    if 'figure' in kinds:
        suggestions.append({
            'id': 'gallery-grid', 'name': 'Gallery grid', 'score': 0.9,
            'description': 'Arrange figures in a compact two-column gallery with captions.',
            'markup': '<!-- mdp-layout:gallery-grid -->\n<div class="mdp-layout-gallery">\n\n![Figure 1](figure-1.png)\n\n![Figure 2](figure-2.png)\n\n</div>\n',
            'css': '.mdp-layout-gallery { display: grid; grid-template-columns: 1fr 1fr; gap: 3mm; }\n.mdp-layout-gallery img { width: 100%; height: auto; }',
            'kind': 'gallery', 'blocks': chosen,
        })
    if 'code' in kinds:
        suggestions.append({
            'id': 'code-focus', 'name': 'Code focus block', 'score': 0.86,
            'description': 'Frame code in a tinted band with a left accent rule and compact type.',
            'markup': '<!-- mdp-layout:code-focus -->\n<div class="mdp-layout-code-focus">\n\n```text\nsample code\n```\n\n</div>\n',
            'css': '.mdp-layout-code-focus pre { background: var(--mdp-shade, #f3f3f3); border-left: 2pt solid var(--mdp-accent); padding: 3mm; }',
            'kind': 'code-focus', 'blocks': chosen,
        })
    if 'quote' in kinds:
        suggestions.append({
            'id': 'quote-band', 'name': 'Quote band', 'score': 0.84,
            'description': 'Turn the quote into a full-width band with an accent rule.',
            'markup': '<!-- mdp-layout:quote-band -->\n<blockquote class="mdp-layout-quote-band">Add a pull quote here.</blockquote>\n',
            'css': '.mdp-layout-quote-band { border-left: 3pt solid var(--mdp-accent); margin: 3mm 0; padding: 2mm 4mm; font-style: italic; }',
            'kind': 'quote-band', 'blocks': chosen,
        })
    if {'paragraph', 'heading', 'list'} & kinds:
        suggestions.append({
            'id': 'callout-highlight', 'name': 'Callout highlight', 'score': 0.78,
            'description': 'Lift the key paragraph into a tinted callout box with a title.',
            'markup': '<!-- mdp-layout:callout-highlight -->\n<div class="mdp-layout-callout">\n\n**Key point** — replace with the selected text.\n\n</div>\n',
            'css': '.mdp-layout-callout { background: var(--mdp-shade-2, #eef3f5); border-left: 2.5pt solid var(--mdp-accent); padding: 2.5mm 4mm; margin: 3mm 0; }',
            'kind': 'callout', 'blocks': chosen,
        })
        suggestions.append({
            'id': 'two-column-compare', 'name': 'Two-column compare', 'score': 0.8,
            'description': 'Place two text blocks side by side for comparison.',
            'markup': '<!-- mdp-layout:two-column-compare -->\n<div class="mdp-layout-compare">\n<div>\n\n**Left**\n\nFirst idea.\n\n</div>\n<div>\n\n**Right**\n\nSecond idea.\n\n</div>\n</div>\n',
            'css': '.mdp-layout-compare { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; }',
            'kind': 'compare', 'blocks': chosen,
        })
    if not suggestions:
        suggestions.append({
            'id': 'stacked-editorial', 'name': 'Stacked editorial', 'score': 0.5,
            'description': 'Keep the selected blocks in a clean single-column stack.',
            'markup': '<!-- mdp-layout:stacked-editorial -->\n<div class="mdp-layout-stacked">\n\nSelect blocks and stack them cleanly.\n\n</div>\n',
            'css': '.mdp-layout-stacked { margin: 2mm 0; }',
            'kind': 'stacked', 'blocks': chosen,
        })
    if prompt:
        for suggestion in suggestions:
            suggestion['prompt'] = str(prompt)
    return sorted(suggestions, key=lambda item: (-item['score'], item['name']))


class LayoutThumbnail(QWidget):
    """Small schematic thumbnail for a block-layout suggestion."""

    def __init__(self, kind='stacked'):
        super().__init__()
        self.kind = kind
        self.setFixedSize(74, 52)
        self.setAccessibleName(f'Layout thumbnail: {kind}')

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor('#1a2a34'))
            painter.setPen(QPen(QColor('#3e5563'), 1))
            painter.setBrush(QColor('#22343f'))
            painter.drawRoundedRect(2, 2, self.width() - 4, self.height() - 4, 3, 3)
            painter.setPen(QPen(QColor(TEAL if self.kind in ('compare', 'gallery') else '#e0a35c'), 1))
            if self.kind == 'compare':
                painter.drawRect(9, 9, 24, 32)
                painter.drawRect(39, 9, 24, 32)
                painter.drawLine(9, 14, 30, 14)
                painter.drawLine(39, 14, 60, 14)
            elif self.kind == 'gallery':
                for x in (9, 39):
                    for y in (9, 29):
                        painter.drawRect(x, y, 24, 15)
            elif self.kind == 'wide-table':
                for y in (10, 21, 32):
                    painter.drawRect(8, y, 58, 8)
            elif self.kind in ('callout', 'quote-band'):
                painter.drawRect(10, 10, 52, 30)
                painter.drawLine(10, 10, 10, 40)
            elif self.kind == 'code-focus':
                painter.drawRect(9, 9, 55, 32)
                for y in (15, 21, 27, 33):
                    painter.drawLine(14, y, 46 if y != 33 else 34, y)
            else:
                for y, width in ((11, 54), (21, 46), (31, 50), (41, 30)):
                    painter.drawLine(9, y, 9 + width, y)
        finally:
            painter.end()


class BlockSuggestionCard(QWidget):
    def __init__(self, panel, suggestion):
        super().__init__()
        self.panel = panel
        self.suggestion = suggestion
        root = QHBoxLayout(self)
        root.setContentsMargins(3, 3, 3, 3)
        root.setSpacing(5)
        self.thumbnail = LayoutThumbnail(suggestion.get('kind', 'stacked'))
        root.addWidget(self.thumbnail)
        text = QVBoxLayout()
        text.setSpacing(0)
        self.title = QLabel(suggestion.get('name', 'Layout'))
        self.title.setStyleSheet('font-weight:600;')
        self.description = QLabel(suggestion.get('description', ''))
        self.description.setWordWrap(True)
        text.addWidget(self.title)
        text.addWidget(self.description)
        root.addLayout(text, 1)
        self.apply_button = QPushButton('Apply')
        self.apply_button.setAccessibleName(f"Apply layout {suggestion.get('name', '')}")
        self.apply_button.clicked.connect(lambda: panel.apply_suggestion(suggestion['id']))
        root.addWidget(self.apply_button)


class AIBlockLayoutAssistantPanel(QWidget):
    """Suggests block arrangements with thumbnails and one-click apply."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.blocks = []
        self.suggestions = []
        self.suggestion_cards = {}
        self.setObjectName('aiBlockAssistantPanel')
        self.setAccessibleName('AI block-layout assistant')
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        root.addWidget(QLabel('AI block-layout assistant · select blocks and arrange them'))
        self.prompt_edit = QLineEdit()
        self.prompt_edit.setPlaceholderText('Optional guidance, e.g. compact handout or compare two ideas')
        self.prompt_edit.setAccessibleName('Block layout guidance')
        root.addWidget(self.prompt_edit)
        self.blocks_list = QListWidget()
        self.blocks_list.setAccessibleName('Blocks available for layout suggestions')
        self.blocks_list.setMaximumHeight(96)
        root.addWidget(self.blocks_list)
        row = QHBoxLayout()
        self.scan_button = QPushButton('Scan blocks')
        self.scan_button.setAccessibleName('Scan document blocks')
        self.scan_button.clicked.connect(self.scan_blocks)
        self.suggest_button = QPushButton('Suggest layouts')
        self.suggest_button.setAccessibleName('Suggest block layouts')
        self.suggest_button.clicked.connect(self.suggest)
        row.addWidget(self.scan_button)
        row.addWidget(self.suggest_button)
        row.addStretch(1)
        root.addLayout(row)
        self.suggestions_list = QListWidget()
        self.suggestions_list.setObjectName('blockLayoutSuggestions')
        self.suggestions_list.setAccessibleName('AI block layout suggestions')
        root.addWidget(self.suggestions_list, 1)
        self.status = QLabel('Scan the open Markdown file, pick blocks, then ask for layout suggestions.')
        self.status.setObjectName('aiBlockAssistantStatus')
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.scan_blocks()

    def _source_text(self):
        source = ''
        if callable(getattr(self.host, 'source', None)):
            try:
                source = self.host.source()
            except (AttributeError, TypeError, ValueError):
                source = ''
        if not source:
            inputs = getattr(getattr(self.host, 'job', None), 'inputs', None) or []
            source = inputs[0] if inputs else ''
        if source and Path(source).is_file():
            try:
                return Path(source).read_text(encoding='utf-8')
            except OSError as error:
                self.status.setText(f'Could not read source: {error}')
                return ''
        return str(source or '')

    def scan_blocks(self):
        self.blocks = extract_blocks(self._source_text())
        self.blocks_list.clear()
        for index, block in enumerate(self.blocks):
            item = QListWidgetItem(f"{block['kind'].title()} · {block['preview']}")
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.blocks_list.addItem(item)
        if not self.blocks and not self.blocks_list.count():
            self.status.setText('No Markdown blocks found; add content or open a Markdown file first.')
        else:
            self.status.setText(f'{len(self.blocks)} block(s) found · tick blocks and generate suggestions.')
        return self.blocks

    def selected_blocks(self):
        chosen = []
        for row in range(self.blocks_list.count()):
            item = self.blocks_list.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                index = item.data(Qt.ItemDataRole.UserRole)
                if isinstance(index, int) and 0 <= index < len(self.blocks):
                    chosen.append(self.blocks[index])
        return chosen

    def suggest(self):
        chosen = self.selected_blocks()
        if not chosen and self.blocks:
            chosen = list(self.blocks)
        self.suggestions = suggest_block_layouts(chosen, self.prompt_edit.text().strip())
        self.suggestions_list.clear()
        self.suggestion_cards = {}
        for suggestion in self.suggestions:
            item = QListWidgetItem()
            card = BlockSuggestionCard(self, suggestion)
            item.setSizeHint(QSize(280, card.sizeHint().height()))
            self.suggestions_list.addItem(item)
            self.suggestions_list.setItemWidget(item, card)
            self.suggestion_cards[suggestion['id']] = card
        self.status.setText(f'{len(self.suggestions)} layout suggestion(s) for {len(chosen)} selected block(s).')
        return self.suggestions

    def apply_suggestion(self, suggestion_id):
        suggestion = next((item for item in self.suggestions if item['id'] == suggestion_id), None)
        if suggestion is None:
            self.status.setText(f'No layout suggestion named {suggestion_id}.')
            return False
        settings = getattr(self.host, 'settings', None)
        styled = False
        if settings is not None and hasattr(settings, '_edit'):
            job = getattr(settings, 'job', None) or getattr(self.host, 'job', None)
            extra = str(getattr(getattr(job, 'css', None), 'extra_css', '') or '')
            marker = f"mdp-layout:{suggestion['id']}"
            if marker not in extra:
                merged = (extra.rstrip() + '\n\n' if extra.strip() else '') + f"/* {marker} */\n" + suggestion['css']
                settings._edit('css.extra_css', merged)
                styled = True
        source = callable(getattr(self.host, 'source', None)) and self.host.source() or ''
        inserted = False
        if source:
            try:
                path = Path(source)
                existing = path.read_text(encoding='utf-8') if path.exists() else ''
                separator = '' if not existing else ('\n\n' if not existing.endswith('\n\n') else '')
                markup = suggestion['markup']
                addition = markup if markup.startswith('\n') else '\n' + markup
                path.write_text(existing + separator + addition, encoding='utf-8')
                inserted = True
            except OSError as error:
                self.status.setText(f'Layout CSS prepared; source insert failed: {error}')
        if hasattr(self.host, 'record_activity'):
            self.host.record_activity('block layout', f"Applied layout · {suggestion['name']}", f"{suggestion['blocks']} · {'inserted' if inserted else 'CSS only'}")
        self.status.setText(f"Applied {suggestion['name']} · CSS {'updated' if styled else 'already present'}" + (' · snippet inserted' if inserted else ' · CSS only'))
        if hasattr(self.host, '_report'):
            self.host._report(f"Applied AI block layout · {suggestion['name']}")
        return True


__all__ = ["AIBlockLayoutAssistantPanel", "BlockSuggestionCard", "LayoutThumbnail", "extract_blocks", "suggest_block_layouts"]
