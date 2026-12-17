"""Imposition: turn logical pages into printed sheets.

Modes
    pages    one logical page per sheet face (no reordering)
    nup       rows x cols logical pages per face, reading order, duplex aware
    booklet  saddle-stitch signature: cols must be even; leaves = cols/2 x rows
    zine / pocketfold
             fold templates from `folds` (one sheet per chunk of panels); `zine` is
             also the PocketMod (one cut), `pocketfold` is the gate fold (no cut)

The booklet formula reproduces the layout the original A7 droplet used for
A4 landscape / 16 pages per sheet / 4x2 grid (front row 0 = [16, 1, 14, 3] …)
and generalises it: leaf k (0-based, outermost first) carries the front pair
(S-2k, 1+2k) and the back pair (2+2k, S-1-2k), where S = pages per sheet.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import pymupdf as fitz

from . import marks, overlay, pdfops
from .geometry import Geometry
from .paper import PT_PER_MM

PAGE = int | None
FaceGrid = list[list[PAGE]]


@dataclass
class SheetPlan:
    index: int
    faces: list[FaceGrid]
    signature: int = 0

    def page_numbers(self) -> list[int]:
        return [p for face in self.faces for row in face for p in row if p]


@dataclass
class Plan:
    mode: str
    page_count: int
    padded: int
    per_sheet: int
    geom: Geometry
    sheets: list[SheetPlan] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    fold_lines: list[dict] = field(default_factory=list)
    cut_lines: list[dict] = field(default_factory=list)
    template_note: str = ""
    #: booklet creep: (sheet, face, row, col) -> mm the placed page moves toward the spine
    creep: dict = field(default_factory=dict)
    #: estimated spine thickness in mm (needs sheet.paper_thickness_mm)
    spine_mm: float = 0.0
    #: pages per signature when the booklet is split into several (0 = one signature)
    signature_pages: int = 0
    #: spine thickness of a single signature, in mm
    signature_spine_mm: float = 0.0
    signature_sizes: tuple[int, ...] = ()

    @property
    def sheet_count(self) -> int:
        return len(self.sheets)

    @property
    def blank_slots(self) -> int:
        total = sum(len(f) * len(f[0]) for s in self.sheets for f in s.faces)
        return total - sum(len(s.page_numbers()) for s in self.sheets)

    @cached_property
    def faces_by_page(self) -> dict[int, list[int]]:
        """One-based logical page to zero-based PDF faces."""
        mapping: dict[int, list[int]] = {}
        index = 0
        for sheet in self.sheets:
            for face in sheet.faces:
                for number in {number for row in face for number in row if number}:
                    mapping.setdefault(number, []).append(index)
                index += 1
        return mapping

    def as_dict(self) -> dict:
        return {
            "mode": self.mode, "page_count": self.page_count, "padded": self.padded,
            "per_sheet": self.per_sheet, "sheets": self.sheet_count,
            "faces_per_sheet": len(self.sheets[0].faces) if self.sheets else 0,
            "blank_slots": self.blank_slots, "notes": self.notes,
            "template_note": self.template_note,
        }


# --------------------------------------------------------------------------- helpers
def _empty_face(rows: int, cols: int) -> FaceGrid:
    return [[None for _ in range(cols)] for _ in range(rows)]


def _put(face: FaceGrid, row: int, col: int, page: PAGE) -> None:
    if 0 <= row < len(face) and 0 <= col < len(face[row]):
        face[row][col] = page


def _page_or_none(number: int, count: int) -> PAGE:
    return number if 1 <= number <= count else None


def pad_to(page_count: int, multiple: int) -> int:
    if multiple <= 0:
        return page_count
    return int(math.ceil(page_count / multiple) * multiple) if page_count else multiple


def booklet_creep_mm(job, leaves: int) -> float:
    """How far the innermost leaf is shifted toward the spine, in millimetres.

    Saddle-stitch creep (shingling): a folded signature pushes its inner leaves outward by
    roughly one sheet thickness per leaf inside them, so the printed pages no longer line
    up in the closed booklet.  An explicit ``sheet.creep_mm`` wins; otherwise
    ``sheet.paper_thickness_mm`` gives the physical estimate, ``(leaves - 1) * thickness``.
    Zero disables compensation.
    """
    explicit = float(getattr(job.sheet, "creep_mm", 0.0) or 0.0)
    if explicit:
        return abs(explicit)
    thickness = float(getattr(job.sheet, "paper_thickness_mm", 0.0) or 0.0)
    return max(0.0, thickness * max(0, leaves - 1))


# --------------------------------------------------------------------------- plans
def _plan_pages(page_count: int, geom: Geometry, job) -> Plan:
    pad_even = bool(getattr(job.sheet, "pad_to_even", True))
    padded = pad_to(page_count, 2) if (geom.duplex and pad_even) else page_count
    plan = Plan("pages", page_count, padded, 1, geom)
    step = 2 if geom.duplex else 1
    for start in range(0, max(padded, 0), step):
        faces_grid = [[[_page_or_none(start + 1, page_count)]]]
        if geom.duplex and start + 1 < padded:
            faces_grid.append([[_page_or_none(start + 2, page_count)]])
        plan.sheets.append(SheetPlan(len(plan.sheets), faces_grid))
    return plan


def _plan_nup(page_count: int, geom: Geometry, job) -> Plan:
    cols, rows, per_face = geom.cols, geom.rows, geom.pages_per_face
    per_sheet = geom.pages_per_sheet
    padded = pad_to(page_count, per_sheet)
    plan = Plan("nup", page_count, padded, per_sheet, geom)
    flip = job.sheet.flip
    for start in range(0, max(padded, 1), per_sheet):
        front = _empty_face(rows, cols)
        for i in range(per_face):
            r, c = divmod(i, cols)
            _put(front, r, c, _page_or_none(start + i + 1, page_count))
        faces = [front]
        if geom.duplex:
            back = _empty_face(rows, cols)
            for i in range(per_face):
                r, c = divmod(i, cols)
                if flip == "long":
                    pr, pc = rows - 1 - r, cols - 1 - c
                else:
                    pr, pc = r, cols - 1 - c
                _put(back, pr, pc, _page_or_none(start + per_face + i + 1, page_count))
            faces.append(back)
        plan.sheets.append(SheetPlan(len(plan.sheets), faces))
    return plan


def _plan_labels(page_count: int, geom: Geometry, job) -> Plan:
    """Every cell on every sheet gets the *same* page: labels, cards, name badges.

    What matters here is not how many pages the document has but how many copies of it the sheet
    needs, so `sheet.label_count` decides — a one-page document and 21 labels is a perfectly
    sensible request, and deriving the sheet count from `page_count` would print one label and
    twenty empty cells.  Page 1 is the label; the grid comes from `pages_per_sheet` exactly as in
    N-up (21 → 3 x 7 on A4), and the count is rounded up to whole sheets so the last sheet is
    filled with placeholders rather than cutting off mid-row.
    """
    cols, rows, per_face = geom.cols, geom.rows, geom.pages_per_face
    per_sheet = geom.pages_per_sheet
    sequential = job.sheet.label_fill == "sequential"
    wanted = page_count if sequential else int(job.sheet.label_count or per_sheet)
    skip = int(job.sheet.label_start_slot or 1) - 1
    padded = pad_to(wanted + skip, per_sheet)
    plan = Plan("labels", wanted, padded, per_sheet, geom)
    for start in range(0, max(padded, 1), per_sheet):
        faces = []
        for side in range(2 if geom.duplex else 1):
            face = _empty_face(rows, cols)
            for i in range(per_face):
                r, c = divmod(i, cols)
                slot = start + side * per_face + i - skip
                if 0 <= slot < wanted:
                    _put(face, r, c, slot + 1 if sequential else 1)
            faces.append(face)
        plan.sheets.append(SheetPlan(len(plan.sheets), faces))
    # the grid is a cut grid: every cell boundary is a cut, all the way across the sheet, so the
    # sheet can be guillotined in two passes.  `at` is a fraction of the sheet, as in the fold
    # modes' lines.
    for column in range(1, cols):
        plan.cut_lines.append({"kind": "cut", "orientation": "v", "at": column / cols,
                               "start": 0.0, "end": 1.0})
    for row in range(1, rows):
        plan.cut_lines.append({"kind": "cut", "orientation": "h", "at": row / rows,
                               "start": 0.0, "end": 1.0})
    contents = "one per logical page" if sequential else "all from page 1"
    plan.notes.append(f"{wanted} labels, {cols} × {rows} per face, {contents}. Cut on the grid lines.")
    return plan


def _plan_booklet(page_count: int, geom: Geometry, job) -> Plan:
    cols, rows = geom.cols, geom.rows
    if cols % 2:
        raise ValueError(f"booklet needs an even number of columns per face, got {cols}")
    per_face = geom.pages_per_face
    # Pages carried by one printed sheet: both sides when duplex, front only otherwise.
    S = geom.pages_per_sheet if geom.duplex else per_face
    leaves_per_face = per_face // 2          # one leaf spans two page cells
    leaf_cols, leaf_rows = cols // 2, rows
    if leaf_cols * leaf_rows != leaves_per_face:
        raise ValueError(
            f"booklet grid {cols}x{rows} does not form complete leaves "
            f"({leaf_cols * leaf_rows} leaves vs {leaves_per_face} expected)")
    padded = pad_to(page_count, S)
    desired = int(job.sheet.signature_pages or 0)
    capacity = min(padded, pad_to(desired, S)) if desired > 0 else padded
    starts = range(0, padded, capacity)
    equal = job.sheet.equal_signatures and len(starts) > 1
    sizes = tuple(capacity if equal else min(capacity, padded - base) for base in starts)
    plan = Plan("booklet", page_count, sum(sizes), S, geom, signature_sizes=sizes)
    if len(sizes) > 1:
        plan.signature_pages = capacity
    for signature, (base, sig) in enumerate(zip(starts, sizes), 1):
        sheets_per_sig = sig // S
        leaves_per_sig = sheets_per_sig * leaves_per_face
        innermost = booklet_creep_mm(job, leaves_per_sig)
        for local_sheet in range(sheets_per_sig):
            front = _empty_face(rows, cols)
            back = _empty_face(rows, cols)
            for leaf in range(leaves_per_face):
                # Nesting is local to the signature: its first sheet is the outermost of
                # that signature, so it carries the signature's first and last page.
                k = local_sheet * leaves_per_face + leaf
                lr, lc = divmod(leaf, leaf_cols)

                _put(front, lr, 2 * lc, _page_or_none(base + sig - 2 * k, page_count))
                _put(front, lr, 2 * lc + 1, _page_or_none(base + 1 + 2 * k, page_count))
                if geom.duplex:
                    _put(back, lr, cols - 2 - 2 * lc, _page_or_none(base + 2 + 2 * k, page_count))
                    _put(back, lr, cols - 1 - 2 * lc, _page_or_none(base + sig - 1 - 2 * k, page_count))
                if k and innermost:
                    amount = innermost * k / (leaves_per_sig - 1)
                    sheet_index = len(plan.sheets)
                    plan.creep[sheet_index, 0, lr, 2 * lc] = amount
                    plan.creep[sheet_index, 0, lr, 2 * lc + 1] = -amount
                    if geom.duplex:
                        plan.creep[sheet_index, 1, lr, cols - 2 - 2 * lc] = amount
                        plan.creep[sheet_index, 1, lr, cols - 1 - 2 * lc] = -amount
            faces = [front] + ([back] if geom.duplex else [])
            plan.sheets.append(SheetPlan(len(plan.sheets), faces, signature))
    # guides: cuts between leaves (both axes), fold down the middle of every leaf
    cell_w = 1.0 / cols
    cell_h = 1.0 / rows
    for i in range(1, leaf_cols):
        plan.cut_lines.append({"kind": "cut", "orientation": "v", "at": i * 2 * cell_w,
                               "start": 0.0, "end": 1.0})
    for j in range(1, leaf_rows):
        plan.cut_lines.append({"kind": "cut", "orientation": "h", "at": j * cell_h,
                               "start": 0.0, "end": 1.0})
    for i in range(leaf_cols):
        plan.fold_lines.append({"kind": "fold", "orientation": "v",
                                "at": (2 * i + 1) * cell_w, "start": 0.0, "end": 1.0})

    thickness = float(getattr(job.sheet, "paper_thickness_mm", 0.0) or 0.0)
    if thickness:
        plan.spine_mm = round(len(plan.sheets) * leaves_per_face * thickness, 2)
        plan.signature_spine_mm = round(max(sizes) // S * leaves_per_face * thickness, 2)
    if len(sizes) > 1:
        last = f"; last signature {sizes[-1]} pages" if sizes[-1] != capacity else ""
        plan.notes.append(
            f"{len(sizes)} signatures of up to {capacity} pages{last}. "
            "Print, fold and staple each group on its own.")
    return plan


def _plan_fold_mode(page_count: int, geom: Geometry, job) -> Plan:
    from . import folds  # imported lazily: fold maps are optional
    template_fn, kind = {
        "zine": (folds.zine_template, "zine"),
        "pocketfold": (folds.pocketfold_template, "pocketfold"),
    }[job.mode]
    slots = template_fn()
    n = len(slots)
    padded = pad_to(page_count, n)
    plan = Plan(job.mode, page_count, padded, n, geom)
    for start in range(0, max(padded, 1), n):
        sides: dict[int, FaceGrid] = {}
        for slot in slots:
            face = sides.setdefault(slot.side, _empty_face(geom.rows, geom.cols))
            _put(face, slot.row, slot.col,
                 _page_or_none(start + slot.offset + 1, page_count))
        plan.sheets.append(SheetPlan(len(plan.sheets), [sides[k] for k in sorted(sides)]))
    for g in folds.fold_guides(kind):
        item = dict(g)
        (plan.cut_lines if item.get("kind") == "cut" else plan.fold_lines).append(item)
    plan.template_note = getattr(folds, "TEMPLATE_NOTES", {}).get(kind, "")
    return plan


def build_plan(page_count: int, geom: Geometry, job) -> Plan:
    """Assign logical pages to sheet faces/cells for the job's mode."""
    if geom.mode == "pages":
        plan = _plan_pages(page_count, geom, job)
    elif geom.mode == "nup":
        plan = _plan_nup(page_count, geom, job)
    elif geom.mode == "labels":
        plan = _plan_labels(page_count, geom, job)
    elif geom.mode == "booklet":
        plan = _plan_booklet(page_count, geom, job)
    elif geom.mode in ("zine", "pocketfold"):
        plan = _plan_fold_mode(page_count, geom, job)
    else:
        raise ValueError(f"unknown mode {geom.mode!r}")
    if not plan.sheets:
        raise RuntimeError("no pages to impose")
    if plan.mode != "labels":
        numbers = [number for sheet in plan.sheets for number in sheet.page_numbers()]
        if len(numbers) != page_count or len(set(numbers)) != page_count:
            raise RuntimeError("imposition must place each logical page exactly once")
    plan.notes.extend(geom.notes)
    return plan


