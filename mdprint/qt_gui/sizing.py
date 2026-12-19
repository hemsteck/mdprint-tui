"""Generate typed, scoped sizing declarations for the CSS workspace."""
import re

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QLineEdit, QPushButton, QWidget

from .css_inspection import rules

ELEMENTS = {
    "Body": "body", "Paragraphs": "main p", "Headings": "main :is(h1,h2,h3,h4,h5,h6)",
    "Lists and tasks": "main :is(ul,ol,dl)", "Quotes": "main blockquote", "Callouts": ".mdp-callout",
    "Tables": "main table", "Table cells": "main :is(th,td)", "Code blocks": "pre.mdp-code",
    "Inline code": ":not(pre) > code", "Images and diagrams": "main img", "Figures": "main figure",
    "Captions": "main :is(caption,figcaption)", "Footnotes": ".footnotes", "Sidenotes": ".mdp-sidenote",
    "Contents": ".mdp-toc", "Inline marks and links": "main :is(a,mark,.mdp-tag)",
    "Section dividers": "main hr", "Custom element": "",
}
PROPERTIES = (
    "font-size", "line-height", "letter-spacing", "width", "min-width", "max-width",
    "height", "min-height", "max-height", "padding", "margin",
)
LENGTH = re.compile(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:mm|cm|in|pt|px|em|rem|ch|%)?", re.I)


def sizing_rule(selector, values):
    parsed = rules(selector + " {}")
    if not selector or len(parsed) != 1 or parsed[0].type != "qualified-rule" or any(c in selector for c in "{};"):
        raise ValueError("Enter a CSS selector for the element.")
    declarations = []
    for name in PROPERTIES:
        value = values.get(name, "").strip()
        if not value:
            continue
        if not LENGTH.fullmatch(value) and value != "auto":
            raise ValueError(f"{name} needs a nonnegative CSS length or auto.")
        if value == "auto" and name not in {"width", "height", "margin", "min-width", "min-height"}:
            raise ValueError(f"{name} needs a size.")
        if value[-1].isdigit() and float(value) and name != "line-height":
            raise ValueError(f"Add a unit to {name}, such as mm or pt.")
        declarations.append(f"  {name}: {value};")
    if not declarations:
        raise ValueError("Enter at least one size.")
    return selector + " {\n" + "\n".join(declarations) + "\n}"


class SizingEditor(QWidget):
    rule_added = Signal(str)
    rules_requested = Signal(str)

    def __init__(self):
        super().__init__()
        form = QFormLayout(self)
        self.family = QComboBox()
        self.family.addItems(ELEMENTS)
        self.selector = QLineEdit(ELEMENTS[self.family.currentText()])
        self.family.currentTextChanged.connect(lambda label: self.selector.setText(ELEMENTS[label]))
        form.addRow("Content type", self.family)
        form.addRow("CSS selector", self.selector)
        inspect = QPushButton("Explain CSS and find matched rules")
        inspect.clicked.connect(lambda: self.rules_requested.emit(self.selector.text().strip()))
        form.addRow(inspect)
        self.entries = {}
        for name in PROPERTIES:
            field = self.entries[name] = QLineEdit(placeholderText="Inherit")
            form.addRow(name.replace("-", " ").capitalize(), field)
        self.feedback = QLabel(wordWrap=True)
        button = QPushButton("Add to inline CSS")
        button.clicked.connect(self._add)
        form.addRow(button)
        form.addRow(self.feedback)

    def _add(self):
        try:
            rule = sizing_rule(self.selector.text().strip(), {key: field.text() for key, field in self.entries.items()})
        except ValueError as error:
            self.feedback.setText(str(error))
            return
        self.feedback.clear()
        self.rule_added.emit(rule)
