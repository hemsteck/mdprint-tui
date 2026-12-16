"""The plan as data — one shape, shared by `mdprint plan --json`, `serve` and the GUI.

Rendering costs seconds (Chromium over CDP); the imposition plan is pure geometry and is
instant.  Everything that wants to show what a setting does to the sheet *before* paying
for that render — the CLI's `--json`, `serve`'s `/plan.json`, and the GUI's summary line — goes through here, so the numbers and, above all, the warnings are the
same in every front end.

`plan_dict` is that one shape.  `summary_line` is the one-liner they all put beside the
sheet map.  `plan_warnings` is the honest part: the font stacks a print will actually use
and the sidenote/column mismatch, both of which are quiet failures that only a render would
otherwise reveal.
"""
from __future__ import annotations

from pathlib import Path

from . import impose, marks, pipeline


def _plural(count: int) -> str:
    return "" if count == 1 else "s"


def media_mm(job, geom) -> tuple[float, float]:
    """The printed sheet size in mm: the paper, grown by bleed/trim marks like `marks.grow`."""
    margin = marks.margin_mm(getattr(job.sheet, "bleed_mm", 0.0) or 0.0,
                             getattr(job.sheet, "crop_marks", "off") or "off")
    return round(geom.sheet_w_mm + 2 * margin, 1), round(geom.sheet_h_mm + 2 * margin, 1)


def bleed_notes(job, geom) -> list[str]:
    """Say when the sheet has grown past the chosen paper — before a print is attempted."""
    margin = marks.margin_mm(getattr(job.sheet, "bleed_mm", 0.0) or 0.0,
                             getattr(job.sheet, "crop_marks", "off") or "off")
    if margin <= 0:
        return []
    w, h = media_mm(job, geom)
    bleed = float(getattr(job.sheet, "bleed_mm", 0.0) or 0.0)
    style = str(getattr(job.sheet, "crop_marks", "off") or "off")
    why = f"bleed {bleed:g} mm" if bleed else "trim marks"
    if style != "off" and bleed:
        why += f" + trim marks ({style})"
    notes = [f"the sheet grows to {w:.0f}x{h:.0f} mm for {why}, larger than the "
            f"{job.sheet.paper} paper ({geom.sheet_w_mm:.0f}x{geom.sheet_h_mm:.0f} mm) — "
            "print on larger stock at 100 % (mdprint refuses to scale it to fit) or export "
            "without bleed/marks"]
    if bleed:
        notes.append("The bleed box reserves space outside trim. Placed artwork stays inside trim.")
    return notes


def plan_warnings(job, style, geom) -> list[str]:
    """The warnings a build would report, computed without a render.

    Font stacks that resolve to nothing installed (`pipeline.font_warnings`) and a sidenote
    wider than the column it floats in (`pipeline.sidenote_warnings`) are both failures the
    page shows and the console does not — so the plan carries them, not just the build.
    A sheet grown by bleed or trim marks past the paper is the third: a plan that does not
    mention it silently sends the user to a printer that can only scale it.
    """
    warnings = list(pipeline.font_warnings(job, style))
    warnings += list(pipeline.sidenote_warnings(job, geom))
    warnings += bleed_notes(job, geom)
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
    media = media_mm(job, geom)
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
        "trim_mm": [round(geom.sheet_w_mm, 1), round(geom.sheet_h_mm, 1)],
        "media_mm": [media[0], media[1]],
        "bleed_mm": round(max(0.0, float(getattr(job.sheet, "bleed_mm", 0.0) or 0.0)), 2),
        "crop_marks": str(getattr(job.sheet, "crop_marks", "off") or "off"),
    }


def summary_line(plan: dict) -> str:
    """The one line shown beside the sheet map: `4 sheets · 16 pages · 0 blanks · 2 warnings`."""
    sheets = int(plan.get("sheets", 0) or 0)
    pages = int(plan.get("logical_pages", 0) or 0)
    blanks = int(plan.get("blank_slots", 0) or 0)
    warnings = len(plan.get("warnings", ()) or ())
    return (f"{sheets} sheet{_plural(sheets)} · {pages} page{_plural(pages)} · "
            f"{blanks} blank{_plural(blanks)} · {warnings} warning{_plural(warnings)}")


#: The figures a diff compares — exactly the four `summary_line` shows, in its order, so a
#: change reads as *those* numbers moving rather than a second, different vocabulary.
_DIFF_FIELDS = (
    ("sheets", "sheets"),
    ("logical_pages", "pages"),
    ("blank_slots", "blanks"),
    ("warnings", "warnings"),
)

#: What the diff is measured against, shown before the first pair.
DIFF_MARKER = "since last build"


def _plan_count(plan: dict, key: str) -> int:
    """The single number a field contributes to the summary line (`warnings` → its count)."""
    if key == "warnings":
        return len(plan.get("warnings", ()) or ())
    return int(plan.get(key, 0) or 0)


def plan_changes(baseline: dict | None, plan: dict) -> list[tuple[str, int, int]]:
    """The fields that moved between two plans, as ``[(label, was, now), …]``.

    Only what a setting *actually* changed appears: the line is there to read the effect of an
    edit against the last settled plan, not to repeat every number.  A ``baseline`` of ``None``
    (nothing built or settled yet) is no diff — the same as an identical plan.
    """
    if not baseline:
        return []
    changes = []
    for key, label in _DIFF_FIELDS:
        was, now = _plan_count(baseline, key), _plan_count(plan, key)
        if was != now:
            changes.append((label, was, now))
    return changes


def diff_line(changes: list[tuple[str, int, int]], *, marker: str = DIFF_MARKER) -> str:
    """``since last build: sheets 4 → 2 · blanks 2 → 0`` — only the fields that moved.

    The new value is last on every pair, and the marker says what the comparison is against.
    """
    moved = " · ".join(f"{label} {was} → {now}" for label, was, now in changes)
    return f"{marker}: {moved}"


def summary_with_diff(plan: dict, baseline: dict | None, *, marker: str = DIFF_MARKER) -> str:
    """The one line under the sheet map — the plain summary, or the diff against a baseline.

    Nothing changed (or no baseline yet) gives exactly `summary_line`, as before; a plan that
    moved shows only the fields that moved, with the new value last.  One line either way, so
    the map and the warnings below it never reflow.
    """
    changes = plan_changes(baseline, plan)
    if not changes:
        return summary_line(plan)
    return diff_line(changes, marker=marker)
