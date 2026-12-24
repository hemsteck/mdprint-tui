"""Line/column source map for assembled stylesheets and external CSS files."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import tinycss2

SOURCE_COMMENT = re.compile(r"/\*\s*source:\s*(?P<file>.+):(?P<line>\d+)\s*\*/")


@dataclass(frozen=True)
class LayerSpan:
    label: str
    start: int
    end: int
    file: str = ""
    start_line: int = 1
    skip_lines: int = 0


@dataclass(frozen=True)
class SourceLocation:
    label: str
    file: str
    line: int
    column: int = 1


class SourceMap:
    """Maps an assembled CSS line back to its layer (and file line when known)."""

    def __init__(self, text: str, spans: list[LayerSpan]):
        self.text = text
        self.spans = list(spans)

    @classmethod
    def from_parts(cls, foundation, engine, *, files=None):
        files = dict(files or {})
        out = ""
        spans: list[LayerSpan] = []

        def file_info(label):
            value = files.get(label, "")
            if isinstance(value, tuple):
                return str(value[0]), int(value[1]) if len(value) > 1 else 0
            return str(value), 0

        def append_part(label, text):
            nonlocal out
            if spans:
                out += "\n\n"
            start = len(out)
            out += text
            path, skip = file_info(label)
            spans.append(LayerSpan(label, start, len(out), path, skip_lines=skip))

        for label, text in foundation:
            append_part(label, text)
        if engine:
            if spans:
                out += "\n\n"
            pos = len(out)
            for index, (label, text) in enumerate(engine):
                if index:
                    out += "\n"
                    pos += 1
                start = pos
                out += text
                pos = len(out)
                path, skip = file_info(label)
                spans.append(LayerSpan(label, start, pos, path, skip_lines=skip))
        out += "\n"
        return cls(out, spans)

    def layer_at(self, line: int) -> LayerSpan | None:
        line = max(1, int(line))
        # offset of the first character of the 1-based line
        offset = 0
        for _ in range(line - 1):
            found = self.text.find("\n", offset)
            if found < 0:
                return None
            offset = found + 1
        for span in self.spans:
            if span.start <= offset <= span.end:
                return span
        return None

    def locate(self, line: int, column: int = 1) -> SourceLocation:
        span = self.layer_at(line)
        if span is None:
            return SourceLocation("", "", max(1, int(line)), max(1, int(column)))
        span_line = self.text.count("\n", 0, span.start) + 1
        local = max(1, int(line) - span_line + 1 - int(span.skip_lines))
        return SourceLocation(span.label, span.file, local, max(1, int(column)))

    def layers(self) -> list[tuple[str, int, int]]:
        """(label, start_line, end_line) for each fragment, 1-based inclusive."""
        result = []
        for span in self.spans:
            start = self.text.count("\n", 0, span.start) + 1
            end = self.text.count("\n", 0, max(span.start, span.end - 1)) + 1
            result.append((span.label, start, end))
        return result


def _files_for(job, style) -> dict[str, str]:
    files = {}
    if job.css.extra_css_file:
        files["CSS file"] = (str(Path(job.css.extra_css_file).expanduser()), 1)
    if job.css.extra_css.strip():
        files["Inline CSS"] = ("", 1)
    if style is not None and getattr(style, "path", None):
        files["Selected style"] = (str(style.path), 1)
    if getattr(job.content, "patterns", None):
        from .cssbuild.patterns import PATTERNS_DIR

        files["Patterns"] = str(PATTERNS_DIR / "patterns.json")
    return files


def source_map(job, style, geom) -> SourceMap:
    """Build the source map for the exact text assembled for (job, style, geom)."""
    from .cssbuild.assembly import stylesheet_parts

    foundation, engine = stylesheet_parts(job, style, geom)
    return SourceMap.from_parts(foundation, engine, files=_files_for(job, style))


def source_comment(file: str, line: int) -> str:
    return f"/* source: {file}:{int(line)} */"


def add_source_comments(text: str, smap: SourceMap | None = None) -> str:
    """Insert optional source comments at the start of each layer of *text*."""
    if smap is None:
        return text
    lines = text.splitlines(keepends=True)
    inserts: dict[int, str] = {}
    for span in smap.spans:
        start_line = smap.text.count("\n", 0, span.start) + 1
        if span.file:
            inserts.setdefault(start_line, source_comment(span.file, 1))
    out = []
    for number, line in enumerate(lines, start=1):
        if number in inserts:
            out.append(inserts[number] + "\n")
        out.append(line)
    return "".join(out)


def strip_source_comments(text: str) -> str:
    return "".join(line for line in text.splitlines(keepends=True)
                   if not SOURCE_COMMENT.fullmatch(line.strip()))


def external_css_status(path) -> dict:
    """Plain status for a watched external CSS file (basename, mtime, bytes, missing)."""
    if not path:
        return {"path": "", "basename": "", "mtime": "", "bytes": 0, "missing": True,
                "message": "No external CSS file configured."}
    p = Path(path).expanduser()
    if not p.is_file():
        return {"path": str(p), "basename": p.name, "mtime": "", "bytes": 0, "missing": True,
                "message": f"CSS file not found: {p}"}
    try:
        stat = p.stat()
    except OSError as error:
        return {"path": str(p), "basename": p.name, "mtime": "", "bytes": 0, "missing": True,
                "message": f"CSS file could not be read: {error}"}
    return {"path": str(p), "basename": p.name, "bytes": stat.st_size,
            "mtime": str(stat.st_mtime_ns), "missing": False, "message": ""}


def read_external(path) -> tuple[str, dict]:
    """Read an external CSS file; missing files return ('', status) with a plain message."""
    status = external_css_status(path)
    if status["missing"]:
        return "", status
    try:
        text = Path(status["path"]).read_text(encoding="utf-8")
    except OSError as error:
        status = dict(status, missing=True, message=f"CSS file could not be read: {error}")
        return "", status
    except UnicodeDecodeError as error:
        status = dict(status, missing=True, message=f"CSS file is not UTF-8 text: {error}")
        return "", status
    return text, status


def parse_external_errors(text: str, source: str = "") -> list[dict]:
    """Line/column-bearing parse errors for an external CSS file."""
    errors: list[dict] = []
    if not text.strip():
        return errors
    try:
        rules = tinycss2.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)
    except Exception as error:  # hostile input must still yield a plain diagnostic
        return [{"severity": "error", "code": "bad-declaration",
                 "message": f"CSS could not be parsed: {error}", "line": 1, "column": 1,
                 "source": source, "snippet": ""}]

    def walk(nodes):
        for node in nodes:
            if node.type == "error":
                line = getattr(node, "source_line", 1) or 1
                lines = text.splitlines()
                snippet = lines[line - 1].strip() if 0 < line <= len(lines) else ""
                errors.append({"severity": "error", "code": "bad-declaration",
                               "message": node.message or "Invalid CSS.", "line": line,
                               "column": getattr(node, "source_column", 1) or 1,
                               "source": source, "snippet": snippet})
                continue
            if node.type == "qualified-rule":
                for child in tinycss2.parse_declaration_list(node.content, skip_comments=True,
                                                             skip_whitespace=True):
                    if child.type == "error":
                        line = getattr(child, "source_line", 1) or 1
                        errors.append({"severity": "error", "code": "bad-declaration",
                                       "message": child.message or "Invalid declaration.",
                                       "line": line, "column": getattr(child, "source_column", 1) or 1,
                                       "source": source, "snippet": ""})
            elif node.type == "at-rule" and node.content is not None and node.lower_at_keyword in (
                    "media", "supports", "layer", "container"):
                walk(tinycss2.parse_rule_list(node.content, skip_comments=True, skip_whitespace=True))

    walk(rules)
    return errors


def mtime_label(status: dict) -> str:
    if status.get("missing") or not status.get("mtime"):
        return "missing"
    try:
        from datetime import datetime

        return datetime.fromtimestamp(int(status["mtime"]) / 1e9).strftime("%H:%M:%S")
    except (ValueError, OSError, OverflowError):
        return "unknown"


__all__ = ["LayerSpan", "SOURCE_COMMENT", "SourceLocation", "SourceMap", "add_source_comments",
           "external_css_status", "mtime_label", "parse_external_errors", "read_external",
           "source_comment", "source_map", "strip_source_comments"]
