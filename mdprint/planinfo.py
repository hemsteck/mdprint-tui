"""The plan as data — one shape, shared by `mdprint plan --json`, `serve` and the GUI.

Rendering costs seconds (Chromium over CDP); the imposition plan is pure geometry and is
instant.  Everything that wants to show what a setting does to the sheet *before* paying
for that render — the CLI's `--json`, `serve`'s `/plan.json`, the GUI's summary line, the
TUI's map caption — goes through here, so the numbers and, above all, the warnings are the
same in every front end.

`plan_dict` is that one shape.  `summary_line` is the one-liner they all put beside the
sheet map.  `plan_warnings` is the honest part: the font stacks a print will actually use
and the sidenote/column mismatch, both of which are quiet failures that only a render would
otherwise reveal.
"""
from __future__ import annotations

from pathlib import Path

from . import impose, pipeline


def _plural(count: int) -> str:
    return "" if count == 1 else "s"


def plan_warnings(job, style, geom) -> list[str]:
    """The warnings a build would report, computed without a render.

    Font stacks that resolve to nothing installed (`pipeline.font_warnings`) and a sidenote
    wider than the column it floats in (`pipeline.sidenote_warnings`) are both failures the
    page shows and the console does not — so the plan carries them, not just the build.
    """
    warnings = list(pipeline.font_warnings(job, style))
    warnings += list(pipeline.sidenote_warnings(job, geom))
    return warnings


def build_plan(job, geom, pages: int):
    """The plan for `pages` logical pages, or ``None`` when the job has nothing to impose."""
    if pages <= 0:
        return None
    try:
        return impose.build_plan(pages, geom, job)
    except RuntimeError:                  # build_plan refuses an empty job
        return None


def plan_dict(job, style, geom, pages: int, *, pages_source: str, plan=None,
              built_pdf: str = "", error: str = "") -> dict:
    """The plan in the one JSON shape every front end speaks.

    `plan` may be passed in by a caller that already holds it — the GUI keeps the object for
    its sheet map and preview, so it must not be built twice.  Otherwise it is built here:
    geometry only, no render, so it is instant.
    """
    if plan is None:
        plan = build_plan(job, geom, pages)
    return {
        "file": [Path(item).name for item in job.inputs],
        "mode": job.mode,
        "paper": f"{job.sheet.paper} {geom.page_w_mm:.0f}x{geom.page_h_mm:.0f}mm",
        "columns": geom.content_columns,
        "logical_pages": pages,
        "pages_source": pages_source,
        "per_sheet": plan.per_sheet if plan else 0,
        "sheets": len(plan.sheets) if plan else 0,
        "padded_pages": plan.padded if plan else 0,
        "blank_slots": max(0, plan.padded - plan.page_count) if plan else 0,
        "plan_notes": list(plan.notes) if plan else [],
        "style": f"{style.id} ({style.name})",
        "warnings": plan_warnings(job, style, geom),
        # kept for the served /plan.json's older readers; the same text as the font half of
        # `warnings`, so a client that only knew `font_notes` still sees the font problems.
        "font_notes": pipeline.font_warnings(job, style),
        "built_pdf": built_pdf,
        "error": error,
    }


def summary_line(plan: dict) -> str:
    """The one line shown beside the sheet map: `4 sheets · 16 pages · 0 blanks · 2 warnings`."""
    sheets = int(plan.get("sheets", 0) or 0)
    pages = int(plan.get("logical_pages", 0) or 0)
    blanks = int(plan.get("blank_slots", 0) or 0)
    warnings = len(plan.get("warnings", ()) or ())
    return (f"{sheets} sheet{_plural(sheets)} · {pages} page{_plural(pages)} · "
            f"{blanks} blank{_plural(blanks)} · {warnings} warning{_plural(warnings)}")
