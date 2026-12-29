"""Control sheet: build a print job with the type-area guide overlay, verify it, report.

`mdprint check` exists so a print job can be signed off in one step: it builds the
PDF *with* the overlay guides, proves the imposition (every cell really carries the
logical page the plan claims), measures the result and writes a one-page report
(text plus a printable PDF) that lists margins, column width, body size, warnings
and the files to send to the printer.

Nothing here talks to a printer — it only reads what was built.
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import re
import statistics
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf as fitz

from . import geometry, impose, overlay, pdfops, pipeline
from .paper import PT_PER_MM
from .spec import Job
from .styles import Style, get_style

WS = re.compile(r"\s+")

#: where a check run puts its files (never mixed with the deliverable)
DIRNAME = "mdprint-check"
REPORT_SUFFIX = "_Kontrolle"
SIGNATURE_CHARS = 34


# --------------------------------------------------------------------------- text helpers
def norm(text: str) -> str:
    return WS.sub("", text or "").lower()


def signature(text: str, length: int = SIGNATURE_CHARS) -> str:
    """First characters of the normalised text — enough to identify a page."""
    return norm(text)[:length]


@dataclass
class CellCheck:
    sheet: int
    face: int
    row: int
    col: int
    planned: int
    found: str
    verdict: str            # ok | match(180) | empty | FAIL

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class CheckReport:
    source: str
    findings: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    cells: list[CellCheck] = field(default_factory=list)
    files: dict = field(default_factory=dict)
    overlay: str = "off"
    created: str = ""
    strict: bool = False            # --fail-on-warning: warnings fail the check too

    # ---- verdict ---------------------------------------------------------
    def unexpected_warnings(self) -> list[str]:
        """Warnings that are not the check's own doing (it forces the overlay)."""
        return [w for w in self.warnings if "type-area guides" not in w]

    @property
    def ok(self) -> int:
        return sum(1 for c in self.cells if c.verdict.startswith("ok")
                   or c.verdict.startswith("match"))

    @property
    def empty(self) -> int:
        return sum(1 for c in self.cells if c.verdict == "empty")

    @property
    def bad(self) -> int:
        return sum(1 for c in self.cells if c.verdict == "FAIL")

    @property
    def passed(self) -> bool:
        if self.bad or not self.findings.get("page_sizes_uniform", True):
            return False
        if self.strict:
            return not self.unexpected_warnings()
        return True

    @property
    def verdict(self) -> str:
        if self.bad:
            return f"DEVIATIONS ({self.bad})"
        if not self.findings.get("page_sizes_uniform", True):
            return "DIFFERENT PAGE SIZES"
        if self.strict and self.unexpected_warnings():
            return f"WARNINGS ({len(self.unexpected_warnings())})"
        return "OK"

    def as_dict(self) -> dict:
        return {"source": self.source, "verdict": self.verdict, "passed": self.passed,
                "strict": self.strict, "overlay": self.overlay, "created": self.created,
                "findings": self.findings, "warnings": self.warnings,
                "cells": {"ok": self.ok, "empty": self.empty, "bad": self.bad,
                          "rows": [c.as_dict() for c in self.cells]},
                "files": self.files}

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), indent=2, ensure_ascii=False)


# --------------------------------------------------------------------------- measuring
def _style_label(job: Job, style: Style | None) -> str:
    """Effective style id, marked when it is only the catalogue default."""
    requested = str(job.css.style_id or job.style_id or "").strip()
    resolved = getattr(style, "id", "") or requested or "default"
    return resolved if requested else f"{resolved} (catalogue default)"


