"""GitHub- and Obsidian-flavoured Markdown, as far as an imposed page can carry it.

Three layers, each where it is safe:

* a **source pass** for the constructs that are whole-line or stateful — `%%comments%%`
  and `![[embeds]]` — fence-aware, so nothing inside a code block is touched;
* **inline rules** registered with the parser for what appears mid-sentence — `==highlight==`,
  `#tag`, `[[wikilink]]`, `^blockref` — which is what keeps them out of code spans and
  escapes for free, because the parser has already separated those;
* a **markup pass** for the callouts/alerts, which are a blockquote whose first line says
  `[!note]` — GitHub's spelling, which Obsidian borrowed and extended.

What is deliberately *not* here: `$math$` and ```mermaid fences cannot be typeset by a
browser print path, so they stay code blocks and the job reports them as unrendered.
"""
from __future__ import annotations

import re
from pathlib import Path

#: GitHub's five alerts; Obsidian borrowed the syntax and added its own names.
GFM_ALERTS = ("note", "tip", "important", "warning", "caution")

#: Callout name → style.  GitHub's names map to themselves; Obsidian's longer list folds
#: onto the same handful of looks, and anything else gets the neutral look rather than a
#: colour, so an invented `> [!banana]` still prints as a callout with its text intact.
CALLOUT_STYLES = {
    "note": "note", "info": "note", "todo": "note",
    "tip": "tip", "hint": "tip", "success": "tip", "check": "tip", "done": "tip",
    "important": "important", "abstract": "important", "summary": "important",
    "tldr": "important",
    "question": "question", "help": "question", "faq": "question",
    "warning": "warning", "attention": "warning",
    "caution": "caution", "danger": "caution", "error": "caution", "failure": "caution",
    "fail": "caution", "missing": "caution", "bug": "caution",
    "example": "example", "quote": "quote", "cite": "quote",
}

#: The looks the stylesheet actually defines (a callout style with no rule falls back).
CALLOUT_LOOKS = ("note", "tip", "important", "question", "warning", "caution",
                 "example", "quote")

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".pdf", ".avif")
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus")
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v")
EMBED_MAX_DEPTH = 3

_FENCE = re.compile(r"^\s*(```+|~~~+)")
_EMBED = re.compile(r"!\[\[([^\]|#]*)(?:#([^\]|]*))?(?:\|([^\]]*))?\]\]")
_CALLOUT_HEAD = re.compile(r"^\s*\[!([A-Za-z][\w-]*)\]([-+]?)\s*(.*)$")


def detect_flavors(text: str) -> set[str]:
    """Which dialect the source is written in, from the constructs only it uses.

    Obsidian is GitHub-flavoured Markdown plus its own extensions, so finding an Obsidian
    marker means both; seeing only `> [!note]`, a task list or a strike-through means
    GitHub's dialect; a plain document stays CommonMark.
    """
    flavors: set[str] = set()
    body = _outside_fences(text)
    if re.search(r"\[\[|%%|==[^=\s].*?==", body):
        flavors.add("obsidian")
    from .emoji import SHORTCODES

    inline_free = re.sub(r"`[^`]*`", "", body)
    shortcode = any(name.lower() in SHORTCODES for name in
                    re.findall(r":([a-z0-9_+\-]+):", inline_free, re.I))
    if "obsidian" in flavors or re.search(r"^\s*>\s*\[!", body, re.M) \
            or re.search(r"^\s*[-*+]\s*\[[ xX]\]", body, re.M) or "~~" in body or shortcode:
        flavors.add("gfm")
    return flavors


def plan(flavor: str, text: str) -> dict:
    """Resolve the `markdown_flavor` setting against the source.

    `auto` follows what the document actually uses; an explicit name forces that dialect
    (and `commonmark` forces *both* off, which is how you find out whether a construct came
    from the document or from the engine).
    """
    if flavor == "auto":
        detected = detect_flavors(text)
        name = "obsidian" if "obsidian" in detected else ("gfm" if "gfm" in detected
                                                         else "commonmark")
    else:
        name = flavor if flavor in ("commonmark", "gfm", "obsidian", "both") else "auto"
        detected = detect_flavors(text)
    return {
        "dialect": name,
        "detected": "obsidian" if "obsidian" in detected else
                    ("gfm" if "gfm" in detected else "commonmark"),
        "gfm": name in ("gfm", "obsidian", "both"),
        "obsidian": name in ("obsidian", "both"),
    }


