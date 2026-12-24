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

PAGEBREAK_FENCE = "\n\n```pagebreak\n```\n\n"     # the sanctioned page break in markdown

#: destinations that are already resolved or not a local file
_IMAGE_SCHEME_PREFIXES = ("http://", "https://", "data:", "#", "mailto:", "file:")
_MD_IMAGE_RE = re.compile(r"(!\[[^\]\n]*\]\(\s*)(<[^>\n]+>|[^)\s]+)")
_HTML_IMAGE_RE = re.compile(r"(<img\b[^>]*?\bsrc\s*=\s*)([\"'])([^\"'\n]+)(\2)", re.I)
_REF_DEF_RE = re.compile(r"^([ \t]{0,3})\[([^\]]+)\]:([ \t]*)(<[^>\n]+>|\S+)(.*)$", re.M)


def _resolve_local_target(raw: str, chapter_dir: Path, *, note: list[str] | None = None,
                          label: str = "", warn_missing: bool = False) -> str:
    """Resolve one image/definition target against the chapter that wrote it.

    A relative reference in a merged document would resolve against the merge scratch
    directory (gone by the next step), so each chapter's local destinations are made
    absolute *before* its text is joined.  URLs, data URIs, fragments and already-absolute
    paths stay untouched.
    """
    from urllib.parse import unquote

    target = raw.strip()
    angle = target.startswith("<") and target.endswith(">")
    if angle:
        target = target[1:-1]
    low = target.lower()
    if (not target or low.startswith(_IMAGE_SCHEME_PREFIXES) or target.startswith("/")
            or Path(target).is_absolute()):
        return raw
    path_part, sep, fragment = target.partition("#")
    decoded = unquote(path_part)
    resolved = (chapter_dir / decoded)
    try:
        resolved = resolved.resolve()
    except OSError:
        resolved = resolved.absolute()
    if warn_missing and not resolved.is_file() and note is not None:
        note.append(f"{label}: image not found: {raw.strip('<>')}")
    # An absolute path must be written the way a browser resolves it against the file:/// base:
    # a URL path ("/C:/…" on Windows), percent-quoted.  "C:/…" is read as the scheme "c:" and
    # "file:///…" is rejected by the Markdown link validator — both fail silently.
    out = _url_for_path(resolved) + (sep + fragment if sep else "")
    return f"<{out}>" if angle else out


def _url_for_path(resolved: Path) -> str:
    """The root-relative URL path a browser loads for an absolute local file."""
    from urllib.parse import quote

    out = quote(resolved.as_posix(), safe="/:()@!$&'*,;=~-._+")
    return out if out.startswith("/") else "/" + out


#: `![[image.png|alt]]` — Obsidian's image embed (a note embed is left to the renderer)
_EMBED_IMAGE_RE = re.compile(r"!\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
_EMBED_IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".avif")


def _rewrite_chapter_images(chunk: str, chapter_dir: Path, note: list[str],
                            chapter_name: str) -> str:
    """Rewrite the non-fenced part of one chapter: inline images, `<img src>`, ref defs."""
    def embed(match: re.Match) -> str:
        target = (match.group(1) or "").strip()
        alias = (match.group(2) or "").strip()
        if not target or Path(target).suffix.lower() not in _EMBED_IMAGE_EXT:
            return match.group(0)          # a note embed: the renderer's business
        found = dialects._find(target, base=chapter_dir, vault=None)
        if found is None:
            note.append(f"{chapter_name}: image embed not found: {target}")
            return match.group(0)
        return f"![{alias or found.stem}]({_url_for_path(found)})"

    chunk = _EMBED_IMAGE_RE.sub(embed, chunk)

    def inline(match: re.Match) -> str:
        return match.group(1) + _resolve_local_target(
            match.group(2), chapter_dir, note=note, label=chapter_name, warn_missing=True)

    chunk = _MD_IMAGE_RE.sub(inline, chunk)
    chunk = _HTML_IMAGE_RE.sub(
        lambda m: m.group(1) + m.group(2)
        + _resolve_local_target(m.group(3), chapter_dir, note=note,
                                label=chapter_name, warn_missing=True) + m.group(4),
        chunk)

    def definition(match: re.Match) -> str:
        label = match.group(2).strip()
        if label.startswith("^"):
            return match.group(0)          # a footnote, not a reference definition
        resolved = _resolve_local_target(match.group(4), chapter_dir)
        return (match.group(1) + f"[{match.group(2)}]:" + match.group(3)
                + resolved + match.group(5))

    return _REF_DEF_RE.sub(definition, chunk)


