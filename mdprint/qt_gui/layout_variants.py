"""Workbench v8 Slice 6: AI auto-layout variant generator with thumbnails and metrics."""
from __future__ import annotations

import math
import re

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import ai_styles, presets
from ..spec import Job
from .module_composer import build_sample_html

TEAL = '#5fe0bd'
ORANGE = '#e0a35c'
INK = '#d8e8e4'

LAYOUT_RECIPES = (
    {
        'id': 'balanced-editorial', 'name': 'Balanced editorial', 'score': 0.72,
        'description': 'Classic single-column book page with moderate leading and calm hierarchy.',
        'settings': {'content.body_size_pt': 10.0, 'content.headings_scale': 1.15, 'content.para_gap_mm': 0.9, 'content.columns': 1, 'content.justify': False},
        'columns': 1, 'keywords': ['book', 'editorial', 'calm', 'balanced'],
    },
    {
        'id': 'compact-handout', 'name': 'Compact handbook', 'score': 0.82,
        'description': 'Two columns, smaller type and tight spacing to fit more on each sheet.',
        'settings': {'content.body_size_pt': 9.0, 'content.headings_scale': 1.08, 'content.para_gap_mm': 0.55, 'content.columns': 2, 'content.justify': True},
        'columns': 2, 'keywords': ['compact', 'handout', 'dense', 'tight', 'two-column', '2-column'],
    },
    {
        'id': 'airy-large-print', 'name': 'Airy large-print', 'score': 0.7,
        'description': 'Generous type and loose paragraph spacing for presentation or accessibility.',
        'settings': {'content.body_size_pt': 11.5, 'content.headings_scale': 1.28, 'content.para_gap_mm': 1.3, 'content.columns': 1, 'content.justify': False},
        'columns': 1, 'keywords': ['airy', 'large', 'large-print', 'accessible', 'presentation', 'spacious'],
    },
    {
        'id': 'reference-three-column', 'name': 'Reference three-column', 'score': 0.66,
        'description': 'Three narrow columns with small type for lookup sheets and checklists.',
        'settings': {'content.body_size_pt': 8.4, 'content.headings_scale': 1.02, 'content.para_gap_mm': 0.45, 'content.columns': 3, 'content.justify': False},
        'columns': 3, 'keywords': ['reference', 'three-column', '3-column', 'checklist', 'lookup', 'compact'],
    },
    {
        'id': 'dense-two-column', 'name': 'Dense two-column', 'score': 0.68,
        'description': 'Efficient two-column flow with slightly smaller body and justified text.',
        'settings': {'content.body_size_pt': 8.8, 'content.headings_scale': 1.15, 'content.para_gap_mm': 0.65, 'content.columns': 2, 'content.justify': True},
        'columns': 2, 'keywords': ['dense', 'two-column', '2-column', 'report', 'compact'],
    },
    {
        'id': 'headline-essay', 'name': 'Headline essay', 'score': 0.64,
        'description': 'Single column with stronger heading scale and airy paragraphs.',
        'settings': {'content.body_size_pt': 10.5, 'content.headings_scale': 1.4, 'content.para_gap_mm': 1.05, 'content.columns': 1, 'content.justify': False},
        'columns': 1, 'keywords': ['essay', 'headline', 'strong', 'editorial'],
    },
)


def _source_text(job):
    inputs = getattr(job, 'inputs', None) or []
    if not inputs:
        return ''
    from pathlib import Path
    try:
        return Path(inputs[0]).read_text(encoding='utf-8')
    except (OSError, ValueError):
        return str(inputs[0] or '')


