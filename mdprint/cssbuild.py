"""Compose the stylesheet: base + style + generated overrides + user CSS.

Resolution order (later wins, no !important needed):
  1. @font-face rules for locally dropped-in font files (css.font_dir)
  2. 00_base.css
  3. the selected style file
  4. the engine block: literal @page rule, behavioural rules, decoration
     switches, every :root override derived from the job spec
  5. css.extra_css_file, then css.extra_css (raw text)
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from . import provenance
from .geometry import Geometry
from .spec import Job
from .styles import Style, base_css_text, base_vars, strip_at_page
from .units import PT_PER_MM, css_len, css_relative, parse_mm

FONT_EXT = (".ttf", ".otf", ".woff2", ".woff")

# Style variables holding a single length that follow the typographic scale.
SCALED_LENGTH_VARS = (
    "--mdp-para-gap", "--mdp-block-gap", "--mdp-heading-gap-above",
    "--mdp-heading-gap-below", "--mdp-list-indent", "--mdp-list-step",
    "--mdp-list-gap", "--mdp-hr-gap",
)
# Style variables holding a whitespace list of lengths only.
SCALED_PAD_VARS = (
    "--mdp-cell-pad", "--mdp-code-pad", "--mdp-code-margin",
    "--mdp-inline-code-pad", "--mdp-h1-pad", "--mdp-h2-pad", "--mdp-h3-pad",
    "--mdp-quote-pad",
)

#: Length parsing lives in ``mdprint.units`` — one unit table for the whole program, so a
#: style variable and a CSS override cannot disagree about what "3" means.  The old names
#: stay as aliases because ``cssbuild.parse_len``/``parse_relative`` are used throughout
#: this module and may be imported by callers.
parse_len = css_len
parse_relative = css_relative


def _fmt(n: float) -> str:
    return f"{n:.4f}".rstrip("0").rstrip(".") or "0"


#: a bare hex colour as a human types it: "333", "1f3a5f", "3338"
BARE_HEX = re.compile(r"[0-9a-fA-F]{3,8}")


_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def box_value(text: str = "", uniform_mm: float | None = None) -> str:
    """A CSS box value (padding/margin) from "all the same" or "T,R,B,L".

    ``"1"`` → ``1mm`` (all sides) · ``"1,2,3,4"`` or ``"1 2 3 4"`` →
    ``1mm 2mm 3mm 4mm`` (top, right, bottom, left) · ``"1 2"`` → ``1mm 2mm``
    (vertical, horizontal — CSS's own two-value form).  Anything else is passed
    through verbatim, so a hand-written ``"0.12mm 0.2mm"``, ``"0.4em"`` or
    ``inherit`` keeps working.  No text and no uniform value → ``""`` (the style decides).
    """
    raw = str(text or "").strip()
    if raw:
        parts = [p for p in re.split(r"[,\s]+", raw) if p]
        if 1 <= len(parts) <= 4 and all(_NUMBER.fullmatch(p) for p in parts):
            return " ".join(f"{p}mm" for p in parts)
        return raw
    if uniform_mm is not None:
        return f"{_fmt(float(uniform_mm))}mm"
    return ""


def _css_value(raw) -> str:
    """A safe CSS value from something a human typed.

    A bare hex colour gets its ``#`` (typing ``1f3a5f`` should work), anything else passes
    through — a named colour, ``color-mix(…)``, ``var(--x)``, ``38em``.  A value that would
    escape the declaration it lands in (a stray ``;`` or ``}``) is dropped entirely:
    ``override_vars`` output is injected into a ``:root`` block, so it must not be able to
    close it.
    """
    text = str(raw or "").strip()
    if not text:
        return ""
    if any(bad in text for bad in (";", "{", "}")):
        return ""
    if BARE_HEX.fullmatch(text):
        return f"#{text}"
    return text


def _scale_single(value: str | None, factor: float) -> str | None:
    parsed = parse_len(value)
    if not parsed or factor == 1.0:
        return value if parsed or value is None else None
    n, unit = parsed
    return f"{_fmt(n * factor)}{unit}"


def _scale_list(value: str | None, factor: float) -> str | None:
    if not value or factor == 1.0:
        return value
    tokens = str(value).split()
    out: list[str] = []
    for tok in tokens:
        parsed = parse_len(tok)
        if not parsed:
            return None            # colours, var(), keywords: leave untouched
        n, unit = parsed
        out.append(f"{_fmt(n * factor)}{unit}")
    return " ".join(out)


# --------------------------------------------------------------------------- fonts
def _face_rules(font_dir: str | Path | None) -> str:
    """@font-face rules for every font file in a folder (family = file stem)."""
    if not font_dir:
        return ""
    d = Path(font_dir).expanduser()
    if not d.is_dir():
        raise FileNotFoundError(f"font_dir does not exist: {d}")
    rules: list[str] = []
    for f in sorted(d.iterdir()):
        if f.suffix.lower() not in FONT_EXT:
            continue
        stem = f.stem
        weight, style = "normal", "normal"
        low = stem.lower()
        for name, w in (("black", 900), ("heavy", 900), ("extrabold", 800),
                        ("semibold", 600), ("demibold", 600), ("medium", 500),
                        ("light", 300), ("thin", 200), ("bold", 700)):
            if name in low:
                weight = str(w)
                break
        if "italic" in low or "oblique" in low:
            style = "italic"
        family = re.sub(r"[-_](bold|italic|oblique|light|regular|medium|black|thin|"
                        r"semibold|extrabold|heavy|demibold)$", "", stem,
                        flags=re.I).replace("_", " ")
        uri = f.as_uri()
        rules.append(f'@font-face{{font-family:"{family}";src:url("{uri}");'
                     f"font-weight:{weight};font-style:{style};font-display:block;}}")
    return "\n".join(rules)


# ------------------------------------------------------------------------ @page
def at_page_rule(geom: Geometry) -> str:
    """The page box, with mirrored margins when the job binds.

    A bound book needs a wider *inner* margin, and CSS says it with the `:left`/`:right`
    page pseudo-classes (a left-hand page has the spine on its right).  The outer margin
    gives up exactly what the inner edge gains, so the type block keeps its width on both
    sides of the spread instead of the text getting narrower on alternates.
    """
    top, right, bottom, left = geom.margins
    rule = (f"@page {{ size: {_fmt(geom.page_w_mm)}mm {_fmt(geom.page_h_mm)}mm; "
            f"margin: {_fmt(top)}mm {_fmt(right)}mm {_fmt(bottom)}mm {_fmt(left)}mm; }}")
    binding = float(getattr(geom, "binding_mm", 0.0) or 0.0)
    if binding <= 0:
        return rule
    # the inner edge gains, the outer edge gives it back — but never more than leaves the
    # outer margin 2 mm of paper, or a big binding would push the type off the page
    give_back = min(binding, max(0.0, min(left, right) - 2.0))
    if give_back <= 0:
        return rule
    return (rule
            + f"\n/* binding: {_fmt(give_back)}mm of extra inner margin */\n"
              f"@page :left  {{ margin: {_fmt(top)}mm {_fmt(right + give_back)}mm "
              f"{_fmt(bottom)}mm {_fmt(left - give_back)}mm; }}\n"
              f"@page :right {{ margin: {_fmt(top)}mm {_fmt(right - give_back)}mm "
              f"{_fmt(bottom)}mm {_fmt(left + give_back)}mm; }}")


def behaviour_rules(job: Job) -> str:
    """Small switches that are a property, not a custom property (they cannot live in :root).

    `text-wrap: pretty` is Chromium 117+ (and ignored elsewhere): it lets the breaker avoid
    a one-word last line, which is the 2025 answer to "no stranded lines" that plain
    widows/orphans cannot express.
    """
    wrap = str(getattr(job.content, "text_wrap", "auto") or "auto")
    if wrap in ("", "auto"):
        return ""
    if wrap == "balance":
        target = "h1, h2, h3, h4, h5, h6, figcaption, li > p:first-child"
    else:                                    # pretty: running prose
        target = "p, li, dd, blockquote p, figcaption"
    return f"\n/* text-wrap: {wrap} */\n{target} {{ text-wrap: {wrap}; }}"


ENGINE_BEHAVIOUR = """
/* --- engine behaviour (works with or without 00_base.css) ---------------- */
*{box-sizing:border-box}
html,body{margin:0;padding:0}
main .mdp-span{column-span:all;break-inside:avoid;max-width:100%}
/* A widened table may use only part of the text width: N columns plus the N-1 gaps.
   `column-span:all` is the browser's only way out of the column flow, so the graded
   width is what makes a 2-of-4 span possible — text does not run beside it. */
