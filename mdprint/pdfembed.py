"""Embed local PDF pages as print figures in Markdown.

Supports standard Markdown image syntax with a page selector::

    ![Annual report](report.pdf#page=2)
    ![Excerpt](report.pdf#page=2-4)

and Obsidian embeds such as ``![[report.pdf#page=2|Annual report]]`` (resolved to the
image syntax before this pass). Pages are rasterised with PyMuPDF, cached by source file
identity + page + DPI, and emitted as ordinary Markdown images so existing figure,
caption, scaling and imposition handling applies.
"""
from __future__ import annotations

import hashlib
import html as _html
import re
from pathlib import Path

from .cache import cache_dir

IMAGE_SYNTAX = re.compile(
    r"!\[([^\]]*)\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)")
PAGE_PARAM = re.compile(r"(?:#|[?&])page=([0-9,\-\s]+)", re.IGNORECASE)


def parse_page_spec(spec: str, page_count: int) -> tuple[list[int], list[str]]:
    """Resolve a 1-based page spec (``2``, ``2-4``, ``1,3,5-6``) against page count."""
    pages: list[int] = []
    warnings: list[str] = []
    text = str(spec or "1").strip() or "1"
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                start_text, end_text = part.split("-", 1)
                start, end = int(start_text), int(end_text)
                if end < start:
                    start, end = end, start
                if start < 1:
                    warnings.append(f"PDF page range {part} starts before page 1; using 1.")
                    start = 1
                if end > page_count:
                    warnings.append(
                        f"PDF page {end} is out of range for a {page_count}-page document.")
                    end = page_count
                candidates = list(range(start, end + 1)) if start <= page_count else []
            else:
                number = int(part)
                if number < 1 or number > page_count:
                    warnings.append(
                        f"PDF page {number} is out of range for a {page_count}-page document.")
                    candidates = []
                else:
                    candidates = [number]
        except ValueError:
            warnings.append(f"Invalid PDF page selector {part!r}; using page 1.")
            candidates = [1] if not pages and page_count >= 1 else []
        for number in candidates:
            if number not in pages:
                pages.append(number)
    if not pages and page_count >= 1 and not warnings:
        pages = [1]
    return pages, warnings


def _page_image(pdf_path: Path, page_number: int, dpi: int, folder: Path) -> Path:
    import pymupdf as fitz

    stat = pdf_path.stat()
    key = hashlib.sha256(
        f"{pdf_path.resolve()}\0{stat.st_size}\0{stat.st_mtime_ns}\0{page_number}\0{dpi}".encode("utf-8")
    ).hexdigest()[:24]
    target = folder / f"{key}.png"
    if target.is_file() and target.stat().st_size > 0:
        return target
    with fitz.open(pdf_path) as document:
        page = document[page_number - 1]
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        pixmap.save(str(target))
    return target


def render_pages(pdf_path, selector: str = "1", *, dpi: int = 144,
                 cache_folder=None) -> tuple[list[tuple[int, Path]], list[str]]:
    """Rasterise selected pages, returning ``[(page_number, png_path), …], warnings``."""
    import pymupdf as fitz

    path = Path(pdf_path).expanduser()
    with fitz.open(path) as document:
        page_count = document.page_count
    pages, warnings = parse_page_spec(selector, page_count)
    folder = Path(cache_folder) if cache_folder else (cache_dir() / "pdf-embeds")
    folder.mkdir(parents=True, exist_ok=True)
    rendered: list[tuple[int, Path]] = []
    for number in pages:
        try:
            rendered.append((number, _page_image(path, number, int(dpi), folder)))
        except Exception as error:  # PyMuPDF raises several renderer-specific errors
            warnings.append(f"Could not render PDF page {number} of {path.name}: {error}")
    return rendered, warnings


def _split_pdf_target(raw_target: str) -> tuple[str, str]:
    target = raw_target.strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1].strip()
    match = PAGE_PARAM.search(target)
    selector = match.group(1).strip() if match else "1"
    path = target.split("#", 1)[0].split("?", 1)[0]
    return path, selector


def expand_pdf_embeds(text: str, base_dir: Path, stats, *, dpi: int = 144,
                      cache_folder=None, placeholders: dict[str, str] | None = None) -> str:
    """Replace Markdown PDF image embeds with rendered page images.

    Without ``placeholders`` this returns ordinary Markdown image lines.  mdrender
    passes a dict so each page becomes a real ``<figure>`` HTML block after parsing;
    Markdown image syntax rejects local ``file:`` URIs.
    """

    def repl(match: re.Match) -> str:
        alt = match.group(1)
        raw_target = match.group(2)
        target, selector = _split_pdf_target(raw_target)
        if not target.lower().endswith(".pdf") or "://" in target:
            return match.group(0)
        candidate = Path(target).expanduser()
        if not candidate.is_absolute():
            candidate = Path(base_dir) / candidate
        if not candidate.is_file():
            if hasattr(stats, "embed_warnings"):
                stats.embed_warnings.append(f"PDF embed not found: {target}")
            return f"[PDF embed missing: {alt or Path(target).name}]"
        try:
            rendered, warnings = render_pages(candidate, selector, dpi=dpi,
                                              cache_folder=cache_folder)
        except Exception as error:
            if hasattr(stats, "embed_warnings"):
                stats.embed_warnings.append(f"PDF embed unavailable: {target} ({error})")
            return f"[PDF embed unavailable: {alt or Path(target).name}]"
        for warning in warnings:
            if hasattr(stats, "embed_warnings"):
                stats.embed_warnings.append(f"{candidate.name}: {warning}")
        if not rendered:
            return f"[PDF embed unavailable: {alt or Path(target).name}]"
        if hasattr(stats, "pdf_embeds"):
            stats.pdf_embeds += len(rendered)
        multiple = len(rendered) > 1
        images = []
        for page_number, image in rendered:
            label = alt.strip() or candidate.stem
            if multiple:
                label = f"{label} — page {page_number}"
            uri = image.resolve().as_uri()
            if placeholders is not None:
                token = f"MDPRINTPDFEMBED{len(placeholders)}TOKEN"
                escaped_label = _html.escape(label)
                placeholders[token] = (
                    f'<figure class="mdp-pdf-embed"><img src="{_html.escape(uri)}" '
                    f'alt="{escaped_label}"><figcaption>{escaped_label}</figcaption></figure>')
                images.append(token)
            else:
                images.append(f"![{label}]({uri})")
        return "\n\n".join(images)

    return IMAGE_SYNTAX.sub(repl, text)
