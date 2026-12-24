"""Build caches, page-count helpers and preview rendering."""
from __future__ import annotations

from .common import (
    COUNT_MAX_CHARS,
    CancelledError,
    Document,
    Geometry,
    Job,
    Path,
    Style,
    _default_pages_per_sheet,
    default_pages_per_sheet,
    geometry,
    get_style,
    impose,
    local_resource_stamps,
    pdfops,
    render_key,
    render_raw,
    source_paths,
    stable_key,
    tempfile,
)


def _default_cache_dir() -> Path:
    """Scratch folder for preview documents (``MDPRINT_CACHE`` overrides)."""
    from .. import cache as cachelib
    return cachelib.cache_dir()


def _typeset_html(job: Job, md: Path, style: Style,
                  char_limit: int | None, dependencies: list | None = None) -> tuple[str, Geometry]:
    """(html, geometry) for one document, optionally truncated to ``char_limit`` chars.

    The shared half of the preview render and the page count: same CSS, same code-size
    fitting, same base URL, so a preview and a full render typeset identically.
    """
    job.sheet.pages_per_sheet = default_pages_per_sheet(job)
    geom = geometry.resolve(job, style)
    document = Document(job, md, style, geom, char_limit)
    html, stats = document.typeset()
    if dependencies is not None:
        dependencies.extend(local_resource_stamps(html, document.base))
        dependencies.extend(stats.get("embed_stamps", {}).values())
    return html, geom


def render_first_page(job: Job, md: str | Path, *, style: Style | None = None,
                      char_limit: int = 4200, progress=None,
                      cache_dir: Path | None = None, pages: int = 1,
                      dependencies: list | None = None, cancelled=None) -> Path:
    """Quick preview render of the first ``pages`` page(s): no imposition, no stamps.

    Typeset with the same CSS as a real build but from a truncated copy of the
    source, so the preview arrives in ~1 s instead of a full document render.
    The result is trimmed to ``pages`` page(s): a live preview only ever needs the
    page in view, and trimming keeps the pane's paging, its raster cache and its
    memory at one page even when the truncated source would run to several.
    Returns the path of the preview PDF in the scratch cache.
    """
    if cancelled and cancelled():
        raise CancelledError()
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    html, _ = _typeset_html(job, md, style, char_limit, dependencies)
    if cancelled and cancelled():
        raise CancelledError()
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    key = render_key(html, md, job.renderer)
    pdf_path = cache / f"preview_{key}_{pages}.pdf"
    if not pdf_path.is_file():
        if progress:
            progress("preview", "rendering first page")
        with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as tmp:
            raw = Path(tmp) / "raw.pdf"
            options = {"cancelled": cancelled} if cancelled else {}
            render_raw(html, key, job.renderer, raw.with_suffix(".html"), raw, **options)
            if cancelled and cancelled():
                raise CancelledError()
            _trim_pdf(raw, pages)
            raw.replace(pdf_path)
    return pdf_path


def count_logical_pages(job: Job, md: str | Path, *, style: Style | None = None,
                        cache_dir: Path | None = None,
                        max_chars: int = COUNT_MAX_CHARS) -> tuple[int, str]:
    """How many logical pages the document typesets to: ``(pages, how)``.

    Renders the **whole** document once (no truncation) and caches the result, because
    the plan cannot otherwise know how many sheets and blanks a job really has — the
    preview deliberately stops at one page, and the assumption "8 pages" is a guess.
    ``how`` is ``"gezaehlt"`` (freshly rendered), ``"cache"`` (re-used) or ``"zu_gross"``
    (the source is above ``max_chars``, so the caller keeps its estimate).
    """
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    if max_chars and sum(path.stat().st_size for path in source_paths(job, md)) > max_chars:
        return 0, "zu_gross"
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    html, geom = _typeset_html(job, md, style, None)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    key = render_key(html, md, job.renderer)
    pdf_path = cache / f"count_{key}.pdf"
    fresh = not pdf_path.is_file()
    if fresh:
        with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as tmp:
            raw = Path(tmp) / "raw.pdf"
            render_raw(html, key, job.renderer, raw.with_suffix(".html"), raw)
            raw.replace(pdf_path)
    import pymupdf as fitz
    doc = fitz.open(str(pdf_path))
    try:
        return doc.page_count, ("gezaehlt" if fresh else "cache")
    finally:
        doc.close()


