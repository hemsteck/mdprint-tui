"""P1-1 live-PDF remainder: measure dense-table gaps from rendered PDF geometry."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import pymupdf as fitz


@dataclass
class LiveGapMetrics:
    columns: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    table_width: float = 0.0
    page_text_width: float = 0.0
    whitespace: float = 0.0
    imbalance: float = 0.0
    gap_variance: float = 0.0
    score: float = 0.0


@dataclass
class LiveGapTrial:
    name: str
    metrics: LiveGapMetrics
    accepted: bool
    reason: str
    delta_score: float
    trace: str


def _metrics(columns, gaps, page_text_width):
    widths = [max(0.0, float(value)) for value in columns]
    gap_values = [max(0.0, float(value)) for value in gaps]
    table_width = sum(widths) + sum(gap_values)
    total_gap = sum(gap_values)
    whitespace = max(0.0, float(page_text_width) - table_width)
    n = len(widths) or 1
    equal = sum(widths) / n if widths else 0.0
    imbalance = sum(abs(width - equal) for width in widths) / max(1.0, sum(widths)) * 100.0
    avg_gap = total_gap / max(1, len(gap_values)) if gap_values else 0.0
    gap_variance = (
        sum((gap - avg_gap) ** 2 for gap in gap_values) / max(1, len(gap_values))
    ) ** 0.5
    score = whitespace * 0.4 + imbalance * 0.8 + gap_variance * 1.5
    return LiveGapMetrics(
        [round(value, 3) for value in widths],
        [round(value, 3) for value in gap_values],
        round(table_width, 3),
        round(float(page_text_width), 3),
        round(whitespace, 3),
        round(imbalance, 3),
        round(gap_variance, 3),
        round(score, 3),
    )


def extract_pdf_tables(pdf_path):
    """Return rasterised table geometry measured from the rendered PDF pages."""
    results = []
    with fitz.open(str(pdf_path)) as pdf:
        for page_index, page in enumerate(pdf):
            try:
                finder = page.find_tables()
                tables = list(getattr(finder, "tables", []) or [])
            except (RuntimeError, ValueError, AttributeError):
                tables = []
            for table_index, table in enumerate(tables):
                rows = list(getattr(table, "rows", []) or [])
                cells = []
                for row in rows[:2]:
                    for cell in getattr(row, "cells", []) or []:
                        if cell is not None:
                            cells.append(tuple(float(value) for value in cell))
                if not cells:
                    continue
                # Use first-row cell x intervals when available, else derive from table bbox.
                bbox = tuple(float(value) for value in table.bbox)
                first_row = [cell for cell in cells if abs(cell[1] - bbox[1]) < 2.0]
                x_edges = []
                for cell in first_row or [bbox]:
                    x_edges.append((cell[0], cell[2]))
                x_edges.sort()
                columns = []
                previous_right = None
                for left, right in x_edges:
                    if previous_right is not None and left - previous_right < 1.0:
                        left = previous_right
                    if right > left:
                        columns.append((left, right))
                    previous_right = right
                if not columns:
                    columns = [(bbox[0], bbox[2])]
                widths = [right - left for left, right in columns]
                gaps = [
                    max(0.0, columns[i + 1][0] - columns[i][1]) for i in range(len(columns) - 1)
                ]
                results.append(
                    {
                        "page": page_index,
                        "table_index": table_index,
                        "bbox": list(bbox),
                        "columns": [list(bounds) for bounds in columns],
                        "widths": widths,
                        "gaps": gaps,
                        "page_text_width": float(page.rect.width),
                    }
                )
    return results


def live_gap_trials(pdf_path, table_selector=0):
    """Measure live PDF columns and evaluate before/after gap-fix candidates."""
    tables = extract_pdf_tables(pdf_path)
    if not tables:
        return {
            "tables": [],
            "trials": [],
            "rejected": [],
            "summary": "No rendered PDF tables detected.",
        }
    table = tables[table_selector] if isinstance(table_selector, int) else tables[0]
    widths, gaps, page_width = table["widths"], table["gaps"], table["page_text_width"]
    base = _metrics(widths, gaps, page_width)
    candidates = []
    if gaps:
        candidates.append(
            ("tighten-gutters", [gap * 0.75 for gap in gaps], "Reduce inter-column gutters by 25%")
        )
    candidates.append(("widen-to-measure", widths, "Expand table toward page text measure"))
    candidates.append(
        (
            "equalize-columns",
            [sum(widths) / max(1, len(widths))] * len(widths),
            "Equalize column widths",
        )
    )
    max_width = max(widths) if widths else 0.0
    if max_width > 0:
        candidates.append(
            (
                "cap-wide-column",
                [min(width, max_width * 0.85) for width in widths],
                "Cap widest column at 85%",
            )
        )
    trials = []
    for name, candidate_widths, description in candidates:
        candidate_gaps = list(gaps)
        candidate_page = page_width
        if name == "widen-to-measure":
            scale = (page_width - sum(gaps)) / sum(widths) if sum(widths) else 1.0
            candidate_widths = [width * scale for width in widths]
        metrics = _metrics(candidate_widths, candidate_gaps, candidate_page)
        accepted = metrics.score < base.score - 1e-6
        delta = round(metrics.score - base.score, 3)
        reason = (
            "accepted: lower measured budget score"
            if accepted
            else "rejected: no measured improvement"
        )
        trace = f"{name} ({description}): before {base.score} → after {metrics.score}; whitespace {base.whitespace}→{metrics.whitespace}, imbalance {base.imbalance}→{metrics.imbalance}, gap variance {base.gap_variance}→{metrics.gap_variance}"
        trials.append(LiveGapTrial(name, metrics, accepted, reason, delta, trace))
    ranked = sorted(
        trials, key=lambda item: (0 if item.accepted else 1, item.metrics.score, item.name)
    )
    rejected = [
        {
            "name": item.name,
            "reason": item.reason,
            "deficit": round(max(0.0, item.metrics.score), 3),
            "trace": item.trace,
            "metrics": asdict(item.metrics),
        }
        for item in ranked
        if not item.accepted
    ]
    return {
        "tables": tables,
        "table": table,
        "base": asdict(base),
        "trials": [asdict(item) for item in ranked],
        "accepted": [item.name for item in ranked if item.accepted],
        "rejected": rejected,
        "summary": f"{len(tables)} rendered table(s); {len([t for t in ranked if t.accepted])} accepted / {len(rejected)} rejected live gap fixes; base score {base.score}",
    }


__all__ = ["LiveGapMetrics", "LiveGapTrial", "extract_pdf_tables", "live_gap_trials"]