main .mdp-span-2{width:calc(2*var(--mdp-column-width) + var(--mdp-column-gap))}
main .mdp-span-3{width:calc(3*var(--mdp-column-width) + 2*var(--mdp-column-gap))}
main .mdp-span-4{width:calc(4*var(--mdp-column-width) + 3*var(--mdp-column-gap))}
main .mdp-span-5{width:calc(5*var(--mdp-column-width) + 4*var(--mdp-column-gap))}
main .mdp-span-6{width:calc(6*var(--mdp-column-width) + 5*var(--mdp-column-gap))}
main .mdp-span-7{width:calc(7*var(--mdp-column-width) + 6*var(--mdp-column-gap))}
main .mdp-span-8{width:calc(8*var(--mdp-column-width) + 7*var(--mdp-column-gap))}
pre.mdp-code{white-space:pre;break-inside:avoid;overflow-wrap:normal;word-break:normal;
  hyphens:none;font-family:var(--mdp-code-block-font,var(--mdp-mono-font));tab-size:var(--mdp-tab-size,4)}
pre.mdp-code.mdp-wrap{white-space:pre-wrap;overflow-wrap:anywhere}
pre.mdp-code.mdp-long{break-inside:auto}
pre.mdp-code.mdp-wide{column-span:all}
pre.mdp-code>code{font:inherit;white-space:inherit;padding:0;background:transparent}
code,pre,kbd,samp{font-family:var(--mdp-mono-font)}
.mdp-wide-glyph{display:inline-block;width:2ch;white-space:nowrap;vertical-align:baseline}
/* TOC page numbers: keep the number on its entry's line, pushed to the right edge. */
nav.mdp-toc li{display:flex;justify-content:space-between;align-items:baseline;gap:1em}
nav.mdp-toc .mdp-toc-page{font-variant-numeric:tabular-nums;white-space:nowrap}
nav.mdp-toc .mdp-toc-title{font-size:1.05em;margin:0 0 .15mm;padding:0;background:none;border:0;break-after:avoid;bookmark-level:none}
h1,h2,h3,h4,h5,h6{break-after:var(--mdp-keep-heading,avoid)}
p.mdp-dropcap::first-letter{font-size:var(--mdp-dropcap-size,2.6em);
  line-height:var(--mdp-dropcap-leading,.82);font-weight:var(--mdp-dropcap-weight,700);
  color:var(--mdp-dropcap-color,currentColor);font-family:var(--mdp-dropcap-font,inherit);
  float:left;padding:0 .08em 0 0}