def _outside_fences(text: str) -> str:
    """The text with fenced code replaced by blank lines, so line numbers survive."""
    out, fence = [], None
    for line in text.split("\n"):
        match = _FENCE.match(line)
        if fence is None and match:
            fence = match.group(1)[0]
            out.append("")
            continue
        if fence is not None:
            if match and match.group(1)[0] == fence:
                fence = None
            out.append("")
            continue
        out.append(line)
    return "\n".join(out)


def strip_comments(text: str, stats=None) -> str:
    """Remove `%%comments%%`, inline or spanning lines, but never inside a code fence.

    An unclosed `%%` swallows the rest of the document, which is what Obsidian does with
    it and is the more useful reading of a half-written comment.
    """
    out: list[str] = []
    fence: str | None = None
    inside = False
    removed = 0
    for line in text.split("\n"):
        match = _FENCE.match(line)
        if match:
            marker = match.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            out.append(line)
            continue
        if fence is not None:
            out.append(line)
            continue
        kept: list[str] = []
        cursor = 0
        while cursor < len(line):
            marker = line.find("%%", cursor)
            if marker < 0:
                break
            if inside:
                removed += 1
            else:
                kept.append(line[cursor:marker])
            inside = not inside
            cursor = marker + 2
        if not inside:
            kept.append(line[cursor:])
        out.append("".join(kept))
    if stats is not None:
        stats.comments += removed
    return "\n".join(out)


def convert_checkboxes(text: str) -> str:
    """Obsidian's extra checkbox states ride along; the task renderer draws them."""
    return re.sub(r"^(\s*[-*+]\s*)\[([ xX\-?/])\]", r"\1[\2]", text, flags=re.M)


def convert_inline_notes(text: str) -> str:
    """`^[note]` → `^^[note]` so the sidenote rule claims it as a margin note.

    Inline code spans, fenced code and an already-doubled marker are left untouched.
    """

    def transform(chunk: str) -> str:
        out: list[str] = []
        index = 0
        fence = ""
        size = len(chunk)
        while index < size:
            if chunk[index] == "`":
                run = 1
                while index + run < size and chunk[index + run] == "`":
                    run += 1
                ticks = "`" * run
                out.append(ticks)
                index += run
                if not fence:
                    fence = ticks
                elif fence == ticks:
                    fence = ""
                continue
            if (not fence and chunk.startswith("^[", index) and index + 1 < size
                    and (index == 0 or chunk[index - 1] != "^")):
                if index != 0 and chunk[index - 1] == "\\":
                    out.append(chunk[index])
                    index += 1
                    continue
                out.append("^^[")
                index += 2
                continue
            out.append(chunk[index])
            index += 1
        return "".join(out)

    return _transform_outside_fences(text, transform)


def _transform_outside_fences(text: str, transform) -> str:
    """Apply `transform` to the parts of the text that are *not* inside a code fence.

    This is the difference between a feature and a bug: `![[x]]` inside a fenced block is
    text a reader is meant to see, and a substitution that walks the whole document will
    rewrite it.  Fence lines are emitted untouched, the runs between them are transformed.
    """
    out: list[str] = []
    buffer: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        match = _FENCE.match(line)
        if match:
            marker = match.group(1)[0]
            if fence is None:
                if buffer:
                    out.append(transform("\n".join(buffer)))
                    buffer = []
                fence = marker
            elif fence == marker:
                fence = None
            out.append(line)
            continue
        if fence is not None:
            out.append(line)
        else:
            buffer.append(line)
    if buffer:
        out.append(transform("\n".join(buffer)))
    return "\n".join(out)