# --------------------------------------------------------------------------- rendering
def _cell_rect(geom: Geometry, face_index: int, row: int, col: int, job) -> fitz.Rect:
    w = geom.sheet_w_mm * PT_PER_MM
    h = geom.sheet_h_mm * PT_PER_MM
    cw, ch = w / geom.cols, h / geom.rows
    rect = fitz.Rect(col * cw, row * ch, (col + 1) * cw, (row + 1) * ch)
    gap = float(job.sheet.gap_mm or 0.0) * PT_PER_MM / 2
    if gap:
        rect = fitz.Rect(rect.x0 + gap, rect.y0 + gap, rect.x1 - gap, rect.y1 - gap)
    return rect


def placed_rect(plan: Plan, job, sheet: int, side: int, row: int, col: int,
                rotate: int = 0, source_size: tuple[float, float] | None = None) -> fitz.Rect:
    """The placed artwork rectangle in sheet points, before any face rotation."""
    geom = plan.geom
    rect = _cell_rect(geom, side, row, col, job)
    inset = float(job.sheet.sheet_margin_mm or 0) * PT_PER_MM
    rect = fitz.Rect(rect.x0 + inset, rect.y0 + inset, rect.x1 - inset, rect.y1 - inset)
    width, height = source_size or (geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM)
    if rotate % 180:
        width, height = height, width
    ratio_differs = abs(width / height - rect.width / rect.height) > 0.02
    if job.sheet.fit == "actual-size":
        # A browser can round the PDF dimensions by a fraction of a point. Use the
        # requested trim at actual size, which the plan checked against the cell.
        width, height = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
        if rotate % 180:
            width, height = height, width
    elif job.sheet.fit == "fit" or job.sheet.trim_width_mm or (not rotate % 180 and ratio_differs):
        scale = min(rect.width / width, rect.height / height)
        width, height = width * scale, height * scale
    else:
        width, height = rect.width, rect.height
    dx = plan.creep.get((sheet, side, row, col), 0.0) * PT_PER_MM
    x = (rect.x0 + rect.x1 - width) / 2 + dx
    y = (rect.y0 + rect.y1 - height) / 2
    return fitz.Rect(x, y, x + width, y + height)


