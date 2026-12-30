"""Batch sheet-nesting optimizer (item 136): pack short jobs onto shared imposed sheets."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field


@dataclass
class NestPage:
    job: str
    page: int
    width_mm: float
    height_mm: float


@dataclass
class Placement:
    job: str
    page: int
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float
    rotated: bool = False


@dataclass
class SidePlan:
    side: str
    placements: list[Placement] = field(default_factory=list)


@dataclass
class SheetPlan:
    index: int
    sides: list[SidePlan] = field(default_factory=list)


@dataclass
class NestReport:
    sheets: list[SheetPlan]
    pages: int
    sheets_before: int
    sheets_after: int
    sheets_saved: int
    waste_before_m2: float
    waste_after_m2: float
    waste_saved_m2: float
    waste_percent: float
    cost_before: float
    cost_after: float
    cost_saved: float
    settings: dict = field(default_factory=dict)

    def as_dict(self):
        return asdict(self)


def _fit_side(items, sheet_w, sheet_h, margin, gutter, allow_rotation=True):
    """Shelf-pack items with bleed already applied; return (placements, leftover)."""
    usable_w = max(0.0, sheet_w - 2 * margin)
    usable_h = max(0.0, sheet_h - 2 * margin)
    ordered = sorted(
        enumerate(items), key=lambda pair: (-max(pair[1].height_mm, pair[1].width_mm), pair[0])
    )
    shelves = []  # {y, h, x, items}
    placements = []
    leftover = []
    for order_index, page in ordered:
        best = None
        for shelf in shelves:
            x_next = shelf["x"]
            if x_next + page.width_mm <= usable_w + 1e-6:
                candidate = (page.width_mm, page.height_mm, False)
                if shelf["h"] + 1e-6 >= page.height_mm:
                    best = (shelf, candidate)
                    break
                if (
                    allow_rotation
                    and page.height_mm <= usable_w - x_next + 1e-6
                    and page.width_mm <= shelf["h"] + 1e-6
                ):
                    best = (shelf, (page.height_mm, page.width_mm, True))
                    break
        if best is None:
            y = sum(shelf["h"] + (gutter if index else 0.0) for index, shelf in enumerate(shelves))
            # First try unrotated new shelf, then rotated.
            width, height, rotated = page.width_mm, page.height_mm, False
            if width > usable_w + 1e-6 and allow_rotation and height <= usable_w + 1e-6:
                width, height, rotated = height, width, True
            if width > usable_w + 1e-6 or y + height > usable_h + 1e-6:
                leftover.append((order_index, page))
                continue
            shelf = {"y": y, "h": height, "x": 0.0, "items": []}
            shelves.append(shelf)
            placement = Placement(
                page.job, page.page, margin + 0.0, margin + y, width, height, rotated
            )
            shelf["x"] = width + gutter
            shelf["items"].append(placement)
            placements.append(placement)
        else:
            shelf, (width, height, rotated) = best
            x = shelf["x"]
            placement = Placement(
                page.job, page.page, margin + x, margin + shelf["y"], width, height, rotated
            )
            shelf["x"] = x + width + gutter
            shelf["items"].append(placement)
            placements.append(placement)
    placements.sort(key=lambda item: (item.job, item.page))
    leftover_pages = [page for _, page in leftover]
    return placements, leftover_pages


def _pack_all(items, sheet_w, sheet_h, margin, gutter, bleed, duplex, allow_rotation=True):
    pages = []
    for item in items:
        pages.append(
            NestPage(
                item.job,
                item.page,
                float(item.width_mm) + 2 * bleed,
                float(item.height_mm) + 2 * bleed,
            )
        )
    remaining = list(pages)
    sheets = []
    while remaining:
        sides = []
        for side_name in ("front", "back") if duplex else ("front",):
            if not remaining:
                break
            placements, leftovers = _fit_side(
                remaining, sheet_w, sheet_h, margin, gutter, allow_rotation
            )
            sides.append(SidePlan(side_name, placements))
            remaining = leftovers
        if not sides or all(not side.placements for side in sides):
            break
        sheets.append(SheetPlan(len(sheets), sides))
    return sheets


def _sheets_one_job(
    page_count, sheet_w, sheet_h, margin, gutter, bleed, sample_w, sample_h, duplex
):
    items = [NestPage("job", index + 1, sample_w, sample_h) for index in range(page_count)]
    pages = [
        NestPage(item.job, item.page, item.width_mm + 2 * bleed, item.height_mm + 2 * bleed)
        for item in items
    ]
    per_side = len(_fit_side(pages, sheet_w, sheet_h, margin, gutter)[0]) or 1
    capacity = per_side * (2 if duplex else 1)
    return max(1, math.ceil(page_count / capacity)) if page_count else 0


def nest_batch(
    jobs,
    *,
    sheet_width_mm=320.0,
    sheet_height_mm=450.0,
    margin_mm=8.0,
    gutter_mm=4.0,
    bleed_mm=3.0,
    duplex=True,
    cost_per_sheet=0.0,
    allow_rotation=True,
):
    """Pack pages from multiple jobs onto shared sheets.

    ``jobs`` is an iterable of ``{'job': name, 'pages': int, 'width_mm': w, 'height_mm': h}`` or
    objects with attributes ``job``/``name``, ``pages``, ``width_mm``, ``height_mm``.
    Each job's page size is repeated for its page count; duplex uses front and back sides.
    """
    pages = []
    for job in jobs:
        if isinstance(job, dict):
            name = str(job.get("job", job.get("name", "")))
            count = int(job.get("pages", 0) or 0)
            width = float(job.get("width_mm", 210.0))
            height = float(job.get("height_mm", 297.0))
        else:
            name = str(getattr(job, "job", getattr(job, "name", "")))
            count = int(getattr(job, "pages", 0) or 0)
            width = float(getattr(job, "width_mm", 210.0))
            height = float(getattr(job, "height_mm", 297.0))
        for page in range(1, count + 1):
            pages.append(NestPage(name, page, width, height))
    sheets = _pack_all(
        pages,
        sheet_width_mm,
        sheet_height_mm,
        margin_mm,
        gutter_mm,
        bleed_mm,
        duplex,
        allow_rotation,
    )
    sheets_before = 0
    for job in jobs:
        if isinstance(job, dict):
            count = int(job.get("pages", 0) or 0)
            width = float(job.get("width_mm", 210.0))
            height = float(job.get("height_mm", 297.0))
        else:
            count = int(getattr(job, "pages", 0) or 0)
            width = float(getattr(job, "width_mm", 210.0))
            height = float(getattr(job, "height_mm", 297.0))
        sheets_before += _sheets_one_job(
            count,
            sheet_width_mm,
            sheet_height_mm,
            margin_mm,
            gutter_mm,
            bleed_mm,
            width,
            height,
            duplex,
        )
    used_area = sum((page.width_mm * page.height_mm) for page in pages)
    sheet_area = sheet_width_mm * sheet_height_mm
    sheets_after = len(sheets)
    gross_after = sheets_after * sheet_area * (1 if not duplex else 1)
    waste_after = max(0.0, gross_after - used_area)
    waste_before = max(0.0, sheets_before * sheet_area - used_area)
    waste_percent = round((waste_after / (gross_after or 1.0)) * 100.0, 2)
    cost_before = round(sheets_before * float(cost_per_sheet), 2)
    cost_after = round(sheets_after * float(cost_per_sheet), 2)
    return NestReport(
        sheets=sheets,
        pages=len(pages),
        sheets_before=sheets_before,
        sheets_after=sheets_after,
        sheets_saved=sheets_before - sheets_after,
        waste_before_m2=round(waste_before / 1_000_000.0, 4),
        waste_after_m2=round(waste_after / 1_000_000.0, 4),
        waste_saved_m2=round((waste_before - waste_after) / 1_000_000.0, 4),
        waste_percent=waste_percent,
        cost_before=cost_before,
        cost_after=cost_after,
        cost_saved=round(cost_before - cost_after, 2),
        settings={
            "sheet_width_mm": sheet_width_mm,
            "sheet_height_mm": sheet_height_mm,
            "margin_mm": margin_mm,
            "gutter_mm": gutter_mm,
            "bleed_mm": bleed_mm,
            "duplex": bool(duplex),
            "allow_rotation": bool(allow_rotation),
            "cost_per_sheet": cost_per_sheet,
        },
    )


def nesting_summary(report):
    return (
        f"{report.pages} page(s): {report.sheets_before} → {report.sheets_after} sheet(s), "
        f"saved {report.sheets_saved} sheet(s) · waste {report.waste_percent:.1f}% · "
        f"cost {report.cost_before:.2f} → {report.cost_after:.2f}"
    )


def report_dict(report):
    data = report.as_dict()
    data["summary"] = nesting_summary(report)
    return data


__all__ = [
    "NestPage",
    "NestReport",
    "Placement",
    "SheetPlan",
    "SidePlan",
    "nest_batch",
    "nesting_summary",
    "report_dict",
]
