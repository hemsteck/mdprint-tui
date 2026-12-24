"""Offscreen accessibility checks for the Qt workbench (M10/M11)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTextEdit,
    QTreeWidget,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import Shiboken


def _name(widget) -> str:
    return str(widget.accessibleName() or "").strip()


def accessibility_findings(root) -> list[dict]:
    """List visible interactive widgets without an accessible name/label."""
    rows: list[dict] = []
    seen: set[int] = set()
    stack = [root]
    while stack:
        widget = stack.pop()
        if widget is None or not isinstance(widget, QWidget):
            continue
        try:
            pointer = Shiboken.getCppPointer(widget)[0]
        except Exception:
            pointer = id(widget)
        if pointer in seen:
            continue
        seen.add(pointer)
        if widget.children():
            stack.extend(widget.children())
        if getattr(widget, "isHidden", lambda: False)() or widget.objectName() in {
                "qt_spinbox_lineedit", "qt_tableview_cornerbutton"}:
            continue
        parent = widget.parent()
        if ((isinstance(widget, QLineEdit) and isinstance(parent, QComboBox))
                or (isinstance(widget, QAbstractButton) and isinstance(parent, QLineEdit))):
            continue
        name = _name(widget)
        reason = ""
        if isinstance(widget, QAbstractButton):
            if not (name or str(widget.text() or "").strip()
                    or str(widget.toolTip() or "").strip()):
                reason = "button has no text, accessible name or tooltip"
        elif isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit, QComboBox,
                                 QSpinBox, QDoubleSpinBox, QSlider,
                                 QListWidget, QTableWidget, QTreeWidget)):
            if not name:
                reason = f"{type(widget).__name__} has no accessible name"
        if reason:
            rows.append({
                "class": type(widget).__name__,
                "object": str(widget.objectName() or ""),
                "parent": f"{type(widget.parent()).__name__}({widget.parent().objectName()!r})"
                          if widget.parent() is not None else "",
                "text": str(getattr(widget, "text", lambda: "")() or "")[:80],
                "reason": reason,
            })
    return rows


class AccessibilityDialog(QDialog):
    """Show the workbench accessibility findings in a reviewable dialog."""

    def __init__(self, root, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Accessibility check")
        self.resize(620, 360)
        self.setAccessibleName("Accessibility check")
        findings = accessibility_findings(root)
        self.findings = findings
        heading = QLabel(
            "No missing accessible names were found."
            if not findings else
            f"{len(findings)} interactive widget(s) need an accessible name or label:")
        heading.setWordWrap(True)
        self.lines = QListWidget()
        self.lines.setAccessibleName("Accessibility findings")
        for row in findings:
            text = f"{row['class']} · {row['text'] or row['object'] or '(unnamed)'} — {row['reason']}"
            self.lines.addItem(text)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self.lines, 1)
        layout.addWidget(self.close_button)