def _inject_links(page, src_page, rect, rotate: int) -> None:
    """Re-add a source page's external links, mapped into the imposed cell.

    `show_pdf_page` places pixels but not annotations, so every URI link a document
    carries would be lost on an imposed sheet.  Internal (GoTo) links are left alone —
    they refer to the logical document, not the sheet.  Rotation is mapped for 0/180;
    a 90/270 cell is skipped (rare, and the reading PDF keeps the links).
    """
    try:
        src_rect = src_page.rect
        sx = rect.width / src_rect.width
        sy = rect.height / src_rect.height
        cx = rect.x0 + rect.width / 2
        cy = rect.y0 + rect.height / 2

        def at(x, y):
            if rotate % 180 == 0:
                return (rect.x0 + (x - src_rect.x0) * sx, rect.y0 + (y - src_rect.y0) * sy)
            # 180 within the cell: mirror about the cell centre
            return (cx - (x - src_rect.x0) * sx, cy - (y - src_rect.y0) * sy)

        for link in src_page.get_links():
            uri = link.get("uri")
            # PyMuPDF reports the clickable rectangle under "from" (also seen as
            # "rect" in some versions): accept either so a link is never dropped
            r = link.get("rect") or link.get("from")
            if not uri or not r:
                continue
            a = at(r.x0, r.y0)
            b = at(r.x1, r.y1)
            page.insert_link({
                "kind": fitz.LINK_URI, "uri": uri,
                "from": fitz.Rect(min(a[0], b[0]), min(a[1], b[1]),
                                  max(a[0], b[0]), max(a[1], b[1])),
            })
    except (ValueError, RuntimeError):
        pass                     # links are cosmetic; the render must never fail for them


