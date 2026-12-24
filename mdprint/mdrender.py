"""Markdown → HTML for print, with width-aware code fitting and print structure."""
from __future__ import annotations

import html as _html
import re
import unicodedata
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.deflist import deflist_plugin
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.footnote import footnote_plugin

from . import dialects
from .colour import is_dark
from .geometry import Geometry
from .mdpasses import (
    _BREAK,
    NAMED_BLOCKS,
    _alpha,
    _bibliography,
    _caption_lines,
    _captions_of,
    _clean_footnote_labels,
    _drop_caps,
    _figures,
    _heading_ids_and_toc,
    _is_delimiter_row,
    _named_classes,
    _reference_plugin,
    _roman,
    _sidenote_plugin,
    _table_widths,
    _tables,
    _tasks,
    _use_named_blocks,
    smart_quote_body,
)
from .paper import PT_PER_MM
from .renderstats import RenderStats
from .spec import Job
from .styles import Style

__all__ = [
    "build_html",
    "html_document",
    "split_frontmatter",
    "title_block_html",
    "fit_code_size",
    "code_cells",
    "highlight_code",
    "highlight_theme",
    "pygments_available",
    "HIGHLIGHT_CHOICES",
    "RenderStats",
    "NAMED_BLOCKS",
    "_fence_extras",
    "_is_delimiter_row",
    "_roman",
    "_alpha",
]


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


def code_cells(s: str) -> int:
    """Terminal cells of a string (wide CJK/emoji count as two)."""
    count = 0
    for c in s:
        if unicodedata.combining(c) or c in ("\ufe0f", "\ufe0e", "\u200d"):
            continue
        count += 2 if unicodedata.east_asian_width(c) in ("W", "F") or ord(c) > 0xFFFF else 1
    return count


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
                lines.extend(range(max(1, min(start, end)), min(max(start, end), 10000) + 1))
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
            return "<!--mdprint-page-->" if token.level == 0 else _BREAK
        code = (token.content.replace("\r\n", "\n").replace("\r", "\n")
                .expandtabs(c.tab_size))
        lines = code.split("\n")
        while lines and not lines[-1].strip():
            lines.pop()
        longest = max((code_cells(line) for line in lines), default=1)
        stats.code_blocks += 1
        lang, mark_lines, title = _fence_extras(info)
        if lang.lower() == "geojson" and getattr(c, "geojson_rendering", "source") == "map":
            from . import geomap
            try:
                svg = geomap.build_svg(code)
            except geomap.MapError as error:
                stats.markdown_warnings.append(
                    f"GeoJSON map unavailable: {error} The JSON printed as source.")
            else:
                caption = geomap.caption_for(code, title or "GeoJSON map")
                stats.geojson_maps += 1
                return (f'<figure class="mdp-map">{svg}'
                        f'<figcaption>{caption}</figcaption></figure>\n')
        if lang.lower() == "stl" and getattr(c, "stl_rendering", "source") == "figure":
            from . import stl
            try:
                svg = stl.build_svg(code)
            except stl.StlError as error:
                stats.markdown_warnings.append(
                    f"STL model unavailable: {error} The STL printed as source.")
            else:
                caption = stl.caption_for(code, title or "STL model")
                stats.stl_models += 1
                return (f'<figure class="mdp-stl">{svg}'
                        f'<figcaption>{caption}</figcaption></figure>\n')
        if lang.lower() == "mermaid":
            if c.markdown_mermaid == "hide":
                return ""
            if c.markdown_mermaid == "image":
                image = re.search(r'\bimage="([^"]+)"', info)
                path = None
                if image:
                    base = Path(job.inputs[0]).expanduser().parent if job.inputs else Path.cwd()
                    candidate = base / image[1]
                    if (candidate.suffix.lower() in {".svg", ".png", ".jpg", ".jpeg", ".webp"}
                            and candidate.is_file()):
                        path = candidate
                if path is None and not image:
                    from . import mermaid
                    try:
                        path = mermaid.render(code)
                    except mermaid.MermaidError as error:
                        stats.markdown_warnings.append(
                            f"Mermaid render unavailable: {error} The diagram printed as source.")
                if path is not None:
                    src = _html.escape(path.resolve().as_uri())
                    caption = _html.escape(title or path.stem or "Mermaid diagram")
                    return f'<figure><img src="{src}" alt="{caption}"><figcaption>{caption}</figcaption></figure>'
                if image:
                    stats.markdown_warnings.append("Mermaid image unavailable. The diagram printed as source.")
            if c.markdown_mermaid == "report":
                stats.markdown_warnings.append("Mermaid diagram printed as source.")
        art = lang.lower() in {"ascii", "asciiart", "ascii-art"}
        lang = lang or c.code_auto_language.strip()
        if not mark_lines and c.code_highlight:
            mark_lines = _fence_extras("x {" + str(c.code_highlight) + "}")[1]
        classes = ["mdp-code"]
        style_attr = ""
        wrap = c.code_ascii_art == "wrap" if art else c.code_wrap
        if wrap:
            classes.append("mdp-wrap")
        elif job.renderer != "vivliostyle" or token.level:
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
        if c.highlight and not art:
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


