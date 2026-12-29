"""Human-readable views of a plan: ASCII sheet maps and summaries."""
from __future__ import annotations

from .impose import Plan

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
    """Plain-text sheet map for text reports."""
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
