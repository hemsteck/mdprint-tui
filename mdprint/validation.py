"""Parse form values without mutating the working job or the user's text.

Also owns structured validation results (`ValidationIssue`) for the job model: the
human `Job.validate()` warning strings are derived from the same ordered checks, so
CLI/Qt callers get stable `code`/`severity`/`key`/`hint` fields without duplicating
the cross-field invariants.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .units import PT_PER_MM, TO_MM, parse_mm


@dataclass(frozen=True)
class ValidationIssue:
    """One structured validation result for a job/settings value."""

    code: str
    severity: str                 # "error" or "warning"
    message: str
    key: str = ""
    hint: str = ""

    def to_dict(self) -> dict:
        return {"code": self.code, "severity": self.severity, "message": self.message,
                "key": self.key, "hint": self.hint}

    def __str__(self) -> str:
        return self.message


def validation_issues(job) -> list[ValidationIssue]:
    """Run the cross-field job invariants and return structured issues in policy order."""
    issues: list[ValidationIssue] = []

    def error(code: str, message: str, key: str = "", hint: str = "") -> None:
        issues.append(ValidationIssue(code, "error", message, key, hint))

    def warning(code: str, message: str, key: str = "", hint: str = "") -> None:
        issues.append(ValidationIssue(code, "warning", message, key, hint))

    from .paper import paper as get_paper
    from .spec import (
        BLEED_MAX_MM,
        CREEP_MAX_MM,
        CROP_MARKS,
        MODES,
        ORIENTATIONS,
        PAGE_LABELS,
        SHEET_IDENTIFY,
    )

    if any(not -10 <= float(offset) <= 10
           for offset in (job.calibration_x_mm, job.calibration_y_mm)):
        error("calibration.range", "Printer calibration offsets must be between −10 and 10 mm",
              "calibration_x_mm", "Use an offset within -10..10 mm.")
    if job.mode not in MODES:
        error("mode.invalid", f"mode must be one of {MODES}", "mode")
    try:
        get_paper(job.sheet.paper)
    except ValueError as exc:
        error("sheet.paper.unknown", str(exc), "sheet.paper")
    c = job.content
    if not isinstance(job.block_layouts, dict) or not all(isinstance(key, str) for key in job.block_layouts):
        error("block_layouts.invalid", "Block layouts must be keyed by block ID.", "block_layouts")
    elif job.block_layouts:
        from .block_layout import check_options
        for block_key, options in job.block_layouts.items():
            try:
                check_options(options)
            except ValueError as exc:
                error("block_layouts.invalid", str(exc), f"block_layouts.{block_key}")
                break
        if job.renderer != "vivliostyle":
            warning("block_layouts.renderer",
                    "Block layouts require Vivliostyle. These choices are inactive with this renderer.",
                    "renderer", "Choose the Vivliostyle renderer to activate block layouts.")
    from .typography import module_rules, typography_rules
    try:
        typography_rules(c)
    except ValueError as exc:
        error("typography.invalid", str(exc), "content.typography")
    if not isinstance(job.css.module_css, dict):
        error("css.module_css.invalid", "Expected CSS declarations by module scope.", "css.module_css")
    else:
        for scope, text in job.css.module_css.items():
            try:
                module_rules(scope, text)
            except ValueError as exc:
                error("css.module_css.invalid", str(exc), f"css.module_css.{scope}")
    if c.code_block_pt is not None and not 1 <= c.code_block_pt <= 72:
        error("content.code_block_pt.range", "Code block type size must be between 1 and 72 pt",
              "content.code_block_pt", "Use a value from 1 to 72 pt.")
    if c.wide_table_flow not in ("compact", "prose-below"):
        error("content.wide_table_flow.invalid", "Wide-table flow must be compact or prose-below",
              "content.wide_table_flow")
    if c.table_span not in ("auto", "column", "half", "full"):
        error("content.table_span.invalid", "Table width must be auto, column, half or full",
              "content.table_span")
    if c.columns < 0 or c.columns > 12:
        error("content.columns.range", "columns must be between 0 (style default) and 12",
              "content.columns")
    if job.sheet.orientation not in ORIENTATIONS:
        error("sheet.orientation.invalid", f"orientation must be one of {ORIENTATIONS}",
              "sheet.orientation")
    if job.sheet.flip not in ("short", "long"):
        error("sheet.flip.invalid", "flip must be 'short' or 'long'", "sheet.flip")
    if job.sheet.page_labels not in PAGE_LABELS:
        error("sheet.page_labels.invalid", f"page_labels must be one of {PAGE_LABELS}",
              "sheet.page_labels")
    if job.sheet.sheet_identify not in SHEET_IDENTIFY:
        error("sheet.sheet_identify.invalid",
              f"sheet_identify must be one of {SHEET_IDENTIFY}", "sheet.sheet_identify")
    if job.sheet.crop_marks not in CROP_MARKS:
        error("sheet.crop_marks.invalid", f"crop_marks must be one of {CROP_MARKS}",
              "sheet.crop_marks")
    if not 0.0 <= float(job.sheet.bleed_mm or 0.0) <= BLEED_MAX_MM:
        error("sheet.bleed_mm.range", f"bleed must be between 0 and {BLEED_MAX_MM:g} mm",
              "sheet.bleed_mm", f"Use 0 to {BLEED_MAX_MM:g} mm.")
    if not 0.0 <= float(job.sheet.creep_mm or 0.0) <= CREEP_MAX_MM:
        error("sheet.creep_mm.range", f"creep must be between 0 and {CREEP_MAX_MM:g} mm",
              "sheet.creep_mm")
    if c.body_size_pt is not None and not (2.0 <= c.body_size_pt <= 24.0):
        error("content.body_size_pt.range", "body size must be between 2 and 24 pt",
              "content.body_size_pt")
    if job.sheet.pages_per_sheet is not None and job.sheet.pages_per_sheet < 1:
        error("sheet.pages_per_sheet.range", "pages_per_sheet must be >= 1",
              "sheet.pages_per_sheet")
    if job.mode == "booklet" and job.sheet.pages_per_sheet is not None:
        least = 4 if job.sheet.duplex else 2
        if job.sheet.pages_per_sheet < least:
            error("sheet.booklet_pages.range",
                  f"a booklet needs at least {least} pages per sheet "
                  f"(pages_per_sheet={job.sheet.pages_per_sheet}); with duplex "
                  f"{job.sheet.duplex!r} that is {least // 2} leaf/leaves per printed side",
                  "sheet.pages_per_sheet")
    if job.sheet.pages_per_sheet and job.sheet.pages_per_sheet > 32:
        warning("sheet.pages_per_sheet.large", "pages per sheet > 32: text will be very small",
                "sheet.pages_per_sheet")
    if c.headings_scale <= 0 or c.code_scale <= 0 or c.table_scale <= 0:
        error("content.scale_factors.range", "content scale factors must be > 0",
              "content.headings_scale")
    if c.body_size_pt is None and max(c.headings_scale, c.code_scale) > 2.5:
        warning("content.scale_factors.large",
                "large scale factors with default body size", "content.body_size_pt")
    if job.sheet.guides == "fold+cut" and job.mode not in ("zine", "booklet"):
        warning("sheet.guides.fold_cut", "cut guides make sense for folded sheet modes",
                "sheet.guides")
    if job.mode == "zine" and job.sheet.duplex:
        warning("mode.zine_duplex", f"{job.mode} prints single-sided; duplex ignored",
                "sheet.duplex")
    if float(job.sheet.creep_mm or 0.0) and job.mode != "booklet":
        warning("sheet.creep.mode",
                "creep compensation only applies to booklets — a zine is a single "
                "sheet, so there are no nested leaves whose depth could accumulate",
                "sheet.creep_mm")
    migrated = job.__dict__.get("_migrated_mode")
    if migrated:
        extra = (" the sheet was turned to landscape (the fold needs 4 columns x 2"
                 " rows)." if job.__dict__.get("_migrated_orientation") else "")
        warning("mode.migrated",
                f"mode '{migrated}' no longer exists – loaded as '{job.mode}' "
                f"(the PocketMod is the zine fold: one sheet, one cut, 8 pages).{extra}",
                "mode")
    from . import overlay as _overlay
    selected = _overlay.parts(job.sheet.guides_overlay)
    if selected:
        warning("sheet.guides_overlay.printed",
                f"type-area guides are printed into the PDF "
                f"({_overlay.level(job.sheet.guides_overlay)}: {', '.join(selected)}) "
                "– for checking, not for the final print",
                "sheet.guides_overlay")
    return issues


def _length_example(field, text, unit):
    suffix = re.search(r"[a-z]+$", text.strip().lower())
    preferred = suffix.group() if suffix and suffix.group() in TO_MM else unit
    example = field.default if field.kind == "slider" else 2
    if not example and field.kind == "slider":
        example = (field.lo + field.hi) / 2
    as_mm = example / PT_PER_MM if unit == "pt" else example
    return f"{as_mm / TO_MM[preferred]:.4g}{preferred}"


def parse_entry(field, raw):
    if not isinstance(raw, str) or not raw.strip():
        return raw.strip() if isinstance(raw, str) and field.kind in ("int", "float", "slider") else raw
    if field.key == "content.margins_explicit":
        try:
            values = [parse_mm(part) for part in raw.split(";" if ";" in raw else ",")]
            if len(values) not in (1, 4) or any(v < 0 or not math.isfinite(v) for v in values):
                raise ValueError
        except ValueError:
            raise ValueError("Use 1 or 4 lengths, e.g. 8mm,6mm,8mm,6mm") from None
        return ",".join(map(str, values))
    if field.kind == "color":
        from .colour import validate_colour
        message = validate_colour(raw, label=field.label)
        if message:
            raise ValueError(message)
        return raw.strip()
    if field.kind not in ("int", "float", "slider"):
        return raw
    unit = "mm" if field.key.endswith("_mm") else "pt" if field.key.endswith("_pt") else ""
    integer = field.kind == "int" or field.integral
    try:
        if unit:
            text = raw.strip()
            if unit == "pt" and text[-1].isdigit():
                text += "pt"
            value = parse_mm(text) * (PT_PER_MM if unit == "pt" else 1)
            value = round(value, 9)
        else:
            value = float(raw.replace(",", "."))
        if not math.isfinite(value) or (integer and not value.is_integer()):
            raise ValueError
    except ValueError:
        if unit:
            example = _length_example(field, raw, unit)
            raise ValueError(f"Use mm, cm, in, pt, px or pc. Try {example}") from None
        raise ValueError("Use a whole number, e.g. 2" if integer else "Use a number, e.g. 1.2") from None
    if field.kind == "slider" and not field.lo <= value <= field.hi:
        example = _length_example(field, raw, unit) if unit else f"{field.default:g}"
        suffix = f" {unit}" if unit else ""
        raise ValueError(f"Use {field.lo:g}–{field.hi:g}{suffix}, e.g. {example}")
    if field.key in {"sheet.pages_per_sheet", "sheet.pages_per_sheet_preview", "sheet.cols",
                     "sheet.rows", "sheet.label_count"} and value < 1:
        raise ValueError("Use a positive count, e.g. 2")
    return int(value) if integer else value
