"""Cache housekeeping for the scratch folder mdprint fills.

Everything expensive-but-reproducible lands in one scratch directory: style samples
(``swatch_*.png/pdf``), preview documents (``preview_*.html/pdf``), first-sheet renders
(``sheet_*.html/pdf`` plus the kept ``sheet_*_raw.pdf``), legacy raster PNGs from older
versions (``preview_<stem>_<page>_<dpi>.png`` — the pane now keeps rasters in memory as PPM
photos) and one browser profile per run (``warm-profile-<pid>/``).  Without a policy that
grows forever — a first survey found 201 MB and 3310 style samples, because the sample key
covers every typographic setting.

Policy: keep the newest files, drop by age until the folder fits a budget, and never
touch anything younger than a grace period (it may be open in a worker).
"""
from __future__ import annotations

import contextlib
import os
import shutil
import time
from pathlib import Path

MB = 1024 * 1024
DEFAULT_BUDGET_MB = 250.0
GRACE_S = 300.0                    # never delete younger than this: it may be in use
PROFILE_GRACE_S = 3600.0           # a browser profile older than this has no live owner

CACHE_ENV = "MDPRINT_CACHE"


def cache_dir(explicit: str | Path | None = None) -> Path:
    """The scratch directory (``MDPRINT_CACHE`` overrides, else ``<project>/.cache``)."""
    if explicit:
        return Path(explicit)
    env = os.environ.get(CACHE_ENV)
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent / ".cache"


def classify(path: Path) -> str:
    """Which family a cache entry belongs to (folders count as their content)."""
    name = path.name
    if name.startswith("warm-profile"):
        return "profile"
    if path.is_dir():
        if name.startswith("swatch"):
            return "swatch"
        inner = next((p for p in path.rglob("*") if p.is_file()), None)
        return classify(inner) if inner is not None else "other"
    if name.startswith("swatch_"):
        return "swatch"
    if name.startswith("count_"):
        return "count"
    if name.startswith("preview_"):
        return "raster" if path.suffix.lower() == ".png" else "preview"
    return "other"


def _size(path: Path) -> int:
    """Bytes under a path — one walk, used by pruning and the size table."""
    try:
        if path.is_dir():
            return sum(size for _path, size in _walk(path))
        return path.stat().st_size
    except OSError:
        return 0


def _walk(root: Path) -> list[tuple[Path, int]]:
    """(file, size) for every file under `root`, in one os.scandir pass.

    `Path.rglob` per family restarts the walk for each top-level entry and costs
    seconds on a cache with thousands of files — the GUI calls this at startup, so it
    walks the tree exactly once and takes the sizes from the scandir entries.
    """
    out: list[tuple[Path, int]] = []
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            out.append((Path(entry.path), entry.stat().st_size))
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def stats(root: str | Path | None = None) -> dict:
    """Total size, file count and a per-family breakdown."""
    root = cache_dir(root)
    out = {"root": str(root), "bytes": 0, "mb": 0.0, "files": 0, "kinds": {}}
    if not root.is_dir():
        return out
    for path, size in _walk(root):
        try:
            top = root / path.relative_to(root).parts[0]
        except ValueError:
            top = path
        bucket = out["kinds"].setdefault(classify(top), {"bytes": 0, "files": 0})
        bucket["bytes"] += size
        bucket["files"] += 1
        out["bytes"] += size
        out["files"] += 1
    out["mb"] = round(out["bytes"] / MB, 1)
    for bucket in out["kinds"].values():
        bucket["mb"] = round(bucket["bytes"] / MB, 1)
    return out


def _live_profiles() -> set[str]:
    """Names of browser profiles that may still belong to this process.

    A retried start adds a numeric suffix (``warm-profile-<pid>-1``), so the check is a
    prefix, not an exact name — otherwise pruning would delete a running profile.
    """
    return {f"warm-profile-{os.getpid()}"}


def _is_live_profile(name: str) -> bool:
    return any(name == live or name.startswith(f"{live}-") for live in _live_profiles())


