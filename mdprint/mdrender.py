"""Markdown → HTML for print, with width-aware code fitting and print structure."""
from __future__ import annotations

import html as _html
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.deflist import deflist_plugin
from mdit_py_plugins.footnote import footnote_plugin

from . import dialects
from .colour import is_dark
from .geometry import Geometry
from .paper import PT_PER_MM
from .spec import Job
from .styles import Style

#: The only sanctioned page break: it must span the columns, because `main` is a multicol
#: container and Chromium demotes a plain `break-before: page` inside it to a column break.
#: Used by the ```pagebreak fence, by file combining and by `content.chapter_breaks`.
_BREAK = '<div class="mdp-break"></div>'

#: Pygments styles offered in the UI; `auto` picks between the two below from the code
#: block's own background, so a dark code block on a dark style does not get light tokens.
HIGHLIGHT_CHOICES = ("auto", "tango", "friendly", "bw", "github-dark", "monokai", "native")
_LIGHT_HIGHLIGHT, _DARK_HIGHLIGHT = "tango", "monokai"
#: lexers are cached per fence language (a document uses three or four)
_LEXERS: dict[str, object] = {}
#: is Pygments importable?  Checked once — it is an optional dependency
_PYGMENTS: bool | None = None


def pygments_available() -> bool:
    """Is syntax highlighting possible at all?  (Nothing here is allowed to hard-fail.)"""
    global _PYGMENTS
    if _PYGMENTS is None:
        try:
            import pygments  # noqa: F401
            _PYGMENTS = True
        except Exception:
            _PYGMENTS = False
    return _PYGMENTS


def highlight_theme(style: Style, job: Job) -> str:
    """The Pygments style to use: the setting, or a light/dark pair picked from the code bg."""
    want = str(getattr(job.content, "highlight_theme", "auto") or "auto")
    if want != "auto":
        return want
    background = (job.content.code_bg or style.var("--mdp-code-bg") or "#f7f7f7")
    return _DARK_HIGHLIGHT if is_dark(background) else _LIGHT_HIGHLIGHT


def highlight_code(code: str, lang: str, theme: str = "auto",
                   style: Style | None = None, job: Job | None = None,
                   linenos: bool = False, hl_lines: list[int] | None = None) -> str | None:
    """Highlighted HTML for a code block, or None to keep it plain text.

    The colours are *inline* (`HtmlFormatter(nowrap=True)`), so a highlighted block needs no
    token stylesheet: it works with `--no-base-css`, with a style fragment that knows nothing
    about Pygments, and inside the print PDF.  Unknown languages and a missing Pygments fall
    back to plain text rather than guessing a lexer.
    """
    if not lang or not pygments_available():
        return None
    try:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import get_lexer_by_name
        from pygments.util import ClassNotFound

        if lang not in _LEXERS:
            try:
                _LEXERS[lang] = get_lexer_by_name(lang, stripnl=False, ensurenl=False)
            except ClassNotFound:
                # an unknown fence tag ("```my-language") stays plain: guessing a lexer
                # would colour ordinary text as if it were code
                _LEXERS[lang] = None
        lexer = _LEXERS[lang]
        if lexer is None:
            return None
        if theme == "auto" and style is not None and job is not None:
            theme = highlight_theme(style, job)
        # `noclasses` is the point: the colour has to travel with the markup, or a style
        # fragment that knows nothing about Pygments (and `--no-base-css`) would print the
        # code black while the preview showed it coloured
        formatter = HtmlFormatter(nowrap=True, noclasses=True, style=theme,
                                  hl_lines=list(hl_lines or []))
        if linenos:
            # line numbers only exist in Pygments' block flavour (its `nowrap` path drops
            # them silently), so keep the inner <pre> and throw the wrapper away
            formatter = HtmlFormatter(nowrap=False, noclasses=True, style=theme,
                                      linenos="inline", hl_lines=list(hl_lines or []))
            markup = highlight(code, lexer, formatter)
            markup = re.sub(r'^<div class="highlight"[^>]*>\s*<pre[^>]*>', "", markup)
            return re.sub(r"</pre>\s*</div>\s*\Z", "", markup)
        return highlight(code, lexer, formatter)
    except Exception:
        return None

_NUMERIC = re.compile(r"^[-+\u2212]?\s?\d[\d\s.,]*(?:\s?(?:%|mm|cm|pt|\u20ac|\$|kg|g|h|min|s|ms|dB|kHz))?$")
_SLUG = re.compile(r"[^a-z0-9]+")


def code_cells(s: str) -> int:
    """Terminal cells of a string (wide CJK/emoji count as two)."""
    count = 0
    for c in s:
        if unicodedata.combining(c) or c in ("\ufe0f", "\ufe0e", "\u200d"):
            continue
        count += 2 if unicodedata.east_asian_width(c) in ("W", "F") or ord(c) > 0xFFFF else 1
    return count


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return _SLUG.sub("-", t.lower()).strip("-") or "section"


