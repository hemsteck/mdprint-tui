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

from . import cssbuild, mdrender, render, source_map
from .merge import merge_sources
from .units import PT_PER_MM, css_len, parse_mm

_recent: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
_budget = 32 * 1024 * 1024
_lock = threading.Lock()
_render_locks = [threading.Lock() for _ in range(64)]
_resources = re.compile('(?:\\bsrc\\s*=\\s*|url\\(\\s*)[\'"]?([^\'")>]+)', re.I)
_dynamic = re.compile('<(?:script|iframe|object|link|embed)\\b|@import\\b|\\bsrcset\\s*=', re.I)
_imports = re.compile('@import\\s+[\'"]([^\'"]+)[\'"]', re.I)

def file_stamp(path):
    try:
        stat = Path(path).stat()
        return (str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    except OSError:
        return (str(path), None)

def local_resource_stamps(text, base):
    """Local assets and CSS imports that were available when rendering started."""
    stamps = {}

    def collect(markup, origin):
        for resource in (*_resources.findall(markup), *_imports.findall(markup)):
            url = urlsplit(urljoin(origin, resource.strip()))
            if resource.startswith(('data:', '#')) or url.scheme != 'file' or url.netloc:
                continue
            path = Path(url2pathname(url.path))
            if path in stamps:
                continue
            stamps[path] = file_stamp(path)
            if path.suffix.lower() == '.css':
                try:
                    css = path.read_text(encoding='utf-8-sig')
                except (OSError, UnicodeError):
                    continue
                collect(css, path.as_uri())
    collect(text, base)
    return tuple(stamps.values())

def render_key(html, md, renderer):
    """Fingerprint exact renderer input. Avoid reuse for remote or dynamic resources."""
    if _dynamic.search(html):
        return uuid.uuid4().hex
    base = md.resolve().as_uri()
    browser = render.find_browser() if renderer in ('auto', 'chromium') else None
    digest = hashlib.sha256(html.encode('utf-8'))
    digest.update(repr((renderer, file_stamp(browser) if browser else None)).encode())
    if renderer == 'vivliostyle':
        from .vivliostyle import fingerprint
        digest.update(repr(fingerprint()).encode())
    for resource in _resources.findall(html):
        if resource.startswith(('data:', '#')):
            continue
        url = urlsplit(urljoin(base, resource.strip()))
        if url.scheme != 'file' or url.netloc:
            return uuid.uuid4().hex
        path = Path(url2pathname(url.path))
        digest.update(repr(file_stamp(path)).encode())
    return digest.hexdigest()

def render_raw(html, key, renderer, html_path, pdf_path, *, cancelled=None):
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
        html_path.write_text(html, encoding='utf-8')
        options = {'cancelled': cancelled} if cancelled else {}
        info = render.render_html_to_pdf(html_path, pdf_path, renderer=renderer, **options)
        if pdf_path.stat().st_size <= _budget:
            data = pdf_path.read_bytes()
            with _lock:
                _recent[key] = (data, info['engine'])
                while len(_recent) > 8 or sum((len(data) for data, _ in _recent.values())) > _budget:
                    _recent.popitem(last=False)
        return info['engine']

def source_paths(job, md):
    if job.combine and len(job.inputs) > 1 and (Path(job.inputs[0]).expanduser() == md):
        return [Path(path).expanduser() for path in job.inputs]
    return [md]

def read_source(paths, limit=None, notes=None, *, origins=None, page_break: bool=False, page_breaks=None, front_matter_index: int=0):
    """Read the selected file or join the required chapters before typesetting."""
    if len(paths) == 1:
        with paths[0].open(encoding='utf-8-sig') as file:
            source = file.read(limit + 1 if limit else -1)
        if origins is not None:
            path = str(paths[0].resolve())
            origins.extend(((path, line) for line in range(1, source.count('\n') + 2)))
    else:
        source = merge_sources(paths, notes=notes, limit=limit, line_origins=origins, page_break=page_break, page_breaks=page_breaks, front_matter_index=front_matter_index)
    if limit and len(source) > limit:
        cut = source.rfind('\n\n', 0, limit)
        source = source[:cut if cut > 0 else limit]
    from .translate import translate_markdown
    return translate_markdown(source, notes=notes)

class Document:
    """Prepare CSS and source once, even for the three-pass numbered TOC."""

    def __init__(self, job, md, style, geom, limit=None, notes=None, *, track_table_sources=False):
        self.job, self.style, self.geom = (job, style, geom)
        self.base = md.resolve().parent.as_uri() + '/'
        paths = source_paths(job, md)
        self.origins = [] if track_table_sources else None
        self.source_stamps = tuple((file_stamp(path.resolve()) for path in paths)) if track_table_sources else ()
        self.source = read_source(paths, limit or None, notes, origins=self.origins, page_break=bool(getattr(job, "combine_page_break", False)), page_breaks=getattr(job, "_merge_page_breaks", None), front_matter_index=int(getattr(job, "_merge_front_matter", 0) or 0))
        self.table_prefix = source_map.marker_prefix(self.source) if track_table_sources else ''
        self.table_cells = []
        self.css = cssbuild.build_css(job, style, geom)
        code_size = cssbuild.override_vars(job, style, geom)['--mdp-code-size']
        try:
            absolute = css_len(code_size)
            length = f'{absolute[0]}{absolute[1]}' if absolute else code_size
            self.code_pt = max(0.1, parse_mm(length) * PT_PER_MM)
        except ValueError:
            measured = cssbuild.override_vars(job, style, geom, include_raw=False)
            self.code_pt = max(0.1, float(measured['--mdp-code-size'].removesuffix('pt')))

    def blocks(self):
        from .flow import block_catalog
        markup, _, stats = mdrender.build_html(self.source, self.geom, self.style, self.job, self.code_pt)
        self.block_stamps = self.source_stamps + tuple(stats.get('embed_stamps', {}).values())
        return block_catalog(markup)

    def typeset(self, toc_pages=None, toc=None):
        self.table_cells = []
        tracking = (self.origins, self.table_prefix, self.table_cells) if self.origins else None
        markup, _, stats = mdrender.build_html(self.source, self.geom, self.style, self.job, self.code_pt, toc_pages=toc_pages, toc=toc, table_sources=tracking)
        if self.job.renderer == 'vivliostyle':
            from .flow import plan_markup
            variables = cssbuild.override_vars(self.job, self.style, self.geom)
            mono = variables.get('--mdp-code-block-font') or variables.get('--mdp-mono-font')
            mono = mono or self.style.variables.get('--mdp-mono-font', 'monospace')
            markup, spans = plan_markup(markup, self.job, self.geom, code_pt=self.code_pt, mono=mono, variables=variables, stats=stats)
            if spans:
                stats['table_spans'] = spans
                stats['span_widths'] = [span for span in spans if span > 1]
                stats['wide_tables'] = len(stats['span_widths'])
        css = self.css + source_map.TABLE_SOURCE_CSS if self.table_cells else self.css
        from .margin_notes import can_use_outer_margin, margin_note_css
        if can_use_outer_margin(self.job, self.geom):
            css = css + '\n' + margin_note_css(self.job, self.geom)
        html = mdrender.html_document(markup, css, base_url=self.base, lang=stats.get('lang') or 'en', direction=self.job.content.text_direction)
        return (html, stats)