#: modes whose `Guides=style` default draws the plan's cut lines, not only its folds
STYLE_CUT_MODES = ("zine", "pocketfold", "labels")


def bleed_settings(job) -> tuple[float, str, float]:
    """(bleed in pt, crop-mark style, margin in pt) for this job.

    The margin is what the media box grows by on every side: the bleed, or more when the
    marks need room outside the trim.  It is 0 for a default job, and every step that uses it
    is skipped then — which is what keeps existing output unchanged.
    """
    bleed = max(0.0, float(getattr(job.sheet, "bleed_mm", 0.0) or 0.0))
    style = str(getattr(job.sheet, "crop_marks", "off") or "off")
    margin = marks.margin_mm(bleed, style)
    return bleed * PT_PER_MM, style, margin * PT_PER_MM


def _shift_annotations(doc, page, dx: float, dy: float) -> None:
    """Move the page's annotation rectangles by ``dx``/``dy`` *PDF* points.

    A link is an annotation: its ``/Rect`` is a PDF coordinate with the origin at the
    bottom-left, so it does not follow the content stream's translation — without this a
    bleed would leave every URI a margin away from the text it belongs to.  The same
    translation is applied here, directly on the raw rectangles: no page-coordinate round
    trip and no re-inserting the link.
    """
    kind, value = doc.xref_get_key(page.xref, "Annots")
    if kind != "array" or not value:
        return
    for number in re.findall(r"(\d+)\s+0\s+R", value):
        xref = int(number)
        rect_kind, rect = doc.xref_get_key(xref, "Rect")
        if rect_kind != "array" or not rect:
            continue
        nums = [float(n) for n in rect.strip("[]").split()]
        if len(nums) != 4:
            continue
        doc.xref_set_key(xref, "Rect", "[%.4f %.4f %.4f %.4f]" % (
            nums[0] + dx, nums[1] + dy, nums[2] + dx, nums[3] + dy))