def resolve_embeds(text: str, *, base: Path, vault: Path | None, stats,
                   depth: int = 0, seen: set[str] | None = None,
                   attachments="link", media="link", comments=True) -> str:
    """`![[note]]`, `![[note#section]]`, `![[image.png|alt]]` → Markdown the engine knows.

    An image becomes a normal `![alt](path)`, so it goes through the same figure/caption
    path as every other image.  A note is read and inlined — with a depth limit and a
    seen-set, because a vault is a graph and two notes that embed each other would
    otherwise not terminate.  Anything that cannot be found becomes visible text and a
    warning, never silence.
    """
    if depth > EMBED_MAX_DEPTH:
        return text
    seen = seen if seen is not None else set()

    def repl(match: re.Match) -> str:
        target = (match.group(1) or "").strip()
        section = (match.group(2) or "").strip()
        alias = (match.group(3) or "").strip()
        if not target and not section:
            return match.group(0)
        found = _find(target, base=base, vault=vault)
        if found is None:
            stats.embed_warnings.append(f"embed not found: {target or section}")
            return f"[embed: {target or section}]"
        if found.suffix.lower() == ".pdf":
            label = alias or found.stem
            selector = ""
            if section:
                heading = section.strip()
                if heading.lower().startswith("page="):
                    selector = "#" + heading
                elif heading.isdigit():
                    selector = f"#page={heading}"
            stats.embeds += 1
            return f"![{label}](<{_relative(found)}{selector}>)"
        if found.suffix.lower() in IMAGE_EXT:
            # a plain Markdown image: the figure pass gives it the caption and the scaling
            label = alias or found.stem
            stats.embeds += 1
            return f"![{label}]({_relative(found)})"
        if found.suffix.lower() not in {".md", ".markdown", ".txt"}:
            if attachments == "hide" or media == "hide":
                return ""
            if attachments == "source":
                return match.group(0)
            stats.embeds += 1
            label = (alias or found.name).replace("[", r"\[").replace("]", r"\]")
            suffix = found.suffix.lower()
            kind = ("Audio" if suffix in AUDIO_EXT else "Video" if suffix in VIDEO_EXT
                    else "PDF" if suffix == ".pdf" else "File")
            if media == "card":
                try:
                    size = found.stat().st_size
                    size_text = f"{size / 1048576:.1f} MB" if size >= 1048576 else f"{size / 1024:.0f} KB"
                except OSError:
                    size_text = ""
                detail = f" · {size_text}" if size_text else ""
                return ("\n\n:::media\n"
                        f"**{kind}** · [{label}](<{_relative(found)}>){detail}\n"
                        ":::\n\n")
            return f"[{label}](<{_relative(found)}>)"
        key = str(found)
        if key in seen:
            stats.embed_warnings.append(f"embed cycle stopped at {found.name}")
            return f"[embed: {target}]"
        try:
            from .typesetting import file_stamp

            stats.embed_stamps.setdefault(key, file_stamp(found))
            inner = found.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            stats.embed_warnings.append(f"embed unreadable: {found.name} ({exc})")
            return f"[embed: {target}]"
        inner = _front_matter_body(inner)
        if section.startswith("^"):
            block_body = _block_of(inner, section)
            if block_body is None:
                stats.embed_warnings.append(f"block not found: {target}#{section}")
                return f"[embed: {target}#{section}]"
            inner = block_body
        elif section:
            section_body = _section_of(inner, section)
            if section_body is None:
                stats.embed_warnings.append(f"section not found: {target}#{section}")
                return f"[embed: {target}#{section}]"
            inner = section_body
        if comments:
            inner = strip_comments(inner, stats)
        # counted only once it really resolved: a found file whose section is missing is a
        # warning, not an embed, and counting it would make the number mean nothing
        stats.embeds += 1
        return resolve_embeds(inner, base=found.parent, vault=vault, stats=stats,
                              depth=depth + 1, seen=seen | {key}, attachments=attachments, media=media,
                              comments=comments)

    return _transform_outside_fences(text, lambda chunk: _EMBED.sub(repl, chunk))


def render_callouts(markup: str, stats) -> str:
    """`<blockquote>` whose first line is `[!note]` → a styled callout div.

    Scanned with a depth counter rather than a regex, because callouts nest (a `> [!tip]`
    inside a `> [!note]`), and a non-greedy regex would close the outer one at the inner
    one's `</blockquote>`.  Applied repeatedly until nothing changes, so a callout that
    only becomes visible once its parent is styled is styled too; an already-styled callout
    is a `<blockquote class=…>`, which the scan does not match, so nothing is counted twice.
    """
    for _ in range(5):
        styled = _render_callouts_once(markup, stats)
        if styled == markup:
            break
        markup = styled
    return markup


