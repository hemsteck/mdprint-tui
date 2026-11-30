"""Installed fonts: list, search, favourites — one implementation for GUI and CLI.

Windows is asked through GDI (`EnumFontFamiliesExW`), which returns the *family names a
browser can use in CSS* together with the pitch/family flags (so "monospace" and
"serif" are facts, not guesses from the name).  Other systems fall back to
`fc-list`.  Favourites live in ``fonts.json`` beside the presets
(``MDPRINT_FONTS`` overrides the path) and survive a font being uninstalled — it is
then listed as *missing* instead of silently disappearing.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

KINDS = ("serif", "sans-serif", "monospace", "cursive", "fantasy")
#: GDI lfPitchAndFamily family nibble -> CSS generic family
_FAMILY_BITS = {0x10: "serif", 0x20: "sans-serif", 0x30: "monospace",
                0x40: "cursive", 0x50: "fantasy"}
_MONO_HINTS = re.compile(r"\b(mono|consolas|courier|lucida console|code|typewriter|"
                         r"terminal|fixed|menlo|inconsolata|iosevka)\b", re.I)
FONT_EXT = (".ttf", ".otf", ".ttc", ".woff", ".woff2")


@dataclass(frozen=True)
class Family:
    name: str
    kind: str = "sans-serif"        # CSS generic family to fall back to
    mono: bool = False
    source: str = "installed"       # installed | folder

    @property
    def stack(self) -> str:
        """A ready-to-use CSS font stack: the family, then its generic fallback."""
        return css_stack(self.name, self.kind)


def css_stack(name: str, kind: str = "sans-serif") -> str:
    quoted = '"' + name.replace('"', "") + '"'
    return f"{quoted}, {kind if kind in KINDS else 'sans-serif'}"


# ------------------------------------------------------------------------ enumeration
def _enumerate_windows() -> list[Family]:
    import ctypes
    from ctypes import wintypes

    class LOGFONTW(ctypes.Structure):
        _fields_ = [("lfHeight", wintypes.LONG), ("lfWidth", wintypes.LONG),
                    ("lfEscapement", wintypes.LONG), ("lfOrientation", wintypes.LONG),
                    ("lfWeight", wintypes.LONG), ("lfItalic", ctypes.c_ubyte),
                    ("lfUnderline", ctypes.c_ubyte), ("lfStrikeOut", ctypes.c_ubyte),
                    ("lfCharSet", ctypes.c_ubyte), ("lfOutPrecision", ctypes.c_ubyte),
                    ("lfClipPrecision", ctypes.c_ubyte), ("lfQuality", ctypes.c_ubyte),
                    ("lfPitchAndFamily", ctypes.c_ubyte), ("lfFaceName", ctypes.c_wchar * 32)]

    class ENUMLOGFONTEXW(ctypes.Structure):
        _fields_ = [("elfLogFont", LOGFONTW), ("elfFullName", ctypes.c_wchar * 64),
                    ("elfStyle", ctypes.c_wchar * 32), ("elfScript", ctypes.c_wchar * 32)]

    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.POINTER(ENUMLOGFONTEXW),
                                       ctypes.c_void_p, wintypes.DWORD, wintypes.LPARAM)
    gdi32, user32 = ctypes.windll.gdi32, ctypes.windll.user32
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.EnumFontFamiliesExW.argtypes = [wintypes.HDC, ctypes.POINTER(LOGFONTW),
                                          callback_type, wintypes.LPARAM, wintypes.DWORD]

    found: dict[str, tuple[str, bool]] = {}

    truetype = 0x4                            # TRUETYPE_FONTTYPE (also OpenType): the only
                                              # faces a browser can print — bitmap (8514oem,
                                              # Fixedsys) and stroke (Modern, Roman, Script)
                                              # fonts are not offered

    def on_font(elf, _metric, font_type, _param):
        if not font_type & truetype:
            return 1
        logfont = elf.contents.elfLogFont
        name = logfont.lfFaceName
        if name and not name.startswith("@") and name not in found:   # "@" = vertical
            pitch = logfont.lfPitchAndFamily
            kind = _FAMILY_BITS.get(pitch & 0xF0, "sans-serif")
            fixed = (pitch & 0x03) == 1 or kind == "monospace"
            found[name] = ("monospace" if fixed else kind, fixed)
        return 1

    wanted = LOGFONTW()
    wanted.lfCharSet = 1                      # DEFAULT_CHARSET: every script
    hdc = user32.GetDC(None)
    try:
        callback = callback_type(on_font)
        gdi32.EnumFontFamiliesExW(hdc, ctypes.byref(wanted), callback, 0, 0)
    finally:
        user32.ReleaseDC(None, hdc)
    return [Family(name, kind, mono) for name, (kind, mono) in found.items()]


def _enumerate_fc() -> list[Family]:
    try:
        out = subprocess.run(["fc-list", ":", "family", "spacing"], capture_output=True,
                             text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found: dict[str, bool] = {}
    for line in out.splitlines():
        family, _, rest = line.partition(":")
        name = family.split(",")[0].strip()
        if name:
            found[name] = found.get(name, False) or "spacing=100" in rest
    return [Family(n, "monospace" if mono else "sans-serif", mono) for n, mono in found.items()]


def _classify(family: Family) -> Family:
    """Name-based correction for fonts GDI reports as plain sans (many Nerd/code fonts)."""
    if not family.mono and _MONO_HINTS.search(family.name):
        return Family(family.name, "monospace", True, family.source)
    return family


_CACHE: list[Family] | None = None
_LOCK = threading.Lock()


def installed(refresh: bool = False) -> list[Family]:
    """Every installed family, sorted case-insensitively (cached for the process)."""
    global _CACHE
    with _LOCK:
        if _CACHE is None or refresh:
            raw = _enumerate_windows() if sys.platform == "win32" else _enumerate_fc()
            seen = {f.name.lower(): _classify(f) for f in raw}
            _CACHE = sorted(seen.values(), key=lambda f: f.name.lower())
        return list(_CACHE)


def is_installed(name: str) -> bool:
    low = name.strip().strip('"').lower()
    return any(f.name.lower() == low for f in installed())


def folder_families(font_dir: str | Path | None) -> list[Family]:
    """Families a `css.font_dir` folder makes available (named like cssbuild does)."""
    if not font_dir:
        return []
    directory = Path(font_dir).expanduser()
    if not directory.is_dir():
        return []
    names: dict[str, Family] = {}
    for file in sorted(directory.iterdir()):
        if file.suffix.lower() not in FONT_EXT:
            continue
        family = re.sub(r"[-_](bold|italic|oblique|light|regular|medium|black|thin|"
                        r"semibold|extrabold|heavy|demibold)$", "", file.stem,
                        flags=re.I).replace("_", " ")
        names.setdefault(family.lower(), _classify(Family(family, source="folder")))
    return sorted(names.values(), key=lambda f: f.name.lower())


# ----------------------------------------------------------------------------- search
def _score(query_tokens: list[str], name: str) -> tuple | None:
    """Rank a name for a query, or None when it does not match every token."""
    low = name.lower()
    words = re.split(r"[\s\-_]+", low)
    position = 0
    for token in query_tokens:
        at = low.find(token)
        if at < 0:
            return None
        position += at
    first = query_tokens[0] if query_tokens else ""
    return (0 if low.startswith(first) else 1 if any(w.startswith(first) for w in words)
            else 2, position, len(low), low)


def search(query: str = "", *, families: list[Family] | None = None, kind: str | None = None,
           mono: bool | None = None, favourites_only: bool = False) -> list[Family]:
    """Filter and rank families.

    Every whitespace-separated token must appear in the name (so ``seg ui`` finds *Segoe UI*);
    names starting with the first token come before word-starts, before substring hits.
    """
    pool = installed() if families is None else families
    favourites = {n.lower() for n in favourite_names()} if favourites_only else None
    tokens = [t for t in re.split(r"\s+", query.lower().strip()) if t]
    ranked = []
    for fam in pool:
        if favourites is not None and fam.name.lower() not in favourites:
            continue
        if mono is not None and fam.mono != mono:
            continue
        if kind and fam.kind != kind:
            continue
        score = _score(tokens, fam.name) if tokens else (0, 0, 0, fam.name.lower())
        if score is not None:
            ranked.append((score, fam))
    ranked.sort(key=lambda item: item[0])
    return [fam for _score_, fam in ranked]


# -------------------------------------------------------------------------- favourites
def store_path() -> Path:
    env = os.environ.get("MDPRINT_FONTS")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) / "mdprint" if base else Path.home() / ".mdprint"
    return root / "fonts.json"


def _load() -> dict:
    try:
        data = json.loads(store_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(names: list[str]) -> None:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": 1, "favourites": names}, indent=2,
                              ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def favourite_names() -> list[str]:
    raw = _load().get("favourites", [])
    seen: dict[str, str] = {}
    for name in raw if isinstance(raw, list) else []:
        if isinstance(name, str) and name.strip():
            seen.setdefault(name.strip().lower(), name.strip())
    return sorted(seen.values(), key=str.lower)


def is_favourite(name: str) -> bool:
    return name.strip().lower() in {n.lower() for n in favourite_names()}


def add_favourite(name: str) -> bool:
    """True when it was added, False when it was already a favourite."""
    name = name.strip().strip('"')
    if not name or is_favourite(name):
        return False
    _save(favourite_names() + [name])
    return True


def remove_favourite(name: str) -> bool:
    low = name.strip().strip('"').lower()
    names = favourite_names()
    kept = [n for n in names if n.lower() != low]
    if len(kept) == len(names):
        return False
    _save(kept)
    return True


def toggle_favourite(name: str) -> bool:
    """Flip the star; returns the new state (True = now a favourite)."""
    if is_favourite(name):
        remove_favourite(name)
        return False
    add_favourite(name)
    return True


def favourite_families() -> list[Family]:
    """Favourites as Family rows; an uninstalled one is kept, flagged `missing`."""
    by_name = {f.name.lower(): f for f in installed()}
    rows = []
    for name in favourite_names():
        fam = by_name.get(name.lower())
        rows.append(fam if fam else Family(name, source="missing"))
    return rows


#: CSS generic families: not something to warn about, and not something to look up.
GENERIC_FAMILIES = ("serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
                    "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded", "inherit",
                    "initial", "unset", "default")


def missing_installed(stack: str, *, label: str) -> str | None:
    """A warning when *nothing* in this CSS stack can render, or None when it is fine.

    Only when no named face in the stack is installed: a stack is *supposed* to fall through
    ("Inter" → "Segoe UI" → sans-serif is a deliberate chain, not a fallback failure), and
    warning about a missing first face would fire on 15 of the 16 catalogue styles while their
    actual output is exactly what the style intended.  The interesting case is the one where
    no named face exists at all and the generic family decides.  (This rule is *different* from
    what this function used to do — it warned on the first face, which is why the warning the
    sign-off check was written for never fired: every style's first face is a download.)
    """
    faces = [part.strip().strip("\"'") for part in (stack or "").split(",") if part.strip()]
    named = [face for face in faces if face.lower() not in GENERIC_FAMILIES]
    if not named:
        return None                                   # no opinion on a generic-only stack
    known = {family.name.lower() for family in installed()}
    if any(face.lower() in known for face in named):
        return None
    return ("none of %s is installed — the %s will render in a generic family instead"
            % (", ".join(f"'{face}'" for face in named[:3]), label))


def stack_notes(stacks: dict[str, str] | None) -> list[str]:
    """Informational substitutions: the first face is missing, a later one will be used.

    Not a warning — the output is what the style intends — but worth one line on a build,
    because "I asked for Linux Libertine and got Times New Roman" is a fact about the print.
    """
    notes: list[str] = []
    if not stacks:
        return notes
    known = {family.name.lower() for family in installed()}
    for label, stack in stacks.items():
        faces = [part.strip().strip("\"'") for part in (stack or "").split(",") if part.strip()]
        named = [face for face in faces if face.lower() not in GENERIC_FAMILIES]
        if len(named) < 2 or named[0].lower() in known:
            continue
        used = next((face for face in named[1:] if face.lower() in known), "")
        if used:
            notes.append(f"{label}: '{named[0]}' is not installed, using '{used}'")
    return notes


def check_stacks(stacks: dict[str, str] | None) -> list[str]:
    """Warnings for a dict of ``label -> CSS stack`` (body text / code / …)."""
    if not stacks:
        return []
    return [w for w in (missing_installed(s, label=label)
                        for label, s in stacks.items()) if w]
