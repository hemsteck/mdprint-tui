"""Imposition rendering: placement, guides, bleed and sheet output."""
from __future__ import annotations

from .. import sheet_identity
from .common import PT_PER_MM, Geometry, Path, fitz, marks, overlay, pdfops, re
from .models import Plan
from .verification import _slot_rotations


def _cell_rect(geom: Geometry, face_index: int, row: int, col: int, job) -> fitz.Rect:
    w = geom.sheet_w_mm * PT_PER_MM
    h = geom.sheet_h_mm * PT_PER_MM
    cw, ch = w / geom.cols, h / geom.rows
    rect = fitz.Rect(col * cw, row * ch, (col + 1) * cw, (row + 1) * ch)
    gap = float(job.sheet.gap_mm or 0.0) * PT_PER_MM / 2
    if gap:
        rect = fitz.Rect(rect.x0 + gap, rect.y0 + gap, rect.x1 - gap, rect.y1 - gap)
    return rect


def placed_rect(plan: Plan, job, sheet: int, side: int, row: int, col: int,
                rotate: int = 0, source_size: tuple[float, float] | None = None) -> fitz.Rect:
    """The placed artwork rectangle in sheet points, before any face rotation."""
    geom = plan.geom
    rect = _cell_rect(geom, side, row, col, job)
    inset = float(job.sheet.sheet_margin_mm or 0) * PT_PER_MM
    rect = fitz.Rect(rect.x0 + inset, rect.y0 + inset, rect.x1 - inset, rect.y1 - inset)
    width, height = source_size or (geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM)
    if rotate % 180:
        width, height = height, width
    ratio_differs = abs(width / height - rect.width / rect.height) > 0.02
    if job.sheet.fit == "actual-size":
        # A browser can round the PDF dimensions by a fraction of a point. Use the
        # requested trim at actual size, which the plan checked against the cell.
        width, height = geom.page_w_mm * PT_PER_MM, geom.page_h_mm * PT_PER_MM
        if rotate % 180:
            width, height = height, width
    elif job.sheet.fit == "fit" or job.sheet.trim_width_mm or (not rotate % 180 and ratio_differs):
        scale = min(rect.width / width, rect.height / height)
        width, height = width * scale, height * scale
    else:
        width, height = rect.width, rect.height
    dx = plan.creep.get((sheet, side, row, col), 0.0) * PT_PER_MM
    x = (rect.x0 + rect.x1 - width) / 2 + dx
    y = (rect.y0 + rect.y1 - height) / 2
    return fitz.Rect(x, y, x + width, y + height)


def _inject_links(page, src_page, rect, rotate: int) -> None:
    """Re-add a source page's external links, mapped into the imposed cell.

    `show_pdf_page` places pixels but not annotations, so every URI link a document
    carries would be lost on an imposed sheet.  Internal (GoTo) links are left alone —
    they refer to the logical document, not the sheet.  Rotation is mapped for 0/180;
    a 90/270 cell is skipped (rare, and the reading PDF keeps the links).
    """
    try:
        src_rect = src_page.rect
        sx = rect.width / src_rect.width
        sy = rect.height / src_rect.height
        cx = rect.x0 + rect.width / 2
        cy = rect.y0 + rect.height / 2

        def at(x, y):
            if rotate % 180 == 0:
                return (rect.x0 + (x - src_rect.x0) * sx, rect.y0 + (y - src_rect.y0) * sy)
            # 180 within the cell: mirror about the cell centre
            return (cx - (x - src_rect.x0) * sx, cy - (y - src_rect.y0) * sy)

        for link in src_page.get_links():
            uri = link.get("uri")
            # PyMuPDF reports the clickable rectangle under "from" (also seen as
            # "rect" in some versions): accept either so a link is never dropped
            r = link.get("rect") or link.get("from")
            if not uri or not r:
                continue
            a = at(r.x0, r.y0)
            b = at(r.x1, r.y1)
            page.insert_link({
                "kind": fitz.LINK_URI, "uri": uri,
                "from": fitz.Rect(min(a[0], b[0]), min(a[1], b[1]),
                                  max(a[0], b[0]), max(a[1], b[1])),
            })
    except (ValueError, RuntimeError):
        pass                     # links are cosmetic; the render must never fail for them


