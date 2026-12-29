"""Table/caption/figure/heading passes and footnote label cleanup."""
from __future__ import annotations

from .blocks import canonical_label, slugify
from .common import (
    _BREAK,
    _CAPTION_LABEL,
    _CAPTION_LINE,
    _FIGURE_LINE,
    _NUMERIC,
    TAGS,
    Geometry,
    Job,
    RenderStats,
    _html,
    re,
)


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


def split_caption_label(text: str) -> tuple[str, str]:
    """`The flow {#fig:flow}` → ("The flow", "fig:flow").

    The label rides at the end of a caption rather than on the image, because a caption is
    where a `Table:`/`Figure:` line already says everything else about the object.
    """
    match = _CAPTION_LABEL.search(text or "")
    if not match:
        return (text or "").strip(), ""
    return text[:match.start()].strip(), match.group("label")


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
    section_refs: dict[str, str] = {}
    sec_count = sub_count = 0
    for heading in re.finditer(r"<h([23])[^>]*>(.*?)</h\1>", markup, re.S):
        level = int(heading.group(1))
        raw = heading.group(2)
        label_match = _CAPTION_LABEL.search(raw)
        if level == 2:
            sec_count += 1
            sub_count = 0
            number = str(sec_count)
        else:
            sub_count += 1
            number = f"{sec_count}.{sub_count}"
        if label_match:
            section_refs[canonical_label(label_match.group("label"))] = f"Section {number}"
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
        if target in section_refs:
            return section_refs[target]
        number = numbers.get(target, "")
        if number and mode != "off":
            return number
        if number:
            # the target exists but carries no printed number, because numbering is off
            stats.reference_warnings.append(f"@{target}: caption numbers are off")
        else:
            stats.reference_warnings.append(f"reference not found: @{target}")
        return "?"

    stats.references_found = len(numbers) + len(section_refs)
    return re.sub(r'<span class="mdp-ref" data-target="([^"]*)">\?</span>', reference, numbered)


def _is_image_only(line: str) -> bool:
    """A line whose whole content is one image (`![alt](url)`)."""
    return bool(re.fullmatch(r"\s*!\[[^\]]*\]\([^)]*\)\s*", line or ""))


def _caption_lines(source: str, stats: RenderStats, *, include_tables=True,
                   line_origins=None) -> tuple[str, dict[int, str], dict[int, str]]:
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
        if include_tables and index + 1 < len(lines) and "|" in line and _is_delimiter_row(lines[index + 1]):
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
    if line_origins is not None:
        line_origins[:] = [origin for origin, wanted in zip(line_origins, keep) if wanted]
    return "\n".join(line for line, wanted in zip(lines, keep) if wanted), \
        table_captions, figure_captions