@dataclass
class RenderStats:
    code_blocks: int = 0
    wide_code_blocks: int = 0
    shrunk_code_blocks: int = 0
    headings: int = 0
    footnotes: int = 0
    images: int = 0
    tables: int = 0
    wide_tables: int = 0
    span_widths: list[int] = field(default_factory=list)   # text columns each table spans
    tasks: int = 0
    chars: int = 0
    words: int = 0
    # ---- markdown dialects (GitHub alerts, Obsidian callouts and syntax) --------------
    dialect: str = "commonmark"                     # what the job rendered as
    detected: str = "commonmark"                    # what the source looked like
    callouts: int = 0
    callout_kinds: dict = field(default_factory=dict)
    highlights: int = 0
    tags: int = 0
    wikilinks: int = 0
    wikilink_targets: list[str] = field(default_factory=list)
    embeds: int = 0
    comments: int = 0
    blockrefs: int = 0
    embed_warnings: list[str] = field(default_factory=list)
    # ---- caption numbers and the references to them -----------------------------------
    caption_numbers: int = 0                        # captions that carried a number
    references: int = 0                             # `@fig:x` / `@tbl:x` seen
    references_found: int = 0                       # labelled captions a reference could reach
    reference_warnings: list[str] = field(default_factory=list)
    #: `^^[…]` notes put in the margin
    sidenotes: int = 0
    frontmatter_keys: list[str] = None  # type: ignore[assignment]
    frontmatter: dict = field(default_factory=dict)
    outline: list = field(default_factory=list)     # [[level, title], …] for PDF bookmarks
    lang: str = "en"                                # BCP-47 tag of the rendered document

    def as_dict(self) -> dict:
        d = self.__dict__.copy()
        d["frontmatter_keys"] = list(self.frontmatter_keys or [])
        d["outline"] = [list(item) for item in self.outline]
        d["frontmatter"] = dict(self.frontmatter)
        d["span_widths"] = list(self.span_widths)
        return d


# --------------------------------------------------------------------------- frontmatter
def split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Minimal YAML frontmatter reader (key: value, quoted or plain)."""
    if not text.startswith("---"):
        return {}, text
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n(?:---|\.\.\.)[ \t]*\r?\n?", text, re.S)
    if not m:
        return {}, text
    body, out = m.group(1), {}
    for line in body.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip().strip("'\"")
        if v.startswith("[") and v.endswith("]"):
            v = ", ".join(x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip())
        out[k.strip()] = v
    return out, text[m.end():]


META_KEYS = ("author", "autor", "date", "datum", "version", "status", "tags",
             "project", "source", "client", "kunde", "kurs", "ort")


def title_block_html(meta: dict[str, str]) -> str:
    title = meta.get("title") or meta.get("titel") or ""
    subtitle = meta.get("subtitle") or meta.get("untertitel") or meta.get("description") or ""
    rest = [f"{k}: {meta[k]}" for k in META_KEYS if meta.get(k)]
    parts = ['<div class="mdp-title-block">']
    if title:
        parts.append(f"<h1>{_html.escape(title)}</h1>")
    if subtitle:
        parts.append(f'<p class="mdp-subtitle">{_html.escape(subtitle)}</p>')
    if rest:
        parts.append(f'<p class="mdp-meta">{_html.escape("  ·  ".join(rest))}</p>')
    parts.append("</div>")
    return "".join(parts) if (title or subtitle or rest) else ""


# --------------------------------------------------------------------------- code fitting
def fit_code_size(longest_cells: int, narrow_pt: float, wide_pt: float, want_pt: float,
                  ratio: float, min_pt: float) -> tuple[float, bool]:
    """Return (pt, wide). Prefers staying inside one column; spans both if needed."""
    cells = max(1, longest_cells)
    narrow = narrow_pt / cells / ratio * 0.985
    wide = wide_pt / cells / ratio * 0.985
    if narrow >= min(want_pt, 2.35):
        return max(min_pt, min(want_pt, narrow)), False
    if wide > narrow * 1.04 and wide > min_pt:
        return max(min_pt, min(want_pt, wide)), True
    return max(min_pt, min(want_pt, narrow)), False


def _fence_extras(info: str) -> tuple[str, list[int], str]:
    """`python {3,5-7} title="listing 1"` → ("python", [3, 5, 6, 7], "listing 1").

    Three things in one info string, in the order other Markdown tools use them: the
    language, a Pygments-style range of lines to mark, and a title for a caption.
    """
    lang = (info or "").strip().split()[0] if info.strip() else ""
    lines: list[int] = []
    match = re.search(r"\{([^}]*)\}", info or "")
    if match:
        for part in match.group(1).split(","):
            part = part.strip()
            if re.fullmatch(r"\d+", part):
                lines.append(int(part))
            elif re.fullmatch(r"\d+\s*-\s*\d+", part):
                start, end = (int(n) for n in part.split("-"))
                lines.extend(range(min(start, end), max(start, end) + 1))
    title = ""
    title_match = re.search(r'title\s*=\s*"([^"]*)"', info or "")
    if not title_match:
        title_match = re.search(r"title\s*=\s*(\S+)", info or "")
    if title_match:
        title = title_match.group(1).strip()
    return lang, lines, title


def _code_renderer(geom: Geometry, job: Job, style: Style, stats: RenderStats, base_pt: float):
    c = job.content
    ratio = c.code_font_ratio
    narrow_pt = geom.column_w_mm * PT_PER_MM - 0.85 * PT_PER_MM
    wide_pt = geom.usable_w_mm * PT_PER_MM - 0.85 * PT_PER_MM

    def render(_renderer, tokens, idx, _options, _env):
        token = tokens[idx]
        info = (token.info or "").strip()
        if info == "pagebreak":
            # a fence of the form ```pagebreak — the one sanctioned way to force a page
            # break (also used to join combined files); not a code block
            return _BREAK
        code = (token.content.replace("\r\n", "\n").replace("\r", "\n")
                .expandtabs(c.tab_size))
        lines = code.split("\n")
        while lines and not lines[-1].strip():
            lines.pop()
        longest = max((code_cells(line) for line in lines), default=1)
        stats.code_blocks += 1
        lang, mark_lines, title = _fence_extras(info)
        if not mark_lines and c.code_highlight:
            mark_lines = _fence_extras("x {" + str(c.code_highlight) + "}")[1]
        classes = ["mdp-code"]
        style_attr = ""
        if c.code_wrap:
            classes.append("mdp-wrap")
        else:
            size, wide = fit_code_size(longest, narrow_pt, wide_pt, base_pt, ratio,
                                       c.code_min_pt if c.code_autofit else base_pt)
            if wide:
                stats.wide_code_blocks += 1
                classes.append("mdp-wide")
            else:
                classes.append("mdp-narrow")
            if size < base_pt * 0.999:
                stats.shrunk_code_blocks += 1
                style_attr = f' style="font-size:{size:.3f}pt"'
        if len(lines) > 46:
            classes.append("mdp-long")
        attr = f' data-lang="{_html.escape(lang)}"' if lang else ""
        inner = _html.escape(code)
        if c.highlight:
            marked = highlight_code(code, lang, c.highlight_theme, style, job,
                                    linenos=bool(c.code_line_numbers),
                                    hl_lines=mark_lines)
            if marked is not None:                    # already escaped by Pygments
                inner = marked
                classes.append("mdp-hl")
        if c.code_line_numbers:
            classes.append("mdp-numbered-code")
        block = (f'<pre class="{" ".join(classes)}"{attr}{style_attr}><code>'
                 f"{inner}</code></pre>\n")
        if title and c.code_caption:
            # a title in the fence (`title="listing 1"`) becomes a caption under the block
            return ('<figure class="mdp-code-figure">' + block
                    + f"<figcaption>{_html.escape(title)}</figcaption></figure>\n")
        return block

    return render


# --------------------------------------------------------------------------- post-processing
def _tasks(markup: str, stats: RenderStats) -> str:
    """`- [x]` becomes a drawn box — and Obsidian's extra states get their own look."""
    states = {
        "x": ("mdp-done-item", "mdp-done"),
        "-": ("mdp-cancelled-item", "mdp-cancelled"),
        "/": ("mdp-progress-item", "mdp-progress"),
        "?": ("mdp-question-item", "mdp-question"),
    }

    def repl(m):
        state = m.group(1).lower()
        stats.tasks += 1
        extra, box_extra = states.get(state, ("", ""))
        cls = " ".join(part for part in ("mdp-task", extra) if part)
        box = " ".join(part for part in ("mdp-box", box_extra) if part)
        return f'<li class="{cls}"><span class="{box}"></span>'

    return re.sub(r"<li>\[([ xX\-/?])\]\s*", repl, markup)