def bleed_settings(job) -> tuple[float, str, float]:
    """(bleed in pt, crop-mark style, margin in pt) for this job.

    The margin is what the media box grows by on every side: the bleed, or more when the
    marks need room outside the trim.  It is 0 for a default job, and every step that uses it
    is skipped then — which is what keeps existing output unchanged.
    """
    bleed = max(0.0, float(getattr(job.sheet, "bleed_mm", 0.0) or 0.0))
    style = str(getattr(job.sheet, "crop_marks", "off") or "off")
    margin = marks.margin_mm(bleed, style)
    return bleed * PT_PER_MM, style, margin * PT_PER_MM


def _shift_annotations(doc, page, dx: float, dy: float) -> None:
    """Move the page's annotation rectangles by ``dx``/``dy`` *PDF* points.

    A link is an annotation: its ``/Rect`` is a PDF coordinate with the origin at the
    bottom-left, so it does not follow the content stream's translation — without this a
    bleed would leave every URI a margin away from the text it belongs to.  The same
    translation is applied here, directly on the raw rectangles: no page-coordinate round
    trip and no re-inserting the link.
    """
    kind, value = doc.xref_get_key(page.xref, "Annots")
    if kind != "array" or not value:
        return
    for number in re.findall(r"(\d+)\s+0\s+R", value):
        xref = int(number)
        rect_kind, rect = doc.xref_get_key(xref, "Rect")
        if rect_kind != "array" or not rect:
            continue
        nums = [float(n) for n in rect.strip("[]").split()]
        if len(nums) != 4:
            continue
        doc.xref_set_key(xref, "Rect", "[%.4f %.4f %.4f %.4f]" % (
            nums[0] + dx, nums[1] + dy, nums[2] + dx, nums[3] + dy))


def resolve_style_guides(plan: Plan, geom: Geometry) -> str:
    """The `Guides=style` default for a plan: ``fold+cut``, ``fold`` or ``none``.

    The *plan* decides the cuts, not the mode.  A booklet of A7 pages on A5 is 4-up: it is folded
    once and then cut apart, so its sheets carry cut lines — and a rule that drew only folds left
    the printed sheet uncut, which is what `mdprint audit` reported as "4 cut line(s) but style
    gives 'fold'".  Any plan that says "cut here" wants those cuts drawn; a booklet plan without
    cut lines is folds only; every other mode draws nothing.

    Kept as a function so the audit asks the renderer's own rule instead of re-deriving it.
    """
    if plan.cut_lines:
        return "fold+cut"
    if geom.mode == "booklet":
        return "fold"
    return "none"


def back_rotation_required(plan: Plan, job) -> bool:
    """Whether a back face must carry a half-turn for the selected binding edge."""
    return plan.geom.duplex and job.sheet.flip == "long" and plan.mode in ("pages", "nup", "booklet")


def rotate_back_faces(doc: fitz.Document, plan: Plan) -> None:
    """Apply the back-face rotation without copying pages or dropping their links."""
    index = 0
    for sheet in plan.sheets:
        if len(sheet.faces) > 1:
            page = doc[index + 1]
            page.set_rotation((page.rotation + 180) % 360)
        index += len(sheet.faces)


def can_copy_logical_pdf(plan: Plan, job) -> bool:
    """Whether the final 1-up PDF can preserve the original pages and their links."""
    guides = job.sheet.guides
    if guides == "style":
        guides = resolve_style_guides(plan, plan.geom)
    return (plan.mode == "pages" and plan.padded == plan.page_count and not plan.cut_lines
            and guides == "none" and job.sheet.marks == "none"
            and not bleed_settings(job)[2] and not job.sheet.gap_mm and not job.sheet.sheet_margin_mm
            and not job.sheet.trim_width_mm and job.sheet.fit == "auto"
            and not overlay.overlay_enabled(job) and not calibration_shift(plan, job))


def calibration_shift(plan: Plan, job) -> tuple[float, float] | None:
    """Convert offsets seen on the finished back to the unrotated PDF axes."""
    if not (plan.geom.duplex and job.calibration_printer
            and (job.calibration_x_mm or job.calibration_y_mm)):
        return None
    sign = -1 if back_rotation_required(plan, job) else 1
    return sign * PT_PER_MM * job.calibration_x_mm, -sign * PT_PER_MM * job.calibration_y_mm