def geometry_findings(job: Job, geom, style: Style | None = None) -> dict:
    """Everything you want to know before pressing print, in one dict."""
    c = job.content
    mt, mr, mb, ml = geom.margins
    columns = int(geom.content_columns or 1)
    gap = float(geom.column_gap_mm or 0.0)
    usable = (geom.page_w_mm or 0.0) - ml - mr
    column_width = (usable - gap * (columns - 1)) / columns if columns else usable
    body = c.body_size_pt
    if body is None and style is not None:
        body = style.base_pt() or None
    return {
        "mode": geom.mode,
        "style": _style_label(job, style),
        "style_name": getattr(style, "name", "") or "",
        "sheet": f"{geom.sheet_paper} {geom.sheet_w_mm:.1f}×{geom.sheet_h_mm:.1f} mm "
                 f"({geom.orientation})",
        "grid": f"{int(geom.cols or 1)}×{int(geom.rows or 1)} = "
                f"{int(geom.cols or 1) * int(geom.rows or 1)} cells",
        "duplex": ("duplex, " + ("short edge" if job.sheet.flip == "short"
                                 else "long edge")) if geom.duplex
                  else "single-sided",
        "page": f"{geom.page_paper_name} {geom.page_w_mm:.2f}×{geom.page_h_mm:.2f} mm",
        "columns": f"{columns}" + (f" (gap {gap:g} mm)" if columns > 1 else ""),
        "column_width_mm": round(column_width, 2),
        "type_area_mm": f"{usable:.2f}×{(geom.page_h_mm - mt - mb):.2f}",
        "margins_mm": f"{mt:g}/{mr:g}/{mb:g}/{ml:g}",
        "body_pt_setting": None if body is None else round(float(body), 2),
        "scale": round(float(geom.scale), 3),
        "leading": c.leading,
    }


def analyse_pdf(path: str | Path) -> dict:
    """Page count, page sizes, text sizes of one PDF (also used by the dev tools)."""
    doc = fitz.open(str(path))
    sizes, spans = [], []
    try:
        for page in doc:
            sizes.append((round(page.rect.width / PT_PER_MM, 1),
                          round(page.rect.height / PT_PER_MM, 1)))
            for block in page.get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        if span.get("text", "").strip():
                            spans.append(round(span["size"], 2))
    finally:
        doc.close()
    return {
        "file": Path(path).name,
        "pages": len(sizes),
        "size": f"{sizes[0][0]}x{sizes[0][1]}mm" if sizes else "-",
        "sizes": sizes,
        "uniform": len(set(sizes)) <= 1,
        "spans": len(spans),
        "pt_min": min(spans) if spans else 0.0,
        "pt_median": round(statistics.median(spans), 2) if spans else 0.0,
        "pt_max": max(spans) if spans else 0.0,
    }


def verify_cells(job: Job, geom, print_pdf: str | Path, reader_pdf: str | Path,
                 plan: impose.Plan) -> list[CellCheck]:
    """Does every cell of the imposed PDF really hold its planned logical page?

    Ported from the `tools/check_imposition.py` proof: the text found inside a cell
    must start with the text of the reading page the plan put there (a 180° placement
    is accepted both ways round).
    """
    reader = fitz.open(str(reader_pdf))
    sheets = fitz.open(str(print_pdf))
    # A bled or crop-marked sheet grows around the trim: its media box starts at (0, 0), the
    # trim starts `inset` in, and `marks.grow` translates the content stream by exactly that
    # inset.  A clip rect built from the plan's cell (trim coordinates) would therefore
    # measure a region `inset` off on such a sheet, so each planned cell is moved out by the
    # same inset before it is read.  The inset is 0 for a default job, which keeps every
    # measurement there unchanged.
    _, _, inset = impose.bleed_settings(job)
    rows: list[CellCheck] = []
    try:
        index = 0
        for sheet in plan.sheets:
            for face_index, face in enumerate(sheet.faces):
                if index >= sheets.page_count:
                    break
                page = sheets[index]
                index += 1
                for r, line in enumerate(face):
                    for c, number in enumerate(line):
                        rect = impose._cell_rect(geom, face_index, r, c, job)
                        if inset:
                            rect = fitz.Rect(rect.x0 + inset, rect.y0 + inset,
                                             rect.x1 + inset, rect.y1 + inset)
                        found = norm(page.get_text("text", clip=rect))
                        # a slot is blank when the plan leaves it empty *or* when it
                        # points past the reading PDF (padding for the duplex pairing)
                        blank_planned = (not number) or number - 1 >= reader.page_count
                        if blank_planned:
                            rows.append(CellCheck(sheet.index + 1, face_index, r, c,
                                                  0 if not number else number,
                                                  found[:22] or "",
                                                  "FAIL" if found else "empty"))
                            continue
                        source = reader[number - 1].get_text()
                        sig = signature(source)
                        if sig and sig in found:
                            verdict, shown = "match", "match"
                        elif sig and norm(sig[::-1]) in found:
                            verdict, shown = "match(180)", "match(180)"
                        else:
                            verdict, shown = "FAIL", (found[:22] or "LEER")
                        rows.append(CellCheck(sheet.index + 1, face_index, r, c, number,
                                              shown, verdict))
    finally:
        reader.close()
        sheets.close()
    return rows