figure{break-inside:var(--mdp-keep-figure,avoid);margin:var(--mdp-block-gap,0.3mm) 0}
figcaption{font-size:var(--mdp-figure-size,.82em);color:var(--mdp-figure-color,var(--mdp-ink-2));
  font-style:var(--mdp-figure-style,italic);margin-top:.1mm}
tr,li{break-inside:avoid}
blockquote{break-inside:var(--mdp-keep-quote,avoid)}
/* break-inside is safe as a variable; a page break inside main's columns is not. */
table{break-inside:var(--mdp-table-break,auto)}
table{width:100%;border-collapse:collapse;margin:var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) 0}
table.mdp-table-wrap-left{float:left;width:48%;margin:var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) 0}
table.mdp-table-wrap-right{float:right;width:48%;margin:var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) 0 var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm))}
td.mdp-num,th.mdp-num{text-align:right;font-variant-numeric:tabular-nums}
td.mdp-center,th.mdp-center{text-align:center}
li.mdp-task{list-style:none}
ul,ol{font-size:var(--mdp-list-size,1em);break-inside:var(--mdp-keep-list,auto)}
.mdp-box{display:inline-block;width:1.6mm;height:1.6mm;border:0.35pt solid currentColor;
  margin-right:0.5mm;vertical-align:-0.1mm}
