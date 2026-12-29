"""The imposition as SVG: sheet geometry you can look at, diff, or plot.

The plan already knows everything about a sheet — cell grid, which logical page sits in
which cell, where the folds and cuts are — so the sheet map can be written as real vector
geometry without touching a renderer or a PDF library.  That makes it useful for
documentation, for reviewing an imposition in a browser, and for a pen plotter (the fold
and cut lines are ordinary strokes in millimetres).

Units: the SVG viewBox is in **millimetres** (1 user unit = 1 mm), so the file measures
as it prints and can be scaled 1:1 to paper.
"""
from __future__ import annotations

from pathlib import Path

from . import sheet_identity
from .impose import Plan, back_rotation_required, placed_rect, slot_rotations
from .overlay import placed_guides
from .paper import PT_PER_MM

__all__ = ["sheet_svg", "plan_svg", "export_svg"]

FACE_NAMES = ("Front", "Back", "Page 3", "Page 4")
COLOURS = {
    "cell": "#ffffff", "blank": "#f2f2f2", "edge": "#555555",
    "sheet": "#222222", "fold": "#999999", "cut": "#cc4444",
    "text": "#111111", "label": "#444444", "area": "#ff4d6e", "rule": "#ff4d6e",
}
GUTTER_MM = 8.0            # space between two faces of one sheet
SHEET_GAP_MM = 12.0        # space between two sheets
LABEL_MM = 5.0             # label band above/below a face