def resolve_style_guides(plan: Plan, geom: Geometry) -> str:
    """The `Guides=style` default for a plan: ``fold+cut``, ``fold`` or ``none``.

    The *plan* decides the cuts, not the mode.  A booklet of A7 pages on A5 is 4-up: it is folded
    once and then cut apart, so its sheets carry cut lines — and a rule that drew only folds left
    the printed sheet uncut, which is what `mdprint audit` reported as "4 cut line(s) but style
    gives 'fold'".  Any plan that says "cut here" wants those cuts drawn; a booklet plan without
    cut lines is folds only; every other mode draws nothing.

    Kept as a function so the audit asks the renderer's own rule instead of re-deriving it.
    """
    if plan.cut_lines:
        return "fold+cut"
    if geom.mode == "booklet":
        return "fold"
    return "none"


def back_rotation_required(plan: Plan, job) -> bool:
    """Whether a back face must carry a half-turn for the selected binding edge."""
    return plan.geom.duplex and job.sheet.flip == "long" and plan.mode in ("pages", "nup", "booklet")


def rotate_back_faces(doc: fitz.Document, plan: Plan) -> None:
    """Apply the back-face rotation without copying pages or dropping their links."""
    index = 0
    for sheet in plan.sheets:
        if len(sheet.faces) > 1:
            page = doc[index + 1]
            page.set_rotation((page.rotation + 180) % 360)
        index += len(sheet.faces)


