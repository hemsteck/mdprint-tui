"""Merging several Markdown chapters into one document (the combined build).

The merged file lives in a scratch directory that is deleted as soon as the build returns,
so every relative image reference is resolved against the chapter that wrote it *before*
joining, and a reference label a later chapter redefines is renamed so it cannot inherit
the first chapter's target.  Keeping this here keeps `pipeline.py` below the audit's module
size ceiling.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import dialects
from .spec import Job

PAGEBREAK_FENCE = '\n\n```pagebreak\n```\n\n'
_IMAGE_SCHEME_PREFIXES = ('http://', 'https://', 'data:', '#', 'mailto:', 'file:')
_MD_IMAGE_RE = re.compile('(!\\[[^\\]\\n]*\\]\\(\\s*)(<[^>\\n]+>|[^)\\s]+)')
_HTML_IMAGE_RE = re.compile('(<img\\b[^>]*?\\bsrc\\s*=\\s*)([\\"\'])([^\\"\'\\n]+)(\\2)', re.I)
_REF_DEF_RE = re.compile('^([ \\t]{0,3})\\[([^\\]]+)\\]:([ \\t]*)(<[^>\\n]+>|\\S+)(.*)$', re.M)

def _resolve_local_target(raw: str, chapter_dir: Path, *, note: list[str] | None=None, label: str='', warn_missing: bool=False) -> str:
    """Resolve one image/definition target against the chapter that wrote it.

    A relative reference in a merged document would resolve against the merge scratch
    directory (gone by the next step), so each chapter's local destinations are made
    absolute *before* its text is joined.  URLs, data URIs, fragments and already-absolute
    paths stay untouched.
    """
    from urllib.parse import unquote
    target = raw.strip()
    angle = target.startswith('<') and target.endswith('>')
    if angle:
        target = target[1:-1]
    low = target.lower()
    if not target or low.startswith(_IMAGE_SCHEME_PREFIXES) or target.startswith('/') or Path(target).is_absolute():
        return raw
    path_part, sep, fragment = target.partition('#')
    decoded = unquote(path_part)
    resolved = chapter_dir / decoded
    try:
        resolved = resolved.resolve()
    except OSError:
        resolved = resolved.absolute()
    if warn_missing and (not resolved.is_file()) and (note is not None):
        note.append(f"{label}: image not found: {raw.strip('<>')}")
    out = _url_for_path(resolved) + (sep + fragment if sep else '')
    return f'<{out}>' if angle else out

def _url_for_path(resolved: Path) -> str:
    """The root-relative URL path a browser loads for an absolute local file."""
    from urllib.parse import quote
    out = quote(resolved.as_posix(), safe="/:()@!$&'*,;=~-._+")
    return out if out.startswith('/') else '/' + out
_EMBED_IMAGE_RE = re.compile('!\\[\\[([^\\]|#]+)(?:#[^\\]|]*)?(?:\\|([^\\]]*))?\\]\\]')
_EMBED_IMAGE_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.bmp', '.avif')

def _rewrite_chapter_images(chunk: str, chapter_dir: Path, note: list[str], chapter_name: str) -> str:
    """Rewrite the non-fenced part of one chapter: inline images, `<img src>`, ref defs."""

    def embed(match: re.Match) -> str:
        target = (match.group(1) or '').strip()
        alias = (match.group(2) or '').strip()
        if not target or Path(target).suffix.lower() not in _EMBED_IMAGE_EXT:
            return match.group(0)
        found = dialects._find(target, base=chapter_dir, vault=None)
        if found is None:
            note.append(f'{chapter_name}: image embed not found: {target}')
            return match.group(0)
        return f'![{alias or found.stem}]({_url_for_path(found)})'
    chunk = _EMBED_IMAGE_RE.sub(embed, chunk)

    def inline(match: re.Match) -> str:
        return match.group(1) + _resolve_local_target(match.group(2), chapter_dir, note=note, label=chapter_name, warn_missing=True)
    chunk = _MD_IMAGE_RE.sub(inline, chunk)
    chunk = _HTML_IMAGE_RE.sub(lambda m: m.group(1) + m.group(2) + _resolve_local_target(m.group(3), chapter_dir, note=note, label=chapter_name, warn_missing=True) + m.group(4), chunk)

    def definition(match: re.Match) -> str:
        label = match.group(2).strip()
        if label.startswith('^'):
            return match.group(0)
        resolved = _resolve_local_target(match.group(4), chapter_dir)
        return match.group(1) + f'[{match.group(2)}]:' + match.group(3) + resolved + match.group(5)
    return _REF_DEF_RE.sub(definition, chunk)

def _reference_labels(text: str) -> list[str]:
    """The non-footnote reference labels this chapter *defines* (outside code fences)."""
    found: list[str] = []

    def scan(chunk: str) -> str:
        for match in _REF_DEF_RE.finditer(chunk):
            label = match.group(2).strip()
            if label and (not label.startswith('^')):
                found.append(label)
        return chunk
    dialects._transform_outside_fences(text, scan)
    return found

def _rename_reference(text: str, label: str, new_label: str) -> str:
    """Rename one reference label (definition and every use) in this chapter's text."""
    escaped = re.escape(label)

    def rename(chunk: str) -> str:
        chunk = re.sub('(\\]\\s*\\[)' + escaped + '\\]', lambda m: m.group(1) + new_label + ']', chunk)
        chunk = re.sub('(\\[)' + escaped + '\\](\\[\\])', lambda m: m.group(1) + new_label + ']' + m.group(2), chunk)
        chunk = re.sub('(^[ \\t]{0,3}\\[)' + escaped + '(\\]:)', lambda m: m.group(1) + new_label + m.group(2), chunk, flags=re.M)
        chunk = re.sub('(?<![!\\\\])\\[' + escaped + '\\](?![(\\[])', lambda m: '[' + new_label + ']', chunk)
        return chunk
    return dialects._transform_outside_fences(text, rename)

