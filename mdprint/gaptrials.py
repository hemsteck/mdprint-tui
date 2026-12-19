"""Candidate one-click fixes for ranked whitespace gaps in the flow preview."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import fields
from .spec import Job


@dataclass(frozen=True)
class GapFix:
    """One candidate setting change aimed at a gap finding."""

    label: str
    description: str
    changes: dict[str, object] = field(default_factory=dict)

    def apply(self, job: Job) -> Job:
        """Return a clone of *job* with this candidate's settings applied."""
        updated = Job.from_dict(job.to_dict())
        for key, value in self.changes.items():
            fields.set_value(updated, key, value)
        return updated

    def change_text(self) -> str:
        parts = []
        for key, value in self.changes.items():
            text = "on" if value is True else "off" if value is False else str(value)
            parts.append(f"{key} = {text}")
        return "; ".join(parts)


def _value(job: Job, key: str, default=None):
    try:
        return fields.get_value(job, key)
    except (KeyError, AttributeError, ValueError):
        return default


def _add(fixes: list[GapFix], job: Job, label: str, description: str,
         changes: dict[str, object], *, force: bool = False):
    effective = {}
    for key, value in changes.items():
        current = _value(job, key, object())
        if force or current != value:
            effective[key] = value
    if not effective:
        return
    if any(existing.changes == effective for existing in fixes):
        return
    fixes.append(GapFix(label, description, effective))


def candidate_fixes(finding, job: Job) -> list[GapFix]:
    """Candidate fixes for one gap finding, skipping settings already at the target."""
    fixes: list[GapFix] = []
    reason = str(getattr(finding, "reason", "") or "").lower()
    c = job.content
    area = f"{getattr(finding, 'area_mm2', 0.0):.1f} mm²"
    location = (f"page {getattr(finding, 'page', '?')}, "
                f"column {getattr(finding, 'column', '?')}")

    want_block_keeps = ("keep" in reason or "fragmentation" in reason
                        or "short continuation" in reason)
    want_balance = want_block_keeps or "empty column" in reason or "balance" in reason
    want_span = ("oversized" in reason or "empty column" in reason)

    if want_block_keeps:
        if getattr(c, "keep_tables_together", False):
            _add(fixes, job, "Allow tables to split",
                 f"Turn off Keep tables on one page so a long table can flow past "
                 f"the {area} gap at {location}.",
                 {"content.keep_tables_together": False})
        if getattr(c, "keep_figures_together", True):
            _add(fixes, job, "Allow figures to split",
                 "Let a tall figure and caption separate when a page/column is nearly full.",
                 {"content.keep_figures_together": False})
        if getattr(c, "keep_quotes_together", True):
            _add(fixes, job, "Allow quotes to split",
                 "Relax the keep rule on block quotes so text fills the rest of the column.",
                 {"content.keep_quotes_together": False})
        if getattr(c, "keep_lists_together", False):
            _add(fixes, job, "Allow lists to split",
                 "Let long lists continue in the next column instead of moving whole.",
                 {"content.keep_lists_together": False})
        if getattr(c, "keep_headings_with_next", True):
            _add(fixes, job, "Release headings",
                 "Allow a heading to stay at the column bottom without dragging its paragraph.",
                 {"content.keep_headings_with_next": False})
        if str(getattr(c, "table_row_break", "avoid")) != "auto":
            _add(fixes, job, "Allow table rows to split",
                 "Set the table row split policy to auto so very tall rows can fragment.",
                 {"content.table_row_break": "auto"})
    if want_balance and getattr(c, "balance_columns", True):
        _add(fixes, job, "Stop balancing columns",
             "Let the multi-column region fill naturally instead of leaving a short balanced tail.",
             {"content.balance_columns": False})
    if "short continuation" in reason and getattr(c, "keep_tables_together", False) is False:
        _add(fixes, job, "Allow table rows to split",
             "Set the table row split policy to auto to carry table content further.",
             {"content.table_row_break": "auto"})
    if want_span and not getattr(c, "span_wide_tables", True):
        _add(fixes, job, "Widen tables across columns",
             f"Let wide tables use several columns to absorb the {area} gap at {location}.",
             {"content.span_wide_tables": True})
    if "oversized" in reason:
        scale = float(getattr(c, "table_scale", 1.0) or 1.0)
        if scale > 0.45:
            target = round(max(0.4, scale - 0.1), 2)
            _add(fixes, job, "Shrink tables 10%",
                 f"Reduce Table scale from {scale:g}× to {target:g}× so a large table "
                 "fits with less trailing whitespace.",
                 {"content.table_scale": target})
        if not getattr(c, "code_wrap", False):
            _add(fixes, job, "Wrap long code",
                 "Turn on Wrap code so an oversized code block can fill the column width.",
                 {"content.code_wrap": True})
        if getattr(c, "keep_tables_together", False):
            _add(fixes, job, "Allow tables to split",
                 "Let the oversized table continue on the next page or column.",
                 {"content.keep_tables_together": False})
        if str(getattr(c, "table_row_break", "avoid")) != "auto":
            _add(fixes, job, "Allow table rows to split",
                 "Permit rows taller than the printable area to split across pages.",
                 {"content.table_row_break": "auto"})
    if "hard break" in reason and getattr(c, "chapter_breaks", False):
        _add(fixes, job, "Avoid forced chapter breaks",
             "Let chapters begin on the current page instead of a forced new page.",
             {"content.chapter_breaks": False})
    return fixes


def describe_gap_fix(finding, fix: GapFix) -> str:
    """Before/after context for one candidate trial."""
    return (f"{fix.label}: {fix.description} Aimed at {getattr(finding, 'reason', 'gap')} "
            f"gap ({getattr(finding, 'area_mm2', 0.0):.1f} mm²), setting "
            f"{fix.change_text()}.")
