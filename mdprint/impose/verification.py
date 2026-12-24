"""Imposition verification: rotations, outlines, plan text and instructions."""
from __future__ import annotations

from .common import FACE_NAMES, FaceGrid
from .models import Plan


def slot_rotations(plan: Plan, job) -> dict:
    """Rotation per cell for fold templates (identical on every sheet).

    Keys are ``(face_index, row, col)``.  Fold templates only ever use 0/180 — a
    half-turn leaves a type area where it was, which is why the overlay can treat
    "90/270" as the only case that swaps margins and column direction.
    """
    if plan.mode not in ("zine", "pocketfold"):
        return {}
    try:
        from .. import folds
    except Exception:
        return {}
    tpl = {"zine": folds.zine_template,
           "pocketfold": folds.pocketfold_template}[plan.mode]()
    return {(slot.side, slot.row, slot.col): getattr(slot, "rotate", 0) for slot in tpl}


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


_slot_rotations = slot_rotations