_CAPTION_LINE = re.compile(r"^\s*(Table|Figure)\s*:\s*(\S.*)$")

#: The block styles a document may name.  A fixed vocabulary, not free-form classes: a
#: rendered class is printed CSS, so letting the source invent one would let it invent
#: styling, and an unknown name stays literal text where the author can see it.
NAMED_BLOCKS = ("lead", "aside", "note", "warning", "tip", "smallprint")


def _named_block_renderer(_self, tokens, idx, _options, _env):
    """`:::name … :::` → `<div class="mdp-block mdp-name">…</div>`."""
    token = tokens[idx]
    name = f"mdp-{token.info.strip()}"
    if token.nesting == 1:
        return f'<div class="mdp-block {name}">\n'
    if token.nesting == -1:
        return "</div>\n"
    return ""


def _named_classes(markup: str) -> str:
    """`{.lead}` lands as `class="lead"` — give it the house prefix, and only for names we define."""
    pattern = r'class="(' + "|".join(NAMED_BLOCKS) + r')"'
    return re.sub(pattern, r'class="mdp-\1"', markup)


_REFERENCE = re.compile(r"@(fig|figure|tbl|table):([A-Za-z0-9_-]+)")


def canonical_label(label: str) -> str:
    """`fig:flow` and `figure:flow` are the same target; so are `tbl:` and `table:`.

    Both spellings are natural to type, and a reference that fails because the author wrote
    `figure:` where the caption said `fig:` would be a papercut, not a feature.
    """
    head, _, tail = str(label or "").partition(":")
    words = {"fig": "figure", "figure": "figure", "tbl": "table", "table": "table"}
    return f"{words.get(head.lower(), head)}:{tail}"


def _reference_plugin(parser) -> None:
    """`@fig:flow` / `@tbl:bench` → a placeholder the caption pass fills with the number.

    A real inline rule rather than a text substitution, so a reference inside a code span stays
    code, and an `@` that belongs to an address (`a@fig.example`) is left alone.
    """
    def rule(state, silent):
        match = _REFERENCE.match(state.src, state.pos)
        if not match or (state.pos and state.src[state.pos - 1].isalnum()):
            return False
        if not silent:
            kind = "figure" if match.group(1) in ("fig", "figure") else "table"
            token = state.push("mdp_ref", "", 0)
            token.content = f"{kind}:{match.group(2)}"
        state.pos = match.end()
        return True

    def render(_self, tokens, idx, _options, _env):
        return (f'<span class="mdp-ref" data-target="{_html.escape(tokens[idx].content)}"'
                f">?</span>")

    parser.inline.ruler.before("link", "mdp_ref", rule)
    parser.add_render_rule("mdp_ref", render)


_SIDENOTE_OPEN = "^^["


