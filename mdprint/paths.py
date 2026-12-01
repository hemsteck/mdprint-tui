"""Where mdprint's own files live — frozen (PyInstaller) or a source checkout.

The package ships data beside its code: the style catalogue (``styles/*.css`` and
``styles/catalog.json``) and the GUI icons.  A source checkout finds them with a plain
``Path(__file__).parent``.  A PyInstaller build unpacks the same files into the bundle
root (``sys._MEIPASS`` for one-file, the app folder for one-folder), so a path derived
only from the source layout can point at nothing.

This module states the resolution once, so a missing data file is a clear error and
every caller agrees on where the files are:

    from .paths import resource_dir
    STYLE_DIR = resource_dir("styles")

It depends on nothing but the standard library and must not import any mdprint module,
so it is safe to import from anywhere (including ``__init__``).
"""
from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """True when running from a PyInstaller (or similar) bundle."""
    return bool(getattr(sys, "frozen", False))


def _meipass() -> Path | None:
    """The bundle's data root, or ``None`` when not frozen."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else None


def package_dir() -> Path:
    """Directory that holds the ``mdprint`` package's own files.

    Under a bundle this is where the collected data files were placed (the ``mdprint``
    folder under ``_MEIPASS``); from source it is the directory of this file.  A few
    candidate locations are probed so one-file and one-folder builds, and a bundle that
    happens to drop the data at the root, all resolve to a directory that actually
    exists — never a path that silently points just outside the extraction folder.
    """
    here = Path(__file__).resolve().parent
    candidates = [here]
    root = _meipass()
    if root is not None:
        candidates += [root / "mdprint", root]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return here


def resource_dir(*parts: str) -> Path:
    """A directory of bundled resources, e.g. ``resource_dir("styles")``."""
    return package_dir().joinpath(*parts)


def resource_path(*parts: str) -> Path:
    """A single bundled resource, e.g. ``resource_path("styles", "catalog.json")``."""
    return package_dir().joinpath(*parts)


def data_root() -> Path:
    """The bundle root (``_MEIPASS`` when frozen) — the base for the ``.cache`` folder."""
    return _meipass() or package_dir().parent
