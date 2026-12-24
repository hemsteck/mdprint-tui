"""Dependency-aware watch support shared by CLI ``mdprint watch`` and Qt proofs.

The watcher tracks inputs, referenced local Markdown assets, recursive local CSS
imports, job/style/font/vault folders and keeps missing dependencies in the snapshot
so a file that appears later invalidates the proof.  Generated output under the output
folder is ignored so a build does not trigger itself.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .typesetting import file_stamp

_MD_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^)]*[\"'])?\s*\)")
_MD_LINK = re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^)]*[\"'])?\s*\)")
_MD_EMBED = re.compile(r"!\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_MD_WIKILINK = re.compile(r"(?<!!)\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
_HTML_REF = re.compile(r"""\b(?:src|href)\s*=\s*["']([^"']+)["']""", re.I)
_CSS_IMPORT = re.compile(r"""@import\s+(?:url\(\s*)?["']?([^"')\s;]+)["']?\s*\)?""", re.I)
_SKIP_SCHEMES = ("http:", "https:", "data:", "mailto:", "#", "//", "tel:", "javascript:")


@dataclass(frozen=True)
class Dependency:
    path: Path
    kind: str
    label: str

    def describe(self) -> str:
        return self.label


def _normal(path) -> Path:
    return Path(path).expanduser().resolve()


def _is_url(target: str) -> bool:
    low = target.strip().lower()
    return not low or low.startswith(_SKIP_SCHEMES)


def _relative_target(target: str) -> str:
    raw = unquote(target.strip().strip("<>").strip())
    raw = urlsplit(raw).path
    if re.match(r"^/[A-Za-z]:", raw):
        raw = raw[1:]
    return raw


def _local_path(target: str, base: Path) -> Path | None:
    if _is_url(target):
        return None
    raw = _relative_target(target)
    if not raw:
        return None
    path = Path(raw)
    return _normal(path if path.is_absolute() else base / path)


def _markdown_file_deps(path: Path, vault_dir: Path | None) -> list[Dependency]:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    found: list[Dependency] = []
    base = path.parent

    def add(target: str, kind: str, *, require_known: bool = False):
        candidate = _local_path(target, base)
        if candidate is None:
            return
        if require_known and not candidate.exists():
            return
        found.append(Dependency(candidate, kind, candidate.name))

    for raw in _MD_IMAGE.findall(text):
        add(raw, "asset")
    for raw in _HTML_REF.findall(text):
        candidate = _local_path(raw, base)
        if candidate is not None and (candidate.exists() or candidate.suffix.lower() in {
                ".md", ".markdown", ".mdown", ".mkd", ".txt", ".rst", ".adoc", ".org",
                ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".pdf", ".css"}):
            add(raw, "asset")
    for raw in _MD_LINK.findall(text):
        candidate = _local_path(raw, base)
        if candidate is not None and (candidate.exists() or candidate.suffix.lower() in {
                ".md", ".markdown", ".mdown", ".mkd", ".txt", ".rst", ".adoc", ".org",
                ".pdf"}):
            add(raw, "asset")
    for raw in _MD_EMBED.findall(text):
        name = raw.strip()
        if not name:
            continue
        for candidate in _vault_candidates(name, base, vault_dir):
            found.append(Dependency(candidate, "embed", candidate.name))
    for raw in _MD_WIKILINK.findall(text):
        name = raw.strip()
        if not name:
            continue
        for candidate in _vault_candidates(name, base, vault_dir):
            if candidate.exists() or candidate.suffix.lower() in {".md", ".markdown", ".mdown"}:
                found.append(Dependency(candidate, "link", candidate.name))
    return found


def _vault_candidates(name: str, base: Path, vault_dir: Path | None) -> list[Path]:
    raw = Path(unquote(name))
    candidates = []
    if raw.is_absolute():
        candidates.append(_normal(raw))
    else:
        candidates.append(_normal(base / raw))
        if vault_dir is not None:
            candidates.append(_normal(vault_dir / raw))
    if raw.suffix == "":
        for candidate in list(candidates):
            candidates.append(candidate.with_suffix(".md"))
            candidates.append(candidate.with_suffix(".markdown"))
    if vault_dir is not None:
        # Keep a missing vault embed visible so creating it later wakes the watcher.
        candidates.append(_normal(vault_dir / raw))
    return list(dict.fromkeys(candidates))


def css_import_dependencies(path: Path, seen: set[Path] | None = None) -> list[Dependency]:
    """Recursively follow local CSS ``@import`` rules, including missing targets."""
    seen = set() if seen is None else seen
    key = _normal(path)
    if key in seen:
        return []
    seen.add(key)
    deps: list[Dependency] = [Dependency(key, "css", key.name)]
    try:
        text = key.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return deps
    for raw in _CSS_IMPORT.findall(text):
        if _is_url(raw):
            continue
        target = _local_path(raw, key.parent)
        if target is None:
            continue
        deps.extend(css_import_dependencies(target, seen))
    return deps


def local_assets(job) -> list[Dependency]:
    """Referenced Markdown assets and embeds without rendering the document."""
    vault = getattr(getattr(job, "content", None), "vault_dir", "") or ""
    vault_dir = _normal(vault) if vault else None
    found: list[Dependency] = []
    for raw in getattr(job, "inputs", []) or []:
        path = _normal(raw)
        if path.is_file():
            found.extend(_markdown_file_deps(path, vault_dir))
    return found


def dependencies(job, *, job_path=None, style_folder=None, out_dir=None,
                 ignore_paths=()) -> tuple[Dependency, ...]:
    """All files/folders whose changes affect the build, deduplicated and labelled."""
    entries: list[Dependency] = []

    def add(path, kind: str, label: str = ""):
        try:
            normalized = _normal(path)
        except (OSError, ValueError):
            return
        entries.append(Dependency(normalized, kind, label or normalized.name))

    for raw in getattr(job, "inputs", []) or []:
        add(raw, "input", Path(str(raw)).name)
    if job_path:
        add(job_path, "job", Path(str(job_path)).name)
    extra_css = getattr(getattr(job, "css", None), "extra_css_file", "") or ""
    if extra_css:
        entries.extend(css_import_dependencies(Path(extra_css)))
    font_dir = getattr(getattr(job, "css", None), "font_dir", "") or ""
    if font_dir:
        add(font_dir, "font-dir", "fonts")
    vault_dir = getattr(getattr(job, "content", None), "vault_dir", "") or ""
    if vault_dir:
        add(vault_dir, "vault", "vault")
    try:
        from .styles import BASE_CSS, CATALOG, STYLE_DIR, get_style, style_dir

        folder = style_dir(style_folder or job.css.style_dir or None)
        add(folder, "style", "styles folder")
        add(folder / BASE_CSS, "style", BASE_CSS)
        add(folder / CATALOG, "style", CATALOG)
        add(STYLE_DIR / BASE_CSS, "style", "base.css")
        style = get_style(job.effective_style_id(), folder)
        if style.path:
            entries.extend(css_import_dependencies(Path(style.path)))
    except (OSError, KeyError, ValueError, AttributeError):
        pass
    entries.extend(local_assets(job))

    out_root = _normal(out_dir) if out_dir else None
    ignored = {_normal(path) for path in ignore_paths if path}
    input_paths = {_normal(raw) for raw in getattr(job, "inputs", []) or []}
    unique: list[Dependency] = []
    seen: set[Path] = set()
    for entry in entries:
        path = entry.path
        if path in seen:
            continue
        if path in ignored and path not in input_paths:
            continue
        if path in input_paths:
            pass
        elif out_root is not None and (path == out_root or out_root in path.parents):
            # Generated PDFs/HTML/JSON in the destination must not rebuild the job.
            continue
        seen.add(path)
        unique.append(entry)
    return tuple(unique)


def stamp(path) -> tuple | None:
    try:
        stat = Path(path).stat()
        return (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    except OSError:
        return None


def snapshot(entries) -> dict[str, tuple | None]:
    result: dict[str, tuple | None] = {}
    for entry in entries:
        dependency = entry if isinstance(entry, Dependency) else Dependency(_normal(entry), "file", str(entry))
        result[str(dependency.path)] = stamp(dependency.path)
    return result


def changes(before: dict[str, tuple | None] | None, after: dict[str, tuple | None],
            entries) -> list[str]:
    """Human-readable trigger lines between two snapshots (deterministic order)."""
    if before is None:
        return ["initial state"]
    by_path = {}
    for entry in entries:
        dependency = entry if isinstance(entry, Dependency) else Dependency(_normal(entry), "file", str(entry))
        by_path[str(dependency.path)] = dependency
    labels = []
    for path, current in after.items():
        previous = before.get(path)
        if previous == current:
            continue
        dependency = by_path.get(path)
        label = dependency.label if dependency else Path(path).name
        kind = dependency.kind if dependency else "file"
        if path not in before or previous is None:
            state = "appeared"
        elif current is None:
            state = "missing"
        else:
            state = "changed"
        labels.append(f"{label} ({kind}) {state}")
    for path in before:
        if path not in after:
            dependency = by_path.get(path)
            labels.append(f"{dependency.label if dependency else Path(path).name} removed")
    return labels


__all__ = ["Dependency", "changes", "css_import_dependencies", "dependencies",
           "local_assets", "snapshot", "stamp", "file_stamp"]