def _sidenote_plugin(parser, job, stats) -> None:
    """`^^[text]` → a note in the margin beside its line.

    Deliberately **not** `^[text]`: markdown-it's footnote plugin already implements that as
    pandoc's *inline footnote*, so a sidenote needs its own marker and `^[…]` keeps working as it
    did.  The two cannot collide — one caret and two carets — so no rule ordering is involved.

    The body is scanned with bracket depth so `^^[a [b] c]` closes in the right place, and it is
    parsed as inline markdown, so emphasis and code inside a note behave.
    """
    side = str(getattr(job.content, "sidenote_side", "right") or "right")
    extra = " mdp-side-left" if side == "left" else ""
    try:
        width = float(getattr(job.content, "sidenote_width_mm", 34.0) or 34.0)
    except (TypeError, ValueError):
        width = 34.0
    # the width goes inline (it is the user's number); the placement does NOT use a negative
    # margin: Chromium clips a float to its multi-column container, so a note that tried to hang
    # into the page margin was silently dropped from the print.  Measured: the span was in the
    # markup and absent from the PDF.  A note that stays inside the column prints.
    inline = f"width:{width:.2f}mm"
    counter = {"n": 0}

    def rule(parse_state, silent):
        src = parse_state.src
        if not src.startswith(_SIDENOTE_OPEN, parse_state.pos):
            return False
        index = parse_state.pos + len(_SIDENOTE_OPEN)
        depth = 0
        while index < len(src):
            char = src[index]
            if char == "\\":
                index += 2
                continue
            if char == "[":
                depth += 1
            elif char == "]":
                if depth == 0:
                    break
                depth -= 1
            index += 1
        if index >= len(src):
            return False                     # unclosed: leave it as written, visibly
        inner = src[parse_state.pos + len(_SIDENOTE_OPEN):index]
        if not silent:
            counter["n"] += 1
            token = parse_state.push("mdp_sidenote", "", 0)
            token.meta = {"side": extra}
            children: list = []              # token.children starts as None; the parser fills a list
            parse_state.md.inline.parse(inner, parse_state.md, parse_state.env, children)
            token.children = children
        parse_state.pos = index + 1
        stats.sidenotes += 1
        return True

    def render(renderer, tokens, idx, options, env):
        token = tokens[idx]
        body = renderer.renderInline(token.children, options, env)
        return (f'<span class="mdp-sidenote{(token.meta or {}).get("side", "")}"'
                f' style="{inline}">{body}</span>')

    parser.inline.ruler.before("link", "mdp_sidenote", rule)
    parser.add_render_rule("mdp_sidenote", render)


def _use_named_blocks(parser) -> None:
    """Register the container syntax and the `{.class}` block attributes."""
    from mdit_py_plugins.attrs import attrs_block_plugin
    from mdit_py_plugins.container import container_plugin

    for name in NAMED_BLOCKS:
        # no `validate`: the plugin then matches the *registered* name exactly, so an
        # unknown `:::asides` stays literal text instead of rendering an invented class
        container_plugin(parser, name, render=_named_block_renderer)
    attrs_block_plugin(parser)


def _split_row(line: str) -> list[str]:
    """The cells of a table row, without the outer bars."""
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [cell.strip() for cell in text.split("|")]


def _is_delimiter_row(line: str) -> bool:
    """`|---|:--:|` — the row that declares a table and its alignment."""
    body = line.strip()
    if "|" not in body or not re.fullmatch(r"[\s|:\-+]+", body):
        return False
    return bool(re.search(r"-{2,}", body))


def _table_widths(source: str) -> list[list[int]]:
    """Per-table column hints, read from the source's own delimiter rows.

    A delimiter row's dash counts are the only width hint plain Markdown offers
    (`|:--:|------|`).  Read here, in table order, so the table renderer (which works on the
    *markup* and no longer sees the source) does not have to guess.
    """
    lines = source.splitlines()
    widths: list[list[int]] = []
    for index, line in enumerate(lines[:-1]):
        if "|" not in line or not _is_delimiter_row(lines[index + 1]):
            continue
        counts = [len(match) for match in re.findall(r"-+", lines[index + 1])]
        widths.append(counts or [1])
    return widths


_CAPTION_LABEL = re.compile(r"\s*\{#(?P<label>[A-Za-z0-9_:-]+)\}\s*$")


def split_caption_label(text: str) -> tuple[str, str]:
    """`The flow {#fig:flow}` → ("The flow", "fig:flow").

    The label rides at the end of a caption rather than on the image, because a caption is
    where a `Table:`/`Figure:` line already says everything else about the object.
    """
    match = _CAPTION_LABEL.search(text or "")
    if not match:
        return (text or "").strip(), ""
    return text[:match.start()].strip(), match.group("label")


#: caption kind → the element it lives in
TAGS = {"figure": "figcaption", "table": "caption"}


def _captions_of(markup: str, job: Job, stats: RenderStats) -> str:
    """Number every caption, and resolve the references to them.

    Runs after the figures, the tables and the heading ids exist, because numbering needs the
    document order and the section count — `Figure 2.1` means "the first figure of chapter 2",
    and only the finished markup knows where chapter 2 began.  A reference whose target is
    missing prints `?` and is reported: a wrong number that looks right is worse than a visible
    blank.
    """
    mode = str(getattr(job.content, "caption_numbers", "off") or "off")
    if mode not in ("document", "section") and "<span class=\"mdp-ref\"" not in markup:
        return markup
    numbers: dict[str, str] = {}
    counters = {"figure": 0, "table": 0}
    section = [0]
    html_words = {"figure": "Figure", "table": "Table"}

    def caption(kind: str, attrs: str, text: str) -> str:
        label = ""
        label_match = re.search(r'data-label="([^"]*)"', attrs)
        if label_match:
            label = label_match.group(1)
            attrs = attrs.replace(label_match.group(0), "")
        counters[kind] += 1
        number = (f"{max(1, section[0])}.{counters[kind]}" if mode == "section"
                  else str(counters[kind]))
        if label:
            numbers[canonical_label(label)] = f"{html_words[kind]} {number}"
        numbered = "" if mode == "off" else (
            f'<span class="mdp-caption-number">{html_words[kind]} {number}.</span> ')
        if mode != "off":
            # the caption line's own "Table:"/"Figure:" prefix would say it twice now that the
            # number carries the word — with numbering off it is the only cue, so it stays
            text = re.sub(r"^\s*(Table|Figure)\s*:\s*", "", text)
        stats.caption_numbers += 1
        return f"<{TAGS[kind]}{attrs}>{numbered}{text}</{TAGS[kind]}>"

    # a scanner, not three patterns: the counters have to advance in document order
    walker = re.compile(r"(?P<h2><h2[\s>])"
                        r"|(?P<fig><figcaption(?P<fattrs>[^>]*)>(?P<ftext>.*?)</figcaption>)"
                        r"|(?P<tbl><caption class=\"mdp-table-caption\"(?P<tattrs>[^>]*)>"
                        r"(?P<ttext>.*?)</caption>)", re.S)
    out: list[str] = []
    cursor = 0
    for match in walker.finditer(markup):
        out.append(markup[cursor:match.start()])
        cursor = match.end()
        if match.group("h2"):
            section[0] += 1
            out.append(match.group(0))
        elif match.group("fig") is not None:
            out.append(caption("figure", match.group("fattrs") or "", match.group("ftext") or ""))
        else:
            out.append(caption("table", match.group("tattrs") or "", match.group("ttext") or ""))
    out.append(markup[cursor:])
    numbered = "".join(out)

    def reference(match: re.Match) -> str:
        target = match.group(1)
        stats.references += 1
        number = numbers.get(target, "")
        if number and mode != "off":
            return number
        if number:
            # the target exists but carries no printed number, because numbering is off
            stats.reference_warnings.append(f"@{target}: caption numbers are off")
        else:
            stats.reference_warnings.append(f"reference not found: @{target}")
        return "?"

    stats.references_found = len(numbers)
    return re.sub(r'<span class="mdp-ref" data-target="([^"]*)">\?</span>', reference, numbered)


