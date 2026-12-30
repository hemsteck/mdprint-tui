"""Item 96: renderer capability matrix and fallback preview."""

from __future__ import annotations

ENGINES = ("chromium", "vivliostyle", "weasyprint")
LEVELS = {"native": 3, "tested": 2, "partial": 1, "manual": 1, "unsupported": 0}
FEATURES = [
    {
        "id": "columns",
        "label": "Multi-column text",
        "engines": {"chromium": "tested", "vivliostyle": "native", "weasyprint": "tested"},
    },
    {
        "id": "sidenotes_outer",
        "label": "True outer-margin sidenotes",
        "engines": {"chromium": "partial", "vivliostyle": "native", "weasyprint": "tested"},
        "note": "Chromium clips floats to the column container; Vivliostyle/WeasyPrint place in the outer margin.",
    },
    {
        "id": "bookmarks",
        "label": "PDF bookmarks / outline",
        "engines": {"chromium": "tested", "vivliostyle": "tested", "weasyprint": "tested"},
    },
    {
        "id": "merged_cells",
        "label": "Merged table cells",
        "engines": {"chromium": "native", "vivliostyle": "native", "weasyprint": "native"},
    },
    {
        "id": "baseline_grid",
        "label": "Baseline grid alignment",
        "engines": {"chromium": "partial", "vivliostyle": "tested", "weasyprint": "tested"},
    },
    {
        "id": "table_continuation",
        "label": "Table continuation bands/prose",
        "engines": {"chromium": "partial", "vivliostyle": "tested", "weasyprint": "partial"},
    },
    {
        "id": "wide_table_flow",
        "label": "Wide-table span/float flow",
        "engines": {"chromium": "partial", "vivliostyle": "native", "weasyprint": "partial"},
    },
    {
        "id": "code_wrap",
        "label": "Long code-line wrapping checks",
        "engines": {"chromium": "tested", "vivliostyle": "tested", "weasyprint": "tested"},
    },
    {
        "id": "column_rule",
        "label": "Column rules",
        "engines": {"chromium": "partial", "vivliostyle": "tested", "weasyprint": "tested"},
    },
    {
        "id": "imposition_marks",
        "label": "Crop/fold marks and bleed",
        "engines": {"chromium": "native", "vivliostyle": "native", "weasyprint": "native"},
    },
    {
        "id": "footnotes",
        "label": "Real footnotes",
        "engines": {"chromium": "partial", "vivliostyle": "tested", "weasyprint": "native"},
    },
    {
        "id": "math",
        "label": "Math rendering",
        "engines": {"chromium": "tested", "vivliostyle": "partial", "weasyprint": "partial"},
    },
]


def renderer_matrix():
    """Return the capability matrix with level scores and per-engine aggregates."""
    features = []
    for feature in FEATURES:
        engines = dict(feature["engines"])
        features.append(
            {
                **feature,
                "levels": dict(engines),
                "scores": {
                    engine: LEVELS.get(engines.get(engine, "unsupported"), 0) for engine in ENGINES
                },
            }
        )
    return {"engines": list(ENGINES), "features": features, "levels": dict(LEVELS)}


def feature_level(engine, feature_id):
    for feature in FEATURES:
        if feature["id"] == feature_id:
            return feature["engines"].get(engine, "unsupported")
    return "unsupported"


def requested_features(job, markdown=""):
    """Infer capability needs from job settings and Markdown content."""
    features = set()
    content = getattr(job, "content", None)
    if int(getattr(content, "columns", 1) or 1) > 1:
        features.add("columns")
    if bool(getattr(content, "sidenotes", False)):
        features.add("sidenotes_outer")
    if float(getattr(content, "baseline_grid_mm", 0) or 0) > 0:
        features.add("baseline_grid")
    if bool(getattr(content, "wide_table_flow", False)):
        features.update(("wide_table_flow", "table_continuation"))
    if bool(getattr(content, "column_rule", False)):
        features.add("column_rule")
    text = str(markdown or "")
    if "```" in text:
        features.add("code_wrap")
    if "|" in text and "---" in text:
        features.add("table_continuation")
    if "\n# " in "\n" + text or text.lstrip().startswith("# "):
        features.add("bookmarks")
    return sorted(features)


def capability_check(job, markdown=""):
    """Check the selected renderer against inferred needs and produce fallback advice."""
    engine = str(getattr(job, "renderer", "chromium") or "chromium").lower()
    needs = requested_features(job, markdown)
    gaps = []
    for feature in needs:
        level = feature_level(engine, feature)
        if LEVELS.get(level, 0) < LEVELS["tested"]:
            gaps.append(
                {
                    "feature": feature,
                    "engine": engine,
                    "level": level,
                    "note": next(
                        (item.get("note", "") for item in FEATURES if item["id"] == feature), ""
                    ),
                }
            )
    scores = {}
    for candidate in ENGINES:
        scores[candidate] = (
            sum(LEVELS[feature_level(candidate, feature)] for feature in needs) if needs else 0
        )
    ranked = sorted(
        ENGINES, key=lambda name: (-scores[name], 0 if name == engine else 1, ENGINES.index(name))
    )
    recommended = engine if not gaps else ranked[0]
    return {
        "engine": engine,
        "requested_features": needs,
        "gaps": gaps,
        "compatible": not gaps,
        "scores": scores,
        "recommended_engine": recommended,
        "fallback_required": recommended != engine,
        "matrix": renderer_matrix(),
    }


def fallback_preview(job, markdown=""):
    """Describe the proposed fallback build without mutating the job."""
    check = capability_check(job, markdown)
    changes = []
    if check["fallback_required"]:
        changes.append(
            {
                "renderer": check["recommended_engine"],
                "reason": "Best capability coverage for requested features: "
                + ", ".join(check["requested_features"]),
            }
        )
    preview = {
        "current_renderer": check["engine"],
        "recommended_renderer": check["recommended_engine"],
        "changes": changes,
        "gaps": check["gaps"],
        "compatible": check["compatible"],
        "scores": check["scores"],
    }
    return preview


def preview_job(job, markdown=""):
    """Return a deep-copied job configured with the fallback renderer when one is recommended."""
    import copy

    preview = fallback_preview(job, markdown)
    copy_job = copy.deepcopy(job)
    if preview["changes"]:
        copy_job.renderer = preview["recommended_renderer"]
    return {"job": copy_job, "preview": preview}


__all__ = [
    "ENGINES",
    "FEATURES",
    "LEVELS",
    "capability_check",
    "fallback_preview",
    "feature_level",
    "preview_job",
    "renderer_matrix",
    "requested_features",
]
