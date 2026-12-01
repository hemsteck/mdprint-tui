"""Structure lint: the things a *reader* will hit, found before the render does.

A finished PDF hides its defects well — a missing cross-reference prints a quiet ``?``, an
empty image alt text prints nothing at all, and a section with no text is just a heading at the
foot of a page.  This module reads the Markdown and reports those, each with a file and (where
the source allows it) a line number and a one-line reason.

Two classes of finding:

``error``  the reader hits it — a heading that skips a level, a duplicate heading, a dangling
           ``@fig:``/``@tbl:`` reference, a table with no caption where the document numbers its
           captions, an image with empty alt text, a footnote referenced but never defined, a
           section with no body text.  Any error makes ``mdprint lint`` exit non-zero.
``note``   unused but not wrong — an unreferenced but labelled caption, a footnote defined but
           never referenced.  Notes never change the exit code.

The cross-reference check does not re-derive what the renderer already knows: it runs the real
figure/caption pass and reads ``RenderStats.reference_warnings``, the same list the build prints.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from pathlib import Path

__all__ = ["Finding", "lint_text", "lint_file", "lint_files", "report_text", "has_errors"]

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"(`{3,}|~{3,})")
_CAPTION_LINE = re.compile(r"^\s*(Table|Figure)\s*:\s*\S")
_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")
_FOOTNOTE = re.compile(r"\[\^([^\]\s]+)\]")
_LABEL = re.compile(r"\{#(fig|tbl|figure|table):([A-Za-z0-9_:-]+)\}")
_REFERENCE = re.compile(r"@(fig|figure|tbl|table):([A-Za-z0-9_-]+)")
WS = re.compile(r"\s+")

#: label head → the canonical head `canonical_label` would produce (kept local: no render import)
_CANON = {"fig": "figure", "figure": "figure", "tbl": "table", "table": "table"}


@dataclass
class Finding:
    """One thing worth telling the author about."""

    file: str
    line: int
    severity: str            # "error" | "note"
    code: str
    message: str

    @property
    def location(self) -> str:
        return f"{self.file}:{self.line}" if self.line else self.file

    def as_dict(self) -> dict:
        return {"file": self.file, "line": self.line, "severity": self.severity,
                "code": self.code, "message": self.message}


def _collapse(text: str) -> str:
    return WS.sub(" ", text or "").strip()


def _code_mask(lines: list[str]) -> list[bool]:
    """True for every line that is inside (or is) a fenced code block — nothing there is markup."""
    mask = [False] * len(lines)
    fence_char = ""
    fence_len = 0
    for index, line in enumerate(lines):
        match = _FENCE.match(line.lstrip())
        if not fence_char:
            if match:
                fence_char = match.group(1)[0]
                fence_len = len(match.group(1))
                mask[index] = True
            continue
        mask[index] = True
        if match and match.group(1)[0] == fence_char and len(match.group(1)) >= fence_len:
            fence_char = ""
            fence_len = 0
    return mask


def _is_delimiter_row(line: str) -> bool:
    """`|---|:--:|` — the row that declares a table and its alignment (mirrors mdrender's)."""
    body = line.strip()
    if "|" not in body or not re.fullmatch(r"[\s|:\-+]+", body):
        return False
    return bool(re.search(r"-{2,}", body))


def _is_table_start(lines: list[str], index: int) -> bool:
    return index + 1 < len(lines) and "|" in lines[index] and _is_delimiter_row(lines[index + 1])


def _headings(lines: list[str], code: list[bool]) -> list[tuple[int, int, str]]:
    """(line_no, level, text) for every ATX heading, in document order."""
    out: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        if code[index]:
            continue
        match = _HEADING.match(line)
        if match:
            out.append((index + 1, len(match.group(1)), match.group(2).strip()))
    return out


def lint_text(source: str, name: str, *, caption_numbers: str = "off",
              footnotes: bool = True) -> list[Finding]:
    """Every source-level check for one document.  Pure: no renderer, no I/O."""
    lines = source.splitlines()
    code = _code_mask(lines)
    findings: list[Finding] = []

    # ---- headings: level jumps and duplicates ------------------------------------------
    headings = _headings(lines, code)
    seen: dict[str, int] = {}
    for position, (line_no, level, text) in enumerate(headings):
        key = _collapse(text).casefold()
        if key and key in seen:
            findings.append(Finding(name, line_no, "error", "duplicate-heading",
                                    f'duplicate heading "{text}" (first at line {seen[key]})'))
        elif key:
            seen[key] = line_no
        if position:
            previous = headings[position - 1][1]
            if level > previous + 1:
                findings.append(Finding(name, line_no, "error", "heading-jump",
                                        f"heading level jumps H{previous} \u2192 H{level} "
                                        f"(a reader loses the outline level)"))

    # ---- sections with no body text ----------------------------------------------------
    for position, (line_no, _level, text) in enumerate(headings):
        end = headings[position + 1][0] - 1 if position + 1 < len(headings) else len(lines)
        body = [lines[i] for i in range(line_no, end) if i < len(lines) and lines[i].strip()]
        if not body:
            shown = f' "{text}"' if text else ""
            findings.append(Finding(name, line_no, "error", "empty-section",
                                    f"section{shown} has no body text before the next heading"))

    # ---- a table with no caption where captions are numbered ---------------------------
    if str(caption_numbers or "off") != "off":
        for index in range(len(lines) - 1):
            if code[index] or not _is_table_start(lines, index):
                continue
            if index and _CAPTION_LINE.match(lines[index - 1]) and not code[index - 1]:
                continue
            findings.append(Finding(name, index + 1, "error", "table-uncaptioned",
                                    "table has no caption while caption numbers are on "
                                    "(add a \"Table: ...\" line above it)"))

    # ---- images with empty alt text ----------------------------------------------------
    for index, line in enumerate(lines):
        if code[index]:
            continue
        for match in _IMAGE.finditer(line):
            if not match.group(1).strip():
                src = match.group(2).strip() or "?"
                findings.append(Finding(name, index + 1, "error", "image-no-alt",
                                        f"image ({src}) has empty alt text \u2014 nothing tells a "
                                        f"reader (or the figure caption) what it shows"))

    # ---- footnotes: referenced but undefined, defined but unreferenced -----------------
    if footnotes:
        findings += _footnote_findings(lines, code, name)

    # ---- stylistic: a labelled caption nothing refers to (a note) -----------------------
    referenced = {f"{_CANON[a]}:{b}" for a, b in _REFERENCE.findall(source)}
    for index, line in enumerate(lines):
        if code[index]:
            continue
        for head, target in _LABEL.findall(line):
            if f"{_CANON[head]}:{target}" not in referenced:
                findings.append(Finding(name, index + 1, "note", "caption-unreferenced",
                                        f"caption label {{{head}:{target}}} is never referenced "
                                        f"\u2014 unused, not wrong"))

    findings.sort(key=lambda f: (f.line or 0, 0 if f.severity == "error" else 1))
    return findings


def _footnote_findings(lines: list[str], code: list[bool], name: str) -> list[Finding]:
    """A dangling reference is an error (it prints literally); an unused definition is a note."""
    references: dict[str, int] = {}
    definitions: dict[str, int] = {}
    for index, line in enumerate(lines):
        if code[index]:
            continue
        for match in _FOOTNOTE.finditer(line):
            label = match.group(1)
            after = line[match.end():].lstrip()
            if after.startswith(":"):
                definitions.setdefault(label, index + 1)
            else:
                references.setdefault(label, index + 1)
    findings: list[Finding] = []
    for label, line_no in references.items():
        if label not in definitions:
            findings.append(Finding(name, line_no, "error", "footnote-undefined",
                                    f"footnote [^{label}] is referenced but never defined "
                                    f"(the marker prints literally)"))
    for label, line_no in definitions.items():
        if label not in references:
            findings.append(Finding(name, line_no, "note", "footnote-unused",
                                    f"footnote [^{label}] is defined but never referenced "
                                    f"\u2014 unused, not wrong"))
    return findings


def reference_findings(source: str, name: str, job, style) -> list[Finding]:
    """The dangling-``@fig:``/``@tbl:`` check, reusing the renderer's own ``reference_warnings``.

    The renderer reports an unresolved reference on ``RenderStats.reference_warnings``; this runs
    that same pass (with caption numbering forced on so a reference to a *real* caption resolves,
    leaving only the genuinely missing ones) and turns each ``reference not found: @…`` into a
    finding.  No second reference resolver is written.
    """
    from . import cssbuild, geometry, mdrender

    probe = copy.deepcopy(job)
    if str(getattr(probe.content, "caption_numbers", "off") or "off") == "off":
        probe.content.caption_numbers = "document"     # only *missing* targets stay unresolved
    try:
        geom = geometry.resolve(probe, style)
        override = cssbuild.override_vars(probe, style, geom)
        code_pt = float(str(override["--mdp-code-size"]).removesuffix("pt") or 3.5)
        _markup, _body, stats = mdrender.build_html(source, geom, style, probe, code_pt)
    except Exception:                       # a document that cannot be typeset: the build reports it
        return []
    findings: list[Finding] = []
    for warning in stats.get("reference_warnings") or []:
        text = str(warning)
        if not text.startswith("reference not found: @"):
            continue
        target = text[len("reference not found: @"):]
        line = _reference_line(source, target)
        findings.append(Finding(name, line, "error", "dangling-reference",
                                f"@{target} is referenced but no caption defines it "
                                f"(the reference prints ?)"))
    return findings


def _reference_line(source: str, target: str) -> int:
    """The 1-based line the reference (in either spelling) appears on, else 0."""
    head, _, tail = str(target).partition(":")
    heads = [h for h, canon in _CANON.items() if canon == _CANON.get(head, head)] or [head]
    pattern = re.compile(r"@(" + "|".join(re.escape(h) for h in heads) + r"):" + re.escape(tail))
    for index, line in enumerate(source.splitlines()):
        if pattern.search(line):
            return index + 1
    return 0


def lint_file(path: str | Path, *, job=None, style=None) -> list[Finding]:
    """Lint one Markdown file.  A file that cannot be read is itself an error finding."""
    target = Path(path).expanduser()
    name = str(target)
    if not target.is_file():
        return [Finding(name, 0, "error", "unreadable", "file not found")]
    try:
        source = target.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return [Finding(name, 0, "error", "unreadable", f"cannot read file ({exc})")]
    caption_numbers = "off"
    footnotes = True
    if job is not None:
        caption_numbers = str(getattr(job.content, "caption_numbers", "off") or "off")
        footnotes = bool(getattr(job.content, "footnotes", True))
    findings = lint_text(source, name, caption_numbers=caption_numbers, footnotes=footnotes)
    if job is not None and style is not None:
        findings += reference_findings(source, name, job, style)
        findings.sort(key=lambda f: (f.line or 0, 0 if f.severity == "error" else 1))
    return findings


def lint_files(paths, *, job=None, style=None) -> list[Finding]:
    """Lint every path, in the order given, keeping each file's findings together."""
    out: list[Finding] = []
    for path in paths:
        out += lint_file(path, job=job, style=style)
    return out


def has_errors(findings) -> bool:
    return any(f.severity == "error" for f in findings)


def report_text(findings, paths=None) -> str:
    """A compact report: one block per file, then the counts."""
    findings = list(findings)
    order: list[str] = []
    for path in (paths or []):
        key = str(Path(path).expanduser())
        if key not in order:
            order.append(key)
    for finding in findings:
        if finding.file not in order:
            order.append(finding.file)

    lines: list[str] = []
    for name in order:
        rows = [f for f in findings if f.file == name]
        if not rows:
            continue
        lines.append(name)
        for finding in rows:
            where = f"line {finding.line}" if finding.line else "     "
            lines.append(f"  {where:<9} {finding.severity:<5} {finding.message}")
        lines.append("")
    errors = sum(1 for f in findings if f.severity == "error")
    notes = sum(1 for f in findings if f.severity == "note")
    files = len({f.file for f in findings})
    if not findings:
        return "no findings \u2014 clean"
    lines.append(f"{errors} error(s), {notes} note(s) across {files} file(s)")
    return "\n".join(lines)