def estimate_metrics(job, source_text=''):
    """Cheap, deterministic page/sheet/ink estimates for comparing layout variants."""
    text = str(source_text or '')
    chars = max(1, len(re.sub(r'\s+', ' ', text)))
    body_pt = float(getattr(job.content, 'body_size_pt', None) or 10.0)
    columns = max(1, int(getattr(job.content, 'columns', 0) or 1))
    gap_mm = float(getattr(job.content, 'para_gap_mm', None) or 0.8)
    margins = getattr(job.content, 'margins_mm', None)
    margin_mm = 15.0
    if isinstance(margins, (list, tuple)) and margins:
        try:
            margin_mm = sum(float(value) for value in margins[:4]) / len(margins[:4])
            margin_mm = margin_mm if margin_mm < 80 else margin_mm / 2
        except (TypeError, ValueError):
            margin_mm = 15.0
    line_height_mm = body_pt * 0.3528 * (1.32 + max(0.0, gap_mm) * 0.12)
    lines_per_page = max(8, int((297.0 - margin_mm * 2) / max(2.0, line_height_mm)))
    column_width_mm = (210.0 - margin_mm * 2) / columns
    chars_per_line = max(8, int(column_width_mm / max(1.2, body_pt * 0.3528 * 0.48)))
    chars_per_page = max(40, int(lines_per_page * chars_per_line * columns * 0.92))
    pages = max(1, int(math.ceil(chars / chars_per_page)))
    sheet = getattr(job, 'sheet', None)
    per_sheet = getattr(sheet, 'pages_per_sheet', None) if sheet is not None else None
    try:
        per_sheet = max(1, int(per_sheet or 1))
    except (TypeError, ValueError):
        per_sheet = 1
    sheets = max(1, int(math.ceil(pages / per_sheet)))
    ink = round(min(95.0, 6.5 + (10.0 / max(4.0, body_pt)) ** 1.25 * 12.0 + max(0.0, 0.9 - gap_mm) * 5.0 + (columns - 1) * 0.8), 1)
    return {'chars': chars, 'pages': pages, 'sheets': sheets, 'ink_coverage': ink, 'columns': columns, 'body_size_pt': body_pt}


def generate_layout_variants(base_job, prompt='', count=5):
    """Generate candidate layouts as validated jobs with metrics and prompt-biased ranking."""
    if base_job is None:
        base_job = presets.default_job()
    prompt_words = set(re.findall(r'[a-z0-9-]+', str(prompt or '').lower()))
    source = _source_text(base_job)
    variants = []
    for recipe in LAYOUT_RECIPES:
        try:
            candidate, applied, warnings = ai_styles.apply_ai_settings(base_job, recipe['settings'])
        except (ai_styles.AIResponseError, ValueError):
            continue
        hits = len(prompt_words & set(recipe['keywords']))
        score = round(float(recipe['score']) + hits * 0.25, 3)
        metrics = estimate_metrics(candidate, source)
        variants.append({
            'id': recipe['id'], 'name': recipe['name'], 'description': recipe['description'],
            'settings': dict(applied), 'candidate': candidate, 'metrics': metrics,
            'score': score, 'prompt_hits': hits, 'warnings': list(warnings),
            'columns': recipe['columns'], 'keywords': list(recipe['keywords']),
        })
    variants.sort(key=lambda item: (-item['score'], item['name']))
    limit = max(2, min(int(count or 5), len(variants))) if variants else 0
    return variants[:limit]


class VariantThumbnail(QWidget):
    """Painted page schematic showing column count and type density."""

    def __init__(self, columns=1, body_pt=10.0, ink=15.0, name=''):
        super().__init__()
        self.columns = max(1, int(columns or 1))
        self.body_pt = float(body_pt or 10.0)
        self.ink = float(ink or 15.0)
        self.setFixedSize(72, 88)
        self.setAccessibleName(f'Layout thumbnail: {name or self.columns} column(s)')

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor('#1a2a34'))
            painter.setPen(QPen(QColor('#5b6f7a'), 1))
            painter.setBrush(QColor('#f7f4ec'))
            painter.drawRect(3, 3, self.width() - 6, self.height() - 6)
            painter.setPen(QPen(QColor('#2b3a42'), 2))
            margin = 8
            columns = self.columns
            gap = 3
            width = (self.width() - margin * 2 - gap * (columns - 1)) / columns
            line_gap = max(3.0, 6.5 - (self.body_pt - 8.0) * 0.35)
            for column in range(columns):
                x = margin + column * (width + gap)
                painter.setPen(QPen(QColor(TEAL if column == 0 else '#8d6e63'), 2))
                painter.drawLine(int(x), 12, int(x + width * 0.55), 12)
                painter.setPen(QPen(QColor('#43545d'), 1))
                y = 18.0
                while y < self.height() - 10:
                    painter.drawLine(int(x), int(y), int(x + width * 0.95), int(y))
                    y += line_gap
            painter.fillRect(0, self.height() - 5, int(self.width() * min(1.0, self.ink / 100.0)), 3, QColor(ORANGE))
        finally:
            painter.end()


