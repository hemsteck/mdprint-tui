"""Sheet identification overlay: date/time plus job/sheet context.

One formatting and placement implementation for the imposed PDF and the sheet
map preview.  Kept Qt-free so tests and the builder can use it without PySide6.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import pymupdf as fitz

from .paper import PT_PER_MM

IDENTIFY_CHOICES = ("off", "compact", "verbose")
DEFAULT_IDENTIFY = "verbose"

FONT_PT = 4.4
LINE_MM = 2.0
INSET_X_MM = 2.0
BASELINE_MM = 1.2
COLOUR = (0.24, 0.24, 0.24)


def choice(job) -> str:
    value = str(getattr(getattr(job, "sheet", None), "sheet_identify", DEFAULT_IDENTIFY)
                or DEFAULT_IDENTIFY).strip().lower()
    return value if value in IDENTIFY_CHOICES else DEFAULT_IDENTIFY


def enabled(job) -> bool:
    return choice(job) != "off"


def build_stamp(job=None) -> str:
    """``YYYY-MM-DD HH:MM``; the reproducible build uses its fixed UTC date."""
    from .pdfops import fixed_dates, reproducible

    if reproducible():
        dates = fixed_dates()
        stamp = str(dates.get("creationDate") or "D:20000101000000Z")
        match = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})", stamp)
        if match:
            year, month, day, hour, minute = match.groups()
            return f"{year}-{month}-{day} {hour}:{minute}"
    return time.strftime("%Y-%m-%d %H:%M")


def job_title(job, fallback: str = "") -> str:
    if fallback:
        return str(fallback)
    inputs = getattr(job, "inputs", None) or []
    for item in inputs:
        name = Path(str(item)).stem
        if name:
            return name
    return "mdprint"


def format_pages(numbers) -> str:
    pages = sorted({int(number) for number in numbers if number})
    if not pages:
        return "—"
    parts: list[str] = []
    start = previous = pages[0]
    for number in pages[1:]:
        if number == previous + 1:
            previous = number
            continue
        parts.append(str(start) if start == previous else f"{start}–{previous}")
        start = previous = number
    parts.append(str(start) if start == previous else f"{start}–{previous}")
    return ", ".join(parts)


def pages_on_sheet(plan, sheet_index: int) -> list[int]:
    if not 0 <= int(sheet_index) < len(plan.sheets):
        return []
    return list(plan.sheets[int(sheet_index)].page_numbers())


def format_lines(job, plan, sheet_index: int, face_index: int = 0, *,
                 stamp: str | None = None, title: str | None = None,
                 renderer: str | None = None) -> list[str]:
    """The overlay text lines for one sheet face (empty when ``off``)."""
    mode = choice(job)
    if mode == "off":
        return []
    sheet_index = max(0, min(int(sheet_index), len(plan.sheets) - 1)) if plan.sheets else 0
    total = max(1, len(plan.sheets))
    number = sheet_index + 1
    pages = format_pages(pages_on_sheet(plan, sheet_index))
    stamp = stamp or build_stamp(job)
    if mode == "compact":
        return [f"{stamp} · sheet {number}/{total} · pages {pages}"]
    sheet = plan.sheets[sheet_index] if plan.sheets else None
    face = ""
    if sheet is not None and len(sheet.faces) > 1:
        names = ("Front", "Back")
        face = " · " + (names[face_index] if face_index < len(names)
                        else f"Face {face_index + 1}")
    style = ""
    effective = getattr(job, "effective_style_id", None)
    if callable(effective):
        style = str(effective() or "")
    if not style:
        style = str(getattr(job, "style_id", "") or "")
    if not style:
        try:
            from .styles import get_style
            style = str(get_style(job.css.style_id or None,
                                  job.css.style_dir or None).id or "")
        except (KeyError, OSError, ValueError, AttributeError, TypeError):
            style = ""
    renderer = renderer or str(getattr(job, "renderer", "auto") or "auto")
    duplex = "duplex" if getattr(plan.geom, "duplex", False) else "single-sided"
    title = job_title(job, title or "")
    return [
        f"{stamp} · {title}",
        f"Sheet {number}/{total}{face} · pages {pages} · {plan.mode} · "
        f"{style or 'style'} · {renderer} · {duplex}",
    ]


def _fit(text: str, max_width_mm: float, font_pt: float) -> str:
    width = max(0.0, float(max_width_mm))
    char_mm = max(0.1, float(font_pt) * 0.5 * 25.4 / 72.0)
    limit = max(4, int(width / char_mm))
    if len(text) <= limit:
        return text
    return text[:max(1, limit - 1)].rstrip() + "…"


def layout(job, plan, sheet_index: int, face_index: int = 0, *,
           stamp: str | None = None, title: str | None = None,
           renderer: str | None = None) -> list[dict]:
    """Placed lines in sheet millimetres from the top-left of the trim sheet."""
    lines = format_lines(job, plan, sheet_index, face_index, stamp=stamp,
                         title=title, renderer=renderer)
    if not lines:
        return []
    geom = plan.geom
    margin = max(0.0, float(getattr(job.sheet, "sheet_margin_mm", 0.0) or 0.0))
    x = margin + INSET_X_MM
    max_width = max(4.0, float(geom.sheet_w_mm) - 2.0 * x)
    base_y = float(geom.sheet_h_mm) - margin - BASELINE_MM
    count = len(lines)
    placed = []
    for index, line in enumerate(lines):
        placed.append({
            "text": _fit(line, max_width, FONT_PT),
            "x_mm": x,
            "baseline_mm": base_y - (count - 1 - index) * LINE_MM,
            "size_pt": FONT_PT,
        })
    return placed


def draw_page(page, job, plan, sheet_index: int, face_index: int = 0, *,
              stamp: str | None = None, title: str | None = None,
              renderer: str | None = None) -> int:
    """Stamp the identification lines onto one PDF page (selectable text)."""
    entries = layout(job, plan, sheet_index, face_index, stamp=stamp,
                     title=title, renderer=renderer)
    for entry in entries:
        page.insert_text(
            fitz.Point(entry["x_mm"] * PT_PER_MM, entry["baseline_mm"] * PT_PER_MM),
            entry["text"], fontname="helv", fontsize=entry["size_pt"],
            color=COLOUR, overlay=True)
    return len(entries)


def stamp_document(doc, plan, job, *, stamp: str | None = None,
                   title: str | None = None, renderer: str | None = None) -> int:
    """Stamp every imposed PDF page by walking the plan's sheet faces."""
    if not enabled(job) or doc is None or plan is None:
        return 0
    stamp = stamp or build_stamp(job)
    if title is None:
        title = str((doc.metadata or {}).get("title") or job_title(job))
    drawn = 0
    page_index = 0
    for sheet_index, sheet in enumerate(plan.sheets):
        for face_index in range(len(sheet.faces)):
            if page_index >= doc.page_count:
                break
            drawn += draw_page(doc[page_index], job, plan, sheet_index, face_index,
                               stamp=stamp, title=title, renderer=renderer)
            page_index += 1
    return drawn


__all__ = ["DEFAULT_IDENTIFY", "IDENTIFY_CHOICES", "build_stamp", "choice", "draw_page",
           "enabled", "format_lines", "format_pages", "job_title", "layout",
           "pages_on_sheet", "stamp_document"]