# --------------------------------------------------------------------------- main entry
def build_html(source: str, geom: Geometry, style: Style, job: Job,
               code_base_pt: float, toc_pages: dict | None = None,
               toc: bool | None = None, *, table_sources=None) -> tuple[str, str, dict]:
    """Return (markup_for_<main>, raw_text_used, stats_dict).

    ``toc`` forces the table of contents on or off (None = whatever the job says), and
    ``toc_pages`` supplies the page numbers for it — see `_heading_ids_and_toc`.
    """
    c = job.content
    stats = RenderStats()
    stats.chars = len(source)
    stats.words = len(source.split())

    meta, body = split_frontmatter(source)
    origins = table_sources[0][source[:len(source) - len(body)].count("\n"):] if table_sources else None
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
        before_embeds = body
        body = dialects.resolve_embeds(body, base=base_dir, vault=vault, stats=stats,
                                       attachments=c.markdown_attachments,
                                       media=getattr(c, "media_treatment", "link"),
                                       comments=c.markdown_comments)
        if stats.embed_stamps and body != before_embeds:
            # Expanded notes can introduce rows that belong to a different file.
            origins = None
    from . import pdfembed
    pdf_embeds: dict[str, str] = {}
    body = pdfembed.expand_pdf_embeds(body, base_dir, stats,
                                      dpi=int(getattr(c, "pdf_embed_dpi", 144) or 144),
                                      placeholders=pdf_embeds)
    if obsidian and c.markdown_tasks:
        body = dialects.convert_checkboxes(body)
    margin_inline = str(getattr(c, "inline_footnote_style", "endnote")) == "margin"
    if margin_inline:
        try:
            note_width = float(getattr(c, "sidenote_width_mm", 34.0) or 34.0)
        except (TypeError, ValueError):
            note_width = 34.0
        available = max(0.0, getattr(geom, "column_w_mm", 0.0) - 4.0)
        if available <= 0 or note_width > available:
            margin_inline = False
            stats.markdown_warnings.append(
                f"Inline footnotes kept as endnotes: sidenote width {note_width:g} mm does "
                f"not fit the {getattr(geom, 'column_w_mm', 0):g} mm column.")
        else:
            body = dialects.convert_inline_notes(body)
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
    if origins is not None and len(origins) != body.count("\n") + 1:
        origins = None
    body, table_captions, figure_captions = _caption_lines(
        body, stats, include_tables=c.markdown_tables, line_origins=origins)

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
              .enable(["strikethrough"]))
    if c.markdown_tables:
        parser.enable("table")
    else:
        parser.disable("table")
    if c.markdown_math != "source":
        parser.use(dollarmath_plugin)

        def math_source(_renderer, tokens, index, _options, _env):
            if c.markdown_math == "hide":
                return ""
            token = tokens[index]
            if c.markdown_math == "mathml":
                from latex2mathml.converter import convert

                try:
                    if len(token.content) <= 4096:
                        display = "block" if token.block else "inline"
                        return convert(token.content, display=display)
                except (ValueError, KeyError, IndexError, RecursionError):
                    pass
                except Exception as error:
                    if type(error).__module__ != "latex2mathml.exceptions":
                        raise
            stats.markdown_warnings.append("Equation printed as source.")
            tag, delimiter = ("pre", "$$") if token.block else ("code", "$")
            return f'<{tag} class="mdp-math-source">{delimiter}{_html.escape(token.content)}{delimiter}</{tag}>'

        parser.add_render_rule("math_inline", math_source)
        parser.add_render_rule("math_block", math_source)
    if c.footnotes:
        parser.use(footnote_plugin)
    parser.use(deflist_plugin)
    if getattr(c, "named_blocks", True):
        _use_named_blocks(parser)
    if (gfm or obsidian) and getattr(c, "markdown_emoji", True):
        from .emoji import emoji_plugin

        emoji_plugin(parser, stats)
    if obsidian:
        dialects.inline_plugin(parser, stats=stats, wikilinks=c.markdown_wikilinks)
    _reference_plugin(parser)
    if getattr(c, "sidenotes", False) or margin_inline:
        _sidenote_plugin(parser, job, stats)
    renderer = _code_renderer(geom, job, style, stats, code_base_pt)
    parser.add_render_rule("fence", renderer)
    parser.add_render_rule("code_block", renderer)
    if origins:
        from .source_map import register_table_sources

        register_table_sources(parser, origins, table_sources[1], table_sources[2])
    markup = parser.render(body)
    for token, figure_html in pdf_embeds.items():
        if f"<p>{token}</p>" in markup:
            markup = markup.replace(f"<p>{token}</p>", figure_html)
        else:
            markup = markup.replace(token, figure_html)
    if getattr(c, "named_blocks", True):
        markup = _named_classes(markup)
    if (gfm or obsidian) and c.markdown_alerts:
        markup = dialects.render_callouts(markup, stats)

    if c.markdown_tasks:
        markup = _tasks(markup, stats, style=getattr(c, "task_style", "box"),
                        visibility=getattr(c, "task_visibility", "all"))
    table_widths = _table_widths(body)
    markup = _tables(markup, job, geom, stats, widths=table_widths, captions=table_captions)
    markup = _figures(markup, job, figure_captions)
    markup = _bibliography(markup, job)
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
    from .cssbuild.patterns import pattern_classes
    classes.extend(pattern_classes(job))
    main_open = f'<main class="{" ".join(classes)}">' if classes else "<main>"
    # A forced page break inside a multi-column container can be demoted to
    # a column break. Keep top-level page fences outside the column context.
    markup = markup.replace("<!--mdprint-page-->", "</main>" + _BREAK + main_open)
    markup_out = main_open + prelude + markup + "</main>"
    from .proof_inspection import annotate_roles

    markup_out = annotate_roles(markup_out)
    # the caller needs the outline (PDF bookmarks) and the front matter (PDF metadata)
    stats.outline = [[level, label] for level, _slug, label in outline]
    stats.outline_ids = [slug for _level, slug, _label in outline]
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