def _reference_labels(text: str) -> list[str]:
    """The non-footnote reference labels this chapter *defines* (outside code fences)."""
    found: list[str] = []

    def scan(chunk: str) -> str:
        for match in _REF_DEF_RE.finditer(chunk):
            label = match.group(2).strip()
            if label and not label.startswith("^"):
                found.append(label)
        return chunk

    dialects._transform_outside_fences(text, scan)
    return found


def _rename_reference(text: str, label: str, new_label: str) -> str:
    """Rename one reference label (definition and every use) in this chapter's text."""
    escaped = re.escape(label)

    def rename(chunk: str) -> str:
        # full and collapsed uses: ![alt][label], [text][label], [label][]
        chunk = re.sub(r"(\]\s*\[)" + escaped + r"\]",
                       lambda m: m.group(1) + new_label + "]", chunk)
        chunk = re.sub(r"(\[)" + escaped + r"\](\[\])",
                       lambda m: m.group(1) + new_label + "]" + m.group(2), chunk)
        # the definition (outside fences, so line-anchored here is enough)
        chunk = re.sub(r"(^[ \t]{0,3}\[)" + escaped + r"(\]:)",
                       lambda m: m.group(1) + new_label + m.group(2), chunk, flags=re.M)
        # a shortcut use: [label] not followed by ( or [
        chunk = re.sub(r"(?<![!\\])\[" + escaped + r"\](?![(\[])",
                       lambda m: "[" + new_label + "]", chunk)
        return chunk

    return dialects._transform_outside_fences(text, rename)


def merged_markdown(job: Job, target: str | Path,
                    notes: list[str] | None = None) -> Path:
    """Concatenate every input into one markdown file, in `job.inputs` order.

    The first file keeps its front matter (it becomes the document's title block and
    PDF metadata); every later file's front matter is dropped so no second title block
    appears mid-document.  Files are separated by a ```pagebreak fence (so each one
    starts on a fresh logical page), unless ``job.combine_page_break`` is off, in which
    case they join directly so all files flow as one continuous scroll.  Returns the
    path of the merged file.

    Because the merged file lives in a scratch directory, every relative image reference is
    resolved against the chapter that wrote it *before* joining (R2), and a reference label
    redefined by a later chapter is renamed so it cannot inherit the first chapter's target.
    Missing local images are appended to ``notes`` naming the chapter and the reference.
    """
    target = Path(target)
    page_break = bool(getattr(job, "combine_page_break", True))
    target.write_text(merge_sources(job.inputs, notes=notes, page_break=page_break),
                      encoding="utf-8")
    return target


def merge_sources(inputs, *, notes=None, limit=None, line_origins=None,
                  page_break: bool = True) -> str:
    """Prepare chapters with absolute assets and independent Markdown references."""
    from .mdrender import split_frontmatter
    notes = notes if notes is not None else []
    parts: list[str] = []
    seen_labels: set[str] = set()
    remaining = limit
    separator = PAGEBREAK_FENCE if page_break else "\n\n"
    for index, item in enumerate(inputs, start=1):
        chapter = Path(item).expanduser()
        chapter_dir = chapter.resolve().parent
        first_line = 1
        # A draft needs at most one more character than its remaining budget.
        with chapter.open(encoding="utf-8-sig") as file:
            text = file.read(-1 if remaining is None else remaining + 1)
            if index > 1:
                # Only the first file supplies front matter. Refill the draft budget
                # with body text from this chapter before moving to the next chapter.
                metadata, body = split_frontmatter(text)
                if metadata:
                    first_line += text[:len(text) - len(body)].count("\n")
                    text = body
                    if remaining is not None:
                        text += file.read(max(0, remaining + 1 - len(text)))
        truncated = remaining is not None and len(text) > remaining
        original_newlines = text.count("\n") if line_origins is not None else 0
        labels = _reference_labels(text)
        for label in labels:
            if label in seen_labels:
                new_label = f"{label}~{index}"
                text = _rename_reference(text, label, new_label)
                labels = [new_label if item_label == label else item_label
                          for item_label in labels]
        seen_labels.update(labels)
        text = dialects._transform_outside_fences(
            text, lambda chunk, d=chapter_dir, n=chapter.name: _rewrite_chapter_images(
                chunk, d, notes, n))
        part = text.strip("\n")
        if line_origins is not None:
            if parts:
                line_origins.extend([None] * (separator.count("\n") - 1))
            count = part.count("\n") + 1
            if text.count("\n") == original_newlines:
                first_line += len(text) - len(text.lstrip("\n"))
                path = str(chapter.resolve())
                line_origins.extend((path, line) for line in range(first_line, first_line + count))
            else:
                line_origins.extend([None] * count)
        parts.append(part)
        if remaining is not None:
            remaining -= len(part) + len(separator)
            if remaining <= 0 or truncated:
                break
    if line_origins is not None:
        line_origins.append(None)
    return separator.join(parts) + "\n"