def _render_callouts_once(markup: str, stats) -> str:
    out, index = [], 0
    while True:
        start = markup.find("<blockquote>", index)
        if start < 0:
            out.append(markup[index:])
            break
        end = _matching_blockquote(markup, start)
        if end < 0:
            out.append(markup[index:])
            break
        inner = markup[start + len("<blockquote>"):end]
        head = _callout_head(inner)
        if head is None:
            out.append(markup[index:end + len("</blockquote>")])
        else:
            kind, body = head
            stats.callouts += 1
            stats.callout_kinds[kind] = stats.callout_kinds.get(kind, 0) + 1
            out.append(markup[index:start])
            out.append(f'<blockquote class="mdp-callout mdp-callout-{kind}">\n'
                       f"{body}</blockquote>")
        index = end + len("</blockquote>")
    return "".join(out)


def _matching_blockquote(markup: str, start: int) -> int:
    """Index of the `</blockquote>` that closes the one opening at `start`, or -1."""
    depth, cursor = 0, start
    while True:
        open_at = markup.find("<blockquote", cursor)
        close_at = markup.find("</blockquote>", cursor)
        if close_at < 0:
            return -1
        if 0 <= open_at < close_at:
            depth += 1
            cursor = open_at + len("<blockquote")
            continue
        depth -= 1
        if depth <= 0:
            return close_at
        cursor = close_at + len("</blockquote>")


def _callout_head(inner: str) -> tuple[str, str] | None:
    """(style, body markup) if this blockquote starts with `[!name]`.

    The marker and any title share the blockquote's *first paragraph* — a soft break in the
    source is a newline in the markup, not a new element — so that paragraph has to be split
    by hand: the title becomes its own block, whatever followed the marker becomes the body,
    and everything after the first paragraph is left alone.  (Getting this wrong is how the
    body of a title-less `> [!note]` ends up looking like a heading.)
    """
    match = re.match(r"\s*<p>\s*\[!([A-Za-z][\w-]*)\]([-+]?)[ \t]*([^\n<]*)", inner)
    if not match:
        return None
    name = match.group(1).lower()
    kind = CALLOUT_STYLES.get(name, "neutral")
    if kind not in CALLOUT_LOOKS:
        kind = "neutral"
    title = match.group(3).strip()
    rest = inner[match.end():]
    closing = rest.find("</p>")
    if closing < 0:
        return kind, (f'<p class="mdp-callout-title">{title}</p>' if title else "") + rest
    body = rest[:closing].strip().lstrip("\n").strip()
    tail = rest[closing + len("</p>"):].lstrip("\n")
    parts = []
    if title:
        parts.append(f'<p class="mdp-callout-title">{title}</p>\n')
    if body:
        parts.append(f"<p>{body}</p>\n")
    parts.append(tail)
    return kind, "".join(parts)


def inline_plugin(parser, *, stats, wikilinks=True) -> None:
    """`==highlight==`, `#tag`, `[[wikilink]]`, `^blockref` as real parser tokens.

    Tokens, not text surgery: the parser has already taken code spans and escapes out of
    the way, so a `==` inside backticks stays literal.  Each token gets a render rule, so
    the emitted HTML never depends on the `html` option (which stays off on purpose).
    """
    def make_html_rule(name: str, pattern: re.Pattern, render, *, name_group=None):
        rule_name = f"mdp_{name}"

        def rule(state, silent: bool):
            match = pattern.match(state.src, state.pos)
            if not match or match.end() == state.pos:
                return False
            if not silent:
                token = state.push(rule_name, "", 0)
                token.content = match.group(0)
                token.meta = {key: value for key, value in match.groupdict().items()
                              if value is not None}
            state.pos = match.end()
            return True

        def render_rule(self, tokens, idx, _options, _env):
            return render(tokens[idx].content, tokens[idx].meta or {})

        parser.inline.ruler.before("link", rule_name, rule)
        parser.add_render_rule(rule_name, render_rule)

    def highlight(text: str, _meta: dict) -> str:
        stats.highlights += 1
        return f'<mark class="mdp-highlight">{_esc(text[2:-2])}</mark>'

    def tag(text: str, _meta: dict) -> str:
        stats.tags += 1
        return f'<span class="mdp-tag">{_esc(text)}</span>'

    def wikilink(text: str, meta: dict) -> str:
        if not wikilinks:
            return _esc(text)
        stats.wikilinks += 1
        label = meta.get("alias") or meta.get("target") or ""
        if meta.get("section"):
            label = label or meta["section"]
        stats.wikilink_targets.append(meta.get("target") or meta.get("section") or "")
        return f'<span class="mdp-wikilink">{_esc(label.strip())}</span>'

    def blockref(_text: str, _meta: dict) -> str:
        stats.blockrefs += 1
        return ""          # a block id is scaffolding, not prose

    make_html_rule("highlight", re.compile(r"==(?=\S)(.+?)(?<=\S)=="), highlight)
    make_html_rule("tag", re.compile(r"(?<![\w#])#([A-Za-z][\w/-]*)"), tag)
    make_html_rule("wikilink",
                   re.compile(r"\[\[(?P<target>[^\]|#]*)(?:#(?P<section>[^\]|]+))?"
                              r"(?:\|(?P<alias>[^\]]+))?\]\]"), wikilink)
    make_html_rule("blockref", re.compile(r"\^([\w-]+)\s*"), blockref)


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _find(target: str, *, base: Path, vault: Path | None) -> Path | None:
    """Locate an embedded note or attachment: beside the source, then in the vault."""
    if not target:
        return None
    name = Path(target).name
    candidates = [Path(target)]
    if not Path(target).suffix:
        candidates.append(Path(target + ".md"))
    for root in (base, vault):
        if root is None:
            continue
        for candidate in candidates:
            for path in (root / candidate, root / name,
                         root / "attachments" / name):
                try:
                    if path.is_file():
                        return path.resolve()
                except OSError:
                    continue
    return None