def _candidates(root: Path, *, grace_s: float, now: float) -> list[tuple]:
    """Deletion candidates, oldest first: files individually, profiles as whole dirs.

    Family folders (``swatches/``) are descended into: the folder's own mtime is
    refreshed whenever a sample lands in it, so pruning it as a unit would either keep
    thousands of stale samples or throw away fresh ones.
    """
    out: list[tuple] = []
    for entry in root.iterdir():
        try:
            if entry.is_dir() and classify(entry) == "profile":
                if _is_live_profile(entry.name) or now - entry.stat().st_mtime < PROFILE_GRACE_S:
                    continue
                out.append((entry.stat().st_mtime, _size(entry), entry, True))
                continue
            if entry.is_dir():
                for f in entry.rglob("*"):
                    if not f.is_file():
                        continue
                    mtime = f.stat().st_mtime
                    if now - mtime >= grace_s:
                        out.append((mtime, f.stat().st_size, f, False))
                continue
            mtime = entry.stat().st_mtime
            if now - mtime >= grace_s:
                out.append((mtime, entry.stat().st_size, entry, False))
        except OSError:
            continue
    return sorted(out, key=lambda item: item[0])


def prune(root: str | Path | None = None, *, budget_mb: float = DEFAULT_BUDGET_MB,
          grace_s: float = GRACE_S) -> dict:
    """Delete the oldest cache entries until the folder fits ``budget_mb``.

    Returns ``{deleted, bytes, kept_mb, before_mb, skipped}``.  Files younger than
    ``grace_s`` (and the current process's browser profile) are never touched.
    """
    root = cache_dir(root)
    report = {"root": str(root), "deleted": 0, "bytes": 0, "before_mb": 0.0,
              "kept_mb": 0.0, "skipped": 0}
    if not root.is_dir():
        return report
    before = stats(root)
    report["before_mb"] = before["mb"]
    budget = budget_mb * MB
    total = before["bytes"]
    if total <= budget:
        report["kept_mb"] = before["mb"]
        return report
    candidates = _candidates(root, grace_s=grace_s, now=time.time())
    report["skipped"] = max(0, before["files"] - sum(
        1 for _mtime, _size_, path, is_dir in candidates if not is_dir))
    touched_dirs: set[Path] = set()
    for _mtime, size, path, is_dir in candidates:
        if total <= budget:
            break
        try:
            if is_dir:
                shutil.rmtree(path)
            else:
                touched_dirs.add(path.parent)
                path.unlink()
        except OSError:
            report["skipped"] += 1
            continue
        total -= size
        report["deleted"] += 1
        report["bytes"] += size
    for folder in touched_dirs:                      # tidy empty family folders away
        if folder != root and folder.is_dir():
            with contextlib.suppress(OSError):
                folder.rmdir()
    report["kept_mb"] = round(max(0, total) / MB, 1)
    return report


def clear(root: str | Path | None = None) -> dict:
    """Remove every cache entry except the current process's browser profile."""
    root = cache_dir(root)
    report = {"root": str(root), "deleted": 0, "bytes": 0, "skipped": 0}
    if not root.is_dir():
        return report
    for entry in root.iterdir():
        if entry.is_dir() and _is_live_profile(entry.name):
            report["skipped"] += 1
            continue
        size = _size(entry)
        try:
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=False)
            else:
                entry.unlink()
        except OSError:
            report["skipped"] += 1
            continue
        report["deleted"] += 1
        report["bytes"] += size
    return report


def describe(report: dict) -> str:
    """One-line summary for the log/status line."""
    if "before_mb" in report:
        return (f"Cache: {report['deleted']} entries removed, "
                f"{report['bytes'] / MB:.1f} MB freed "
                f"({report['before_mb']:.1f} → {report['kept_mb']:.1f} MB)")
    return (f"Cache: {report['deleted']} entries removed, "
            f"{report['bytes'] / MB:.1f} MB freed")