_FIGURE_LINE = re.compile(r"^\s*Figure\s*:\s*(\S.*)$")


def _is_image_only(line: str) -> bool:
    """A line whose whole content is one image (`![alt](url)`)."""
    return bool(re.fullmatch(r"\s*!\[[^\]]*\]\([^)]*\)\s*", line or ""))


def _caption_lines(source: str, stats: RenderStats) -> tuple[str, dict[int, str], dict[int, str]]:
    """Lift the caption lines out of the source: (source, table captions, figure captions).

    Two conventions, both pandoc's: `Table: …` directly *above* a table, `Figure: …` directly
    *below* an image on its own line.  A caption may end with a label — `{#tbl:bench}`,
    `{#fig:flow}` — which `@tbl:bench` / `@fig:flow` then resolves to its number.

    The lines are *removed* from the source, not just read: a caption line that stays in the
    flow is a paragraph, and the caption element then prints the same words twice.  (It did.)

    A `Figure:` line with no image directly above it is a third case: it belongs to nothing, so
    it stays a literal paragraph (correct — it is the user's text), but a `@fig:` reference to
    its label would then resolve to `?`.  That half-rendered state is reported on the stats'
    reference-warning list rather than left silent.
    """
    lines = source.split("\n")
    table_captions: dict[int, str] = {}
    figure_captions: dict[int, str] = {}
    keep = [True] * len(lines)
    tables = figures = 0
    for index, line in enumerate(lines):
        # a table's caption sits above its header row, whose next line is the delimiter row
        if index + 1 < len(lines) and "|" in line and _is_delimiter_row(lines[index + 1]):
            tables += 1
            if index and _CAPTION_LINE.match(lines[index - 1]):
                table_captions[tables - 1] = \
                    _CAPTION_LINE.match(lines[index - 1]).group(0).strip()
                keep[index - 1] = False
            continue
        if _is_image_only(line):
            figures += 1
            if index + 1 < len(lines) and _FIGURE_LINE.match(lines[index + 1]):
                figure_captions[figures - 1] = \
                    _FIGURE_LINE.match(lines[index + 1]).group(1).strip()
                keep[index + 1] = False
            continue
        # a `Figure:` line the image pass did not claim (keep still True) has no image above it
        match = _FIGURE_LINE.match(line)
        if match and keep[index]:
            stats.reference_warnings.append(
                f"Figure: line has no image above it: {match.group(1).strip()}")
    return "\n".join(line for line, wanted in zip(lines, keep) if wanted), \
        table_captions, figure_captions