def can_copy_logical_pdf(plan: Plan, job) -> bool:
    """Whether the final 1-up PDF can preserve the original pages and their links."""
    guides = job.sheet.guides
    if guides == "style":
        guides = resolve_style_guides(plan, plan.geom)
    return (plan.mode == "pages" and plan.padded == plan.page_count and not plan.cut_lines
            and guides == "none" and job.sheet.marks == "none"
            and not bleed_settings(job)[2] and not job.sheet.gap_mm and not job.sheet.sheet_margin_mm
            and not job.sheet.trim_width_mm and job.sheet.fit == "auto"
            and not overlay.overlay_enabled(job) and not calibration_shift(plan, job))


def calibration_shift(plan: Plan, job) -> tuple[float, float] | None:
    """Convert offsets seen on the finished back to the unrotated PDF axes."""
    if not (plan.geom.duplex and job.calibration_printer
            and (job.calibration_x_mm or job.calibration_y_mm)):
        return None
    sign = -1 if back_rotation_required(plan, job) else 1
    return sign * PT_PER_MM * job.calibration_x_mm, -sign * PT_PER_MM * job.calibration_y_mm


def render_plan(plan: Plan, src_pdf: str | Path, out_pdf: str | Path, job,
                *, cut_lines: list[dict] | None = None) -> dict:
    """Draw every sheet face and save the print-ready PDF."""
    geom = plan.geom
    src = fitz.open(str(src_pdf))
    out = fitz.open()
    W, H = geom.sheet_w_mm * PT_PER_MM, geom.sheet_h_mm * PT_PER_MM
    bleed_pt, crop_style, margin_pt = bleed_settings(job)
    gap_pt, arm_pt = marks.gap_arm_pt(margin_pt)
    rotate_map = _slot_rotations(plan, job)
    draw_overlay = overlay.overlay_enabled(job)
    calibration = calibration_shift(plan, job)
    if getattr(geom, "rotate_page", False) and plan.mode == "nup" and not rotate_map:
        # a portrait logical page turned onto a landscape cell: every cell holds it 90°
        rotate_map = {(f, r, c): 90
                      for f in range(len(plan.sheets[0].faces))
                      for r in range(geom.rows) for c in range(geom.cols)}
    for sheet in plan.sheets:
        for face_index, face in enumerate(sheet.faces):
            page = out.new_page(width=W, height=H)
            placements = []
            for row, line in enumerate(face):
                for col, number in enumerate(line):
                    src_page = src[number - 1] if number and number <= src.page_count else None
                    if src_page is None and not draw_overlay:
                        continue
                    rotate = rotate_map.get((face_index, row, col), 0)
                    size = (src_page.rect.width, src_page.rect.height) if src_page is not None else None
                    rect = placed_rect(plan, job, sheet.index, face_index, row, col, rotate, size)
                    if draw_overlay:
                        placements.append((tuple(value / PT_PER_MM for value in rect), rotate))
                    if src_page is None:
                        continue
                    page.show_pdf_page(rect, src, number - 1, keep_proportion=False, rotate=rotate)
                    if rotate % 180 == 0:
                        _inject_links(page, src_page, rect, rotate)
            guides = job.sheet.guides
            if guides == "style":
                guides = resolve_style_guides(plan, geom)
            cuts = (plan.cut_lines or []) + list(cut_lines or [])
            pdfops.draw_grid_guides(page, geom, guides, cut_lines=cuts)
            if draw_overlay:
                overlay.draw_sheet_cells(page, geom, float(job.sheet.gap_mm or 0.0),
                                         parts=job.sheet.guides_overlay,
                                         placements=placements)
            if job.sheet.marks != "none":
                rects = [_cell_rect(geom, face_index, r, c, job)
                         for r in range(geom.rows) for c in range(geom.cols)]
                pdfops.draw_cell_marks(page, rects, job.sheet.marks)
            if crop_style != "off":
                # trim coordinates: the marks start at a negative offset and so cannot land
                # inside the trimmed page
                marks.draw_crop_marks(page, fitz.Rect(0, 0, W, H), crop_style,
                                      gap_pt=gap_pt, arm_pt=arm_pt)
            if margin_pt:
                # the sheet grows around the trim; the content stream carries one translation,
                # so cells, guides, marks and placed pages all move out with it
                marks.grow(out, page, margin_pt=margin_pt, bleed_pt=bleed_pt)
                _shift_annotations(out, page, margin_pt, margin_pt)
            if face_index == 1 and calibration:
                marks.translate(out, page, *calibration)
                _shift_annotations(out, page, *calibration)
    flip = job.sheet.flip
    if back_rotation_required(plan, job):
        # Back faces of a long-edge (side-bound) pack must carry a half-turn so the
        # second side reads upright when the sheet is flipped over its long edge.
        # Set the /Rotate flag on the odd (back) pages instead of re-rendering the
        # whole PDF through a second document: the output is identical (content,
        # guides and overlay turn together) and the injected URI links survive —
        # the old copy loop dropped every annotation on *both* faces.
        rotate_back_faces(out, plan)
    out.set_metadata({"title": Path(out_pdf).stem,
                      "subject": f"mdprint {plan.mode}: {plan.sheet_count} sheets, "
                                 f"{plan.padded} logical pages, duplex={geom.duplex} "
                                 f"flip={flip}, {geom.cols}x{geom.rows} per face"})
    pdfops.stamp_dates(out)
    out.save(str(out_pdf), garbage=4, deflate=True)
    out.close()
    src.close()
    return plan.as_dict() | {"path": str(out_pdf)}


