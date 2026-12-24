"""Reusable CSS editor components shared by the dock, dialogs and CSS workspace.

These widgets carry no job-level orchestration: the CSS workspace dialog, the
bottom workbench and future panels can host the same variable table, inline CSS
editor, module CSS editor and override grid without re-implementing them.
"""
from __future__ import annotations

from pygments.lexers import CssLexer
from pygments.token import Comment, Keyword, Name, Number, String
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .css_editor import CodeEditor, EditorTools
from .css_variables_view import EffectiveVariablesView, VariableGrid

__all__ = [
    "EffectiveVariablesView", "InlineCssEditor", "InlineHighlighter",
    "ModuleCssEditor", "VariableGrid",
]


class InlineHighlighter(QSyntaxHighlighter):
    """CSS syntax colours shared by the inline and module editors."""

    def __init__(self, document):
        super().__init__(document)
        self.lexer = CssLexer()
        self.formats = {}
        for token, color in ((Comment, "#6b7280"), (Keyword, "#6d55ad"), (Name, "#227a9c"),
                             (Number, "#986417"), (String, "#31805d")):
            style = QTextCharFormat()
            style.setForeground(QColor(color))
            self.formats[token] = style

    def highlightBlock(self, text):
        ascii_only = text.isascii()
        for offset, token, value in self.lexer.get_tokens_unprocessed(text, stack=("root", "content")):
            style = next((fmt for kind, fmt in self.formats.items() if token in kind), None)
            if style:
                # Qt uses UTF-16 offsets while the lexer indexes Python characters.
                start = offset if ascii_only else len(text[:offset].encode("utf-16-le")) // 2
                size = len(value) if ascii_only else len(value.encode("utf-16-le")) // 2
                self.setFormat(start, size, style)


class InlineCssEditor(QWidget):
    """Inline CSS code editor with highlighter, editor tools and diagnostics."""

    changed = Signal()
    reload_requested = Signal()

    def __init__(self, text: str = "", *, extra_css_file: str = "", parent=None):
        super().__init__(parent)
        self.editor = CodeEditor(text)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.highlighter = InlineHighlighter(self.editor.document())
        self.tools = EditorTools(self.editor)
        self.reload_button = QPushButton("Reload external CSS")
        self.reload_button.setVisible(bool(extra_css_file))
        self.reload_button.clicked.connect(self.reload_requested.emit)
        self.diagnostics = QPlainTextEdit(readOnly=True)
        self.diagnostics.setMaximumHeight(110)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self.tools)
        layout.addWidget(self.reload_button)
        layout.addWidget(self.editor, 1)
        layout.addWidget(self.diagnostics)
        self.editor.textChanged.connect(self.changed.emit)

    def text(self) -> str:
        return self.editor.toPlainText()

    def set_text(self, text: str) -> None:
        self.editor.setPlainText(text)

    def append_rule(self, rule: str) -> None:
        self.editor.appendPlainText(rule)

    @property
    def document(self):
        return self.editor.document()


class ModuleCssEditor(QWidget):
    """Scoped module CSS editor: scope picker, code editor, tools and pin switch."""

    changed = Signal()

    def __init__(self, values: dict[str, str] | None = None, *,
                 pinned: bool = False, font=None, parent=None):
        super().__init__(parent)
        from ..typography import SCOPES

        self.module_values = dict(values or {})
        self.module_scope = QComboBox()
        for scope, targets in SCOPES.items():
            self.module_scope.addItem(f"{scope.title()} · {targets}", scope)
        self.module_text = CodeEditor(self.module_values.get("tables", ""))
        if font is not None:
            self.module_text.setFont(font)
        self.module_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.module_highlighter = InlineHighlighter(self.module_text.document())
        self.pin_modules = QCheckBox("Pin module CSS when applying presets")
        self.pin_modules.setChecked(bool(pinned))
        self.module_tools = EditorTools(self.module_text)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Enter declarations for the entire scope or rules for its listed "
                                "elements, e.g. td { padding: 1mm }"))
        layout.addWidget(self.pin_modules)
        layout.addWidget(self.module_scope)
        layout.addLayout(self.module_tools)
        layout.addWidget(self.module_text)
        self.module_scope.currentIndexChanged.connect(self._switch_module)
        self.module_text.textChanged.connect(self._update_module)

    def _switch_module(self):
        self.module_text.setPlainText(self.module_values.get(self.module_scope.currentData(), ""))

    def _update_module(self):
        scope = self.module_scope.currentData()
        text = self.module_text.toPlainText()
        if text.strip():
            self.module_values[scope] = text
        else:
            self.module_values.pop(scope, None)
        self.changed.emit()

    def values(self) -> dict[str, str]:
        return dict(self.module_values)
