"""A source-located report of Markdown features, configured statuses and fallbacks."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import dialects
from .spec import Job

PARSED = "parsed"
PRESERVED = "preserved"
REPORTED = "reported"
HIDDEN = "hidden"
UNRESOLVED = "unresolved"
UNSUPPORTED = "unsupported"

STATUSES = (PARSED, PRESERVED, REPORTED, HIDDEN, UNRESOLVED, UNSUPPORTED)

_INLINE_PATTERNS = {
    "Table": re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$"),
    "Task item": re.compile(r"^\s*[-*+]\s*\[[ xX\-?/]\]"),
    "Alert / callout": re.compile(r"^\s*>\s*\[![A-Za-z]"),
    "Heading": re.compile(r"^#{1,6}\s+\S"),
    "Wikilink": re.compile(r"(?<!!)\[\[[^\]]+\]\]"),
    "Embed": re.compile(r"!\[\[([^\]]+)\]\]"),
    "Highlight": re.compile(r"==(?=\S).+?(?<=\S)=="),
    "Tag": re.compile(r"(?:^|\s)#[A-Za-z][\w/-]+"),
    "Footnote": re.compile(r"\[\^[^\]]+\]"),
    "Raw HTML": re.compile(r"</?[A-Za-z][^>]*>"),
    "Inline math": re.compile(r"(?<!\$)\$(?!\$)[^$\n]+\$(?!\$)"),
    "Display math": re.compile(r"^\s*\$\$"),
}


@dataclass(frozen=True)
class FeatureRow:
    feature: str
    status: str
    count: int
    lines: tuple[int, ...]
    note: str = ""

    def as_dict(self) -> dict:
        return {"feature": self.feature, "status": self.status, "count": self.count,
                "lines": list(self.lines), "note": self.note}

    def line_text(self, limit: int = 8) -> str:
        shown = ", ".join(str(number) for number in self.lines[:limit])
        if len(self.lines) > limit:
            shown += f", … (+{len(self.lines) - limit})"
        return shown


def _scan_lines(source: str):
    """Split into outside-fence lines and fenced blocks (info text + body)."""
    outside: list[tuple[int, str]] = []
    fences: list[tuple[int, str, str]] = []
    fence_marker = None
    fence_line = 0
    fence_info = ""
    fence_body: list[str] = []
    for number, line in enumerate(source.splitlines(), start=1):
        match = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if match:
            marker = match.group(1)[0]
            if fence_marker is None:
                fence_marker, fence_line, fence_info = marker * len(match.group(1)), number, match.group(2).strip()
                fence_body = []
            elif marker * len(match.group(1)) >= fence_marker:
                fences.append((fence_line, fence_info, "\n".join(fence_body)))
                fence_marker = None
            continue
        if fence_marker is not None:
            fence_body.append(line)
        else:
            outside.append((number, line))
    if fence_marker is not None:
        fences.append((fence_line, fence_info, "\n".join(fence_body)))
    return outside, fences


def _first(value: str) -> str:
    return value.strip().split("|", 1)[0].split("#", 1)[0].strip()


def scan(source: str, job: Job | None = None, *, base_dir: Path | None = None) -> list[FeatureRow]:
    """Inventory constructs present in ``source`` with their configured print status."""
    job = job or Job()
    c = job.content
    flavors = dialects.plan(getattr(c, "markdown_flavor", "auto"), source)
    obsidian, gfm = flavors["obsidian"], flavors["gfm"]
    outside, fences = _scan_lines(source)
    rows: list[FeatureRow] = []

    def collect(name: str, status: str, note: str = ""):
        pattern = _INLINE_PATTERNS[name]
        if name in {"Inline math", "Display math"}:
            lines = [number for number, line in outside if pattern.search(line)]
        elif name == "Embed":
            matches = [(number, match) for number, line in outside
                       for match in pattern.finditer(line)]
            lines = [number for number, _match in matches]
        else:
            lines = [number for number, line in outside if pattern.search(line)]
        if lines:
            rows.append(FeatureRow(name, status, len(lines), tuple(lines), note))

    collect("Heading", PARSED, "section headings and PDF outline")
    collect("Table", PARSED if c.markdown_tables else PRESERVED,
            "pipe tables parsed" if c.markdown_tables else "tables disabled: source kept as text")
    task_status = PARSED if (gfm or obsidian) and c.markdown_tasks else PRESERVED
    collect("Task item", task_status,
            f"checkbox style: {getattr(c, 'task_style', 'box')}; print policy: "
            f"{getattr(c, 'task_visibility', 'all')}" if task_status == PARSED else
            "dialect or task setting does not process task markers")
    alert_status = PARSED if (gfm or obsidian) and c.markdown_alerts else PRESERVED
    collect("Alert / callout", alert_status,
            "callout title styled" if alert_status == PARSED else "dialect or alert setting keeps the marker")
    wiki_status = PARSED if obsidian and c.markdown_wikilinks else PRESERVED
    collect("Wikilink", wiki_status,
            "Obsidian wikilink formatted" if wiki_status == PARSED else "kept as literal text")

    embed_matches = []
    for number, line in outside:
        embed_matches.extend((number, match) for match in _INLINE_PATTERNS["Embed"].finditer(line))
    if embed_matches:
        if not (obsidian and getattr(c, "markdown_embeds", True)):
            rows.append(FeatureRow("Embed", PRESERVED, len(embed_matches),
                                   tuple(number for number, _match in embed_matches),
                                   "embeds disabled or not an Obsidian document"))
        else:
            unresolved = []
            for number, match in embed_matches:
                target = _first(match.group(1))
                if base_dir is not None and target:
                    found = dialects._find(target, base=Path(base_dir), vault=None)
                    if found is None:
                        unresolved.append(number)
            if unresolved:
                missing_targets = sorted({
                    _first(match.group(1)) for number, match in embed_matches
                    if number in unresolved})[:6]
                rows.append(FeatureRow(
                    "Unresolved embed", UNRESOLVED, len(unresolved), tuple(unresolved),
                    "target not found beside the source: " + ", ".join(missing_targets)))
            resolved = len(embed_matches) - len(unresolved)
            if resolved:
                rows.append(FeatureRow("Embed", PARSED, resolved,
                                       tuple(number for number, _match in embed_matches
                                             if number not in unresolved),
                                       "note/image/PDF/attachment embed resolved"))

    if obsidian:
        collect("Highlight", PARSED if getattr(c, "markdown_highlights", True) else PRESERVED,
                "Obsidian highlight")
        collect("Tag", PARSED, "Obsidian tag")
    comment_count = len(re.findall(r"%%", source)) // 2
    comment_lines = [number for number, line in outside if "%%" in line]
    if comment_count or comment_lines:
        hidden = obsidian and c.markdown_comments
        rows.append(FeatureRow("Comment", HIDDEN if hidden else PRESERVED,
                               max(comment_count, len(comment_lines)),
                               tuple(comment_lines),
                               "hidden from print" if hidden else "kept as literal text"))
    collect("Footnote", PARSED if c.footnotes else PRESERVED,
            "endnote" if c.footnotes else "footnotes disabled: literal marker")

    math_lines = sorted({*([number for number, line in outside
                            if _INLINE_PATTERNS["Display math"].search(line)]),
                         *([number for number, line in outside
                            if _INLINE_PATTERNS["Inline math"].search(line)])})
    if math_lines:
        mode = str(getattr(c, "markdown_math", "source"))
        status = {"mathml": PARSED, "report": REPORTED, "hide": HIDDEN,
                  "source": PRESERVED}.get(mode, PRESERVED)
        rows.append(FeatureRow("Math", status, len(math_lines), tuple(math_lines),
                               f"Math handling: {mode}"))

    mermaid_lines = [line for line, info, _body in fences if info.lower().startswith("mermaid")]
    if mermaid_lines:
        mode = str(getattr(c, "markdown_mermaid", "source"))
        status = {"image": PARSED, "report": REPORTED, "hide": HIDDEN,
                  "source": PRESERVED}.get(mode, PRESERVED)
        rows.append(FeatureRow("Mermaid diagram", status, len(mermaid_lines), tuple(mermaid_lines),
                               f"Mermaid handling: {mode}"))

    code_fences = [line for line, info, _body in fences
                   if not info.lower().startswith("mermaid") and info.lower() != "pagebreak"]
    if code_fences:
        art = [line for line, info, _body in fences
               if info and info.split()[0].lower() in {"ascii", "asciiart", "ascii-art"}]
        rows.append(FeatureRow("Code fence", PARSED, len(code_fences), tuple(code_fences),
                               f"{len(art)} ASCII-art fence(s)" if art else "highlighted code block"))

    from .emoji import SHORTCODES
    emoji_lines = [number for number, line in outside
                   if any(name.lower() in SHORTCODES for name in
                          re.findall(r":([a-z0-9_+\-]+):", line, re.I))]
    if emoji_lines:
        active = (gfm or obsidian) and getattr(c, "markdown_emoji", True)
        rows.append(FeatureRow("Emoji shortcode", PARSED if active else PRESERVED,
                               len(emoji_lines), tuple(emoji_lines),
                               "Unicode glyph" if active else "literal shortcode"))

    html_lines = [number for number, line in outside if _INLINE_PATTERNS["Raw HTML"].search(line)]
    if html_lines:
        rows.append(FeatureRow("Raw HTML", PRESERVED, len(html_lines), tuple(html_lines),
                               "HTML rendering is disabled; markup prints as visible text"))

    return sorted(rows, key=lambda row: (min(row.lines) if row.lines else 10**9, row.feature))


def report_text(source: str, job: Job | None = None, *, path: str = "",
                base_dir: Path | None = None) -> str:
    job = job or Job()
    rows = scan(source, job, base_dir=base_dir)
    flavors = dialects.plan(getattr(job.content, "markdown_flavor", "auto"), source)
    lines = [f"mdprint Markdown feature report{(' · ' + Path(path).name) if path else ''}",
             f"Dialect: {flavors['dialect']} (detected: {flavors['detected']}) · "
             f"{len(source.splitlines())} source line(s) · {len(rows)} feature(s)"]
    if not rows:
        lines.append("No configured Markdown features were detected in this source.")
        return "\n".join(lines)
    for row in rows:
        lines.append(f"\n{row.feature} · {row.status} · {row.count} occurrence(s)")
        lines.append(f"  lines: {row.line_text()}")
        if row.note:
            lines.append(f"  {row.note}")
    return "\n".join(lines)
