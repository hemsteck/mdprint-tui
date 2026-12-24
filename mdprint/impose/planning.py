"""Imposition planning: page/nup/booklet/fold plans."""
from __future__ import annotations

from .common import PAGE, FaceGrid, Geometry, math
from .models import Plan, SheetPlan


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
    from .. import folds  # imported lazily: fold maps are optional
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
