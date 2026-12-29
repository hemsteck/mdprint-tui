"""Safe workspace clutter review and cleanup for `mdprint tidy`.

Only known generated artefact patterns are recognised.  The default run is a
dry-run; ``--apply`` removes those entries and reports reclaimed bytes.  Source,
tests, docs, jobs, presets, styles, fonts, ``.venv``, ``dist``, ``.git`` and
unknown files are never touched.  A symlink/junction or a path escaping the
chosen root is refused.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

PROTECTED_PARTS = frozenset({".git", ".venv", "venv", "dist", "build"})
TOP_DIRS = {
    "out": "mdprint build output",
    "out-booklet": "generated booklet sheet images",
    "mdprint-check": "control-sheet output",
    "measurement_scratch": "layout measurement scratch files",
    "mdprint.egg-info": "setuptools build metadata",
    ".ruff_cache": "ruff cache",
    ".mypy_cache": "mypy cache",
}
CACHE_DIRS = {"pdf-embeds"}
CACHE_FILE_PREFIXES = ("preview_", "settled_")
ROOT_EXPORT_NAMES = ("mdprint_proof.pdf",)
ROOT_EXPORT_SUFFIXES = ("_Kontrolle.pdf", "_Leseseiten.pdf", "_Kontrolle.txt", "_Montage.txt")


@dataclass(frozen=True)
class TidyEntry:
    path: str
    kind: str
    category: str
    bytes: int
    files: int
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def _safe_join(root: Path, relative: str) -> Path | None:
    """Resolve *relative* under *root*; refuse escapes and symlinks."""
    root = root.resolve()
    candidate = (root / relative)
    try:
        if candidate.is_symlink():
            return None
        resolved = candidate.resolve()
        resolved.relative_to(root)
    except (OSError, ValueError):
        return None
    return resolved


def is_protected(path: Path, root: Path) -> bool:
    """True when *path* lies in a protected location or outside *root*."""
    try:
        root = root.resolve()
        resolved = path.resolve()
        rel = resolved.relative_to(root)
    except (OSError, ValueError):
        return True
    if any(part in PROTECTED_PARTS for part in rel.parts):
        return True
    # The renewal audit snapshots are working evidence, not generated clutter.
    if rel.parts[:2] == (".cache", "renewal"):
        return True
    return False


def _measure(path: Path) -> tuple[int, int]:
    if path.is_file():
        try:
            return path.stat().st_size, 1
        except OSError:
            return 0, 0
    total = files = 0
    for base, _dirs, names in os.walk(path, followlinks=False):
        for name in names:
            try:
                stat = (Path(base) / name).stat()
            except OSError:
                continue
            total += stat.st_size
            files += 1
    return total, files


def _entry(root: Path, relative: str, category: str, reason: str) -> TidyEntry | None:
    path = _safe_join(root, relative)
    if path is None or not path.exists() or is_protected(path, root):
        return None
    size, files = _measure(path)
    kind = "dir" if path.is_dir() else "file"
    return TidyEntry(relative.replace("\\", "/"), kind, category, size, files, reason)


def scan(root: Path | str = ".", *, include_exports: bool = False) -> list[TidyEntry]:
    """Find recognised generated clutter under *root* without deleting anything."""
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")
    entries: dict[str, TidyEntry] = {}
    for name, reason in TOP_DIRS.items():
        item = _entry(root, name, "build", reason)
        if item:
            entries[item.path] = item
    # Recursive Python bytecode caches, pruning protected trees.
    for base, dirs, _files in os.walk(root, topdown=True, followlinks=False):
        rel_base = Path(base).relative_to(root)
        dirs[:] = [d for d in dirs if d not in PROTECTED_PARTS]
        for name in list(dirs):
            if name == "__pycache__":
                rel = (rel_base / name).as_posix()
                item = _entry(root, rel, "python-cache", "Python bytecode cache")
                if item:
                    entries[item.path] = item
                dirs.remove(name)
    cache = root / ".cache"
    if cache.is_dir() and not is_protected(cache, root):
        for child in sorted(cache.iterdir()):
            if child.name == "renewal":
                continue
            if child.is_dir() and child.name.startswith("warm-profile-"):
                item = _entry(root, f".cache/{child.name}", "proof-cache",
                              "browser warm-up profile left by proof previews")
                if item:
                    entries[item.path] = item
            elif child.is_dir() and child.name in CACHE_DIRS:
                item = _entry(root, f".cache/{child.name}", "proof-cache",
                              "generated PDF embed cache")
                if item:
                    entries[item.path] = item
            elif child.is_file() and child.name.startswith(CACHE_FILE_PREFIXES):
                item = _entry(root, f".cache/{child.name}", "proof-cache",
                              "generated proof preview PDF")
                if item:
                    entries[item.path] = item
    fixtures = root / "tests" / "fixtures"
    if fixtures.is_dir():
        for child in sorted(fixtures.iterdir()):
            name = child.name
            if child.is_file() and (
                (name.startswith("sample_nup_") and (
                    ".job_" in name and name.endswith(".json")
                    or "_Montage" in name and name.endswith(".txt")))
            ):
                item = _entry(root, f"tests/fixtures/{name}", "generated-fixture",
                              "numbered duplicate output left by test runs")
                if item:
                    entries[item.path] = item
    if include_exports:
        for child in sorted(root.iterdir()):
            if child.is_file() and not child.is_symlink() and (
                child.name in ROOT_EXPORT_NAMES
                or (("_pages_" in child.name or "-pages_" in child.name)
                    and child.suffix.lower() == ".pdf")
                or child.name.endswith(ROOT_EXPORT_SUFFIXES)
            ):
                item = _entry(root, child.name, "export",
                              "generated root-level print/export artefact")
                if item:
                    entries[item.path] = item
    return sorted(entries.values(), key=lambda e: (e.category, e.path))


def _remove_tree(path: Path) -> tuple[list[dict], int]:
    """Delete a tree as far as the OS allows; return (errors, bytes_reclaimed)."""
    before, _files = _measure(path)
    errors: list[dict] = []
    if path.is_file():
        try:
            path.unlink()
        except OSError as error:
            errors.append({"path": str(path), "error": str(error)})
    else:
        for base, _dirs, names in os.walk(path, topdown=False, followlinks=False):
            for name in names:
                target = Path(base) / name
                try:
                    target.unlink()
                except OSError as error:
                    errors.append({"path": str(target), "error": str(error)})
            for name in _dirs:
                target = Path(base) / name
                try:
                    target.rmdir()
                except OSError:
                    pass                 # not empty because a child file is locked
        try:
            path.rmdir()
        except OSError as error:
            if not errors:
                errors.append({"path": str(path), "error": str(error)})
    after = _measure(path)[0] if path.exists() else 0
    return errors, max(0, before - after)


def apply_entries(root: Path | str, entries: list[TidyEntry]) -> dict:
    """Delete the scanned entries; refuses protected/escaping paths again."""
    root = Path(root).expanduser().resolve()
    deleted: list[str] = []
    errors: list[dict] = []
    reclaimed = 0
    for entry in entries:
        target = _safe_join(root, entry.path)
        if target is None or is_protected(target, root):
            errors.append({"path": entry.path, "error": "refused protected or escaping path"})
            continue
        if not target.exists():
            continue
        item_errors, saved = _remove_tree(target)
        reclaimed += saved
        if item_errors:
            errors.append({"path": entry.path,
                           "error": f"{len(item_errors)} locked item(s) could not be deleted"})
        elif not target.exists():
            deleted.append(entry.path)
    return {"deleted": deleted, "errors": errors, "reclaimed_bytes": reclaimed}


def run(root: Path | str = ".", *, apply: bool = False,
        include_exports: bool = False) -> dict:
    root = Path(root).expanduser().resolve()
    entries = scan(root, include_exports=include_exports)
    total_bytes = sum(e.bytes for e in entries)
    total_files = sum(e.files for e in entries)
    result = {
        "root": str(root),
        "apply": bool(apply),
        "include_exports": bool(include_exports),
        "entries": [e.to_dict() for e in entries],
        "total_bytes": total_bytes,
        "total_files": total_files,
        "reclaimed_bytes": 0,
        "deleted": [],
        "errors": [],
        "ok": True,
    }
    if apply:
        applied = apply_entries(root, entries)
        result.update(applied)
        result["ok"] = not result["errors"]
    return result


def format_report(report: dict) -> str:
    """Human-readable scan/apply summary."""
    mode = "applied" if report.get("apply") else "dry-run"
    lines = [f"mdprint tidy — {mode}: {len(report['entries'])} item(s), "
             f"{report['total_bytes']:,} bytes in {report['total_files']:,} file(s)"]
    for entry in report["entries"]:
        flag = "dir " if entry["kind"] == "dir" else "file"
        lines.append(f"  {flag} {entry['path']}  {entry['bytes']:,} B  [{entry['category']}] "
                     f"{entry['reason']}")
    if report.get("apply"):
        lines.append(f"reclaimed: {report['reclaimed_bytes']:,} bytes · "
                     f"deleted: {len(report['deleted'])} item(s) · errors: {len(report['errors'])}")
    else:
        lines.append("dry-run only — rerun with --apply to remove these generated items")
    for error in report["errors"]:
        lines.append(f"  error: {error['path']}: {error['error']}")
    return "\n".join(lines)


def cmd_tidy(args) -> int:
    """CLI entry point for `mdprint tidy`."""
    try:
        report = run(getattr(args, "root", ".") or ".", apply=bool(getattr(args, "apply", False)),
                     include_exports=bool(getattr(args, "include_exports", False)))
    except (OSError, ValueError) as error:
        print(f"mdprint tidy: {error}")
        return 2
    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_report(report))
    return 0 if report["ok"] else 1


__all__ = ["TidyEntry", "apply_entries", "cmd_tidy", "format_report", "is_protected",
           "run", "scan"]
