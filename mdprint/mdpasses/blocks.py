"""Task lists, bibliography, named blocks, references and sidenotes."""
from __future__ import annotations

from .common import (
    _LINK_TAG,
    _REFERENCE,
    _SIDENOTE_OPEN,
    _SLUG,
    NAMED_BLOCKS,
    Job,
    RenderStats,
    _html,
    re,
    unicodedata,
)


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return _SLUG.sub("-", t.lower()).strip("-") or "section"


def _tasks(markup: str, stats: RenderStats, *, style: str = "box",
           visibility: str = "all") -> str:
    """`- [x]` becomes a drawn box (or a glyph/plain mark) with optional state filtering."""
    states = {
        "x": ("mdp-done-item", "mdp-done"),
        "-": ("mdp-cancelled-item", "mdp-cancelled"),
        "/": ("mdp-progress-item", "mdp-progress"),
        "?": ("mdp-question-item", "mdp-question"),
    }

    def repl(m):
        raw = m.group(1)
        state = raw.lower()
        stats.tasks += 1
        extra, box_extra = states.get(state, ("", ""))
        hidden = ((visibility == "hide-checked" and state == "x")
                  or (visibility == "hide-unchecked" and state == " "))
        cls = " ".join(part for part in (
            "mdp-task", extra, "mdp-task-hidden" if hidden else "") if part)
        if style == "glyph":
            glyph = "☑" if state == "x" else "☐"
            return f'<li class="{cls}"><span class="mdp-task-glyph">{glyph}</span> '
        if style == "plain":
            return f'<li class="{cls}"><span class="mdp-task-mark">[{raw}]</span> '
        box = " ".join(part for part in ("mdp-box", box_extra) if part)
        return f'<li class="{cls}"><span class="{box}"></span>'

    return re.sub(r"<li>\[([ xX\-/?])\]\s*", repl, markup)


def _bibliography(markup: str, job: Job) -> str:
    """Append a References section collecting external links in first-appearance order."""
    if not getattr(job.content, "bibliography", False):
        return markup
    seen: set[str] = set()
    entries: list[tuple[str, str]] = []
    for match in _LINK_TAG.finditer(markup):
        url = _html.unescape(match.group(1)).strip()
        if not url.lower().startswith(("http://", "https://")):
            continue
        if url in seen:
            continue
        seen.add(url)
        label = _html.unescape(re.sub(r"<[^>]+>", "", match.group(2))).strip()
        entries.append((url, label if label and label != url else ""))
    if not entries:
        return markup
    items = []
    for url, label in entries:
        escaped_url = _html.escape(url)
        if label:
            items.append(f'<li><a href="{escaped_url}">{_html.escape(label)}</a> '
                         f'<span class="mdp-ref-url">{escaped_url}</span></li>')
        else:
            items.append(f'<li><a href="{escaped_url}">{escaped_url}</a></li>')
    return (markup + '\n<section class="mdp-bibliography"><h2>References</h2>'
            '<ol class="mdp-bibliography-list">' + "".join(items) + "</ol></section>\n")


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


def canonical_label(label: str) -> str:
    """`fig:flow` and `figure:flow` are the same target; so are `tbl:` and `table:`.

    Both spellings are natural to type, and a reference that fails because the author wrote
    `figure:` where the caption said `fig:` would be a papercut, not a feature.
    """
    head, _, tail = str(label or "").partition(":")
    words = {"fig": "figure", "figure": "figure", "tbl": "table", "table": "table",
             "sec": "section", "section": "section"}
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
            kind = {"fig": "figure", "figure": "figure", "tbl": "table", "table": "table",
                    "sec": "section", "section": "section"}[match.group(1).lower()]
            token = state.push("mdp_ref", "", 0)
            token.content = f"{kind}:{match.group(2)}"
        state.pos = match.end()
        return True

    def render(_self, tokens, idx, _options, _env):
        return (f'<span class="mdp-ref" data-target="{_html.escape(tokens[idx].content)}"'
                f">?</span>")

    parser.inline.ruler.before("link", "mdp_ref", rule)
    parser.add_render_rule("mdp_ref", render)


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
