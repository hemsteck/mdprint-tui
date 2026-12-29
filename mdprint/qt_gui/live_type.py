"""Direct-CSS live type sample preview.

A small fixed-text panel that restyles itself straight from the job's style
variables and content fields.  It never invokes the typesetting/layout pipeline,
so it refreshes instantly while CSS fields are edited.
"""
from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QTextBrowser, QVBoxLayout, QWidget

from .. import fields
from ..styles import get_style

_HEX = re.compile(r'^#?[0-9a-fA-F]{3,8}$')
SAMPLE_PARAGRAPH = (
    'The quick brown fox jumps over the lazy dog while typography, spacing, '
    'colour and rules update straight from CSS. No pagination, imposition or '
    'layout pass runs for this sample.'
)
SAMPLE_QUOTE = 'Good type is invisible; the reader only feels the rhythm.'
SAMPLE_ITEMS = ('Headings, body copy and links share one palette', 'Lists and block quotes keep their block rhythm', 'Code chips show mono face and accent contrast')
SAMPLE_CODE = 'mdprint style --set content.body_size_pt=10.0'
SAMPLE_TITLE = 'Live type sample'


def _colour(variables: dict, keys: tuple[str, ...], fallback: str) -> str:
    for key in keys:
        raw = str(variables.get(key, '') or '').strip()
        if not raw:
            continue
        token = raw.split('!')[0].strip().split()[0]
        if _HEX.match(token):
            return token if token.startswith('#') else '#' + token
    return fallback


def _number(job, key: str, default: float, low: float, high: float) -> float:
    try:
        value = float(fields.get_value(job, key))
    except (KeyError, TypeError, ValueError, AttributeError):
        value = default
    return max(low, min(high, value))


def _face(style) -> str:
    raw = str(getattr(style, 'face', '') or '')
    return raw.split(',')[0].strip().strip('"\'') or 'Segoe UI'


class _LiveView(QTextBrowser):
    """Read-only rich text view with the small PdfPane zoom compatibility alias."""

    def zoomFactor(self) -> float:
        return 1.0

    def set_actual_size(self) -> None:
        self.zoomFactor()


class LiveTypePane(QWidget):
    """Small fixed-sample preview re-rendered directly from CSS settings."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('live_type_pane')
        self.setAccessibleName('Live type sample')
        self.job = None
        self.style = None
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(2)
        self.caption = QLabel('Live type sample · direct CSS re-render')
        self.caption.setObjectName('live_type_caption')
        root.addWidget(self.caption)
        self.view = _LiveView(self)
        self.view.setObjectName('live_type_view')
        self.view.setAccessibleName('Live type sample text')
        self.view.setReadOnly(True)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setOpenExternalLinks(False)
        self.view.setMinimumHeight(90)
        self.view.setMaximumHeight(190)
        self.view.setMaximumWidth(560)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        root.addWidget(self.view, 0, Qt.AlignmentFlag.AlignLeft)
        root.addStretch(1)

    def set_job(self, job) -> None:
        self.job = job
        self.refresh(job)

    def refresh(self, job=None, style=None) -> None:
        if job is not None:
            self.job = job
        job = self.job
        if job is None:
            self.view.clear()
            return
        if style is None:
            try:
                style = get_style(job.effective_style_id(), job.css.style_dir or None)
            except (OSError, ValueError, KeyError):
                style = self.style
        self.style = style
        variables = getattr(style, 'variables', {}) if style is not None else {}
        bg = _colour(variables, ('--mdp-paper', '--mdp-page-bg', '--mdp-bg'), '#ffffff')
        ink = _colour(variables, ('--mdp-ink', '--mdp-text'), '#192b38')
        muted = _colour(variables, ('--mdp-muted', '--mdp-ink-2'), '#5d6b78')
        accent = _colour(variables, ('--mdp-accent', '--mdp-link-color'), '#176354')
        heading = _colour(variables, ('--mdp-heading-color', '--mdp-accent'), accent)
        try:
            ink = _colour({'ink': str(fields.get_value(job, 'content.ink_color'))}, ('ink',), ink)
            accent = _colour({'accent': str(fields.get_value(job, 'content.accent_color'))}, ('accent',), accent)
            heading = _colour({'heading': str(fields.get_value(job, 'content.heading_color'))}, ('heading',), heading)
            muted = _colour({'muted': str(fields.get_value(job, 'content.muted_color'))}, ('muted',), muted)
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
        size = _number(job, 'content.body_size_pt', 9.5, 5.0, 18.0)
        leading = _number(job, 'content.leading', 1.25, 0.9, 2.2)
        align = 'left'
        try:
            align = 'justify' if bool(fields.get_value(job, 'content.justify')) else 'left'
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
        face = _face(style)
        family = "'" + face.replace("'", '') + "', 'Segoe UI', sans-serif"
        code_bg = _colour(variables, ('--mdp-code-bg', '--mdp-code-background'), '#eef2f5')
        quote_bg = _colour(variables, ('--mdp-quote-bg', '--mdp-blockquote-bg'), '#f4f7f9')
        items = ''.join(f'<li style="margin:0 0 1px 0;">{item}</li>' for item in SAMPLE_ITEMS)
        html = f'''
        <div style="font-family:{family}; font-size:{size:.1f}pt; color:{ink}; background-color:{bg}; line-height:{leading:.2f};">
          <div style="font-size:1.55em; font-weight:700; color:{heading}; margin-bottom:1px;">{SAMPLE_TITLE}</div>
          <div style="font-size:0.82em; color:{muted}; margin-bottom:4px;">Fixed sample text · {getattr(style, 'name', 'default style')}</div>
          <p style="text-align:{align}; margin:2px 0 4px 0;">{SAMPLE_PARAGRAPH} <span style="color:{accent}; font-weight:600;">Link colour</span>.</p>
          <div style="background-color:{quote_bg}; border-left:2px solid {accent}; padding:3px 6px; margin:3px 0; color:{muted}; font-style:italic;">{SAMPLE_QUOTE}</div>
          <ul style="margin:2px 0 3px 16px; padding:0;">{items}</ul>
          <div style="font-family:Consolas,'Courier New',monospace; font-size:0.85em; background-color:{code_bg}; color:{ink}; padding:3px 5px;">{SAMPLE_CODE}</div>
        </div>'''
        self.view.document().setDefaultStyleSheet(f'body {{ background-color: {bg}; color: {ink}; }}')
        self.view.setHtml(html)

    def open(self, path=None, keep_position: bool = False) -> None:
        if path is None and self.job is None:
            self.view.clear()
            return
        self.refresh(self.job)

    def clear(self) -> None:
        self.view.clear()

    def set_actual_size(self) -> None:
        self.view.set_actual_size()


__all__ = ['LiveTypePane', 'SAMPLE_TITLE']
