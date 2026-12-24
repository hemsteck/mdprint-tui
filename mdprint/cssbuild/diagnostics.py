"""Structured CSS diagnostics for user stylesheets and style modules.

The Qt CSS inspector and CLI can share these findings instead of each re-parsing
raw CSS.  Braces are scanned with string/comment awareness so a brace in content
or a comment does not produce a false alarm; declarations and variable references
are inspected with tinycss2, which is already a runtime dependency.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path

import tinycss2 as css

_VAR_REF = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,|\))")


@dataclass(frozen=True)
class Diagnostic:
    severity: str          # "error" | "warning"
    code: str              # unbalanced-brace | bad-declaration | unknown-variable
    message: str
    line: int = 1
    column: int = 1
    source: str = ""
    snippet: str = ""

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "source": self.source,
            "snippet": self.snippet,
        }


def _line_col(text: str, offset: int) -> tuple[int, int]:
    before = text[:offset]
    line = before.count("\n") + 1
    last = before.rfind("\n")
    return line, offset - last


def _line_text(text: str, line: int) -> str:
    lines = text.splitlines()
    return lines[line - 1].strip() if 0 < line <= len(lines) else ""


def _brace_diagnostics(text: str, source: str) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    stack: list[int] = []
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < length else ""
        if ch == "/" and nxt == "*":
            end = text.find("*/", i + 2)
            i = length if end == -1 else end + 2
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            while i < length:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "{":
            stack.append(i)
        elif ch == "}":
            if not stack:
                line, col = _line_col(text, i)
                diagnostics.append(Diagnostic(
                    "error", "unbalanced-brace", "Unexpected closing '}'.",
                    line, col, source, _line_text(text, line)))
            else:
                stack.pop()
        i += 1
    for offset in stack:
        line, col = _line_col(text, offset)
        diagnostics.append(Diagnostic(
            "error", "unbalanced-brace", "Unclosed '{' block.",
            line, col, source, _line_text(text, line)))
    return diagnostics


def _walk_rules(rules, text: str, source: str, diagnostics: list[Diagnostic]) -> None:
    for rule in rules:
        if rule.type == "error":
            diagnostics.append(Diagnostic(
                "error", "bad-declaration", rule.message or "Invalid CSS.",
                getattr(rule, "source_line", 1), getattr(rule, "source_column", 1),
                source, _line_text(text, getattr(rule, "source_line", 1))))
            continue
        if rule.type == "qualified-rule":
            _check_declarations(rule.content, text, source, diagnostics)
        elif rule.type == "at-rule" and rule.content is not None and rule.lower_at_keyword in (
                "media", "supports", "layer", "container"):
            nested = css.parse_rule_list(rule.content, skip_comments=True, skip_whitespace=True)
            _walk_rules(nested, text, source, diagnostics)


def _check_declarations(content, text: str, source: str, diagnostics: list[Diagnostic]) -> None:
    for node in css.parse_declaration_list(content, skip_comments=True, skip_whitespace=True):
        if node.type == "error":
            diagnostics.append(Diagnostic(
                "error", "bad-declaration", node.message or "Invalid declaration.",
                getattr(node, "source_line", 1), getattr(node, "source_column", 1),
                source, _line_text(text, getattr(node, "source_line", 1))))
            continue
        if node.type != "declaration":
            continue
        if not css.serialize(node.value).strip():
            diagnostics.append(Diagnostic(
                "error", "bad-declaration", f"Declaration '{node.name}' has no value.",
                getattr(node, "source_line", 1), getattr(node, "source_column", 1),
                source, _line_text(text, getattr(node, "source_line", 1))))
            continue
        for token in node.value:
            if token.type == "error":
                diagnostics.append(Diagnostic(
                    "error", "bad-declaration", token.message or "Invalid declaration value.",
                    getattr(node, "source_line", 1), getattr(node, "source_column", 1),
                    source, _line_text(text, getattr(node, "source_line", 1))))
                break


def diagnose_css(text: str | None, *, known_vars=None, source: str = "") -> list[Diagnostic]:
    """Return structured diagnostics for *text*.

    ``known_vars`` is an optional collection of variable names that are defined by the
    base stylesheet, the selected style and the job.  When supplied, ``var()``
    references outside it are reported as ``unknown-variable`` warnings.
    """
    text = "" if text is None else str(text)
    if not text.strip():
        return []
    diagnostics = _brace_diagnostics(text, source)
    try:
        rules = css.parse_stylesheet(text, skip_comments=True, skip_whitespace=True)
        _walk_rules(rules, text, source, diagnostics)
    except Exception as exc:                        # keep diagnostics usable on hostile input
        diagnostics.append(Diagnostic(
            "error", "bad-declaration", f"CSS could not be parsed: {exc}",
            1, 1, source, _line_text(text, 1)))
    if known_vars is not None:
        known = set(known_vars)
        for match in _VAR_REF.finditer(text):
            name = match.group(1)
            if name in known:
                continue
            line, col = _line_col(text, match.start())
            diagnostics.append(Diagnostic(
                "warning", "unknown-variable", f"Unknown CSS variable {name}.",
                line, col, source, _line_text(text, line)))
    diagnostics.sort(key=lambda item: (item.line, item.column, item.code))
    return diagnostics


def diagnose_css_file(path: str | Path, *, known_vars=None) -> list[Diagnostic]:
    """Diagnose a UTF-8 CSS file; missing files yield one readable error diagnostic."""
    p = Path(path).expanduser()
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        return [Diagnostic("error", "bad-declaration", f"Could not read CSS file: {exc}",
                           1, 1, str(p))]
    return diagnose_css(text, known_vars=known_vars, source=str(p))


def diagnose_job(job, style, geom) -> list[Diagnostic]:
    """Diagnose every user/module CSS surface of a job against its effective variables.

    Findings carry a readable source label (``module:blocks``, ``css.extra_css`` or the
    CSS file path), so the CLI and Qt inspector can present the same list.
    """
    from .assembly import effective_vars

    known = set(effective_vars(job, style, geom))
    found: list[Diagnostic] = []
    for scope, text in (job.css.module_css or {}).items():
        found.extend(replace(item, source=f"module:{scope}")
                     for item in diagnose_css(text, known_vars=known))
    if job.css.extra_css_file:
        found.extend(diagnose_css_file(job.css.extra_css_file, known_vars=known))
    if str(job.css.extra_css or "").strip():
        found.extend(diagnose_css(job.css.extra_css, known_vars=known, source="css.extra_css"))
    return found