# --------------------------------------------------------------------------- reporting
def _kv_lines(findings: dict, skip: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    labels = {
        "mode": "Mode", "style": "Style", "sheet": "Sheet", "grid": "Grid",
        "duplex": "Print", "page": "Logical page", "columns": "Text columns",
        "column_width_mm": "Column width (mm)", "type_area_mm": "Type area (mm)",
        "margins_mm": "Margins t/r/b/l (mm)", "body_pt_setting": "Font (style preset, pt)",
        "style_name": "Style name",
        "body_pt_measured": "Font (measured, median)", "scale": "Scaling",
        "leading": "Leading", "logical_pages": "Logical pages",
        "padded_pages": "Padded to", "sheets": "Sheets", "blank_slots": "Empty cells",
        "print_pages": "Print-PDF pages", "reader_pages": "Reading pages",
        "page_sizes_uniform": "Page sizes uniform", "seconds": "Compute time (s)",
    }
    out = []
    for key, value in findings.items():
        if key in skip or value in (None, ""):
            continue
        label = labels.get(key, key)
        if isinstance(value, bool):
            value = "yes" if value else "NO"
        out.append((label, str(value)))
    return out


def report_text(report: CheckReport) -> str:
    """The one-page report as plain text (greppable, used by the CLI and tests)."""
    lines = [f"mdprint control sheet – {Path(report.source).name}",
             f"Created: {report.created}",
             f"Result: {'PASS' if report.passed else 'FAIL'}  ({report.verdict})",
             ""]
    width = max((len(k) for k, _ in _kv_lines(report.findings)), default=0)
    for label, value in _kv_lines(report.findings):
        lines.append(f"  {label.ljust(width)} : {value}")
    lines += ["", f"Type area in PDF: {report.overlay}"]
    if report.cells:
        lines.append(f"Imposition: {report.ok} cells correct, {report.empty} "
                     f"blank by design, {report.bad} deviating")
        for cell in report.cells:
            if cell.verdict == "FAIL":
                lines.append(f"  ! Sheet {cell.sheet} page {cell.face} cell "
                             f"{cell.row},{cell.col}: plan {cell.planned}, "
                             f"found {cell.found!r}")
    else:
        lines.append("Imposition: none (1 page per sheet)")
    if report.warnings:
        lines += ["", "Notes:"]
        lines += [f"  - {w}" for w in report.warnings]
    if report.strict:
        lines.append(f"strict (--fail-on-warning): {'passed' if report.passed else 'failed'}"
                     + ("" if report.passed else f" — {len(report.unexpected_warnings())} "
                                                       f"unexpected warning(s)"))
    if report.files:
        lines += ["", "Files:"]
        lines += [f"  {key}: {value}" for key, value in report.files.items()]
    return "\n".join(lines) + "\n"


def report_pdf(path: str | Path, report: CheckReport, *, sheets: int = 2) -> Path:
    """Write the report as a printable A4 page, with thumbnails of the first sheets."""
    out = Path(path)
    page_w, page_h = 210.0 * PT_PER_MM, 297.0 * PT_PER_MM
    doc = fitz.open()
    page = doc.new_page(width=page_w, height=page_h)
    margin = 16.0 * PT_PER_MM
    x = margin
    y = margin + 4.0 * PT_PER_MM
    red = (0.72, 0.10, 0.20) if not report.passed else (0.10, 0.35, 0.18)
    page.insert_text((x, y), f"mdprint control sheet – {Path(report.source).name}",
                     fontsize=13, fontname="hebo")
    y += 6.0 * PT_PER_MM
    page.insert_text((x, y), f"{report.created} · Type area: {report.overlay}",
                     fontsize=7.5)
    y += 5.0 * PT_PER_MM
    page.insert_text((x, y), f"Result: {'PASS' if report.passed else 'FAIL'} – "
                             f"{report.verdict}", fontsize=10.5, color=red,
                     fontname="hebo")
    y += 7.0 * PT_PER_MM

    rows = _kv_lines(report.findings)
    label_w = 44.0 * PT_PER_MM
    for label, value in rows:
        page.insert_text((x, y), f"{label}", fontsize=8, fontname="hebo")
        page.insert_text((x + label_w, y), value, fontsize=8)
        y += 4.6 * PT_PER_MM
        if y > page_h - margin - 40.0 * PT_PER_MM:
            break
    y += 2.0 * PT_PER_MM
    page.draw_line(fitz.Point(x, y), fitz.Point(page_w - margin, y), color=(0.6, 0.6, 0.6),
                   width=0.5)
    y += 4.5 * PT_PER_MM
    if report.cells:
        page.insert_text((x, y), f"Imposition: {report.ok} correct · {report.empty} "
                                 f"blank by design · {report.bad} deviating", fontsize=8.5,
                         fontname="hebo")
        y += 4.6 * PT_PER_MM
    for cell in [c for c in report.cells if c.verdict == "FAIL"][:6]:
        page.insert_text((x, y), f"! Sheet {cell.sheet} page {cell.face} cell "
                                 f"{cell.row},{cell.col}: plan {cell.planned}, "
                                 f"found {cell.found[:26]}", fontsize=7.5,
                         color=(0.72, 0.10, 0.20))
        y += 4.0 * PT_PER_MM
    for warning in report.warnings[:6]:
        page.insert_text((x, y), f"- {warning[:120]}", fontsize=7.5)
        y += 4.0 * PT_PER_MM
    if len(report.warnings) > 6:
        page.insert_text((x, y), f"- … {len(report.warnings) - 6} more notes",
                         fontsize=7.5)
        y += 4.0 * PT_PER_MM

    # thumbnails of the first imposed sheets, side by side at the bottom
    print_pdf = report.files.get("print")
    if print_pdf and Path(print_pdf).exists():
        try:
            src = fitz.open(str(print_pdf))
            thumbs = []
            for index in range(min(sheets, src.page_count)):
                pix = src[index].get_pixmap(dpi=72)
                thumbs.append(pix)
            src.close()
            if thumbs:
                usable_w = page_w - 2 * margin
                gap = 6.0 * PT_PER_MM
                cell_w = (usable_w - gap * (len(thumbs) - 1)) / len(thumbs)
                top = max(y + 4.0 * PT_PER_MM, page_h / 2)
                for index, pix in enumerate(thumbs):
                    scale = min(cell_w / pix.width, (page_h - margin - top) / pix.height)
                    w, h = pix.width * scale, pix.height * scale
                    left = x + index * (cell_w + gap)
                    page.insert_image(fitz.Rect(left, top, left + w, top + h), pixmap=pix)
                page.insert_text((x, page_h - margin + 2.0 * PT_PER_MM),
                                 f"Preview: first {len(thumbs)} printed page(s) from "
                                 f"{Path(print_pdf).name}", fontsize=7)
        except Exception as exc:                        # a report must never fail the run
            page.insert_text((x, page_h - margin + 2.0 * PT_PER_MM),
                             f"(preview not possible: {exc})", fontsize=7)
    doc.set_metadata({"title": f"mdprint control sheet {Path(report.source).stem}",
                      "subject": report.verdict})
    pdfops.stamp_dates(doc)
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    pdfops.normalise_ids(out)
    return out


# --------------------------------------------------------------------------- the run
def read_findings(report: CheckReport, print_pdf: str | Path,
                  reader_pdf: str | Path | None) -> None:
    """Fill in the measured half of the findings from the built PDFs."""
    info = analyse_pdf(print_pdf)
    report.findings["print_pages"] = info["pages"]
    report.findings["page_sizes_uniform"] = info["uniform"]
    report.findings["body_pt_measured"] = info["pt_median"]
    if reader_pdf and Path(reader_pdf).exists():
        reader_info = analyse_pdf(reader_pdf)
        report.findings["reader_pages"] = reader_info["pages"]
        report.findings["page_sizes_uniform"] = (
            info["uniform"] and reader_info["uniform"])
    if not info["uniform"]:
        report.warnings.append("The print PDF mixes page sizes: "
                               + ", ".join(f"{w}x{h}mm" for w, h in sorted(set(info["sizes"]))))


def run(job: Job, md: str | Path, *, level: str | None = None, out_dir: str | Path | None = None,
        report: bool = True, style: Style | None = None, progress=None,
        fail_on_warning: bool = False) -> CheckReport:
    """Build a check PDF (with overlay), verify it and write the report files.

    The caller's job is never modified — the check makes its own copy.  With
    `job.combine` and several inputs the merged document is checked as a whole.
    """
    check_job = copy.deepcopy(job)
    wanted = level or overlay.level(check_job.sheet.guides_overlay)
    if wanted in ("off", "", None):
        wanted = "all"                       # a control sheet wants the full overlay
    check_job.sheet.guides_overlay = wanted
    # A control sheet verifies cell content: a sheet-identification stamp would be read as
    # page text in the first cell and look like a misplaced page.
    check_job.sheet.sheet_identify = "off"

    if style is None:
        style = get_style(check_job.css.style_id or check_job.style_id or None,
                          check_job.css.style_dir or None)

    merged = tempfile.TemporaryDirectory(prefix="mdprint_merge_",
                                         ignore_cleanup_errors=True)
    merge_notes: list[str] = []
    try:
        if check_job.combine and len(check_job.inputs) > 1:
            md_path = pipeline.merged_markdown(check_job, Path(merged.name) / "gesamt.md",
                                               notes=merge_notes)
            base = pipeline.combined_base(check_job, check_job.inputs[0], style)
        else:
            md_path = Path(md)
            base = None
        target = Path(out_dir) if out_dir else Path(check_job.output_dir or md_path.parent) / DIRNAME
        check_job.output_dir = str(target)
        check_job.inputs = [str(md_path)]

        report_obj = CheckReport(source=str(job.inputs[0] if check_job.combine else md_path),
                                 overlay=wanted, strict=bool(fail_on_warning),
                                 created=_dt.datetime.now().strftime("%Y-%m-%d %H:%M"))

        result = pipeline.build_file(check_job, md_path, style=style, progress=progress,
                                      base=base)
    finally:
        merged.cleanup()
    geom = geometry.resolve(check_job, style)
    report_obj.findings.update(geometry_findings(check_job, geom, style))
    report_obj.findings.update({
        "logical_pages": result.logical_pages,
        "padded_pages": result.padded_pages,
        "sheets": result.sheets,
        "blank_slots": result.blank_slots,
        "seconds": round(result.seconds, 2),
    })
    report_obj.warnings = list(result.warnings) + list(merge_notes)
    # a style/job whose first-choice font is not installed would silently fall back —
    # say so at sign-off, using the effective stacks the build would have rendered
    from . import cssbuild as cssbuild_mod
    from . import fonts as fontlib
    # the *effective* stacks, not the job's overrides: a style's own face is the common case,
    # and asking `override_vars` for it returns "" — which is how this warning stayed silent
    # for every catalogue style it was written to warn about
    table = cssbuild_mod.effective_vars(check_job, style, geom)
    for warn in fontlib.check_stacks({
            "body text": table.get("--mdp-body-font", ""),
            "headings": table.get("--mdp-heading-font", ""),
            "code": table.get("--mdp-mono-font", "")}):
        report_obj.warnings.append(warn)

    plan = impose.build_plan(result.padded_pages, geom, check_job)
    if result.reader_pdf:
        report_obj.cells = verify_cells(check_job, geom, result.print_pdf,
                                        result.reader_pdf, plan)
    read_findings(report_obj, result.print_pdf, result.reader_pdf or None)
    if not result.reader_pdf:
        report_obj.warnings.append("No reading-pages PDF (1 page per sheet): the "
                                   "print order is the reading order")

    report_obj.files = {"print": str(result.print_pdf)}
    if result.reader_pdf:
        report_obj.files["reader"] = str(result.reader_pdf)
    if result.instructions_path:
        report_obj.files["imposition"] = str(result.instructions_path)
    stem = md_path.stem + REPORT_SUFFIX
    text_path = target / f"{stem}.txt"
    text_path.write_text(report_text(report_obj), encoding="utf-8")
    report_obj.files["report (text)"] = str(text_path)
    if report:
        pdf_path = report_pdf(target / f"{stem}.pdf", report_obj)
        report_obj.files["report (pdf)"] = str(pdf_path)
    return report_obj
