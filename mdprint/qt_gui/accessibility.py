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


def _focusable(widget) -> bool:
    try:
        if not widget.isVisible() or not widget.isEnabled():
            return False
        from PySide6.QtCore import Qt
        return bool(widget.focusPolicy() & Qt.FocusPolicy.TabFocus)
    except Exception:
        return False


def focus_order(root) -> list[dict]:
    """Visible, enabled Tab-focusable widgets in Qt's actual tab chain order."""
    rows: list[dict] = []
    seen: set[int] = set()
    current = root.nextInFocusChain() if hasattr(root, "nextInFocusChain") else None
    start = current
    for _ in range(2000):
        if current is None or current is root:
            break
        if current is start and rows:
            break
        try:
            pointer = Shiboken.getCppPointer(current)[0]
        except Exception:
            pointer = id(current)
        if pointer in seen:
            break
        seen.add(pointer)
        if _focusable(current):
            rows.append({
                "class": type(current).__name__,
                "object": str(current.objectName() or ""),
                "name": _name(current) or str(getattr(current, "text", lambda: "")() or "")[:80],
            })
        current = current.nextInFocusChain()
        if current is start:
            break
    return rows


def focus_order_findings(root) -> list[dict]:
    """Visible interactive controls missing from the keyboard tab chain."""
    reachable: set[int] = set()
    # Build pointers from the chain directly for a reliable identity comparison.
    current = root.nextInFocusChain() if hasattr(root, "nextInFocusChain") else None
    start = current
    for _ in range(2000):
        if current is None or current is root:
            break
        try:
            reachable.add(Shiboken.getCppPointer(current)[0])
        except Exception:
            reachable.add(id(current))
        current = current.nextInFocusChain()
        if current is start:
            break
    missing: list[dict] = []
    stack = [root]
    seen: set[int] = set()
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
        if widget is root or getattr(widget, "isHidden", lambda: False)():
            continue
        if not _focusable(widget):
            continue
        if not isinstance(widget, (QAbstractButton, QComboBox, QLineEdit, QListWidget,
                                   QPlainTextEdit, QSpinBox, QDoubleSpinBox, QSlider,
                                   QTableWidget, QTextEdit, QTreeWidget)):
            continue
        if pointer not in reachable:
            missing.append({"class": type(widget).__name__(),
                            "object": str(widget.objectName() or ""),
                            "name": _name(widget) or str(getattr(widget, "text", lambda: "")() or "")[:80],
                            "reason": "not reachable in keyboard tab order"})
    return missing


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
        self.focus_rows = focus_order(root)
        self.focus_missing = focus_order_findings(root)
        self.focus_list = QListWidget()
        self.focus_list.setAccessibleName("Keyboard focus order")
        for index, row in enumerate(self.focus_rows, start=1):
            self.focus_list.addItem(f"{index}. {row['class']} · {row['name'] or row['object'] or '(unnamed)'}")
        for row in self.focus_missing:
            self.focus_list.addItem(f"UNREACHABLE: {row['class']} · {row['name'] or row['object']}")
        self.focus_heading = QLabel(
            f"Keyboard focus order: {len(self.focus_rows)} reachable control(s)"
            + (f", {len(self.focus_missing)} unreachable" if self.focus_missing else ", none unreachable"))
        self.focus_heading.setWordWrap(True)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(self.lines, 1)
        layout.addWidget(self.focus_heading)
        layout.addWidget(self.focus_list, 1)
        layout.addWidget(self.close_button)
