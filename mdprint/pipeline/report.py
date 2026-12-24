"""Build reporting, asset discovery and job doctor."""
from __future__ import annotations

from .common import _IMG_SRC, Job, Path, defaultdict, deque, pdfops, re, render, tempfile


def resolve_assets(html_text: str, base: Path) -> list[str]:
    """The on-disk files behind every `<img>` the renderer emitted, in order.

    The Markdown has already been parsed (MarkdownIt produced the `<img>` tags), so this
    reads the finished markup rather than re-parsing the source — reference-style images
    and Obsidian embeds included.  Remote (`http:`, `data:`) sources name no local file and
    are skipped; a relative src resolves against the same directory the renderer used.
    """
    from urllib.parse import unquote, urlparse

    found: list[str] = []
    for raw in _IMG_SRC.findall(html_text or ""):
        src = raw.strip()
        if not src or src.startswith(("data:", "#", "mailto:")):
            continue
        low = src.lower()
        if low.startswith(("http://", "https://")):
            continue
        if low.startswith("file:"):
            src = unquote(urlparse(src).path)
        else:
            src = unquote(src)
        if re.match(r"^/[A-Za-z]:", src):     # a URL path on Windows: "/C:/…" → "C:/…"
            src = src[1:]
        path = Path(src)
        if not path.is_absolute():
            path = base / path
        try:
            if path.is_file() and str(path.resolve()) not in found:
                found.append(str(path.resolve()))
        except OSError:
            continue                     # an unreadable path simply is not an asset we can bundle
    return found


def _outdir(job: Job, md: Path) -> Path:
    if job.output_dir:
        d = Path(job.output_dir).expanduser()
    else:
        d = md.parent
    d.mkdir(parents=True, exist_ok=True)
    return d


def _toc_page_numbers(stats, entries):
    pages = defaultdict(deque)
    for _, title, page in entries:
        pages[title].append(page)
    return {slug: pages[title].popleft()
            for slug, (_, title) in zip(stats["outline_ids"], stats["outline"]) if pages[title]}


def _find_toc_headings(typeset, render_pdf, raw_pdf, stats, *, column_bands=False):
    headings = stats["outline"]
    entries = pdfops.resolve_outline_pages(raw_pdf, headings, after_contents=True, column_bands=column_bands)
    if entries or not headings:
        return entries
    with_contents = pdfops.count_pages(raw_pdf)
    plain_html, _ = typeset(toc=False)
    render_pdf(plain_html)
    shift = max(0, with_contents - pdfops.count_pages(raw_pdf))
    return [[level, title, page + shift]
            for level, title, page in pdfops.resolve_outline_pages(raw_pdf, headings, column_bands=column_bands)]


def doctor(*, with_cache: bool = True) -> dict:
    """Environment check for desktop diagnostics and the doctor command.

    `with_cache=False` skips the cache size: measuring it walks the scratch folder,
    which is the slowest part of the check and pointless on a start path that does not
    show the number (the GUI reports it in its own cache dialog on demand).
    """
    from ..styles import load_styles
    info: dict = {"python": None, "browser": None, "styles": 0, "folds": False,
                  "weasyprint": False, "tmp": None}
    import sys
    info["python"] = sys.version.split()[0]
    b = render.find_browser()
    info["browser"] = str(b) if b else None
    try:
        info["styles"] = len(load_styles())
    except Exception as exc:
        info["styles_error"] = str(exc)
    try:
        from .. import folds
        info["folds"] = bool(folds.zine_template())
    except Exception:
        info["folds"] = False
    try:
        import weasyprint  # noqa: F401
        info["weasyprint"] = True
    except ImportError:
        pass                     # WeasyPrint is an optional fallback engine
    try:
        from .. import warmbrowser
        info["warm_renderer"] = not warmbrowser.disabled()
    except Exception:
        info["warm_renderer"] = False
    if with_cache:
        try:
            from .. import cache as cachelib
            info["cache_mb"] = cachelib.stats()["mb"]
        except Exception:
            info["cache_mb"] = None
    info["tmp"] = tempfile.gettempdir()
    return info