def _esc(text: object) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _fmt(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def _guide_segments(plan: Plan, lines: list[dict], face_x: float, face_w: float,
                    face_h: float) -> list[str]:
    """Lines of one face as SVG, drawn from the sheet fractions the plan stores."""
    out: list[str] = []
    for item in lines or []:
        colour = COLOURS["cut"] if item.get("kind") == "cut" else COLOURS["fold"]
        dash = "3,2" if item.get("kind") == "cut" else "2,2"
        at = float(item.get("at", 0.5))
        start = float(item.get("start", 0.0))
        end = float(item.get("end", 1.0))
        if item.get("orientation") == "h":
            y = at * face_h
            x0, x1 = face_x + start * face_w, face_x + end * face_w
            out.append(f'<line x1="{_fmt(x0)}" y1="{_fmt(y)}" x2="{_fmt(x1)}" '
                       f'y2="{_fmt(y)}" stroke="{colour}" stroke-width="0.3" '
                       f'stroke-dasharray="{dash}"/>')
        else:
            x = face_x + at * face_w
            y0, y1 = start * face_h, end * face_h
            out.append(f'<line x1="{_fmt(x)}" y1="{_fmt(y0)}" x2="{_fmt(x)}" '
                       f'y2="{_fmt(y1)}" stroke="{colour}" stroke-width="0.3" '
                       f'stroke-dasharray="{dash}"/>')
    return out


def _face_group(plan: Plan, job, sheet_index: int, face_index: int,
                x: float, y: float, *, show_type_area: bool, show_numbers: bool) -> list[str]:
    geom = plan.geom
    face = plan.sheets[sheet_index].faces[face_index]
    w, h = geom.sheet_w_mm, geom.sheet_h_mm
    transform = (f' transform="rotate(180 {_fmt(w / 2)} {_fmt(h / 2)})"'
                 if face_index == 1 and back_rotation_required(plan, job) else "")
    out: list[str] = [
        f'<g id="sheet{sheet_index + 1}-face{face_index + 1}" '
        f'transform="translate({_fmt(x)},{_fmt(y)})">',
        f'<rect x="0" y="0" width="{_fmt(w)}" height="{_fmt(h)}" fill="#ffffff" '
        f'stroke="{COLOURS["sheet"]}" stroke-width="0.5"/>',
    ]
    if transform:
        out.append(f"<g{transform}>")
    rows, cols = len(face), len(face[0]) if face else 0
    cw, ch = w / max(1, cols), h / max(1, rows)
    font = max(2.0, min(cw, ch) * 0.3)
    rotations = slot_rotations(plan, job)
    placements = []
    for r, line in enumerate(face):
        for c, number in enumerate(line):
            rotate = rotations.get((face_index, r, c), 90 if geom.rotate_page else 0)
            rect = placed_rect(plan, job, sheet_index, face_index, r, c, rotate)
            x0, y0, x1, y1 = [value / PT_PER_MM for value in rect]
            placements.append(((x0, y0, x1, y1), rotate))
            blank = show_numbers and not number
            out.append(
                f'<rect x="{_fmt(x0)}" y="{_fmt(y0)}" width="{_fmt(x1 - x0)}" '
                f'height="{_fmt(y1 - y0)}" fill="{COLOURS["blank"] if blank else COLOURS["cell"]}" '
                f'stroke="{COLOURS["edge"] if not blank else "#dddddd"}" stroke-width="0.25"/>')
            if show_numbers and number:
                cx, cy = _fmt((x0 + x1) / 2), _fmt((y0 + y1) / 2)
                out.append(
                    f'<text x="{cx}" y="{cy}" transform="rotate({-rotate} {cx} {cy})" '
                    f'font-size="{_fmt(font)}" fill="{COLOURS["text"]}" '
                    f'text-anchor="middle" dominant-baseline="central" '
                    f'font-family="sans-serif">{_esc(number)}</text>')
    if show_type_area:
        for box in placed_guides(geom, placements):
            bx0, by0, bx1, by1 = box.area
            out.append(f'<rect x="{_fmt(bx0)}" y="{_fmt(by0)}" width="{_fmt(bx1 - bx0)}" '
                       f'height="{_fmt(by1 - by0)}" fill="none" stroke="{COLOURS["area"]}" '
                       f'stroke-width="0.3" stroke-dasharray="1.5,1.5"/>')
            for (ax, ay), (bx, by) in box.rules:
                out.append(f'<line x1="{_fmt(ax)}" y1="{_fmt(ay)}" x2="{_fmt(bx)}" '
                           f'y2="{_fmt(by)}" stroke="{COLOURS["rule"]}" '
                           f'stroke-width="0.2" stroke-dasharray="0.8,1.2"/>')
    out += _guide_segments(plan, plan.fold_lines, 0.0, w, h)
    out += _guide_segments(plan, plan.cut_lines, 0.0, w, h)
    for entry in sheet_identity.layout(job, plan, sheet_index, face_index,
                                       title=sheet_identity.job_title(job)):
        size_mm = entry["size_pt"] * 25.4 / 72.0
        out.append(
            f'<text class="mdp-sheet-id" x="{_fmt(entry["x_mm"])}" '
            f'y="{_fmt(entry["baseline_mm"])}" font-size="{_fmt(size_mm)}" '
            f'fill="#3d3d3d" font-family="sans-serif">{_esc(entry["text"])}</text>')
    if transform:
        out.append("</g>")
    name = FACE_NAMES[face_index] if face_index < len(FACE_NAMES) else f"Page {face_index + 1}"
    # built before the f-string: a multi-line replacement field is Python 3.12+ syntax
    signature = f"Signature {plan.sheets[sheet_index].signature} · " if plan.signature_pages else ""
    caption = f"{signature}Sheet {sheet_index + 1} · {name}  ({geom.cols}×{geom.rows})"
    out.append(f'<text x="0" y="{_fmt(h + 3.5)}" font-size="3.2" fill="{COLOURS["label"]}" '
               f'font-family="sans-serif">{_esc(caption)}</text>')
    out.append("</g>")
    return out


def sheet_svg(plan: Plan, job, *, sheet_index: int = 0, show_type_area: bool = False,
              show_numbers: bool = True) -> str:
    """One sheet (all its faces side by side) as a standalone SVG document."""
    return plan_svg(plan, job, show_type_area=show_type_area,
                    sheets=[sheet_index], show_numbers=show_numbers)


def plan_svg(plan: Plan, job, *, show_type_area: bool = False,
             sheets: list[int] | None = None, show_numbers: bool = True) -> str:
    """Every sheet (or the listed ones) stacked vertically, as one SVG document."""
    geom = plan.geom
    chosen = list(range(plan.sheet_count)) if sheets is None else list(sheets)
    chosen = [i for i in chosen if 0 <= i < plan.sheet_count] or [0]
    # faces are laid out side by side with a gutter, so the sheet block is that wide
    faces_per_sheet = max(len(plan.sheets[i].faces) for i in chosen)
    faces_w = geom.sheet_w_mm * faces_per_sheet + GUTTER_MM * (faces_per_sheet - 1)
    block_h = geom.sheet_h_mm + LABEL_MM
    total_h = len(chosen) * block_h + (len(chosen) - 1) * SHEET_GAP_MM
    title = f"mdprint {plan.mode}: {plan.sheet_count} sheets, {plan.page_count} pages"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_fmt(faces_w)}mm" '
        f'height="{_fmt(total_h)}mm" viewBox="0 0 {_fmt(faces_w)} {_fmt(total_h)}">',
        f'<title>{_esc(title)}</title>',
        f'<rect x="0" y="0" width="{_fmt(faces_w)}" height="{_fmt(total_h)}" fill="#ffffff"/>',
    ]
    y = 0.0
    for index in chosen:
        x = 0.0
        for face_index in range(len(plan.sheets[index].faces)):
            parts += _face_group(plan, job, index, face_index, x, y,
                                 show_type_area=show_type_area, show_numbers=show_numbers)
            x += geom.sheet_w_mm + GUTTER_MM
        y += block_h + SHEET_GAP_MM
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def export_svg(plan: Plan, out_path: str | Path, job, *, show_type_area: bool = False,
               sheets: list[int] | None = None) -> Path:
    """Write the plan to `out_path` as SVG; returns the path."""
    out = Path(out_path).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(plan_svg(plan, job, show_type_area=show_type_area, sheets=sheets),
                   encoding="utf-8")
    return out
