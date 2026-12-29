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
    rule = f'@page {{ size: {_fmt(geom.page_w_mm)}mm {_fmt(geom.page_h_mm)}mm; margin: {_fmt(top)}mm {_fmt(right)}mm {_fmt(bottom)}mm {_fmt(left)}mm; }}'
    binding = float(getattr(geom, 'binding_mm', 0.0) or 0.0)
    if binding <= 0:
        return rule
    give_back = min(binding, max(0.0, min(left, right) - 2.0))
    if give_back <= 0:
        return rule
    return rule + f'\n/* binding: {_fmt(give_back)}mm of extra inner margin */\n@page :left  {{ margin: {_fmt(top)}mm {_fmt(right + give_back)}mm {_fmt(bottom)}mm {_fmt(left - give_back)}mm; }}\n@page :right {{ margin: {_fmt(top)}mm {_fmt(right - give_back)}mm {_fmt(bottom)}mm {_fmt(left + give_back)}mm; }}'

def behaviour_rules(job: Job) -> str:
    """Small switches that are a property, not a custom property (they cannot live in :root).

    `text-wrap: pretty` is Chromium 117+ (and ignored elsewhere): it lets the breaker avoid
    a one-word last line, which is the 2025 answer to "no stranded lines" that plain
    widows/orphans cannot express.
    """
    wrap = str(getattr(job.content, 'text_wrap', 'auto') or 'auto')
    if wrap in ('', 'auto'):
        return ''
    if wrap == 'balance':
        target = 'h1, h2, h3, h4, h5, h6, figcaption, li > p:first-child'
    else:
        target = 'p, li, dd, blockquote p, figcaption'
    return f'\n/* text-wrap: {wrap} */\n{target} {{ text-wrap: {wrap}; }}'
ENGINE_BEHAVIOUR = '\n/* --- engine behaviour (works with or without 00_base.css) ---------------- */\n*{box-sizing:border-box}\nhtml,body{margin:0;padding:0}\nmain .mdp-span{column-span:all;break-inside:avoid;max-width:100%}\n/* A widened table may use only part of the text width: N columns plus the N-1 gaps.\n   `column-span:all` is the browser\'s only way out of the column flow, so the graded\n   width is what makes a 2-of-4 span possible — text does not run beside it. */\nmain .mdp-span-2{width:calc(2*var(--mdp-column-width) + var(--mdp-column-gap))}\nmain .mdp-span-3{width:calc(3*var(--mdp-column-width) + 2*var(--mdp-column-gap))}\nmain .mdp-span-4{width:calc(4*var(--mdp-column-width) + 3*var(--mdp-column-gap))}\nmain .mdp-span-5{width:calc(5*var(--mdp-column-width) + 4*var(--mdp-column-gap))}\nmain .mdp-span-6{width:calc(6*var(--mdp-column-width) + 5*var(--mdp-column-gap))}\nmain .mdp-span-7{width:calc(7*var(--mdp-column-width) + 6*var(--mdp-column-gap))}\nmain .mdp-span-8{width:calc(8*var(--mdp-column-width) + 7*var(--mdp-column-gap))}\npre.mdp-code{white-space:pre;break-inside:avoid;overflow-wrap:normal;word-break:normal;\n  hyphens:none;font-family:var(--mdp-code-block-font,var(--mdp-mono-font));tab-size:var(--mdp-tab-size,4)}\npre.mdp-code.mdp-wrap{white-space:pre-wrap;overflow-wrap:anywhere}\npre.mdp-code.mdp-long{break-inside:auto}\npre.mdp-code.mdp-wide{column-span:all}\npre.mdp-code>code{font:inherit;white-space:inherit;padding:0;background:transparent}\ncode,pre,kbd,samp{font-family:var(--mdp-mono-font)}\n.mdp-wide-glyph{display:inline-block;width:2ch;white-space:nowrap;vertical-align:baseline}\n/* TOC page numbers: keep the number on its entry\'s line, pushed to the right edge. */\nnav.mdp-toc li{display:flex;justify-content:space-between;align-items:baseline;gap:1em}\nnav.mdp-toc .mdp-toc-page{font-variant-numeric:tabular-nums;white-space:nowrap}\nnav.mdp-toc .mdp-toc-title{font-size:1.05em;margin:0 0 .15mm;padding:0;background:none;border:0;break-after:avoid;bookmark-level:none}\nh1,h2,h3,h4,h5,h6{break-after:var(--mdp-keep-heading,avoid)}\np.mdp-dropcap::first-letter{font-size:var(--mdp-dropcap-size,2.6em);\n  line-height:var(--mdp-dropcap-leading,.82);font-weight:var(--mdp-dropcap-weight,700);\n  color:var(--mdp-dropcap-color,currentColor);font-family:var(--mdp-dropcap-font,inherit);\n  float:left;padding:0 .08em 0 0}\nfigure{break-inside:var(--mdp-keep-figure,avoid);margin:var(--mdp-block-gap,0.3mm) 0}\nfigcaption{font-size:var(--mdp-figure-size,.82em);color:var(--mdp-figure-color,var(--mdp-ink-2));\n  font-style:var(--mdp-figure-style,italic);margin-top:.1mm}\ntr,li{break-inside:avoid}\nblockquote{break-inside:var(--mdp-keep-quote,avoid)}\n/* break-inside is safe as a variable; a page break inside main\'s columns is not. */\ntable{break-inside:var(--mdp-table-break,auto)}\ntable{width:100%;border-collapse:collapse;margin:var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) 0}\ntable.mdp-table-wrap-left{float:left;width:48%;margin:var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) 0}\ntable.mdp-table-wrap-right{float:right;width:48%;margin:var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) 0 var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm)) var(--mdp-table-spacing,var(--mdp-block-gap,0.3mm))}\ntd.mdp-num,th.mdp-num{text-align:right;font-variant-numeric:tabular-nums}\ntd.mdp-center,th.mdp-center{text-align:center}\nli.mdp-task{list-style:none}\nul,ol{font-size:var(--mdp-list-size,1em);break-inside:var(--mdp-keep-list,auto)}\n.mdp-box{display:inline-block;width:1.6mm;height:1.6mm;border:0.35pt solid currentColor;\n  margin-right:0.5mm;vertical-align:-0.1mm}\nli.mdp-done-item>.mdp-box{background:currentColor}\nimg{max-width:calc(100% * var(--mdp-img-scale,1));height:auto}\nmain.mdp-plain-headings h1,main.mdp-plain-headings h2,main.mdp-plain-headings h3{\n  background:none;border-left:0;border-bottom:0.3pt solid #999;padding:0}\nmain.mdp-no-decoration h1,main.mdp-no-decoration h2,main.mdp-no-decoration h3,\nmain.mdp-no-decoration h4{background:none!important;border:0!important;padding:0!important}\nmain.mdp-nobox h1,main.mdp-nobox h2,main.mdp-nobox h3,main.mdp-nobox blockquote,\nmain.mdp-nobox pre.mdp-code,main.mdp-nobox table,main.mdp-nobox th,main.mdp-nobox td{\n  background:transparent!important;border:0!important}\nmain.mdp-numbered{counter-reset:mdp-sec mdp-sub}\nmain.mdp-numbered h2{counter-increment:mdp-sec;counter-reset:mdp-sub}\nmain.mdp-numbered h2::before{content:counter(mdp-sec) "  "}\nmain.mdp-numbered h3{counter-increment:mdp-sub}\nmain.mdp-numbered h3::before{content:counter(mdp-sec) "." counter(mdp-sub) "  "}\n'