def merged_markdown(job: Job, target: str | Path, notes: list[str] | None=None) -> Path:
    """Concatenate every input into one markdown file, in `job.inputs` order.

    Files flow together by default; per-file overrides in ``job._merge_page_breaks``
    (index -> bool) start a chosen file on a fresh page and ``job._merge_front_matter``
    selects which chapter supplies the document front matter.  The first file keeps its
    front matter unless another source is selected; all other front matter is dropped.
    """
    target = Path(target)
    page_break = bool(getattr(job, 'combine_page_break', False))
    page_breaks = getattr(job, '_merge_page_breaks', None)
    front_matter_index = int(getattr(job, '_merge_front_matter', 0) or 0)
    target.write_text(
        merge_sources(job.inputs, notes=notes, page_break=page_break, page_breaks=page_breaks, front_matter_index=front_matter_index),
        encoding='utf-8',
    )
    return target


def merge_sources(inputs, *, notes=None, limit=None, line_origins=None, page_break: bool=False, page_breaks=None, front_matter_index: int=0) -> str:
    """Prepare chapters with absolute assets and independent Markdown references."""
    from .mdrender import split_frontmatter
    notes = notes if notes is not None else []
    parts: list[str] = []
    seen_labels: set[str] = set()
    remaining = limit
    front_matter_override = max(0, int(front_matter_index or 0))
    front_matter_raw = ''
    breaks = page_breaks or {}

    def wants_break(boundary):
        return bool(breaks.get(boundary, breaks.get(str(boundary), page_break)))

    for index, item in enumerate(inputs, start=1):
        chapter = Path(item).expanduser()
        chapter_dir = chapter.resolve().parent
        first_line = 1
        with chapter.open(encoding='utf-8-sig') as file:
            text = file.read(-1 if remaining is None else remaining + 1)
            should_strip = index > 1 or front_matter_override > 0
            if should_strip:
                metadata, body = split_frontmatter(text)
                if metadata:
                    raw_meta = text[:len(text) - len(body)]
                    if front_matter_override > 0 and index == front_matter_override + 1:
                        front_matter_raw = raw_meta.rstrip('\n')
                    first_line += raw_meta.count('\n')
                    text = body
                    if remaining is not None:
                        text += file.read(max(0, remaining + 1 - len(text)))
        truncated = remaining is not None and len(text) > remaining
        original_newlines = text.count('\n') if line_origins is not None else 0
        labels = _reference_labels(text)
        for label in labels:
            if label in seen_labels:
                new_label = f'{label}~{index}'
                text = _rename_reference(text, label, new_label)
                labels = [new_label if item_label == label else item_label for item_label in labels]
        seen_labels.update(labels)
        text = dialects._transform_outside_fences(text, lambda chunk, d=chapter_dir, n=chapter.name: _rewrite_chapter_images(chunk, d, notes, n))
        part = text.strip('\n')
        join_fence = index > 1 and wants_break(index - 1)
        if line_origins is not None:
            if parts:
                extra = (PAGEBREAK_FENCE.count('\n') - 1) if join_fence else 0
                line_origins.extend([None] * max(0, extra))
            count = part.count('\n') + 1
            if text.count('\n') == original_newlines:
                first_line += len(text) - len(text.lstrip('\n'))
                path = str(chapter.resolve())
                line_origins.extend(((path, line) for line in range(first_line, first_line + count)))
            else:
                line_origins.extend([None] * count)
        parts.append(part)
        next_boundary = index if index >= 1 else 1
        estimated_separator = PAGEBREAK_FENCE if wants_break(next_boundary) else '\n\n'
        if remaining is not None:
            remaining -= len(part) + len(estimated_separator)
            if remaining <= 0 or truncated:
                break
    if line_origins is not None:
        line_origins.append(None)
    pieces = []
    for position, part in enumerate(parts):
        if position > 0:
            pieces.append(PAGEBREAK_FENCE + '\n\n' if wants_break(position) else '\n\n')
        pieces.append(part)
    merged = ''.join(pieces) + '\n'
    if front_matter_override > 0 and front_matter_raw:
        merged = front_matter_raw + '\n\n' + merged.lstrip('\n')
    return merged
