"""Smart quotes conversion for prose."""
from __future__ import annotations

from .common import _APOSTROPHE, _PROTECTED, _STRUCTURAL_LINE, QUOTE_PAIRS, RenderStats, dialects


def _primary_subtag(lang: str) -> str:
    """`de-AT` / `de_AT` / `DE` → `de` — the part a language table is keyed on."""
    return str(lang or "").strip().lower().replace("_", "-").split("-")[0]


def _quote_opens(text: str, index: int) -> bool:
    """Is the quote at `index` an *opening* one?  By context, the way a typesetter reads it."""
    previous = text[index - 1] if index else ""
    return previous == "" or previous.isspace() or previous in "([{<\u201e\u201c\u201a\u2018\u00ab\u00bb"


def _convert_prose(text: str, pairs: dict) -> str:
    """Straight quotes and `--` in one run of ordinary text (never code or a link target)."""
    open_d, close_d = pairs["double"]
    open_s, close_s = pairs["single"]
    # an em dash from `---` first, or the `--` rule would eat its prefix
    text = text.replace("---", "\u2014").replace("--", "\u2013")
    out: list[str] = []
    for index, char in enumerate(text):
        if char == '"':
            out.append(open_d if _quote_opens(text, index) else close_d)
        elif char == "'":
            previous = text[index - 1] if index else ""
            following = text[index + 1] if index + 1 < len(text) else ""
            if previous.isalnum() and following.isalnum():
                out.append(_APOSTROPHE)              # geht’s, don’t — not a quotation
            else:
                out.append(open_s if _quote_opens(text, index) else close_s)
        else:
            out.append(char)
    return "".join(out)


def _convert_line(line: str, pairs: dict) -> str:
    """Convert a single source line, stepping over the spans `_PROTECTED` reaches."""
    if _STRUCTURAL_LINE.match(line) and "-" in line:
        return line                                  # a break/underline/delimiter row: syntax
    out: list[str] = []
    cursor = 0
    for match in _PROTECTED.finditer(line):
        out.append(_convert_prose(line[cursor:match.start()], pairs))
        out.append(match.group(0))                   # code span / link target: verbatim
        cursor = match.end()
    out.append(_convert_prose(line[cursor:], pairs))
    return "".join(out)


def smart_quote_body(body: str, lang: str, stats: RenderStats) -> str:
    """Replace straight quotes with the document language's typographic pair.

    The pass is the same shape as the dialect source passes — `dialects._transform_outside_fences`
    turns the body into the runs *between* code fences and hands each one to `transform`, so a
    fenced block is never reached; `_PROTECTED` does the same job inside a run, for code spans
    and link targets.  A language with no table is left as written and reported on
    `reference_warnings` (the list the unresolved-reference and bare-`Figure:` notes already use),
    because a silent no-op would look like a working setting that did nothing.
    """
    pairs = QUOTE_PAIRS.get(_primary_subtag(lang))
    if pairs is None:
        stats.reference_warnings.append(
            f"smart quotes: no typographic quote pairs for language '{lang or 'en'}' — "
            "quotes left as written")
        return body
    return dialects._transform_outside_fences(
        body, lambda chunk: "\n".join(_convert_line(line, pairs) for line in chunk.split("\n")))
