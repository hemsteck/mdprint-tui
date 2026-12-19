"""Write an explicit mdprint span next to a selected Markdown block."""
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from markdown_it import MarkdownIt
from PySide6.QtWidgets import QInputDialog, QMessageBox

from ..block_layout import ANNOTATION


def blocks(source):
    parser = MarkdownIt("commonmark", {"html": True}).enable("table")
    lines = source.splitlines()
    tokens = parser.parse(source)
    for index, token in enumerate(tokens):
        if token.level or not token.map:
            continue
        line = token.map[0]
        if token.type in {"table_open", "fence", "code_block"}:
            yield line, lines[line]
        elif token.type == "paragraph_open":
            children = tokens[index + 1].children or []
            if len(children) == 1 and children[0].type == "image":
                yield line, lines[line]


def with_span(source, line, span):
    lines = source.splitlines(keepends=True)
    if line and lines[line - 1].strip().lower().startswith("table:"):
        line -= 1
    annotation = line - 1
    while annotation >= 0 and not lines[annotation].strip():
        annotation -= 1
    newline = "\r\n" if "\r\n" in source else "\n"
    if annotation >= 0 and (match := ANNOTATION.fullmatch(lines[annotation].strip())):
        settings = re.sub(r"(?:^|\s)span\s*=\s*\S+", "", match[1]).strip()
        if span:
            settings = f"span={span} {settings}".strip()
        lines[annotation:line] = [f"<!-- mdprint:{settings} -->{newline}{newline}"] if settings else []
    elif span:
        separator = newline if line and lines[line - 1].strip() else ""
        lines.insert(line, f"{separator}<!-- mdprint:span={span} -->{newline}{newline}")
    return "".join(lines)


def edit(parent, path):
    source_path = Path(path)
    try:
        before = source_path.read_bytes()
        encoding = "utf-8-sig" if before.startswith(b"\xef\xbb\xbf") else "utf-8"
        source = before.decode(encoding)
        choices = list(blocks(source))
        if not choices:
            QMessageBox.information(parent, "Markdown spans", "No tables, code blocks, or standalone images found.")
            return False
        labels = [f"Line {line + 1} · {title.strip()[:90]}" for line, title in choices]
        selected, accepted = QInputDialog.getItem(parent, "Markdown spans", "Choose a source block",
                                                  labels, 0, False)
        if not accepted:
            return False
        line = choices[labels.index(selected)][0]
        widths = ["Automatic", *(f"{columns} columns" for columns in range(1, 13))]
        width, accepted = QInputDialog.getItem(parent, "Save span in Markdown", "Width of this block",
                                               widths, 0, False)
        if not accepted:
            return False
        data = with_span(source, line, widths.index(width)).encode(encoding)
        if data == before:
            return False
        with NamedTemporaryFile(prefix=".mdprint-", dir=source_path.parent, delete=False) as file:
            scratch = Path(file.name)
            file.write(data)
        try:
            scratch.chmod(source_path.stat().st_mode & 0o777)
            if source_path.read_bytes() != before:
                raise OSError("The Markdown changed while the span editor was open.")
            scratch.replace(source_path)
        finally:
            scratch.unlink(missing_ok=True)
    except (OSError, UnicodeError) as error:
        QMessageBox.warning(parent, "Could not save Markdown span", str(error))
        return False
    return True