def render_plan(plan: Plan, src_pdf: str | Path, out_pdf: str | Path, job,
                *, cut_lines: list[dict] | None = None) -> dict:
    """Draw every sheet face and save the print-ready PDF."""
    geom = plan.geom
    src = fitz.open(str(src_pdf))
    out = fitz.open()
    W, H = geom.sheet_w_mm * PT_PER_MM, geom.sheet_h_mm * PT_PER_MM
    bleed_pt, crop_style, margin_pt = bleed_settings(job)
    gap_pt, arm_pt = marks.gap_arm_pt(margin_pt)
    rotate_map = _slot_rotations(plan, job)
    draw_overlay = overlay.overlay_enabled(job)
    identify = sheet_identity.enabled(job)
    identify_stamp = sheet_identity.build_stamp(job) if identify else ""
    identify_title = (str((src.metadata or {}).get("title") or "")
                      or sheet_identity.job_title(job))
    calibration = calibration_shift(plan, job)
    if getattr(geom, "rotate_page", False) and plan.mode == "nup" and not rotate_map:
        # a portrait logical page turned onto a landscape cell: every cell holds it 90°
        rotate_map = {(f, r, c): 90
                      for f in range(len(plan.sheets[0].faces))
                      for r in range(geom.rows) for c in range(geom.cols)}
    for sheet_index, sheet in enumerate(plan.sheets):
        for face_index, face in enumerate(sheet.faces):
            page = out.new_page(width=W, height=H)
            placements = []
            for row, line in enumerate(face):
                for col, number in enumerate(line):
                    src_page = src[number - 1] if number and number <= src.page_count else None
                    if src_page is None and not draw_overlay:
                        continue
                    rotate = rotate_map.get((face_index, row, col), 0)
                    size = (src_page.rect.width, src_page.rect.height) if src_page is not None else None
                    rect = placed_rect(plan, job, sheet.index, face_index, row, col, rotate, size)
                    if draw_overlay:
                        placements.append((tuple(value / PT_PER_MM for value in rect), rotate))
                    if src_page is None:
                        continue
                    page.show_pdf_page(rect, src, number - 1, keep_proportion=False, rotate=rotate)
                    if rotate % 180 == 0:
                        _inject_links(page, src_page, rect, rotate)
            guides = job.sheet.guides
            if guides == "style":
                guides = resolve_style_guides(plan, geom)
            cuts = (plan.cut_lines or []) + list(cut_lines or [])
            pdfops.draw_grid_guides(page, geom, guides, cut_lines=cuts)
            if draw_overlay:
                overlay.draw_sheet_cells(page, geom, float(job.sheet.gap_mm or 0.0),
                                         parts=job.sheet.guides_overlay,
                                         placements=placements)
            if job.sheet.marks != "none":
                rects = [_cell_rect(geom, face_index, r, c, job)
                         for r in range(geom.rows) for c in range(geom.cols)]
                pdfops.draw_cell_marks(page, rects, job.sheet.marks)
            if crop_style != "off":
                # trim coordinates: the marks start at a negative offset and so cannot land
                # inside the trimmed page
                marks.draw_crop_marks(page, fitz.Rect(0, 0, W, H), crop_style,
                                      gap_pt=gap_pt, arm_pt=arm_pt)
            if identify:
                sheet_identity.draw_page(page, job, plan, sheet_index, face_index,
                                         stamp=identify_stamp, title=identify_title)
            if margin_pt:
                # the sheet grows around the trim; the content stream carries one translation,
                # so cells, guides, marks and placed pages all move out with it
                marks.grow(out, page, margin_pt=margin_pt, bleed_pt=bleed_pt)
                _shift_annotations(out, page, margin_pt, margin_pt)
            if face_index == 1 and calibration:
                marks.translate(out, page, *calibration)
                _shift_annotations(out, page, *calibration)
    flip = job.sheet.flip
    if back_rotation_required(plan, job):
        # Back faces of a long-edge (side-bound) pack must carry a half-turn so the
        # second side reads upright when the sheet is flipped over its long edge.
        # Set the /Rotate flag on the odd (back) pages instead of re-rendering the
        # whole PDF through a second document: the output is identical (content,
        # guides and overlay turn together) and the injected URI links survive —
        # the old copy loop dropped every annotation on *both* faces.
        rotate_back_faces(out, plan)
    out.set_metadata({"title": Path(out_pdf).stem,
                      "subject": f"mdprint {plan.mode}: {plan.sheet_count} sheets, "
                                 f"{plan.padded} logical pages, duplex={geom.duplex} "
                                 f"flip={flip}, {geom.cols}x{geom.rows} per face"})
    pdfops.stamp_dates(out)
    out.save(str(out_pdf), garbage=4, deflate=True)
    out.close()
    src.close()
    return plan.as_dict() | {"path": str(out_pdf)}