def _relative(path: Path) -> str:
    """A path the renderer can open: absolute keeps working whatever the CWD is."""
    return path.as_posix()


def _front_matter_body(text: str) -> str:
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    return text[end + 4:].lstrip("\n") if end > 0 else text


def _block_of(text: str, block_id: str) -> str | None:
    """The paragraph/list item carrying an Obsidian ``^block-id`` marker."""
    wanted = block_id.strip().lstrip("^").strip().lower()
    if not wanted:
        return None
    lines = text.split("\n")
    marker = re.compile(r"\s*\^" + re.escape(wanted) + r"\s*$", re.IGNORECASE)
    for index, line in enumerate(lines):
        match = marker.search(line)
        if not match:
            continue
        if line[:match.start()].strip():
            end = index
            start = end
            while (start > 0 and lines[start - 1].strip()
                   and not re.match(r"^#{1,6}\s", lines[start - 1])):
                start -= 1
            block = lines[start:end + 1]
            block[-1] = marker.sub("", block[-1]).rstrip()
            return "\n".join(block).strip()
        end = index - 1
        while end >= 0 and not lines[end].strip():
            end -= 1
        if end < 0:
            return ""
        start = end
        while (start > 0 and lines[start - 1].strip()
               and not re.match(r"^#{1,6}\s", lines[start - 1])):
            start -= 1
        return "\n".join(lines[start:end + 1]).strip()
    return None


def _heading_range(text: str, first: str, last: str) -> str | None:
    """Lines from heading ``first`` through the section of heading ``last``."""
    wanted_start, wanted_end = first.strip().lower(), last.strip().lower()
    lines = text.split("\n")
    start_index = end_index = end_level = None
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if not match:
            continue
        title = match.group(2).strip().lower()
        level = len(match.group(1))
        if start_index is None:
            if title == wanted_start:
                start_index = index
            continue
        if end_index is None:
            if title == wanted_end:
                end_index, end_level = index, level
        elif level <= end_level:
            return "\n".join(lines[start_index:index]).strip()
    if start_index is not None and end_index is not None:
        return "\n".join(lines[start_index:]).strip()
    return None


def _section_of(text: str, heading: str) -> str | None:
    """The body of `#heading` up to the next heading of the same or a higher level.

    ``first#last`` selects a heading range from the first heading through the
    section of the last heading (Obsidian's heading-range transclusion).
    """
    wanted = heading.strip().lower().lstrip("#").strip()
    if "#" in wanted:
        parts = [part.strip() for part in wanted.split("#") if part.strip()]
        if len(parts) >= 2:
            return _heading_range(text, parts[0], parts[-1])
    lines = text.split("\n")
    start = level = None
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if not match:
            continue
        title = match.group(2).strip().lower()
        if start is None:
            if title == wanted:
                start, level = index + 1, len(match.group(1))
        elif level is not None and len(match.group(1)) <= level:
            return "\n".join(lines[start:index])
    if start is not None:
        return "\n".join(lines[start:])
    return None
