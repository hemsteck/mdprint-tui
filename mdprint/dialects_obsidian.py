"""Obsidian embed path/block helpers extracted from dialects.py."""
from __future__ import annotations

import re
from pathlib import Path


def _esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _find(target: str, *, base: Path, vault: Path | None) -> Path | None:
    """Locate an embedded note or attachment: beside the source, then in the vault."""
    if not target:
        return None
    name = Path(target).name
    candidates = [Path(target)]
    if not Path(target).suffix:
        candidates.append(Path(target + ".md"))
    for root in (base, vault):
        if root is None:
            continue
        for candidate in candidates:
            for path in (root / candidate, root / name,
                         root / "attachments" / name):
                try:
                    if path.is_file():
                        return path.resolve()
                except OSError:
                    continue
    return None


def _relative(path: Path) -> str:
    """A path the renderer can open: absolute keeps working whatever the CWD is."""
    return path.as_posix()


def _front_matter_body(text: str) -> str:
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    return text[end + 4:].lstrip("\n") if end > 0 else text


def _block_of(text: str, block_id: str) -> str | None:
    """The paragraph/list item carrying an Obsidian ``^block-id`` marker."""
    wanted = block_id.strip().lstrip("^").strip().lower()
    if not wanted:
        return None
    lines = text.split("\n")
    marker = re.compile(r"\s*\^" + re.escape(wanted) + r"\s*$", re.IGNORECASE)
    for index, line in enumerate(lines):
        match = marker.search(line)
        if not match:
            continue
        if line[:match.start()].strip():
            end = index
            start = end
            while (start > 0 and lines[start - 1].strip()
                   and not re.match(r"^#{1,6}\s", lines[start - 1])):
                start -= 1
            block = lines[start:end + 1]
            block[-1] = marker.sub("", block[-1]).rstrip()
            return "\n".join(block).strip()
        end = index - 1
        while end >= 0 and not lines[end].strip():
            end -= 1
        if end < 0:
            return ""
        start = end
        while (start > 0 and lines[start - 1].strip()
               and not re.match(r"^#{1,6}\s", lines[start - 1])):
            start -= 1
        return "\n".join(lines[start:end + 1]).strip()
    return None


def _heading_range(text: str, first: str, last: str) -> str | None:
    """Lines from heading ``first`` through the section of heading ``last``."""
    wanted_start, wanted_end = first.strip().lower(), last.strip().lower()
    lines = text.split("\n")
    start_index = end_index = end_level = None
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if not match:
            continue
        title = match.group(2).strip().lower()
        level = len(match.group(1))
        if start_index is None:
            if title == wanted_start:
                start_index = index
            continue
        if end_index is None:
            if title == wanted_end:
                end_index, end_level = index, level
        elif level <= end_level:
            return "\n".join(lines[start_index:index]).strip()
    if start_index is not None and end_index is not None:
        return "\n".join(lines[start_index:]).strip()
    return None


def _section_of(text: str, heading: str) -> str | None:
    """The body of `#heading` up to the next heading of the same or a higher level.

    ``first#last`` selects a heading range from the first heading through the
    section of the last heading (Obsidian's heading-range transclusion).
    """
    wanted = heading.strip().lower().lstrip("#").strip()
    if "#" in wanted:
        parts = [part.strip() for part in wanted.split("#") if part.strip()]
        if len(parts) >= 2:
            return _heading_range(text, parts[0], parts[-1])
    lines = text.split("\n")
    start = level = None
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.*)$", line)
        if not match:
            continue
        title = match.group(2).strip().lower()
        if start is None:
            if title == wanted:
                start, level = index + 1, len(match.group(1))
        elif level is not None and len(match.group(1)) <= level:
            return "\n".join(lines[start:index])
    if start is not None:
        return "\n".join(lines[start:])
    return None
