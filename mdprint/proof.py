"""A proof sheet for the print shop: the ink, the ruler, the trim and what exactly was set.

The page a printer asks for before a run.  It answers four questions on paper:

* is the black really black, and are the document's inks what the style claims (swatches)?
* is 100 mm really 100 mm on this output (a ruler you can hold against it)?
* where is the trim, and which margins/binding were used (corner marks and the digest)?
* did the fonts actually embed (the font list, read back out of the built PDF)?

Everything is drawn with PyMuPDF, so the sheet is a normal PDF with real (measurable) marks —
not a screenshot of a preview.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

import pymupdf as fitz

from . import __version__
from .colour import to_rgb
from .cssbuild import css_variables
from .geometry import Geometry
from .paper import PT_PER_MM
from .spec import Job
from .styles import Style

#: the variables worth printing as a swatch, in the order a printer reads them
SWATCH_VARS = ("--mdp-ink", "--mdp-accent", "--mdp-muted", "--mdp-rule", "--mdp-head-bg",
               "--mdp-code-bg", "--mdp-table-line", "--mdp-link")

MARGIN_MM = 18.0
HELV = "helv"
BOLD = "hebo"
MONO = "cour"


def _ink(colour: str | None) -> tuple[float, float, float] | None:
    """A `var(--mdp-x)`-style value or a hex string → a 0..1 RGB triple, else None."""
    if not colour:
        return None
    text = str(colour).strip()
    if text.startswith("var("):
        return None
    rgb = to_rgb(text)
    return None if rgb is None else tuple(c / 255 for c in rgb)


def build_proof_sheet(job: Job, style: Style, geom: Geometry, *, out_pdf: str | Path,
                      logical_pages: int = 0, sheets: int = 0,
                      print_pdf: str | Path | None = None,
                      generated: _dt.date | None = None) -> Path:
    """Write the proof sheet and return its path.

    `print_pdf` (optional) is read for its font list, so the sheet states what really ended
    up in the file rather than what was asked for.
    """
    out = Path(out_pdf)
    width, height = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
    doc = fitz.open()
    page = doc.new_page(width=width, height=height)
    left, top = MARGIN_MM * PT_PER_MM, MARGIN_MM * PT_PER_MM
    right, bottom = width - left, height - top
    y = top

    def line(text: str, size: float = 9.0, *, font: str = HELV, gap: float = 1.8,
             indent: float = 0.0, colour: tuple[float, float, float] = (0.08, 0.08, 0.09),
             where: float | None = None) -> None:
        nonlocal y
        page.insert_text((left + indent, (y if where is None else where) + size),
                         text, fontsize=size, fontname=font, color=colour)
        y += size + gap

    # ------------------------------------------------------------------ heading
    line(f"mdprint {__version__} — proof sheet", 16.0, font=BOLD, gap=3.0)
    # a fixed date under PDF_REPRODUCIBLE, so a proof sheet can be diffed like any output
    from .pdfops import fixed_dates

    stamp = generated.isoformat() if generated else (
        fixed_dates().get("date") or _dt.date.today().isoformat())
    line(f"{stamp} · mode {job.mode} · style {style.id} ({style.name}) · "
         f"base {style.base_pt():.2f} pt", 9.0, colour=(0.32, 0.32, 0.36), gap=8.0)

    # ------------------------------------------------------------------ inks
    variables = dict((name, (value, source))
                     for name, value, source in css_variables(job, style, geom))
    line("Inks", 11.0, font=BOLD, gap=2.5)
    swatch_w = swatch_h = 14.0 * PT_PER_MM
    x = left
    drawn = 0
    for name in SWATCH_VARS:
        value = variables.get(name, ("", ""))[0]
        rgb = _ink(value)
        if rgb is None:
            continue
        rect = fitz.Rect(x, y, x + swatch_w, y + swatch_h)
        page.draw_rect(rect, color=(0.55, 0.55, 0.6), width=0.4)
        page.draw_rect(rect, color=rgb, fill=rgb, width=0.2)
        page.insert_text((x, y + swatch_h + 7.0), name.removeprefix("--mdp-"),
                         fontsize=6.0, fontname=MONO, color=(0.25, 0.25, 0.3))
        page.insert_text((x, y + swatch_h + 13.0), value, fontsize=6.0, fontname=MONO,
                         color=(0.45, 0.45, 0.5))
        x += swatch_w + 4.0 * PT_PER_MM
        drawn += 1
        if drawn % 4 == 0:                    # four to a row
            x = left
            y += swatch_h + 20.0
    if drawn % 4:
        y += swatch_h + 20.0
    y += 4.0

    # ------------------------------------------------------------------ ruler
    line("Scale check — this line is exactly 100 mm.  Measure it.", 11.0, font=BOLD, gap=4.0)
    ruler_y = y + 8.0
    end = left + 100.0 * PT_PER_MM
    page.draw_line(fitz.Point(left, ruler_y), fitz.Point(end, ruler_y),
                   color=(0.1, 0.1, 0.12), width=0.8)
    shape = page.new_shape()
    for millimetre in range(0, 101):
        if millimetre % 10:
            continue
        tick = 4.0 if millimetre % 50 == 0 else 2.4
        shape.draw_line(fitz.Point(left + millimetre * PT_PER_MM, ruler_y),
                        fitz.Point(left + millimetre * PT_PER_MM, ruler_y - tick))
        if millimetre % 50 == 0:
            page.insert_text((left + millimetre * PT_PER_MM - 4.0, ruler_y - 7.0),
                             str(millimetre), fontsize=6.0, fontname=MONO,
                             color=(0.3, 0.3, 0.34))
    shape.finish(color=(0.1, 0.1, 0.12), width=0.6)
    shape.commit()
    y = ruler_y + 14.0

    # ------------------------------------------------------------------ fonts
    line("Fonts in the built PDF", 11.0, font=BOLD, gap=2.5)
    fonts: list[str] = []
    if print_pdf and Path(print_pdf).is_file():
        built = fitz.open(print_pdf)
        seen = set()
        for number in range(min(4, built.page_count)):
            for font in built[number].get_fonts(full=True):
                name = str(font[3])
                if name not in seen:
                    seen.add(name)
                    fonts.append(name)
        built.close()
    for name in fonts or ["(no built PDF given)"]:
        line(f"· {name}", 8.0, font=MONO, gap=0.8)
    y += 4.0

    # ------------------------------------------------------------------ digest
    line("Settings", 11.0, font=BOLD, gap=2.5)
    top_m, right_m, bottom_m, left_m = geom.margins
    rows = [
        ("logical pages", f"{logical_pages}" if logical_pages else "—"),
        ("sheets", f"{sheets}" if sheets else "—"),
        ("sheet paper", f"{geom.sheet_w_mm:.1f} x {geom.sheet_h_mm:.1f} mm "
                        f"({geom.sheet_paper})"),
        ("grid", f"{geom.cols} x {geom.rows} per face, duplex={geom.duplex}"),
        ("page box", f"{geom.page_w_mm:.1f} x {geom.page_h_mm:.1f} mm"),
        ("margins T,R,B,L", f"{top_m:.1f}, {right_m:.1f}, {bottom_m:.1f}, {left_m:.1f} mm"),
        ("binding margin", f"{getattr(geom, 'binding_mm', 0.0):.1f} mm inner "
                           f"(@page :left/:right)"),
        ("printer inset", f"{getattr(job.sheet, 'sheet_margin_mm', 0.0):.1f} mm"),
        ("marks / guides", f"{job.sheet.marks} / {job.sheet.guides}"),
        ("columns", f"{geom.content_columns} x {geom.column_gap_mm:.1f} mm gap"),
        ("text", f"{'justified' if job.content.justify else 'ragged right'}, "
                 f"hyphens {job.content.hyphenate}, wrap {job.content.text_wrap}, "
                 f"widows/orphans {job.content.widows}/{job.content.orphans}"),
        ("code", f"scale {job.content.code_scale:g}, autofit {job.content.code_autofit}, "
                 f"colour {'on' if job.content.highlight else 'off'} "
                 f"({job.content.highlight_theme})"),
        ("output", f"{Path(str(out)).name}"),
    ]
    for label, value in rows:
        page.insert_text((left, y + 8.0), label, fontsize=8.0, fontname=HELV,
                         color=(0.32, 0.32, 0.36))
        page.insert_text((left + 34.0 * PT_PER_MM, y + 8.0), value, fontsize=8.0,
                         fontname=MONO, color=(0.08, 0.08, 0.09))
        y += 11.5
    y += 6.0

    # ------------------------------------------------------------------ marks
    arm = 3.0 * PT_PER_MM
    for x, ycorner, sx, sy in ((left, top, 1, 1), (right, top, -1, 1),
                               (left, bottom, 1, -1), (right, bottom, -1, -1)):
        page.draw_line(fitz.Point(x, ycorner), fitz.Point(x + sx * arm, ycorner),
                       color=(0.1, 0.1, 0.12), width=0.5)
        page.draw_line(fitz.Point(x, ycorner), fitz.Point(x, ycorner + sy * arm),
                       color=(0.1, 0.1, 0.12), width=0.5)
    page.insert_text((left, bottom + 6.0),
                     "Corner marks sit on the trim (the page edge).  Printed at 100 %: "
                     "no 'fit to page'.", fontsize=7.0, fontname=HELV,
                     color=(0.32, 0.32, 0.36))
    doc.set_metadata({"title": f"{Path(str(out)).stem} — mdprint proof sheet",
                      "subject": f"mdprint {__version__} proof sheet for {style.id}"})
    from .pdfops import stamp_dates

    stamp_dates(doc)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    return out
