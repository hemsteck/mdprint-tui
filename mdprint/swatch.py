"""Style swatches: a one-page sample typeset in a style, rasterised for the picker.

The GUI style list shows a rendered swatch so a style can be judged visually instead of
from its description.  Every swatch uses the same built-in sample document but the
*current* page size, columns, margins and typography, so it shows what the style would
do right now.  Renders are cached by a key derived from that state.
"""
from __future__ import annotations

import time
from pathlib import Path

from . import pipeline, presets
from .keys import stable_digest
from .spec import Job
from .styles import Style

#: Small document exercising every element a style treats differently.
SWATCH_TEXT = """---
title: Style sample
subtitle: Heading · Text · List · Table · Code
author: mdprint
---

# Typography sample

A paragraph in normal type, with *italics*, **bold** and `inline code`, plus a
[link](https://example.org) — enough text to judge line breaks, column width and
leading. The second sentence keeps going, so the column really is filled and the
texture becomes visible.

## Section two

1. First list item
2. Second item with `code`
3. Third item

> A quotation for checking indent, rule and background.

| Code | Value | Unit | Verdict |
|:--|--:|:--|:--|
| K-001 | 11.80 | bar | ok |
| K-002 | 91.20 | °C | check |
| K-003 | 4.48 | l/min | ok |

```python
def probe(lines=3):
    return [f"Line {i}" for i in range(lines)]
```

Closing sentence with a footnote[^1].

[^1]: Footnote markers are rendered as text.
"""


def sample_path(cache_dir: str | Path) -> Path:
    """Write (once) the sample Markdown a swatch is typeset from."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "style-sample.md"
    if not path.is_file() or path.read_text(encoding="utf-8") != SWATCH_TEXT:
        path.write_text(SWATCH_TEXT, encoding="utf-8")
    return path


def swatch_key(job: Job, style_id: str, *, tier: str = "exact") -> str:
    """Cache key for a style sample.

    ``exact`` (the pane): everything that changes the look of the sample page, so the
    sample always shows the current settings.

    ``catalogue`` (the style gallery): only what the gallery actually compares — the
    style, the paper/orientation and the column count.  Fiddling with body size,
    leading, margins or a CSS variable then leaves the 16 cards alone instead of
    re-rendering all of them.
    """
    sheet, content, css = job.sheet, job.content, job.css
    if tier == "catalogue":
        raw = "|".join(str(x) for x in (
            "catalogue", style_id, sheet.paper, sheet.orientation, content.columns,
            presets.STORE_VERSION,
        ))
    else:
        raw = "|".join(str(x) for x in (
            style_id, sheet.paper, sheet.orientation, content.columns,
            content.body_size_pt, content.leading, content.column_gap_mm,
            content.margins_mm, content.scale_override, content.auto_scale,
            content.heading_decoration, content.justify, content.body_font,
            content.mono_font, repr(sorted(content.variables.items())),
            repr(sorted(css.variables.items())), css.extra_css, css.font_dir,
            presets.STORE_VERSION,
        ))
    # a *stable* key: the sample cache is read on the next start, and Python salts
    # str hashing per process — `hash()` would miss every time (see mdprint/keys.py)
    return stable_digest(raw, digits=10)


def swatch_paths(job: Job, style: Style, cache_dir: str | Path,
                 style_id: str | None = None, *, tier: str = "exact") -> tuple[Path, Path]:
    """(pdf, png) cache paths for this style at the given tier."""
    cache_dir = Path(cache_dir)
    key = swatch_key(job, style_id or style.id, tier=tier)
    return cache_dir / f"swatch_{key}.pdf", cache_dir / f"swatch_{key}.png"


def swatch_png(job: Job, style: Style, cache_dir: str | Path, *,
               height_px: int = 420, force: bool = False,
               style_id: str | None = None, tier: str = "exact") -> Path:
    """Render (or reuse) a rasterised sample page for `style`.

    Returns the PNG path; the PDF it was rasterised from sits next to it.
    """
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    pdf_path, png_path = swatch_paths(job, style, cache_dir, style_id, tier=tier)
    if png_path.is_file() and not force:
        return png_path
    md = sample_path(cache_dir)
    source = pipeline.render_first_page(job, md, style=style,
                                        char_limit=len(SWATCH_TEXT) + 200,
                                        cache_dir=cache_dir)
    import pymupdf as fitz
    doc = fitz.open(str(source))
    try:
        page = doc[0]
        # dpi floor is low on purpose: a small swatch is still readable at 24 dpi
        dpi = max(24, min(400, round(height_px / page.rect.height * 72)))
        page.get_pixmap(dpi=dpi).save(png_path)
        pdf_path.write_bytes(source.read_bytes())
    finally:
        doc.close()
    return png_path


def swatch_pdf(job: Job, style: Style, cache_dir: str | Path,
               style_id: str | None = None, *, tier: str = "exact") -> Path:
    """The single-page PDF behind a swatch (rendering it if needed)."""
    cache_dir = Path(cache_dir)
    pdf_path, png_path = swatch_paths(job, style, cache_dir, style_id, tier=tier)
    if not pdf_path.is_file() or not png_path.is_file():
        swatch_png(job, style, cache_dir, style_id=style_id, tier=tier)
    return pdf_path


def prewarm(job: Job, cache_dir: str | Path, styles: list[Style],
            progress=None, should_stop=None) -> list[str]:
    """Render swatches for a list of styles. Returns the ids that are available."""
    done: list[str] = []
    for style in styles:
        if should_stop is not None and should_stop():
            break
        _, png = swatch_paths(job, style, cache_dir)
        if png.is_file():
            done.append(style.id)
            continue
        started = time.perf_counter()
        try:
            swatch_png(job, style, cache_dir)
            done.append(style.id)
            if progress:
                progress(style.id, time.perf_counter() - started)
        except Exception as exc:                     # keep pre-warming the rest
            if progress:
                progress(style.id, f"Error: {exc}")
    return done