class VariantCard(QWidget):
    def __init__(self, panel, variant):
        super().__init__()
        self.panel = panel
        self.variant = variant
        root = QHBoxLayout(self)
        root.setContentsMargins(3, 3, 3, 3)
        root.setSpacing(5)
        metrics = variant['metrics']
        self.thumbnail = VariantThumbnail(variant.get('columns', 1), metrics['body_size_pt'], metrics['ink_coverage'], variant['name'])
        root.addWidget(self.thumbnail)
        text = QVBoxLayout()
        text.setSpacing(0)
        self.title = QLabel(variant['name'])
        self.title.setStyleSheet('font-weight:600;')
        self.description = QLabel(variant['description'])
        self.description.setWordWrap(True)
        self.metrics_label = QLabel(f"~{metrics['pages']} pp · {metrics['sheets']} sheet(s) · {metrics['ink_coverage']}% ink · {variant['score']:.2f}")
        self.metrics_label.setObjectName('variantMetrics')
        text.addWidget(self.title)
        text.addWidget(self.description)
        text.addWidget(self.metrics_label)
        root.addLayout(text, 1)
        self.apply_button = QPushButton('Apply')
        self.apply_button.setAccessibleName(f"Apply layout variant {variant['name']}")
        self.apply_button.clicked.connect(lambda: panel.apply_variant(variant['id']))
        root.addWidget(self.apply_button)


class LayoutVariantsPanel(QWidget):
    """Generate, compare and apply multiple candidate layouts in one panel."""

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.variants = []
        self.variant_cards = {}
        self.selected_variant_id = ''
        self.last_applied = None
        self.setObjectName('layoutVariantsPanel')
        self.setAccessibleName('AI auto-layout variant generator')
        root = QVBoxLayout(self)
        root.setContentsMargins(5, 5, 5, 5)
        root.setSpacing(4)
        root.addWidget(QLabel('Auto-layout variants · generate, compare metrics and apply'))
        row = QHBoxLayout()
        self.prompt_edit = QLineEdit()
        self.prompt_edit.setPlaceholderText('Optional direction: compact handout, airy book, three-column reference')
        self.prompt_edit.setAccessibleName('Layout variant direction')
        self.prompt_edit.returnPressed.connect(self.generate)
        self.generate_button = QPushButton('Generate variants')
        self.generate_button.setAccessibleName('Generate layout variants')
        self.generate_button.clicked.connect(self.generate)
        row.addWidget(self.prompt_edit, 1)
        row.addWidget(self.generate_button)
        root.addLayout(row)
        self.variants_list = QListWidget()
        self.variants_list.setObjectName('layoutVariantCards')
        self.variants_list.setAccessibleName('Generated layout variant cards')
        self.variants_list.currentRowChanged.connect(self._card_selected)
        self.variants_list.setMaximumHeight(240)
        root.addWidget(self.variants_list)
        self.metrics_table = QTableWidget(0, 7)
        self.metrics_table.setObjectName('layoutVariantMetrics')
        self.metrics_table.setAccessibleName('Layout variant comparison metrics')
        self.metrics_table.setHorizontalHeaderLabels(['Variant', 'Columns', 'Body pt', 'Pages', 'Sheets', 'Ink %', 'Score'])
        self.metrics_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.metrics_table.verticalHeader().setVisible(False)
        self.metrics_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.metrics_table.setMaximumHeight(150)
        self.metrics_table.currentCellChanged.connect(self._table_selected)
        root.addWidget(self.metrics_table)
        self.preview = QTextBrowser()
        self.preview.setObjectName('layoutVariantPreview')
        self.preview.setAccessibleName('Selected layout variant sample preview')
        self.preview.setMinimumHeight(120)
        root.addWidget(self.preview, 1)
        self.apply_selected_button = QPushButton('Apply selected variant')
        self.apply_selected_button.setAccessibleName('Apply selected layout variant')
        self.apply_selected_button.clicked.connect(self.apply_selected)
        root.addWidget(self.apply_selected_button)
        self.status = QLabel('Generate variants to compare pages, sheets and estimated ink coverage.')
        self.status.setObjectName('layoutVariantsStatus')
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.generate()

    def current_job(self):
        return getattr(self.host, 'job', None) or presets.default_job()

    def generate(self, prompt=None, count=5):
        text = str(prompt if prompt is not None else self.prompt_edit.text()).strip()
        self.variants = generate_layout_variants(self.current_job(), prompt=text, count=count)
        self.variant_cards = {}
        self.variants_list.blockSignals(True)
        self.variants_list.clear()
        for variant in self.variants:
            item = QListWidgetItem()
            card = VariantCard(self, variant)
            item.setSizeHint(QSize(300, card.sizeHint().height()))
            item.setData(Qt.ItemDataRole.UserRole, variant['id'])
            self.variants_list.addItem(item)
            self.variants_list.setItemWidget(item, card)
            self.variant_cards[variant['id']] = card
        self.variants_list.blockSignals(False)
        self.metrics_table.setRowCount(len(self.variants))
        for row, variant in enumerate(self.variants):
            metrics = variant['metrics']
            values = (
                variant['name'], str(metrics['columns']), f"{metrics['body_size_pt']:g}",
                f"~{metrics['pages']}", str(metrics['sheets']), f"{metrics['ink_coverage']}%", f"{variant['score']:.2f}",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, variant['id'])
                self.metrics_table.setItem(row, column, item)
        if self.variants:
            self.variants_list.setCurrentRow(0)
            self.metrics_table.setCurrentCell(0, 0)
            self.selected_variant_id = self.variants[0]['id']
            self._update_preview()
        else:
            self.selected_variant_id = ''
            self.preview.setHtml('<p>No layout variants could be generated from the current job.</p>')
        self.status.setText(f'{len(self.variants)} layout variant(s) generated' + (f' for “{text}”' if text else '') + ' · compare metrics and apply one.')
        return self.variants

    def variant(self, variant_id):
        return next((item for item in self.variants if item['id'] == variant_id), None)

    def select_variant(self, variant_id):
        variant = self.variant(variant_id)
        if variant is None:
            return False
        self.selected_variant_id = variant_id
        row = self.variants.index(variant)
        self.variants_list.blockSignals(True)
        self.variants_list.setCurrentRow(row)
        self.variants_list.blockSignals(False)
        self.metrics_table.blockSignals(True)
        self.metrics_table.setCurrentCell(row, 0)
        self.metrics_table.blockSignals(False)
        self._update_preview()
        return True

    def _card_selected(self, row):
        if 0 <= row < len(self.variants):
            self.select_variant(self.variants[row]['id'])

    def _table_selected(self, row, _column, _prev_row=None, _prev_col=None):
        if 0 <= row < len(self.variants):
            self.select_variant(self.variants[row]['id'])

    def _update_preview(self):
        variant = self.variant(self.selected_variant_id)
        if variant is None:
            return
        self.preview.setHtml(build_sample_html(variant['candidate'], []))
        self.status.setText(f"Selected {variant['name']} · " + ' · '.join(f"{key.split('.')[-1]} {value}" for key, value in variant['settings'].items()))

    def apply_variant(self, variant_id):
        variant = self.variant(variant_id)
        if variant is None:
            self.status.setText(f'No layout variant named {variant_id}.')
            return False
        candidate = Job.from_dict(variant['candidate'].to_dict())
        style_dock = getattr(self.host, 'style_dock', None)
        if style_dock is not None and hasattr(style_dock, 'ai_job'):
            style_dock.ai_job.emit(candidate)
        else:
            self.host.job = candidate
        self.last_applied = variant_id
        self.select_variant(variant_id)
        if hasattr(self.host, 'record_activity'):
            self.host.record_activity('layout variant', f"Applied auto-layout · {variant['name']}", ', '.join(f'{key}={value}' for key, value in variant['settings'].items()))
        if hasattr(self.host, '_report'):
            self.host._report(f"Applied auto-layout variant · {variant['name']}")
        metrics = variant['metrics']
        self.status.setText(f"Applied {variant['name']} · ~{metrics['pages']} pages · {metrics['sheets']} sheet(s) · {metrics['ink_coverage']}% ink")
        return True

    def apply_selected(self):
        return self.apply_variant(self.selected_variant_id)


