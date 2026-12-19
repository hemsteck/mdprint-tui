"""Line navigation and property completion for job CSS."""
import re

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtGui import QKeySequence, QPainter, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QColorDialog,
    QCompleter,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QWidget,
)

PROPERTIES = """background border color column-count column-gap column-span break-before break-after
break-inside display font-family font-size font-weight font-style font-feature-settings font-optical-sizing
font-variation-settings font-variant-numeric font-variant-ligatures height hyphens line-height margin margin-top
margin-bottom min-height max-height min-width max-width padding text-align white-space width word-break""".split()


class Numbers(QWidget):
    def paintEvent(self, event):
        editor = self.parentWidget()
        painter = QPainter(self)
        painter.fillRect(event.rect(), editor.palette().alternateBase())
        painter.setPen(editor.palette().text().color())
        block = editor.firstVisibleBlock()
        while block.isValid():
            top = int(editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top())
            if top > event.rect().bottom():
                break
            painter.drawText(0, top, self.width() - 5, editor.fontMetrics().height(),
                             Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
            block = block.next()
        painter.end()


class CodeEditor(QPlainTextEdit):
    def __init__(self, text):
        super().__init__(text)
        self.numbers = Numbers(self)
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(lambda *_: self.numbers.update())
        self.update_margin()

    def update_margin(self):
        width = self.fontMetrics().horizontalAdvance(str(max(self.blockCount(), 99))) + 12
        self.setViewportMargins(width, 0, 0, 0)
        self.numbers.setGeometry(0, self.contentsRect().top(), width, self.contentsRect().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_margin()


class EditorTools(QHBoxLayout):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.line = QSpinBox(minimum=1, maximum=editor.blockCount())
        self.line.setAccessibleName("Go to CSS line")
        editor.blockCountChanged.connect(self.line.setMaximum)
        editor.cursorPositionChanged.connect(lambda: self.line.setValue(editor.textCursor().blockNumber() + 1))
        self.line.editingFinished.connect(lambda: self.jump(self.line.value()))
        self.addWidget(QLabel("Line"))
        self.addWidget(self.line)
        self.search = QLineEdit(placeholderText="Find in CSS")
        self.addWidget(self.search, 1)
        self.search.returnPressed.connect(self.find)
        self.model = QStringListModel(PROPERTIES, editor)
        self.completer = QCompleter(self.model, editor)
        self.completer.setWidget(editor)
        self.completer.activated.connect(self.insert)
        actions = [("Find next", self.find)]
        if not editor.isReadOnly():
            actions.extend([("Replace", self.replace), ("Color", self.color),
                            ("Complete", self.complete), ("Undo", editor.undo)])
            QShortcut(QKeySequence("Ctrl+Space"), editor, activated=self.complete)
        for label, action in actions:
            button = QPushButton(label, autoDefault=False)
            button.clicked.connect(action)
            self.addWidget(button)
        QShortcut(QKeySequence.StandardKey.Find, editor, activated=self.search.setFocus)

    def jump(self, line):
        cursor = self.editor.textCursor()
        cursor.setPosition(self.editor.document().findBlockByNumber(line - 1).position())
        self.editor.setTextCursor(cursor)
        self.editor.centerCursor()

    def find(self):
        if not self.editor.find(self.search.text()):
            self.editor.moveCursor(QTextCursor.MoveOperation.Start)
            self.editor.find(self.search.text())

    def replace(self):
        needle = self.search.text()
        if not needle:
            self.search.setFocus()
            return
        if self.editor.textCursor().selectedText() != needle:
            self.find()
        cursor = self.editor.textCursor()
        if cursor.selectedText().casefold() == needle.casefold():
            text, ok = QInputDialog.getText(self.editor, "Replace selection", "Replacement")
            if ok:
                cursor.insertText(text)
                self.editor.setTextCursor(cursor)
                self.find()

    def color(self):
        color = QColorDialog.getColor(parent=self.editor)
        if color.isValid():
            self.editor.insertPlainText(color.name())

    def complete(self):
        cursor = self.editor.textCursor()
        prefix = re.search(r"[\w-]*$", cursor.block().text()[:cursor.positionInBlock()])[0]
        self.completer.setCompletionPrefix(prefix)
        self.editor.setFocus()
        self.completer.complete(self.editor.cursorRect())

    def insert(self, value):
        self.editor.insertPlainText(value[len(self.completer.completionPrefix()):])
