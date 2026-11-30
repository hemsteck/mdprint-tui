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


def _table_meta(source: str) -> tuple[list[list[int]], dict[int, str]]:
    """Per-table column hints and captions, read from the source's own rows.

    A delimiter row's dash counts are the only width hint plain Markdown offers
    (`|:--:|------|`), and a `Table: …` line directly above a table is the caption
    convention pandoc uses.  Both are read here, in table order, so the table renderer
    (which works on the *markup* and no longer sees the source) does not have to guess.
    """
    lines = source.splitlines()
    widths: list[list[int]] = []
    captions: dict[int, str] = {}
    for index, line in enumerate(lines[:-1]):
        if "|" not in line or not _is_delimiter_row(lines[index + 1]):
            continue
        counts = [len(match) for match in re.findall(r"-+", lines[index + 1])]
        widths.append(counts or [1])
        if index:
            match = _CAPTION_LINE.match(lines[index - 1])
            if match:
                captions[len(widths) - 1] = f"{match.group(1)}: {match.group(2).strip()}"
    return widths, captions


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
            below = str(c.table_caption) == "below"
            klass = "mdp-table-caption mdp-caption-below" if below else "mdp-table-caption"
            caption = f'<caption class="{klass}">{_html.escape(text)}</caption>'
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


def _figures(markup: str, job: Job) -> str:
    """Turn an image with alt text into a captioned figure.

    The base stylesheet styles figure/figcaption but nothing ever emits them —
    `![alt](url)` came out as a bare `<img>` in a paragraph, so the alt text was
    invisible and the caption styles were dead.  With `figure_captions` on, an
    image that has non-empty alt text becomes `<figure><img…><figcaption>alt</figcaption>
    </figure>`; a title in the markdown link (`![alt](url "Title")`) wins over alt.
    """
    if not job.content.figure_captions:
        return markup

    def repl(m):
        whole = m.group(0)
        tag = m.group("tag")
        alt = ""
        m_alt = re.search(r'alt="([^"]*)"', tag)
        if m_alt:
            alt = _html.unescape(m_alt.group(1))
        m_title = re.search(r'title="([^"]*)"', tag)
        caption = _html.unescape(m_title.group(1)) if m_title and m_title.group(1) else alt
        if not caption:
            return whole
        # a standalone image (only content of its paragraph) becomes a figure;
        # an image inline in running text keeps the paragraph
        pre, post = m.group("pre") or "", m.group("post") or ""
        if re.fullmatch(r"\s*<p>\s*", pre) and re.fullmatch(r"\s*</p>", post):
            return f"<figure>{tag}<figcaption>{_html.escape(caption)}</figcaption></figure>"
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
    # English document hyphenates with the wrong rules.
    stats.lang = str(meta.get("lang") or meta.get("sprache") or c.doc_lang or "en").strip() or "en"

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
    renderer = _code_renderer(geom, job, style, stats, code_base_pt)
    parser.add_render_rule("fence", renderer)
    parser.add_render_rule("code_block", renderer)
    markup = parser.render(body)
    if getattr(c, "named_blocks", True):
        markup = _named_classes(markup)
    if gfm or obsidian:
        markup = dialects.render_callouts(markup, stats)

    markup = _tasks(markup, stats)
    table_widths, table_captions = _table_meta(body)
    markup = _tables(markup, job, geom, stats, widths=table_widths, captions=table_captions)
    markup = _figures(markup, job)
    markup = _drop_caps(markup, job)
    if c.footnotes:
        markup = _clean_footnote_labels(markup, job)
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
