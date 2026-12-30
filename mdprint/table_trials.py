"""P1-1 dense-table remainder: measured gap-fix trials, budget ranking, rejected traces."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .table_columns import measure_column_bounds, normalise_rows, solve_widths


@dataclass(frozen=True)
class TrialMetrics:
    widths: tuple[float, ...] = ()
    total_width_pt: float = 0.0
    available_pt: float = 0.0
    whitespace_pt: float = 0.0
    overflow: bool = False
    overflow_pt: float = 0.0
    wrapped_cells: int = 0
    awkward_breaks: int = 0
    fill_ratio: float = 0.0
    imbalance: float = 0.0
    score: float = 0.0


@dataclass
class TableTrial:
    name: str
    settings: dict = field(default_factory=dict)
    metrics: TrialMetrics = field(default_factory=TrialMetrics)
    accepted: bool = False
    reason: str = ""
    delta_score: float = 0.0
    trace: str = ""

    def as_dict(self):
        data = asdict(self)
        data["metrics"] = asdict(self.metrics)
        return data


def _measure_cells(rows, widths, font, font_size, padding):
    wrapped = awkward = 0
    for row in rows:
        for index, text in enumerate(row):
            if index >= len(widths) or not text:
                continue
            usable = max(0.0, widths[index] - 2 * padding)
            natural = font.text_length(text, fontsize=font_size)
            if natural > usable + 1e-6:
                wrapped += 1
                words = text.split()
                if len(words) > 1:
                    longest = max(font.text_length(word, fontsize=font_size) for word in words)
                    if longest > usable * 0.72:
                        awkward += 1
                elif natural > usable * 1.5:
                    awkward += 1
    return wrapped, awkward


def evaluate_solution(
    rows,
    font,
    font_size,
    available,
    *,
    padding=3.0,
    max_column_pt=90.0,
    column_min_pt=None,
    column_max_pt=None,
    dash_weights=None,
):
    """Measure one table candidate with the real column solver and return TrialMetrics."""
    table_rows = normalise_rows(rows)
    bounds = measure_column_bounds(
        table_rows,
        font,
        font_size,
        padding=padding,
        max_column_pt=max_column_pt,
        column_min_pt=column_min_pt,
        column_max_pt=column_max_pt,
    )
    solution = solve_widths(
        table_rows,
        font,
        font_size,
        available,
        padding=padding,
        max_column_pt=max_column_pt,
        column_min_pt=column_min_pt,
        column_max_pt=column_max_pt,
        dash_weights=dash_weights,
        bounds=bounds,
        strict=False,
    )
    widths = tuple(float(value) for value in solution.widths)
    total = sum(widths)
    minimums = bounds.minimum
    overflow_pt = max(0.0, sum(minimums) - float(available))
    overflow = bool(solution.overflow or overflow_pt > 1e-6)
    whitespace = max(0.0, float(available) - total)
    wrapped, awkward = _measure_cells(table_rows, widths, font, font_size, padding)
    count = len(widths)
    equal = 100.0 / count if count else 0.0
    imbalance = (
        max((abs(100.0 * width / total - equal) for width in widths), default=0.0)
        if total > 0
        else 0.0
    )
    fill = min(1.0, total / available) if available > 0 else 0.0
    # Lower score is better: overflow dominates; wrapping/awkwardness next; whitespace and imbalance tie-break.
    score = (
        overflow_pt * 1000.0
        + (250.0 if solution.overflow else 0.0)
        + wrapped * 12.0
        + awkward * 18.0
        + whitespace * 1.5
        + imbalance * 0.25
    )
    return TrialMetrics(
        widths,
        round(total, 3),
        round(float(available), 3),
        round(whitespace, 3),
        overflow,
        round(overflow_pt, 3),
        wrapped,
        awkward,
        round(fill, 4),
        round(imbalance, 3),
        round(score, 3),
    )


def _gap_fix_candidates(available, padding, font_size, dash_weights):
    return [
        (
            "tighten-cell-padding",
            "Reduce cell padding to reclaim wrapped cell space",
            {"padding": max(1.5, padding * 0.7)},
        ),
        (
            "widen-span",
            "Offer 2 extra padding units of track width",
            {"available": float(available) + padding * 2},
        ),
        (
            "smaller-table-type",
            "Reduce table type size 6%",
            {"font_size": max(4.0, font_size * 0.94)},
        ),
        (
            "unweighted-slack",
            "Share slack evenly instead of following dash weights",
            {"dash_weights": None},
        ),
        (
            "relax-column-cap",
            "Raise per-column cap so wide content is not starved",
            {"max_column_pt": 120.0},
        ),
        (
            "tight-column-floor",
            "Lower the per-column floor to fit more fields",
            {"column_min_pt": [0.0] * 16},
        ),
    ]


def trial_gap_fixes(
    rows,
    font,
    font_size,
    available,
    *,
    padding=3.0,
    max_column_pt=90.0,
    column_min_pt=None,
    column_max_pt=None,
    dash_weights=None,
):
    """Run measured before/after gap-fix trials; return (trials, base_metrics) with accepted/rejected ranking."""
    base = evaluate_solution(
        rows,
        font,
        font_size,
        available,
        padding=padding,
        max_column_pt=max_column_pt,
        column_min_pt=column_min_pt,
        column_max_pt=column_max_pt,
        dash_weights=dash_weights,
    )
    trials = []
    for name, description, changes in _gap_fix_candidates(
        available, padding, font_size, dash_weights
    ):
        candidate = {
            "padding": padding,
            "available": available,
            "font_size": font_size,
            "max_column_pt": max_column_pt,
            "column_min_pt": column_min_pt,
            "dash_weights": dash_weights,
        }
        candidate.update(changes)
        try:
            metrics = evaluate_solution(
                rows,
                font,
                candidate["font_size"],
                candidate["available"],
                padding=candidate["padding"],
                max_column_pt=candidate["max_column_pt"],
                column_min_pt=candidate["column_min_pt"],
                column_max_pt=column_max_pt,
                dash_weights=candidate["dash_weights"],
            )
        except (ValueError, TypeError) as error:
            trials.append(
                TableTrial(
                    name,
                    changes,
                    base,
                    False,
                    f"rejected: solver error {error}",
                    0.0,
                    f"{name}: rejected ({error})",
                )
            )
            continue
        accepted = metrics.score < base.score - 1e-6
        delta = round(metrics.score - base.score, 3)
        reason = "accepted: lower budget score" if accepted else "rejected: no measured improvement"
        trace = f"{name}: before {base.score} → after {metrics.score} (wrapped {base.wrapped_cells}→{metrics.wrapped_cells}, whitespace {base.whitespace_pt}→{metrics.whitespace_pt})"
        trials.append(TableTrial(name, changes, metrics, accepted, reason, delta, trace))
    return trials, base


def rank_budget(trials):
    """Rank trials by score: accepted fixes first (best score), then rejected by score with traces."""
    ordered = sorted(
        trials, key=lambda trial: (0 if trial.accepted else 1, trial.metrics.score, trial.name)
    )
    for index, trial in enumerate(ordered, 1):
        trial.settings["budget_rank"] = index
    return ordered


def rejected_traces(trials):
    """Return rejected trials with explicit trace/deficit information."""
    result = []
    for trial in trials:
        if trial.accepted:
            continue
        deficit = round(max(0.0, trial.metrics.score), 3)
        result.append(
            {
                "name": trial.name,
                "reason": trial.reason,
                "deficit": deficit,
                "trace": trial.trace,
                "overflow_pt": trial.metrics.overflow_pt,
                "wrapped_cells": trial.metrics.wrapped_cells,
                "whitespace_pt": trial.metrics.whitespace_pt,
                "settings": dict(trial.settings),
            }
        )
    return result


def trial_report(trials, base):
    ranked = rank_budget(trials)
    accepted = [trial.name for trial in ranked if trial.accepted]
    rejected = rejected_traces(trials)
    return {
        "base": asdict(base),
        "accepted": accepted,
        "rejected": rejected,
        "ranking": [
            {
                "rank": index,
                "name": trial.name,
                "score": trial.metrics.score,
                "accepted": trial.accepted,
            }
            for index, trial in enumerate(ranked, 1)
        ],
        "summary": f"{len(accepted)} accepted / {len(rejected)} rejected gap fixes; base score {base.score}",
    }


def _default_font():
    class MonoFont:
        def text_length(self, text, fontsize=10):
            return len(str(text)) * 0.55 * float(fontsize)

    return MonoFont()


def tuning_cases():
    """Additional measured table-column tuning cases beyond the base solver tests."""
    return [
        {
            "name": "wide-numeric-decimal",
            "rows": [
                ["ID", "Tax", "Total"],
                ["1", "1,234.50", "99,999.95"],
                ["2", "12.00", "7.25"],
            ],
            "font_size": 9.0,
            "available": 180.0,
            "kwargs": {"dash_weights": [1, 3, 3]},
        },
        {
            "name": "long-unbreakable-token",
            "rows": [
                ["Key", "Reference"],
                ["A1", "supercalifragilisticexpialidocious-reference-code-2026"],
            ],
            "font_size": 9.0,
            "available": 220.0,
            "kwargs": {"column_max_pt": 70.0},
        },
        {
            "name": "many-fields-narrow",
            "rows": [["a", "b", "c", "d", "e", "f", "g"], ["1", "2", "3", "4", "5", "6", "7"]],
            "font_size": 9.0,
            "available": 150.0,
            "kwargs": {},
        },
        {
            "name": "cjk-mixed-widths",
            "rows": [["名称", "说明"], ["短", "这是一个比较长的中文说明文本"], ["x", "y"]],
            "font_size": 9.0,
            "available": 200.0,
            "kwargs": {"dash_weights": [1, 4]},
        },
        {
            "name": "empty-cells-balanced",
            "rows": [["A", "B", "C"], ["", "", ""], ["one", "", "three"]],
            "font_size": 8.0,
            "available": 240.0,
            "kwargs": {},
        },
        {
            "name": "tight-column-floor",
            "rows": [["No", "Description"], ["1", "A short note"], ["2", "Another note"]],
            "font_size": 8.5,
            "available": 140.0,
            "kwargs": {"column_min_pt": [16, 16]},
        },
    ]


def run_tuning_cases():
    """Run every tuning case through bounds/solver and return measured summary rows."""
    font = _default_font()
    results = []
    for case in tuning_cases():
        metrics = evaluate_solution(
            case["rows"],
            font,
            case["font_size"],
            case["available"],
            **{key: value for key, value in case["kwargs"].items() if key != "column_min_pt"},
            **(
                {"column_min_pt": case["kwargs"]["column_min_pt"]}
                if "column_min_pt" in case["kwargs"]
                else {}
            ),
        )
        results.append(
            {
                "case": case["name"],
                "score": metrics.score,
                "overflow": metrics.overflow,
                "wrapped_cells": metrics.wrapped_cells,
                "whitespace_pt": metrics.whitespace_pt,
                "widths": metrics.widths,
                "fill_ratio": metrics.fill_ratio,
            }
        )
    return results


def broader_corpus():
    """Broader regression table corpora beyond the six tuning cases."""
    return [
        {
            "name": "single-column",
            "rows": [["Only"], ["One value"], ["Another"]],
            "availability": 180.0,
            "font_size": 9.0,
            "kwargs": {},
        },
        {
            "name": "escaped-pipes",
            "rows": [["Formula", "Meaning"], [r"a \| b", "alternation"], [r"x \| y", "choice"]],
            "availability": 200.0,
            "font_size": 9.0,
            "kwargs": {},
        },
        {
            "name": "ragged-rows",
            "rows": [["A", "B", "C"], ["1"], ["1", "2"], ["1", "2", "3", "4"]],
            "availability": 190.0,
            "font_size": 8.5,
            "kwargs": {},
        },
        {
            "name": "long-header",
            "rows": [["A very long descriptive column header", "Value"], ["row", "1"]],
            "availability": 200.0,
            "font_size": 9.0,
            "kwargs": {"column_max_pt": 80.0},
        },
        {
            "name": "dense-numeric",
            "rows": [
                ["Qty", "Unit", "Price", "Tax", "Total"],
                ["1", "ea", "1.00", "0.19", "1.19"],
                ["100", "box", "99.99", "18.99", "118.98"],
            ],
            "availability": 220.0,
            "font_size": 8.5,
            "kwargs": {"dash_weights": [1, 1, 2, 1, 2]},
        },
        {
            "name": "empty-cells-wide",
            "rows": [["A", "B", "C", "D"], ["", "", "", ""], ["", "x", "", "y"]],
            "availability": 240.0,
            "font_size": 9.0,
            "kwargs": {},
        },
        {
            "name": "mixed-scripts",
            "rows": [
                ["Term", "Übersetzung"],
                ["Straße", "street"],
                ["名称", "name"],
                ["رقم", "number"],
            ],
            "availability": 210.0,
            "font_size": 8.5,
            "kwargs": {},
        },
        {
            "name": "tight-floor-many",
            "rows": [
                ["1", "2", "3", "4", "5", "6", "7", "8"],
                ["a", "b", "c", "d", "e", "f", "g", "h"],
            ],
            "availability": 200.0,
            "font_size": 8.0,
            "kwargs": {"column_min_pt": [12] * 8},
        },
    ]


def run_broader_corpus():
    font = _default_font()
    results = []
    for case in broader_corpus():
        kwargs = dict(case.get("kwargs") or {})
        metrics = evaluate_solution(
            case["rows"], font, case["font_size"], case["availability"], **kwargs
        )
        results.append(
            {
                "case": case["name"],
                "score": metrics.score,
                "overflow": metrics.overflow,
                "wrapped_cells": metrics.wrapped_cells,
                "columns": len(metrics.widths),
                "whitespace_pt": metrics.whitespace_pt,
            }
        )
    return results


__all__ = [
    "broader_corpus",
    "run_broader_corpus",
    "TableTrial",
    "TrialMetrics",
    "evaluate_solution",
    "rank_budget",
    "rejected_traces",
    "run_tuning_cases",
    "trial_gap_fixes",
    "trial_report",
    "tuning_cases",
]