def _tables(markup: str, job: Job, geom: Geometry, stats: RenderStats, *,
            widths: list[list[int]] | None = None,
            captions: dict[int, str] | None = None) -> str:
    c = job.content
    seen = {"n": 0}

    def table_repl(m):
        block = m.group(0)
        head = re.search(r"<tr>(.*?)</tr>", block, re.S)
        ncols = len(re.findall(r"<th[\s>]", head.group(1))) if head else 0
        stats.tables += 1
        index = seen["n"]
        seen["n"] += 1
        colgroup = ""
        counts = (widths or [])[index] if widths and index < len(widths) else []
        if counts and c.table_width_from_dashes:
            # the dashes of the delimiter row as a proportion of the type width: a
            # discoverable hint, and the only one plain Markdown gives you
            total = sum(counts) or 1
            colgroup = "<colgroup>" + "".join(
                f'<col style="width:{value / total * 100:.3f}%">' for value in counts
            ) + "</colgroup>"
        caption = ""
        text = (captions or {}).get(index)
        if text and str(c.table_caption) != "off":
            # a label at the end of the caption rides along as data, so the numbering pass can
            # build the reference map without re-reading the source
            text, label = split_caption_label(text)
            below = str(c.table_caption) == "below"
            klass = "mdp-table-caption mdp-caption-below" if below else "mdp-table-caption"
            data = f' data-label="{label}"' if label else ""
            caption = f'<caption class="{klass}"{data}>{_html.escape(text)}</caption>'
        classes = ""
        # Grade the widening by the table's own width: in a 4-column layout a 2-column
        # table spans 2 columns, a 3-column table spans 3, and anything as wide or wider
        # than the text spans all of them.  `span_min_table_cols` is the floor (narrower
        # tables stay inside their column), the text width is the ceiling.
        span = min(ncols, geom.content_columns) if ncols else 0
        # A floated table cannot also span columns (column-span and float fight in
        # Chromium) — text-wrap mode wins over widening: the table keeps its own
        # part of the column and the paragraphs flow around it.
        if c.table_wrap in ("left", "right"):
            classes = f' class="mdp-table-wrap-{c.table_wrap}"'
        elif (c.span_wide_tables and geom.content_columns > 1
                and ncols >= max(2, c.span_min_table_cols)):
            # the full width needs no width rule: `table{width:100%}` already spans it
            grade = f" mdp-span-{span}" if span < geom.content_columns else ""
            classes = f' class="mdp-span{grade} mdp-table-wide"'
            stats.wide_tables += 1
            stats.span_widths.append(span)
        return f"<table{classes}>{colgroup}{caption}" + block[len("<table>"):]

    markup = re.sub(r"<table>.*?</table>", table_repl, markup, flags=re.S)

    def cell_repl(m):
        attrs = m.group(1) or ""
        inner = m.group(2)
        text = re.sub(r"<[^>]+>", "", inner).strip()
        if _NUMERIC.match(text):
            cls = "mdp-num"
            if 'class="' in attrs:
                attrs = attrs.replace('class="', f'class="{cls} ', 1)
            else:
                attrs = f' class="{cls}"' + attrs
        return f"<td{attrs}>{inner}</td>"

    return re.sub(r"<td([^>]*)>(.*?)</td>", cell_repl, markup, flags=re.S)


def _clean_footnote_labels(markup: str, job: Job | None = None) -> str:
    """Show `[1]` for every reference to note 1 — or `1`, or `i`, as the job asks.

    The plugin puts the anchor id (`fnref1:1`) into the visible label as well, so a
    second reference to the same note reads `[1:1]` — the suffix is only needed in the
    anchor.  The distinct anchors stay, which keeps one back-arrow per reference.

    `footnote_marker` picks the shape (bracketed or a bare superscript) and
    `footnote_numbers` the numbering (arabic, alpha, roman); the *list* at the end of the
    document gets the same numbering through `--mdp-footnote-numbers`.
    """
    c = job.content if job is not None else None
    marker = str(getattr(c, "footnote_marker", "bracket") or "bracket")
    scheme = str(getattr(c, "footnote_numbers", "arabic") or "arabic")

    def repl(match: re.Match) -> str:
        number = re.sub(r"\D", "", match.group("href")) or "1"
        try:
            index = int(number)
        except ValueError:
            index = 1
        if scheme == "alpha":
            number = _alpha(index)
        elif scheme == "roman":
            number = _roman(index).lower()
        label = number if marker == "super" else f"[{number}]"
        return f"{match.group('pre')}{label}"

    return re.sub(r'(?P<pre><sup class="footnote-ref"><a href="#(?P<href>fn[^"]+)"[^>]*>)'
                  r"\[[^\]]*\]", repl, markup)


def _alpha(number: int) -> str:
    """1 → a, 26 → z, 27 → aa (the spreadsheet convention)."""
    letters = ""
    while number > 0:
        number, rest = divmod(number - 1, 26)
        letters = chr(ord("a") + rest) + letters
    return letters or "a"