def slot_rotations(plan: Plan, job) -> dict:
    """Rotation per cell for fold templates (identical on every sheet).

    Keys are ``(face_index, row, col)``.  Fold templates only ever use 0/180 — a
    half-turn leaves a type area where it was, which is why the overlay can treat
    "90/270" as the only case that swaps margins and column direction.
    """
    if plan.mode not in ("zine", "pocketfold"):
        return {}
    try:
        from . import folds
    except Exception:
        return {}
    tpl = {"zine": folds.zine_template,
           "pocketfold": folds.pocketfold_template}[plan.mode]()
    return {(slot.side, slot.row, slot.col): getattr(slot, "rotate", 0) for slot in tpl}


#: kept for callers that used the private name
_slot_rotations = slot_rotations


def face_index_for_page(plan: Plan, page_index: int) -> tuple[int, int]:
    """(sheet, face) of the imposed PDF page with this 0-based index.

    Walks the plan instead of assuming a fixed number of faces per sheet, so a plan
    whose last sheet carries fewer faces cannot shift the mapping.
    """
    if page_index < 0:
        raise ValueError("page_index must be >= 0")
    for sheet in plan.sheets:
        count = len(sheet.faces)
        if page_index < count:
            return sheet.index, page_index
        page_index -= count
    last = plan.sheets[-1].index if plan.sheets else 0
    return last, 0


def printed_index_for_page(plan: Plan, logical_page: int) -> int | None:
    """0-based printed PDF page that carries this 1-based logical page (None if dropped).

    The inverse of `face_index_for_page`, used to point PDF bookmarks at the sheet a
    chapter actually lands on.
    """
    faces = plan.faces_by_page.get(logical_page)
    return faces[0] if faces else None


# --------------------------------------------------------------------------- reports
FACE_NAMES = ("Front", "Back")


def sheet_outline(plan: Plan, entries: list) -> list[list]:
    """Bookmark tree for an imposed PDF: one node per printed face, headings nested.

    `entries` is [[level, title, logical page], …]; every heading is placed under the
    face that carries its logical page, so the outline of a booklet reads
    "Sheet 1 · Front → chapter …".
    """
    bookmarks: list[list[list]] = []
    for sheet in plan.sheets:
        for face_index, face in enumerate(sheet.faces):
            printed = len(bookmarks) + 1
            name = FACE_NAMES[face_index] if face_index < len(FACE_NAMES) \
                else f"Page {face_index + 1}"
            bookmarks.append([[1, f"Sheet {sheet.index + 1} · {name}", printed]])
    for level, title, page in entries or ():
        for index in plan.faces_by_page.get(int(page), ()):
            bookmarks[index].append([min(6, max(2, int(level) + 1)), str(title), index + 1])
    return [entry for group in bookmarks for entry in group]


def face_text(face: FaceGrid) -> list[str]:
    width = max((len(str(p)) if p else 2) for line in face for p in line)
    return [" ".join((str(p).rjust(width) if p else "·".rjust(width)) for p in line)
            for line in face]


def plan_text(plan: Plan, max_sheets: int = 6) -> str:
    """ASCII map of the first sheets — used by the CLI and the GUI preview."""
    lines: list[str] = []
    names = ["Front", "Back"]
    for sheet in plan.sheets[:max_sheets]:
        lines.append(f"Sheet {sheet.index + 1}")
        for fi, face in enumerate(sheet.faces):
            header = "  " + (names[fi] if fi < len(names) else f"Page {fi + 1}")
            lines.append(header)
            for row in face_text(face):
                lines.append("    " + row)
    if len(plan.sheets) > max_sheets:
        lines.append(f"… {len(plan.sheets) - max_sheets} more sheets")
    return "\n".join(lines)


