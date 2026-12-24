"""Build caches, page-count helpers and preview rendering."""
from __future__ import annotations

from dataclasses import dataclass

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


@dataclass(frozen=True)
class SettledRender:
    """One settled full-document raw render shared by count, preview and 1:1 views."""

    path: Path
    key: str
    pages: int
    fresh: bool


def _settled_path(cache: Path, key: str) -> Path:
    return cache / f"settled_{key}.pdf"


def _settled_existing(job: Job, md: Path, style: Style, cache_dir: Path | None):
    """Return ``(path, key)`` if a matching settled full render already exists."""
    html, _geom = _typeset_html(job, md, style, None)
    key = render_key(html, md, job.renderer)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    path = _settled_path(cache, key)
    return (path, key) if path.is_file() else (None, key)


def settled_render(job: Job, md: str | Path, *, style: Style | None = None,
                   cache_dir: Path | None = None, max_chars: int | None = None,
                   cancelled=None, progress=None) -> SettledRender | None:
    """Return a cached full raw PDF for the exact job/document/CSS/resource inputs."""
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    if max_chars and sum(path.stat().st_size for path in source_paths(job, md)) > max_chars:
        return None
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    if cancelled and cancelled():
        raise CancelledError()
    html, _geom = _typeset_html(job, md, style, None)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    key = render_key(html, md, job.renderer)
    path = _settled_path(cache, key)
    fresh = not path.is_file()
    if fresh:
        if progress:
            progress("preview", "rendering settled document")
        with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as tmp:
            raw = Path(tmp) / "raw.pdf"
            options = {"cancelled": cancelled} if cancelled else {}
            render_raw(html, key, job.renderer, raw.with_suffix(".html"), raw, **options)
            raw.replace(path)
    pages = pdfops.count_pages(path)
    return SettledRender(path, key, pages, fresh)


def register_settled(job: Job, md: str | Path, style: Style, html: str,
                     pdf_path: str | Path, *, cache_dir: Path | None = None) -> Path | None:
    """Offer a just-built raw PDF to the shared settled cache (best effort)."""
    try:
        md = Path(md).expanduser()
        key = render_key(html, md, job.renderer)
        cache = Path(cache_dir) if cache_dir else _default_cache_dir()
        cache.mkdir(parents=True, exist_ok=True)
        target = _settled_path(cache, key)
        if target.is_file():
            return target
        source = Path(pdf_path)
        if not source.is_file():
            return None
        payload = source.read_bytes()
        temp = target.with_suffix(".tmp")
        temp.write_bytes(payload)
        temp.replace(target)
        return target
    except Exception:
        return None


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
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    # If a settled full render already matches this job/document/CSS/resources,
    # derive the first pages from it instead of rendering a second PDF for the 1:1 view.
    settled_path, settled_key = _settled_existing(job, md, style, cache)
    if settled_path is not None:
        pdf_path = cache / f"preview_{settled_key}_{pages}.pdf"
        if not pdf_path.is_file():
            with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as tmp:
                raw = Path(tmp) / "raw.pdf"
                raw.write_bytes(settled_path.read_bytes())
                _trim_pdf(raw, pages)
                raw.replace(pdf_path)
        return pdf_path
    html, _ = _typeset_html(job, md, style, char_limit, dependencies)
    if cancelled and cancelled():
        raise CancelledError()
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

    Renders the **whole** document once and shares that settled raw PDF with the
    preview/1:1 path; a repeated count or matching preview reuses it.  ``how`` is
    ``"gezaehlt"`` (freshly rendered), ``"cache"`` (re-used) or ``"zu_gross"``.
    """
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    settled = settled_render(job, md, style=style, cache_dir=cache_dir,
                             max_chars=max_chars)
    if settled is None:
        return 0, "zu_gross"
    return settled.pages, ("gezaehlt" if settled.fresh else "cache")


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