def _auto_colgroup(block: str, job, geom, span: int, counts: list[int]) -> str:
    """Measured column widths for ``Column sizing = auto``.

    Widths are computed from cell text (font metrics), the per-column min/max
    fields and optional delimiter-dash weights.  Returns an empty string for an
    empty/unreadable table; overflow is handled by the solver's emergency
    fallback so a build never fails on a very wide table.
    """
    import pymupdf as fitz

    from ..measure import DocumentParser, Table, elements
    from ..paper import PT_PER_MM
    from ..table_columns import solve_widths

    parser = DocumentParser()
    parser.feed(block)
    node = next(elements(parser.root, {"table"}), None)
    if node is None:
        return ""
    table = Table.read(node)
    rows = table.column_rows()
    if not rows:
        return ""
    c = job.content
    font = fitz.Font("hebo")
    table_pt = max(2.0, float(c.body_size_pt or 7.5) * 0.92 * float(c.table_scale or 1))
    columns = max(1, int(getattr(geom, "content_columns", 1) or 1))
    if c.table_wrap in ("left", "right"):
        available = 0.48 * geom.column_w_mm * PT_PER_MM
    else:
        span = max(1, min(int(span or 1), columns))
        available = (span * geom.column_w_mm
                     + max(0, span - 1) * geom.column_gap_mm) * PT_PER_MM
    min_mm = max(0.0, float(getattr(c, "table_column_min_mm", 0.0) or 0.0))
    max_mm = max(0.0, float(getattr(c, "table_column_max_mm", 31.75) or 31.75))
    solution = solve_widths(
        rows, font, table_pt, available,
        column_min_pt=min_mm * PT_PER_MM if min_mm > 0 else None,
        column_max_pt=max_mm * PT_PER_MM,
        max_column_pt=max_mm * PT_PER_MM,
        dash_weights=counts if (counts and c.table_width_from_dashes) else None,
        strict=False)
    if not solution.widths:
        return ""
    return "<colgroup>" + "".join(
        f'<col style="width:{percent:.3f}%">' for percent in solution.percents
    ) + "</colgroup>"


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
        # Explicit table width: auto grades by table columns (below); column/half/full
        # force a span independent of the table's column count.  A floated table always
        # stays one column (column-span and float conflict in Chromium) and wins over
        # the global table width strategy.
        width_mode = str(getattr(c, "table_span", "auto") or "auto")
        span = min(ncols, geom.content_columns) if ncols else 0
        effective_span = 1
        if c.table_wrap in ("left", "right"):
            classes = f' class="mdp-table-wrap-{c.table_wrap}"'
            effective_span = 1
        elif width_mode in ("full", "half", "column"):
            columns = geom.content_columns
            if width_mode == "full":
                span = max(1, columns)
            elif width_mode == "half":
                span = max(1, (columns + 1) // 2)
            else:
                span = 1
            effective_span = max(1, span)
            if span > 1 and columns > 1:
                grade = f" mdp-span-{span}" if span < columns else ""
                classes = f' class="mdp-span{grade} mdp-table-wide"'
                stats.wide_tables += 1
                stats.span_widths.append(span)
        elif (job.renderer != "vivliostyle" and c.span_wide_tables and geom.content_columns > 1
                and ncols >= max(2, c.span_min_table_cols)):
            # the full width needs no width rule: `table{width:100%}` already spans it
            grade = f" mdp-span-{span}" if span < geom.content_columns else ""
            classes = f' class="mdp-span{grade} mdp-table-wide"'
            effective_span = max(1, span)
            stats.wide_tables += 1
            stats.span_widths.append(span)
        elif (c.span_wide_tables and geom.content_columns > 1
              and ncols >= max(2, c.span_min_table_cols)):
            effective_span = max(1, min(ncols, geom.content_columns))
        if c.table_layout == "auto":
            colgroup = _auto_colgroup(block, job, geom, effective_span, counts)
        if not colgroup and counts and c.table_width_from_dashes:
            # the dashes of the delimiter row as a proportion of the type width: a
            # discoverable hint, and the only one plain Markdown gives you
            total = sum(counts) or 1
            colgroup = "<colgroup>" + "".join(
                f'<col style="width:{value / total * 100:.3f}%">' for value in counts
            ) + "</colgroup>"
        weights = (f' data-mdp-col-weights="{",".join(str(value) for value in counts)}"'
                   if counts and c.table_width_from_dashes else "")
        return f"<table{classes}{weights}>{colgroup}{caption}" + block[len("<table>"):]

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

    ``toc_pages`` maps a heading ID to the page it lands on; while it is missing the
    page column is filled with a fixed-width placeholder, so the TOC keeps its height and
    the real numbers cannot shift the layout when they are filled in later.
    """
    entries: list[tuple[int, str, str]] = []
    seen: set[str] = set()
    suffixes: dict[str, int] = {}
    # `chapter_breaks` cannot be a CSS `break-before: page` on h1: every element lives
    # inside `main`, which is a multicol container even at one column, and Chromium
    # demotes a page break there to a *column* break.  The column-spanning break element
    # (the same one the ```pagebreak fence emits) puts the break back into page context.
    break_before_h1 = bool(job.content.chapter_breaks)
    divider_pages = bool(getattr(job.content, "chapter_dividers", False))
    seen_h1 = False

    def repl(m):
        nonlocal seen_h1
        level, inner = int(m.group(1)), m.group(2)
        heading_label = _CAPTION_LABEL.search(inner)
        if heading_label:
            inner = inner[:heading_label.start()].rstrip()
        label = re.sub(r"<[^>]+>", "", inner)
        label = _html.unescape(label).strip()
        base = slug = slugify(label)
        next_suffix = suffixes.get(base, 1)
        while slug in seen:
            slug = f"{base}-{next_suffix}"
            next_suffix += 1
        suffixes[base] = next_suffix
        seen.add(slug)
        entries.append((level, slug, label))
        prefix = ""
        suffix = ""
        classes = ""
        if level == 1 and divider_pages:
            if seen_h1:
                prefix = _BREAK
            classes = ' class="mdp-chapter-divider"'
            suffix = _BREAK
            seen_h1 = True
        elif level == 1 and break_before_h1:
            if seen_h1:                  # the first chapter starts the document anyway
                prefix = _BREAK
            seen_h1 = True
        return f'{prefix}<h{level} id="{slug}"{classes}>{inner}</h{level}>{suffix}'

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
                value = "00" if toc_pages is None else toc_pages.get(slug, toc_pages.get(label, "??"))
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
