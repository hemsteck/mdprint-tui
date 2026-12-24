"""Engine behaviour, @page and property-level rules emitted with every stylesheet."""
from __future__ import annotations

from ..geometry import Geometry
from ..spec import Job
from .values import _fmt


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
