"""One Markdown/CSS render path for drafts, page counts and finished documents."""
from __future__ import annotations

import hashlib
import re
import threading
import uuid
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import url2pathname

from . import cssbuild, mdrender, render

# Keep raw, unstamped bytes only in this process. A printed document never trusts
# an old scratch file, and trimming a preview cannot truncate a subsequent build.
_recent: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
_budget = 32 * 1024 * 1024
_lock = threading.Lock()
_render_locks = [threading.Lock() for _ in range(64)]
_resources = re.compile(r"""(?:\bsrc\s*=\s*|url\(\s*)['"]?([^'")>]+)""", re.I)
_dynamic = re.compile(r"<(?:script|iframe|object|link|embed)\b|@import\b|\bsrcset\s*=", re.I)


def file_stamp(path):
    try:
        stat = Path(path).stat()
        return str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    except OSError:
        return str(path), None


def render_key(html, md, renderer):
    """Fingerprint exact renderer input. Avoid reuse for remote or dynamic resources."""
    if _dynamic.search(html):
        return uuid.uuid4().hex
    base = md.resolve().as_uri()
    browser = render.find_browser() if renderer in ("auto", "chromium") else None
    digest = hashlib.sha256(html.encode("utf-8"))
    digest.update(repr((renderer, browser)).encode())
    for resource in _resources.findall(html):
        if resource.startswith(("data:", "#")):
            continue
        url = urlsplit(urljoin(base, resource.strip()))
        if url.scheme != "file" or url.netloc:
            return uuid.uuid4().hex
        path = Path(url2pathname(url.path))
        digest.update(repr(file_stamp(path)).encode())
    return digest.hexdigest()


def render_raw(html, key, renderer, html_path, pdf_path):
    """Serialize identical requests, including a count racing the automatic draft."""
    with _render_locks[int(key[:2], 16) % len(_render_locks)]:
        with _lock:
            cached = _recent.get(key)
            if cached:
                _recent.move_to_end(key)
        if cached:
            data, engine = cached
            pdf_path.write_bytes(data)
            return engine
        html_path.write_text(html, encoding="utf-8")
        info = render.render_html_to_pdf(html_path, pdf_path, renderer=renderer)
        if pdf_path.stat().st_size <= _budget:
            data = pdf_path.read_bytes()
            with _lock:
                _recent[key] = (data, info["engine"])
                while len(_recent) > 8 or sum(len(data) for data, _ in _recent.values()) > _budget:
                    _recent.popitem(last=False)
        return info["engine"]


PAGEBREAK_FENCE = "\n\n```pagebreak\n```\n\n"


def source_paths(job, md):
    if job.combine and len(job.inputs) > 1 and Path(job.inputs[0]).expanduser() == md:
        return [Path(path).expanduser() for path in job.inputs]
    return [md]


def read_source(paths, limit=None):
    """Stream only the required prefix. Later chapters start on a fresh page."""
    chunks = []
    remaining = limit
    for index, path in enumerate(paths):
        with path.open(encoding="utf-8-sig") as file:
            text = file.read(remaining + 1 if remaining is not None else -1)
        if index:
            front, body = mdrender.split_frontmatter(text)
            if front:
                text = body
        if len(paths) > 1:
            text = text.strip("\n")
        chunks.append(text)
        if remaining is not None:
            remaining -= len(text) + len(PAGEBREAK_FENCE)
            if remaining <= 0:
                break
    source = PAGEBREAK_FENCE.join(chunks)
    if len(paths) > 1:
        source += "\n"
    if limit and len(source) > limit:
        cut = source.rfind("\n\n", 0, limit)
        return source[:cut if cut > 0 else limit]
    return source


class Document:
    """Prepare CSS and source once, even for the three-pass numbered TOC."""

    def __init__(self, job, md, style, geom, limit=None):
        self.job, self.style, self.geom = job, style, geom
        self.base = md.resolve().parent.as_uri() + "/"
        self.source = read_source(source_paths(job, md), limit or None)
        self.css = cssbuild.build_css(job, style, geom)
        code_size = cssbuild.override_vars(job, style, geom)["--mdp-code-size"]
        self.code_pt = float(str(code_size).removesuffix("pt") or 3.5)

    def typeset(self, toc_pages=None, toc=None):
        markup, _, stats = mdrender.build_html(
            self.source, self.geom, self.style, self.job, self.code_pt,
            toc_pages=toc_pages, toc=toc)
        html = mdrender.html_document(markup, self.css, base_url=self.base,
                                      lang=stats.get("lang") or "en",
                                      direction=self.job.content.text_direction)
        return html, stats
