"""Human-readable views of a plan: ASCII sheet maps and summaries."""
from __future__ import annotations

from .geometry import Geometry
from .impose import Plan, face_text

BOX_H, BOX_V, BOX_X = "─", "│", "┼"


def _cell_width(plan: Plan) -> int:
    widest = 2
    for sheet in plan.sheets:
        for face in sheet.faces:
            for row in face:
                for page in row:
                    widest = max(widest, len(str(page)) if page else 1)
    return widest + 1


def face_rows(face, width: int) -> list[str]:
    lines: list[str] = []
    top = "┌" + "┬".join(BOX_H * width for _ in face[0]) + "┐"
    bottom = "└" + "┴".join(BOX_H * width for _ in face[0]) + "┘"
    mid = "├" + BOX_X.join(BOX_H * width for _ in face[0]) + "┤"
    lines.append(top)
    for index, row in enumerate(face):
        if index:
            lines.append(mid)
        cells = [" " + (str(p) if p else "·").center(width - 2) + " " for p in row]
        lines.append(BOX_V + BOX_V.join(cells) + BOX_V)
    lines.append(bottom)
    return lines


def plan_markup(plan: Plan, max_sheets: int = 4, title: bool = True) -> str:
    """Plain-text sheet map (no markup) suitable for a Textual Static widget."""
    out: list[str] = []
    if title:
        names = ["Front", "Back", "Page 3", "Page 4"]
        out.append(f"{plan.mode}  ·  {plan.sheet_count} sheets  ·  "
                   f"{plan.page_count} pages (padded {plan.padded})")
    width = _cell_width(plan)
    for sheet in plan.sheets[:max_sheets]:
        out.append("")
        out.append(f"Sheet {sheet.index + 1}")
        for fi, face in enumerate(sheet.faces):
            out.append(f"  {names[fi] if fi < len(names) else f'Page {fi + 1}'}"
                       f"   {plan.geom.cols} x {plan.geom.rows}")
            for line in face_rows(face, width):
                out.append("  " + line)
    if len(plan.sheets) > max_sheets:
        out.append("")
        out.append(f"… {len(plan.sheets) - max_sheets} more sheets "
                   f"(total {plan.sheet_count})")
    return "\n".join(out)


def geometry_lines(geom: Geometry, style=None, job=None) -> list[str]:
    """Key numbers a user needs before printing."""
    lines = [
        f"Mode            {geom.mode}",
        f"Sheet           {geom.sheet_paper} {geom.sheet_w_mm:.1f} x {geom.sheet_h_mm:.1f} mm "
        f"({geom.orientation})",
        f"Logical page    {geom.page_w_mm:.2f} x {geom.page_h_mm:.2f} mm "
        f"({geom.page_paper_name})",
        f"Grid            {geom.cols} x {geom.rows} per printed face "
        f"({geom.pages_per_face} pages), {geom.pages_per_sheet} per sheet",
        f"Print           {'duplex' if geom.duplex else 'single-sided'}"
        + (f", flip on the {geom.orientation} sheet edge" if geom.duplex else ""),
        f"Columns         {geom.content_columns} x {geom.column_w_mm:.2f} mm "
        f"(gap {geom.column_gap_mm:.2f} mm)",
        f"Margins         {geom.margins[0]:.2f} / {geom.margins[1]:.2f} / "
        f"{geom.margins[2]:.2f} / {geom.margins[3]:.2f} mm",
        f"Type scaling    x{geom.scale:.3f}"
        + (f"  ({style.id}: base {style.base_pt():.2f} pt)" if style else ""),
    ]
    return lines