class LayoutVariantsMixin:
    """Adds the Auto-layout variants dock."""

    def _init_layout_variants(self):
        self.layout_variants_panel = LayoutVariantsPanel(self)
        self.layout_variants = self.layout_variants_panel
        box = QDockWidget('Layout variants', self)
        box.setObjectName('layout_variants_dock')
        box.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas)
        box.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetMovable | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        box.setWidget(self.layout_variants_panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, box)
        target = getattr(self, 'settings_dock', None) or getattr(self, 'contextual_dock', None)
        if target is not None:
            self.tabifyDockWidget(target, box)
        box.hide()
        box.visibilityChanged.connect(lambda visible: self.layout_variants_panel.generate() if visible and not self.layout_variants_panel.variants else None)
        self.layout_variants_dock = box
        self.layout_variants_action = box.toggleViewAction()
        self.layout_variants_action.setText('Layout variants')
        self.layout_variants_action.setToolTip('Generate and compare auto-layout variants with pages, sheets and ink metrics')
        self.layout_variants_action.setObjectName('layoutVariantsAction')
        self.layout_variants_action.triggered.connect(lambda _checked=False: self.layout_variants_panel.generate())
        view_menu = None
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if menu is not None and menu_action.text().replace('&', '').lower() == 'view':
                view_menu = menu
                break
        if view_menu is not None:
            view_menu.addAction(self.layout_variants_action)


__all__ = ['LAYOUT_RECIPES', 'LayoutVariantsMixin', 'LayoutVariantsPanel', 'VariantThumbnail', 'estimate_metrics', 'generate_layout_variants']