def render_first_sheet(job: Job, md: str | Path, *, style: Style | None = None,
                       char_limit: int = 4200, progress=None,
                       cache_dir: Path | None = None, faces: int = 1) -> Path:
    """Quick preview of the FIRST IMPOSED SHEET (the full printed page).

    Unlike ``render_first_page`` (a bare logical page) this runs the same
    geometry/impose path as a real build but from a truncated copy of the
    source, so the preview shows the sheet exactly as it will print — slots,
    duplex faces, fold guides included — in roughly the same ~1 s budget.
    Returns the path of a one-sheet preview PDF in the scratch cache.
    """
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    job.sheet.pages_per_sheet = _default_pages_per_sheet(job)
    html, geom = _typeset_html(job, md, style, char_limit)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    key = render_key(html, md, job.renderer)
    stamp = stable_key(job.mode, job.sheet, geom, faces)
    pdf_path = cache / f"preview_sheet_{key}_{stamp}.pdf"
    if not pdf_path.is_file():
        if progress:
            progress("preview", "rendering first sheet")
        with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as tmp:
            raw = Path(tmp) / "raw.pdf"
            render_raw(html, key, job.renderer, raw.with_suffix(".html"), raw)
            plan = impose.build_plan(pdfops.count_pages(raw), geom, job)
            sheet = Path(tmp) / "sheet.pdf"
            impose.render_plan(plan, raw, sheet, job)
            _trim_pdf(sheet, min(faces, len(plan.sheets[0].faces)))
            raw.replace(pdf_path.with_name(pdf_path.stem + "_raw.pdf"))
            sheet.replace(pdf_path)
    return pdf_path


def sheet_first_pages(sheet_pdf: str | Path, pages: int = 1) -> Path | None:
    """The first logical ``pages`` from a first-sheet render's raw PDF, or None.

    ``render_first_sheet`` rendered the truncated document into ``sheet_<stamp>_raw.pdf``
    before imposing the sheet.  That raw file *is* the logical document, so the 1:1 pane
    can take page 1 from it in a few milliseconds instead of paying a second browser render.
    Returns None when the raw PDF is absent (an older cache entry, a caller that mocked the
    sheet path) or has fewer than ``pages`` pages — the caller then falls back to
    ``render_first_page`` with its own character budget.
    """
    sheet = Path(sheet_pdf)
    raw = sheet.with_name(sheet.stem + "_raw.pdf")
    if not raw.is_file():
        return None
    target = sheet.with_name(f"{sheet.stem}_first{pages}.pdf")
    if target.is_file():
        return target
    try:
        import pymupdf as fitz
    except ImportError:
        return None
    try:
        doc = fitz.open(str(raw))
    except Exception:
        return None
    try:
        if doc.page_count < pages:
            return None
        doc.select(list(range(pages)))
        doc.save(str(target))
    except Exception:
        return None
    finally:
        doc.close()
    return target if target.is_file() else None


def _trim_pdf(pdf: Path, pages: int) -> None:
    """Keep only the first ``pages`` page(s) of ``pdf`` (no-op when already that short).

    The browser always writes the whole truncated document; the preview only needs the
    page in view.  Rewriting a second page away is cheap and keeps the preview pane's
    paging, raster cache and memory at one page.
    """
    if pages <= 0:
        return
    try:
        import pymupdf as fitz
    except ImportError:
        return
    try:
        doc = fitz.open(str(pdf))
    except Exception:
        return
    tmp = pdf.with_name(pdf.name + ".tmp")
    try:
        if doc.page_count <= pages:
            return
        doc.select(list(range(pages)))
        doc.save(str(tmp))
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass                     # a temp file we cannot remove does not block the return
        return
    finally:
        doc.close()
    try:
        tmp.replace(pdf)
    except OSError:
        pass                     # the untrimmed PDF is still valid; a skipped trim is cosmetic