def _roman(number: int) -> str:
    """1 → I, 4 → IV, 1990 → MCMXC."""
    if number <= 0 or number > 3999:
        return str(number)
    table = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
             (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
    out = []
    for value, glyph in table:
        while number >= value:
            out.append(glyph)
            number -= value
    return "".join(out)


def _figures(markup: str, job: Job, captions: dict[int, str] | None = None) -> str:
    """Turn an image with alt text into a captioned figure.

    The base stylesheet styles figure/figcaption but nothing ever emits them —
    `![alt](url)` came out as a bare `<img>` in a paragraph, so the alt text was
    invisible and the caption styles were dead.  With `figure_captions` on, an
    image that has non-empty alt text becomes `<figure><img…><figcaption>alt</figcaption>
    </figure>`; a title in the markdown link (`![alt](url "Title")`) wins over alt, and a
    `Figure: …` line under the image (already lifted out of the flow) wins over both.
    """
    if not job.content.figure_captions:
        return markup
    seen = {"n": 0}

    def repl(m):
        whole = m.group(0)
        tag = m.group("tag")
        index = seen["n"]
        seen["n"] += 1
        alt = ""
        m_alt = re.search(r'alt="([^"]*)"', tag)
        if m_alt:
            alt = _html.unescape(m_alt.group(1))
        m_title = re.search(r'title="([^"]*)"', tag)
        caption = _html.unescape(m_title.group(1)) if m_title and m_title.group(1) else alt
        label = ""
        line = (captions or {}).get(index)
        if line:
            caption, label = split_caption_label(line)
        if not caption and not label:
            return whole
        # a standalone image (only content of its paragraph) becomes a figure;
        # an image inline in running text keeps the paragraph
        pre, post = m.group("pre") or "", m.group("post") or ""
        if re.fullmatch(r"\s*<p>\s*", pre) and re.fullmatch(r"\s*</p>", post):
            data = f' data-label="{_html.escape(label)}"' if label else ""
            return (f"<figure>{tag}<figcaption{data}>{caption}</figcaption></figure>")
        return whole

    pattern = r"(?P<pre><p>)?(?P<tag><img[^>]*>)(?P<post></p>)?"
    return re.sub(pattern, repl, markup)


def _drop_caps(markup: str, job: Job) -> str:
    """Put the drop-cap class on the first paragraph after a heading.

    The base stylesheet styles `p.mdp-dropcap::first-letter` (floated initial,
    sized by --mdp-dropcap-size) — mark this paragraph here so a heading's first
    paragraph opens with a decorated initial.  Only h1/h2 open a section.
    """
    if not job.content.drop_caps:
        return markup

    def repl(m):
        p_open = m.group("open")
        return m.group("head") + p_open.replace(
            "<p", '<p class="mdp-dropcap"', 1) + m.group("rest")

    pattern = (r"(?P<head><h[12][^>]*>.*?</h[12]>\s*)"
               r"(?P<open><p[ >][^>]*>)(?P<rest>.*?)(?=<h[12]|$)")
    return re.sub(pattern, repl, markup, flags=re.S)


def _heading_ids_and_toc(markup: str, job: Job, toc_pages: dict | None = None,
                         toc_enabled: bool | None = None
                         ) -> tuple[str, list[tuple[int, str, str]], str]:
    """Assign stable ids to h1..h3, collect them for the PDF outline, optionally build a TOC.

    ``toc_pages`` maps a heading's label to the page it lands on; while it is missing the
    page column is filled with a fixed-width placeholder, so the TOC keeps its height and
    the real numbers cannot shift the layout when they are filled in later.
    """
    entries: list[tuple[int, str, str]] = []
    seen: dict[str, int] = {}
    # `chapter_breaks` cannot be a CSS `break-before: page` on h1: every element lives
    # inside `main`, which is a multicol container even at one column, and Chromium
    # demotes a page break there to a *column* break.  The column-spanning break element
    # (the same one the ```pagebreak fence emits) puts the break back into page context.
    break_before_h1 = bool(job.content.chapter_breaks)
    seen_h1 = False

    def repl(m):
        nonlocal seen_h1
        level, inner = int(m.group(1)), m.group(2)
        label = re.sub(r"<[^>]+>", "", inner)
        label = _html.unescape(label).strip()
        slug = slugify(label)
        if slug in seen:
            seen[slug] += 1
            slug = f"{slug}-{seen[slug]}"
        else:
            seen[slug] = 0
        entries.append((level, slug, label))
        prefix = ""
        if level == 1 and break_before_h1:
            if seen_h1:                  # the first chapter starts the document anyway
                prefix = _BREAK
            seen_h1 = True
        return f'{prefix}<h{level} id="{slug}">{inner}</h{level}>'

    markup = re.sub(r"<h([1-3])>(.*?)</h\1>", repl, markup, flags=re.S)
    toc = ""
    want_toc = job.content.toc if toc_enabled is None else bool(toc_enabled)
    if want_toc and entries:
        numbered = bool(job.content.toc_page_numbers)
        items = []
        for level, slug, label in entries:
            cls = f' class="mdp-toc-l{level}"' if level > 1 else ""
            page = ""
            if numbered:
                value = "00" if toc_pages is None else toc_pages.get(label, "??")
                page = f'<span class="mdp-toc-page">{value}</span>'
            items.append(f'<li{cls}><a href="#{slug}">{_html.escape(label)}</a>{page}</li>')
        # the title is generated after the heading pass, so it never appears in the TOC
        # or in the PDF outline — it is a label for the list, not a document heading
        title = ""
        if str(job.content.toc_title or "").strip():
            title = ('<h2 class="mdp-toc-title">'
                     + _html.escape(str(job.content.toc_title).strip()) + "</h2>")
        toc = '<nav class="mdp-toc">' + title + "".join(items) + "</nav>"
    return markup, entries, toc


# --------------------------------------------------------------------------- smart quotes
#: The typographic quote pairs a document language uses, keyed by the *primary* subtag so
#: `de-AT` and `de` share the German row.  A language with no row is a deliberate silence, not
#: a gap: the wrong pair is worse than an untouched straight quote, so nothing is guessed.
QUOTE_PAIRS = {
    "de": {"double": ("\u201e", "\u201c"), "single": ("\u201a", "\u2018")},   # „…“  ‚…‘
    "en": {"double": ("\u201c", "\u201d"), "single": ("\u2018", "\u2019")},   # “…”  ‘…’
}

#: The one straight-quote glyph that becomes an apostrophe (`geht’s`, `don’t`) — right single
#: quote in every language that uses one, so it is not part of the per-language table.
_APOSTROPHE = "\u2019"

#: A line that is only dashes, pipes, colons, plus signs and spaces is *syntax*, not prose: a
#: thematic break (`---`), a setext underline, or a table's delimiter row (`|:--:|----|`).  A
#: dash pass that rewrote one of these would stop the element being an element, so they are
#: skipped whole.
_STRUCTURAL_LINE = re.compile(r"^[\s|:+\-]*$")

#: The spans a quote/dash pass must leave exactly as written: an inline code span (a run of
#: backticks), a link/image destination and title (`](…)`), and a scheme or e-mail autolink.
#: A source pass never sees a *generated* attribute, and this keeps the hand-written ones out
#: of reach too.
_PROTECTED = re.compile(
    r"(`+)[^`]*?\1"                          # inline code span (same run length opens and closes)
    r"|\]\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\)"    # link/image destination and title
    r"|<[A-Za-z][A-Za-z0-9+.\-]*:[^<>\s]+>"  # `<scheme:…>` autolink
    r"|<[^\s<>@]+@[^\s<>@]+>"                # `<name@host>` autolink
)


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


# --------------------------------------------------------------------------- main entry
def build_html(source: str, geom: Geometry, style: Style, job: Job,
               code_base_pt: float, toc_pages: dict | None = None,
               toc: bool | None = None) -> tuple[str, str, dict]:
    """Return (markup_for_<main>, raw_text_used, stats_dict).

    ``toc`` forces the table of contents on or off (None = whatever the job says), and
    ``toc_pages`` supplies the page numbers for it — see `_heading_ids_and_toc`.
    """
    c = job.content
    stats = RenderStats()
    stats.chars = len(source)
    stats.words = len(source.split())

    meta, body = split_frontmatter(source)
    stats.frontmatter_keys = sorted(meta)

    # ---- markdown dialect: what the document is written in -----------------------------
    # `auto` follows the constructs the source actually uses; the three layers (source
    # pass, inline rules, markup pass) are applied only for the dialect that owns them.
    flavors = dialects.plan(str(getattr(c, "markdown_flavor", "auto") or "auto"), body)
    stats.dialect = flavors["dialect"]
    stats.detected = flavors["detected"]
    obsidian, gfm = flavors["obsidian"], flavors["gfm"]
    base_dir = Path(job.inputs[0]).expanduser().parent if job.inputs else Path.cwd()
    vault = None
    if getattr(c, "vault_dir", ""):
        vault = Path(str(c.vault_dir)).expanduser()
    if obsidian and getattr(c, "markdown_comments", True):
        body = dialects.strip_comments(body, stats)
    if obsidian and getattr(c, "markdown_embeds", True):
        body = dialects.resolve_embeds(body, base=base_dir, vault=vault, stats=stats)
    if obsidian:
        body = dialects.convert_checkboxes(body)
    # document language: front matter wins, then the job field, then the English default.
    # Chromium uses it for hyphenation and line breaking, so a German default on an
    # English document hyphenates with the wrong rules.  Resolved once, here, and shared by the
    # `<html lang=…>` and the smart-quote pass below — one source of truth, not two.
    stats.lang = str(meta.get("lang") or meta.get("sprache") or c.doc_lang or "en").strip() or "en"
    # per-language typography, opt-in: straight quotes become the document language's pair
    # (German „…“, English “…”) outside code spans, code fences and link titles.  Gated on the
    # setting, which is off by default, so a document that never asked for it is untouched.
    if getattr(c, "smart_quotes", False):
        body = smart_quote_body(body, stats.lang, stats)
    # caption lines leave the flow here, before anything parses them into paragraphs
    body, table_captions, figure_captions = _caption_lines(body, stats)

    prelude = ""
    if meta:
        verbatim = c.frontmatter_mode in ("verbatim", "both")
        if verbatim:
            blob = "---\n" + "\n".join(f"{k}: {v}" for k, v in meta.items()) + "\n---"
            prelude += ('<pre class="mdp-frontmatter">' + _html.escape(blob) + "</pre>")
        if c.title_block and c.frontmatter_mode in ("title-block", "both"):
            prelude += title_block_html(meta)

    parser = (MarkdownIt("default", {"html": False, "typographer": obsidian, "breaks": False,
                                     "linkify": gfm})
              .enable(["table", "strikethrough"]))
    if c.footnotes:
        parser.use(footnote_plugin)
    parser.use(deflist_plugin)
    if getattr(c, "named_blocks", True):
        _use_named_blocks(parser)
    if obsidian:
        dialects.inline_plugin(parser, stats=stats)
    _reference_plugin(parser)
    if getattr(c, "sidenotes", False):
        _sidenote_plugin(parser, job, stats)
    renderer = _code_renderer(geom, job, style, stats, code_base_pt)
    parser.add_render_rule("fence", renderer)
    parser.add_render_rule("code_block", renderer)
    markup = parser.render(body)
    if getattr(c, "named_blocks", True):
        markup = _named_classes(markup)
    if gfm or obsidian:
        markup = dialects.render_callouts(markup, stats)

    markup = _tasks(markup, stats)
    table_widths = _table_widths(body)
    markup = _tables(markup, job, geom, stats, widths=table_widths, captions=table_captions)
    markup = _figures(markup, job, figure_captions)
    markup = _drop_caps(markup, job)
    if c.footnotes:
        markup = _clean_footnote_labels(markup, job)
    # caption numbers and the references to them, *before* the TOC is built: the TOC's own
    # `<h2>` title would otherwise count as a chapter and shift every `Figure 2.1`
    markup = _captions_of(markup, job, stats)
    markup, outline, toc = _heading_ids_and_toc(markup, job, toc_pages, toc)
    stats.headings = len(outline)
    stats.footnotes = len(re.findall(r'class="footnote-item"', markup))
    stats.images = len(re.findall(r"<img[\s>]", markup))
    if toc:
        markup = toc + markup

    classes = []
    if c.section_numbering:
        classes.append("mdp-numbered")
    if c.heading_decoration == "plain":
        classes.append("mdp-plain-headings")
    elif c.heading_decoration == "none":
        classes.append("mdp-no-decoration")
    if not c.boxes:
        classes.append("mdp-nobox")
    main_open = f'<main class="{" ".join(classes)}">' if classes else "<main>"
    markup_out = main_open + prelude + markup + "</main>"
    # the caller needs the outline (PDF bookmarks) and the front matter (PDF metadata)
    stats.outline = [[level, label] for level, _slug, label in outline]
    stats.frontmatter = dict(meta)
    return markup_out, body, stats.as_dict()


def html_document(markup: str, css: str, base_url: str | None = None,
                  lang: str = "en", direction: str = "ltr") -> str:
    base = f"<base href='{_html.escape(base_url, quote=True)}'>" if base_url else ""
    # `dir` is only written when it is not the default, so an LTR document's HTML is
    # byte-identical to what it was before RTL existed (reproducible output, stable caches)
    rtl = str(direction or "ltr").lower().startswith("r")
    return ("<!doctype html><html lang='" + lang + ("' dir='rtl'>" if rtl else "'>")
            + "<head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"{base}<style>{css}</style></head><body>{markup}</body></html>")