def assembly_instructions(plan: Plan, job) -> str:
    geom = plan.geom
    out = [f"mdprint – assembly instructions ({plan.mode})",
           f"Paper size: {geom.sheet_paper} {geom.sheet_w_mm:.0f}x{geom.sheet_h_mm:.0f}mm "
           f"({geom.orientation})",
           f"Logical page: {geom.page_w_mm:.2f}x{geom.page_h_mm:.2f}mm "
           f"({geom.page_paper_name}), {geom.content_columns} columns",
           f"Grid: {geom.cols} x {geom.rows} per printed side, "
           f"{'duplex, short edge' if geom.duplex and job.sheet.flip == 'short' else ''}"
           f"{'duplex, long edge' if geom.duplex and job.sheet.flip == 'long' else ''}"
           f"{'single-sided' if not geom.duplex else ''}",
           f"Sheets: {plan.sheet_count}  ·  logical pages: {plan.page_count} "
           f"(padded to {plan.padded})", ""]
    if plan.mode == "booklet":
        cuts_v = [c for c in plan.cut_lines if c["orientation"] == "v"]
        cuts_h = [c for c in plan.cut_lines if c["orientation"] == "h"]
        folds_v = [f for f in plan.fold_lines if f["orientation"] == "v"]
        out += [
            "1. Print at 100 % / actual size, do NOT enable the booklet option",
            "   in the printer driver – the PDF is already imposed.",
            f"2. Cut lengthwise: {len(cuts_v)} cut(s) – also split the sheet",
            f"   edges crosswise: {len(cuts_h)} cut(s).",
            f"3. Fold: {len(folds_v)} fold line(s) per sheet (see fold marks).",
            "4. Nest the folded sheets into each other at the centre, sorted by",
            "   the printed page numbers; staple at the spine if needed.",
        ]
        if plan.spine_mm:
            out.append(f"5. Spine ≈ {plan.spine_mm:g} mm ({plan.padded // 4} leaves × "
                       f"paper thickness) – size the cover and the staple position for "
                       f"that width.")
        if plan.signature_pages:
            out.append(f"6. Fold and staple signatures individually, up to {plan.signature_pages} pages "
                       f"(≈ {plan.signature_spine_mm:g} mm thick), then stack them in order.")
            if plan.signature_sizes[-1] != plan.signature_pages:
                out.append(f"   Last signature: {plan.signature_sizes[-1]} pages including blanks.")
        if plan.creep:
            out.append("7. Creep compensation is on: inner leaves are shifted toward the "
                       "spine, so the margins line up in the closed, untrimmed booklet.")
    elif plan.mode == "zine":
        out += [
            "1. Print single-sided, 100 %, no scaling.",
            "2. Crease every fold line with a bone folder first, then open again.",
            "3. Cut through the cut line (dashed).",
            "4. Push the sheet together like a concertina until page 1",
            "   ends up at the front and the pages read in sequence.",
            "",
            "Note: this is exactly how a PocketMod is folded – the PocketMod is",
            "   this 8-page fold (one sheet, one cut).",
        ]
        if plan.template_note:
            out += ["", f"Note: {plan.template_note}"]
    elif plan.mode == "pocketfold":
        out += [
            "1. Print single-sided, 100 %, no scaling.",
            "2. Fold in half lengthwise (x = 50 %), then open again.",
            "3. Fold in half crosswise (y = 50 %).",
            "4. Fold the two outer arms (x = 25 % / 75 %) inward –",
            "   no cut needed; the inside ends up on the back.",
            "5. Closed, page 1 faces front and page 8 faces back;",
            "   open it up to reveal the long inner spread (pages 4-7).",
        ]
        if plan.template_note:
            out += ["", f"Note: {plan.template_note}"]
    else:
        out += ["1. Print as specified (no scaling).",
                "2. Separate at the crop marks if needed."]
    if geom.duplex:
        edge = "short sheet edge" if job.sheet.flip == "short" else "long sheet edge"
        out += ["", f"Printer: duplex, flip on the {edge}."]
    bleed = float(getattr(job.sheet, "bleed_mm", 0.0) or 0.0)
    crop_style = str(getattr(job.sheet, "crop_marks", "off") or "off")
    if bleed or crop_style != "off":
        page_size = f"{geom.sheet_w_mm:.0f}x{geom.sheet_h_mm:.0f} mm"
        if bleed:
            out += [f"Bleed: {bleed:g} mm on every side – the finished page (trim) is "
                    f"{page_size}, cut it out after printing."]
        if crop_style != "off":
            shape = ("four corner L-marks" if crop_style == "corner"
                     else "corner L-marks plus ticks at the edge midpoints")
            out += [f"Marks: {shape}, outside the trim box – they never print inside the "
                    f"finished page."]
    return "\n".join(out)