li.mdp-done-item>.mdp-box{background:currentColor}
img{max-width:calc(100% * var(--mdp-img-scale,1));height:auto}
main.mdp-plain-headings h1,main.mdp-plain-headings h2,main.mdp-plain-headings h3{
  background:none;border-left:0;border-bottom:0.3pt solid #999;padding:0}
main.mdp-no-decoration h1,main.mdp-no-decoration h2,main.mdp-no-decoration h3,
main.mdp-no-decoration h4{background:none!important;border:0!important;padding:0!important}
main.mdp-nobox h1,main.mdp-nobox h2,main.mdp-nobox h3,main.mdp-nobox blockquote,
main.mdp-nobox pre.mdp-code,main.mdp-nobox table,main.mdp-nobox th,main.mdp-nobox td{
  background:transparent!important;border:0!important}
main.mdp-numbered{counter-reset:mdp-sec mdp-sub}
main.mdp-numbered h2{counter-increment:mdp-sec;counter-reset:mdp-sub}
main.mdp-numbered h2::before{content:counter(mdp-sec) "  "}
main.mdp-numbered h3{counter-increment:mdp-sub}
main.mdp-numbered h3::before{content:counter(mdp-sec) "." counter(mdp-sub) "  "}
"""


def _rule_from_spec(kind: str, style: Style) -> str | None:
    """Column rule declaration derived from the spec choice."""
    if kind == "style":
        return None
    if kind == "none":
        return "0"
    return {"hairline": "0.18pt", "solid": "0.4pt", "dashed": "0.3pt"}.get(kind, "0.18pt")


def _rule_style(kind: str, style: Style) -> str | None:
    if kind == "dashed":
        return "dashed"
    if kind in ("hairline", "solid"):
        return "solid"
    return None


def override_vars(job: Job, style: Style, geom: Geometry, *, include_raw: bool = True) -> dict[str, str]:
    """The effective :root override map for a job."""
    c = job.content
    out: dict[str, str] = {}
    f = geom.scale if c.scale_spacing else 1.0
    # One knob for the vertical rhythm, multiplied into the same factor "scale spacing too"
    # uses: the spacing preset (a shape the eye reads as tighter or airier) and the
    # everything-bigger knob both scale the gaps, and an explicit gap field still wins.
    knob = {"tight": 0.85, "airy": 1.35, "normal": 1.0,
            "style": 1.0}.get(str(getattr(c, "spacing_preset", "style")), 1.0)
    if getattr(c, "scale_all", None):
        knob *= float(c.scale_all)
    f *= knob
    fs = geom.scale
    base = base_vars()

    def val(name: str, default: str | None = None) -> str | None:
        """Style value, else the 00_base.css default."""
        return style.var(name) or base.get(name) or default

    out["--mdp-page-w"] = f"{_fmt(geom.page_w_mm)}mm"
    out["--mdp-page-h"] = f"{_fmt(geom.page_h_mm)}mm"
    out["--mdp-margin-t"] = f"{_fmt(geom.margins[0])}mm"
    out["--mdp-margin-r"] = f"{_fmt(geom.margins[1])}mm"
    out["--mdp-margin-b"] = f"{_fmt(geom.margins[2])}mm"
    out["--mdp-margin-l"] = f"{_fmt(geom.margins[3])}mm"
    out["--mdp-columns"] = str(geom.content_columns)
    out["--mdp-column-gap"] = f"{_fmt(geom.column_gap_mm)}mm"
    #: one column's width: lets CSS size a widened table to N columns (`--mdp-span-N`)
    out["--mdp-column-width"] = f"{_fmt(geom.column_w_mm)}mm"
    out["--mdp-column-fill"] = "balance" if c.balance_columns else "auto"

    rule_w = _rule_from_spec(c.column_rule, style)
    if rule_w is not None:
        out["--mdp-column-rule-width"] = rule_w
    rule_s = _rule_style(c.column_rule, style)
    if rule_s:
        out["--mdp-column-rule-style"] = rule_s
    if c.column_rule != "style":
        out["--mdp-column-rule-color"] = val("--mdp-ink-3", "#999999")

    # ---- body
    body_pt = c.body_size_pt if c.body_size_pt else style.base_pt() * fs
    if getattr(c, "scale_all", None):
        # "everything bigger": the em-based sizes (code, tables, quotes) and the heading
        # ratios follow the body size by themselves, which is why this is one line
        body_pt *= float(c.scale_all)
    out["--mdp-body-size"] = f"{_fmt(body_pt)}pt"
    if c.leading:
        out["--mdp-leading"] = _fmt(c.leading)
    if c.weight:
        out["--mdp-body-weight"] = str(int(c.weight))
    if c.body_font:
        out["--mdp-body-font"] = c.body_font
    if c.mono_font:
        out["--mdp-mono-font"] = c.mono_font
    out["--mdp-text-align"] = "justify" if c.justify else "left"
    if str(getattr(c, "text_direction", "ltr") or "ltr").lower().startswith("r"):
        # RTL: `text-align: left` would still push the text to the physical left, so the
        # engine's own default flips with the writing direction (only the default does — an
        # explicit choice is an explicit choice).  The base stylesheet uses logical sides
        # (padding-inline-start, border-inline-start), so lists, quotes, TOC and rules flip
        # by themselves once dir="rtl" is on the document.
        if not c.justify:
            out["--mdp-text-align"] = "right"
    out["--mdp-hyphens"] = "auto" if c.hyphenate else "none"
    out["--mdp-tab-size"] = str(int(c.tab_size))
    out["--mdp-img-scale"] = _fmt(c.image_scale)

    # ---- typography refinements (item: top styling features) — emitted only when
    # they differ from the base 00_base.css defaults, so the variable table keeps
    # showing unchanged values as "the base default"
    if c.widows is not None:
        # None = "the stylesheet decides": the base says 3, a style may say 2.  Comparing
        # against a hard-coded 2 here meant a job silently overrode every style that chose
        # its own value — and changing the base default broke it without a word.
        out["--mdp-widows"] = str(int(c.widows))
    if c.orphans is not None:
        out["--mdp-orphans"] = str(int(c.orphans))
    if c.small_caps:
        out["--mdp-small-caps"] = "small-caps"
    if c.letter_spacing:
        out["--mdp-letter-spacing"] = str(c.letter_spacing)
    banding = {"shade": "var(--mdp-shade-2)",
               "accent": "color-mix(in srgb, var(--mdp-accent) 12%, transparent)"}
    if c.table_banding in banding:
        out["--mdp-row-stripe"] = banding[c.table_banding]
    if c.table_spacing:
        out["--mdp-table-spacing"] = str(c.table_spacing)

    # ---- finishing: rules, numbering, keeps, footnotes, list/definition styling ----------
    rule = "var(--mdp-table-line, currentColor)"
    # `style` keeps whatever the stylesheet decides; anything else states it outright
    rules = {"none": ("0", "0"), "rows": (f"1px solid {rule}", "0"),
             "cols": ("0", f"1px solid {rule}"),
             "all": (f"1px solid {rule}", f"1px solid {rule}")}
    if str(c.table_rules) in rules:
        horizontal, vertical = rules[str(c.table_rules)]
        out["--mdp-table-rule-h"] = horizontal
        out["--mdp-table-rule-v"] = vertical
    number_style = {"arabic": "decimal", "alpha": "lower-alpha", "roman": "lower-roman"}
    out["--mdp-list-numbers"] = number_style.get(str(c.list_numbers), "decimal")
    if c.list_item_gap_mm:
        # a length field is written as value+unit by hand: `css_len()` parses "(1.5, 'pt')",
        # it does not format one (the tuple reached the stylesheet as a tuple, once)
        out["--mdp-item-gap"] = f"{_fmt(float(c.list_item_gap_mm))}mm"
    if str(c.dl_style) in ("inline", "none"):
        out["--mdp-dl-display"] = str(c.dl_style)
    if str(c.dl_style) == "inline":
        # `display:inline` on the list alone changes nothing on paper: dt/dd are block boxes
        # and each still starts a line (measured — identical baselines before this was added)
        out["--mdp-dl-item-display"] = "inline"
    # keeps: `avoid` is what a printed page wants; the switch is there to turn it off
    out["--mdp-keep-heading"] = "avoid" if c.keep_headings_with_next else "auto"
    out["--mdp-keep-figure"] = "avoid" if c.keep_figures_together else "auto"
    out["--mdp-keep-quote"] = "avoid" if c.keep_quotes_together else "auto"
    out["--mdp-keep-list"] = "avoid" if c.keep_lists_together else "auto"
    out["--mdp-footnote-numbers"] = number_style.get(str(c.footnote_numbers), "decimal")
    out["--mdp-footnote-sep"] = "block" if c.footnote_separator else "none"

    # ---- relative content scaling (heading ladder, code, tables, lists, quotes)
    for name in ("--mdp-h1-scale", "--mdp-h2-scale", "--mdp-h3-scale", "--mdp-h4-scale",
                 "--mdp-h5-scale", "--mdp-h6-scale"):
        parsed = parse_relative(val(name, "1"))
        b = parsed[0] if parsed else 1.0
        out[name] = _fmt(b * c.headings_scale)

    code_parsed = parse_len(val("--mdp-code-size"))
    code_base = (code_parsed[0] if code_parsed else style.base_pt() * 0.7) * fs * c.code_scale
    out["--mdp-code-size"] = f"{_fmt(c.code_block_pt or code_base)}pt"
    if c.code_block_font:
        out["--mdp-code-block-font"] = c.code_block_font
    out["--mdp-code-leading"] = val("--mdp-code-leading", "1.06")
    inline = parse_relative(val("--mdp-inline-code-size"))
    if inline:
        out["--mdp-inline-code-size"] = f"{_fmt(inline[0] * c.inline_code_scale)}{inline[1]}"

    table = parse_relative(val("--mdp-table-size"))
    if table:
        out["--mdp-table-size"] = f"{_fmt(table[0] * c.table_scale)}{table[1]}"
    quote = parse_relative(val("--mdp-quote-size"))
    if quote:
        out["--mdp-quote-size"] = f"{_fmt(quote[0] * c.quote_scale)}{quote[1]}"

    # ---- rhythm
    gap = c.para_gap_mm
    if gap is not None:
        # An explicit/preset value wins even when it happens to equal the spec default;
        # only an untouched default rides the rhythm knob.
        if provenance.is_default(job, "content.para_gap_mm"):
            gap = float(gap) * knob
        out["--mdp-para-gap"] = f"{_fmt(gap)}mm"
    elif f != 1.0:
        v = _scale_single(val("--mdp-para-gap"), f)
        if v:
            out["--mdp-para-gap"] = v
    hgap = c.heading_gap_mm if c.heading_gap_mm is not None else None
    if hgap is not None:
        out["--mdp-heading-gap-above"] = f"{_fmt(hgap)}mm"
        out["--mdp-heading-gap-below"] = f"{_fmt(hgap * 0.55)}mm"
    elif f != 1.0:
        for name in ("--mdp-heading-gap-above", "--mdp-heading-gap-below",
                     "--mdp-block-gap", "--mdp-hr-gap"):
            v = _scale_single(val(name), f)
            if v:
                out[name] = v
    if c.list_indent_mm is not None:
        out["--mdp-list-indent"] = f"{_fmt(c.list_indent_mm)}mm"
    if c.list_step_mm is not None:
        out["--mdp-list-step"] = f"{_fmt(c.list_step_mm)}mm"
    if c.list_scale != 1.0 or f != 1.0:
        # the list's *text* too — scaling only the indent and the 0.07mm gap made the
        # control look dead next to the code/table/quote multipliers
        if c.list_scale != 1.0:
            out["--mdp-list-size"] = f"{_fmt(c.list_scale)}em"
        for name in ("--mdp-list-indent", "--mdp-list-step", "--mdp-list-gap"):
            if name in out:
                continue
            v = _scale_single(val(name), f * c.list_scale)
            if v:
                out[name] = v
    if c.first_line_indent_mm:
        out["--mdp-first-indent"] = f"{_fmt(c.first_line_indent_mm)}mm"
    if f != 1.0:
        for name in SCALED_PAD_VARS:
            if name in out:
                continue
            v = _scale_list(val(name), f)
            if v:
                out[name] = v

    # ---- ink, accent and the rest of the exposed style variables -------------
    # Every one of these is a variable the styles already tune (styles/CONTRACT.md), so a
    # value here recolours the whole document at once instead of style by style.
    for name, raw in (
            ("--mdp-ink", c.ink_color),
            ("--mdp-ink-2", c.muted_color),
            ("--mdp-accent", c.accent_color),
            ("--mdp-rule", c.rule_color),
            ("--mdp-heading-color", c.heading_color),
            ("--mdp-marker-color", c.marker_color),
            ("--mdp-code-bg", c.code_bg),
            ("--mdp-code-ink", c.code_ink),
            ("--mdp-link-color", c.link_color),
            ("--mdp-hr-color", c.hr_color),
            ("--mdp-quote-bg", c.quote_bg),
            ("--mdp-head-bg", c.head_bg),
    ):
        value = _css_value(raw)
        if value:
            out[name] = value
    if c.heading_font:
        out["--mdp-heading-font"] = _css_value(c.heading_font)
    if c.heading_weight:
        out["--mdp-heading-weight"] = str(int(c.heading_weight))
    if c.heading_leading:
        out["--mdp-heading-leading"] = _fmt(c.heading_leading)
    if c.heading_transform in ("none", "uppercase", "small-caps"):
        out["--mdp-heading-transform"] = c.heading_transform
    if c.heading_gap_below_mm is not None:
        out["--mdp-heading-gap-below"] = f"{_fmt(c.heading_gap_below_mm)}mm"
    if c.measure:
        out["--mdp-measure"] = _css_value(c.measure)
    if c.font_features:
        out["--mdp-font-features"] = _css_value(c.font_features)

    markers = {"disc": "disc", "square": "square", "dash": '"–"', "dot": '"·"',
               "none": "none"}
    if c.list_marker in markers:
        out["--mdp-marker-char"] = markers[c.list_marker]

    code_borders = {
        "none": {"--mdp-code-border-left": "0"},
        "left": {"--mdp-code-border-left": "0.48pt solid var(--mdp-ink-3)",
                 "--mdp-code-border": "0"},
        "full": {"--mdp-code-border": "0.4pt solid var(--mdp-ink-3)",
                 "--mdp-code-border-left": "0"},
    }
    for name, value in code_borders.get(str(c.code_border), {}).items():
        out[name] = value

    if c.cell_pad or c.cell_pad_mm is not None:
        out["--mdp-cell-pad"] = box_value(c.cell_pad, c.cell_pad_mm)
    if c.code_pad or c.code_pad_mm is not None:
        out["--mdp-code-pad"] = box_value(c.code_pad, c.code_pad_mm)
    if c.quote_pad or c.quote_pad_mm is not None:
        out["--mdp-quote-pad"] = box_value(c.quote_pad, c.quote_pad_mm)
    if c.block_gap_mm is not None:
        value = float(c.block_gap_mm)
        if provenance.is_default(job, "content.block_gap_mm"):
            value *= knob
        out["--mdp-block-gap"] = f"{_fmt(value)}mm"
    if c.table_layout in ("fixed", "auto"):
        out["--mdp-table-layout"] = c.table_layout
    if c.keep_tables_together:
        out["--mdp-table-break"] = "avoid"
    out["--mdp-table-heading"] = (
        "table-header-group" if getattr(c, "table_repeat_headers", True) else "table-row-group")
    row_break = str(getattr(c, "table_row_break", "avoid") or "avoid")
    if row_break == "auto":
        out["--mdp-table-row-break"] = "auto"

    # ---- raw user variables win over everything derived above
    # A baseline grid snaps body leading to whole grid lines and rounds the main
    # vertical gaps to the same grid.  Zero leaves every value untouched.
    grid_mm = float(getattr(c, "baseline_grid_mm", 0) or 0)
    if grid_mm > 0:
        grid_pt = grid_mm * PT_PER_MM
        factor = out.get("--mdp-leading") or val("--mdp-leading", "1.13")
        try:
            factor = float(factor)
        except (TypeError, ValueError):
            factor = 1.13
        lines = max(1, math.ceil(body_pt * factor / grid_pt - 1e-9))
        out["--mdp-leading"] = _fmt(lines * grid_pt / body_pt)
        gaps = [("--mdp-para-gap", "0.8mm")]
        if bool(getattr(c, "baseline_snap_floats", True)):
            gaps.append(("--mdp-block-gap", "0.9mm"))
        if bool(getattr(c, "baseline_snap_headings", True)):
            gaps.extend((("--mdp-heading-gap-above", "1.2mm"),
                         ("--mdp-heading-gap-below", "0.6mm")))
        for name, fallback in gaps:
            raw = out.get(name) or val(name, fallback)
            try:
                gap_mm = float(parse_mm(str(raw)))
            except (ValueError, TypeError):
                continue
            steps = max(0 if gap_mm <= 0 else 1, round(gap_mm / grid_mm))
            out[name] = f"{_fmt(steps * grid_mm)}mm"
    if include_raw:
        for variables in (c.variables, job.css.variables):
            out.update((custom_property_name(key), str(value))
                       for key, value in (variables or {}).items())
    return out


def custom_property_name(key: str) -> str:
    return key if key.startswith("--") else f"--mdp-{key}"


def _vars_block(variables: dict[str, str]) -> str:
    if not variables:
        return ""
    body = "".join(f"\n  {k}: {v};" for k, v in variables.items())
    return f":root {{{body}\n}}"


def effective_vars(job: Job, style: Style, geom: Geometry) -> dict[str, str]:
    """The variable table as the renderer will see it: base, style, then the job's overrides.

    `override_vars` answers a different question — what this *job* states — which is why a
    font check built on it stayed silent for every catalogue style: their faces come from the
    style file, not from an override.  Anything asking "what will actually be used?" wants this.
    """
    return {name: value for name, value, _source in css_variables(job, style, geom)}


def build_css(job: Job, style: Style, geom: Geometry, *,
              include_base: bool | None = None) -> str:
    """Full stylesheet text for a job."""
    return assemble_stylesheet(*stylesheet_parts(job, style, geom, include_base=include_base))


def assemble_stylesheet(foundation, engine) -> str:
    parts = [text for _, text in foundation] + ["\n".join(text for _, text in engine)]
    return "\n\n".join(p for p in parts if p.strip()) + "\n"


def stylesheet_parts(job: Job, style: Style, geom: Geometry, *, include_base: bool | None = None):
    """Ordered, labeled stylesheet fragments shared by the renderer and CSS workspace."""
    include_base = (not job.css.disable_base_css) if include_base is None else include_base
    foundation = []
    faces = _face_rules(job.css.font_dir)
    if faces:
        foundation.append(("Font folder", "/* --- locally embedded font files (css.font_dir) --- */\n" + faces))
    if include_base:
        foundation.append(("Base stylesheet", "/* --- 00_base.css --- */\n"
                           + strip_at_page(base_css_text(style.path.parent if style.path else None))))
    if not job.css.disable_style_css:
        foundation.append(("Selected style", f"/* --- style: {style.id} {style.name} --- */\n"
                           + strip_at_page(style.text)))

    engine = [("Generated rules", text) for text in
              (at_page_rule(geom), behaviour_rules(job), ENGINE_BEHAVIOUR.strip())]
    if job.renderer == "vivliostyle":
        from .flow import CSS

        engine.append(("Generated rules", CSS.strip()))
    overrides = _vars_block(override_vars(job, style, geom))
    if overrides:
        engine.append(("Job settings", "/* --- job overrides (spec) --- */\n" + overrides))
    from .typography import module_rules, typography_rules
    typography = typography_rules(job.content)
    if typography:
        engine.append(("Typography", typography))
    for scope, text in job.css.module_css.items():
        engine.append((f"Module · {scope}", module_rules(scope, text)))
    if job.css.extra_css_file:
        p = Path(job.css.extra_css_file).expanduser()
        if not p.is_file():
            raise FileNotFoundError(f"extra_css_file not found: {p}")
        engine.append(("CSS file", f"/* --- extra_css_file: {p.name} --- */\n"
                       + p.read_text(encoding="utf-8")))
    if job.css.extra_css.strip():
        engine.append(("Inline CSS", "/* --- extra_css (user) --- */\n" + job.css.extra_css.strip()))
    return foundation, engine


def css_summary(job: Job, style: Style, geom: Geometry) -> list[tuple[str, str]]:
    """(variable, effective value) pairs for the GUI's live CSS inspector."""
    return [(name, value) for name, value, _source in css_variables(job, style, geom)]


def css_variables(job: Job, style: Style, geom: Geometry) -> list[tuple[str, str, str]]:
    """(name, effective value, source) for every CSS variable that can apply.

    ``source`` says where the value comes from, which is what makes a style that is
    *missing* a setting visible:

    ``setting``  the job/geometry computes it (page size, margins, body size, …)
    ``style``    the selected stylesheet declares it
    ``default``  nothing sets it — the shared base stylesheet's default applies

    The last group is the interesting one: those rows show what a style leaves to the
    foundation, so the GUI can print the default and mark it as such.
    """
    from .styles import base_vars
    defaults = dict(base_vars())
    style_vars = dict(style.variables)
    computed = dict(override_vars(job, style, geom))
    rows: list[tuple[str, str, str]] = []
    for name in sorted(set(defaults) | set(style_vars) | set(computed)):
        if name in computed:
            value, source = computed[name], "setting"
        elif name in style_vars:
            value, source = style_vars[name], "style"
        else:
            value, source = defaults[name], "default"
        rows.append((name, str(value), source))
    return rows
