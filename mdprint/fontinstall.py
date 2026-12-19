"""Suggest, download and install fonts proposed by AI style presets.

The portable app keeps downloaded fonts beside its other data
(``paths.config_dir()/fonts``) and also registers them for the current Windows user
so other applications can use them.  Installing system fonts is optional: the
``@font-face`` rules added to the job's inline CSS make the font available to the
browser renderer even when the system registration fails.
"""
from __future__ import annotations

import os
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import fonts, paths

ANDROID_UA = (
    "Mozilla/5.0 (Linux; U; Android 2.2; en-us; Nexus One Build/FRF91) "
    "AppleWebKit/533.1 (KHTML, like Gecko) Version/4.0 Mobile Safari/533.1"
)
GOOGLE_CSS = "https://fonts.googleapis.com/css?family={query}"
FONT_FIELDS = ("content.body_font", "content.heading_font", "content.mono_font",
               "content.code_block_font")
GENERIC = set(fonts.KINDS) | {
    "system-ui", "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded",
    "emoji", "math", "fangsong", "cursive", "fantasy", "monospace", "serif",
    "sans-serif", "inherit", "initial", "unset", "revert",
}
_FACE = re.compile(r"@font-face\s*\{(?P<body>[^}]+)\}", re.I)
_URL = re.compile(r"url\((?P<quote>['\"]?)(?P<url>https?://[^)'\"]+)(?P=quote)\)")
_STYLE = re.compile(r"font-style\s*:\s*([^;]+);", re.I)
_WEIGHT = re.compile(r"font-weight\s*:\s*([^;]+);", re.I)


def _safe_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-") or "font"


def primary_family(stack: str) -> str:
    """First family in a CSS font stack, unquoted; generic families return ''."""
    for part in re.split(r",(?=(?:[^\"']|[\"'][^\"']*[\"'])*$)", str(stack or "")):
        name = part.strip().strip("\"'").strip()
        if not name or name.startswith("var("):
            continue
        return "" if name.casefold() in GENERIC else name
    return ""


def _font_value_keys(settings: dict | None) -> list[str]:
    keys = []
    for key in sorted(settings or {}):
        name = key.casefold()
        if "font" not in name:
            continue
        if any(word in name for word in ("size", "weight", "feature", "axes", "optical",
                                         "ligature", "ratio", "spacing", "line", "heading_scale")):
            continue
        keys.append(key)
    return keys


def suggested_families(settings: dict | None, *, installed=None) -> list[str]:
    """Font families requested by style settings that are not installed yet."""
    check = installed if installed is not None else (lambda name: fonts.is_installed(name))
    found = []
    for key in _font_value_keys(settings):
        family = primary_family(str((settings or {}).get(key) or ""))
        if family and family not in found and not check(family):
            found.append(family)
    return found


def _open_bytes(url: str, **kwargs) -> bytes:
    request = urllib.request.Request(url, headers=kwargs.get("headers") or {})
    with urllib.request.urlopen(request, timeout=kwargs.get("timeout", 30)) as response:
        return response.read()


def _parse_faces(css: str) -> list[dict]:
    faces = []
    for match in _FACE.finditer(css or ""):
        body = match.group("body")
        url_match = _URL.search(body)
        if not url_match:
            continue
        style = (_STYLE.search(body).group(1).strip().strip("\"'")
                 if _STYLE.search(body) else "normal")
        weight = (_WEIGHT.search(body).group(1).strip().strip("\"'")
                  if _WEIGHT.search(body) else "400")
        faces.append({"url": url_match.group("url"), "style": style, "weight": weight,
                      "format": "truetype"})
    return faces


def fetch_font_family(family: str, destination: str | Path | None = None, *,
                      opener=None, timeout: int = 30) -> dict:
    """Download TTF faces for *family* from Google Fonts and return saved file details.

    ``opener`` is injectable for tests: it receives ``(url, headers=..., timeout=...)``
    and returns bytes.  Files are written into ``destination`` (default:
    ``paths.config_dir()/fonts/<slug>``) and never overwrite an unrelated family.
    """
    name = primary_family(family) or str(family or "").strip().strip("\"'")
    if not name or name.casefold() in GENERIC:
        raise ValueError("Choose a real font family to download.")
    fetch = opener or _open_bytes
    query = urllib.parse.quote_plus(name) + ":400,700"
    try:
        css_bytes = fetch(GOOGLE_CSS.format(query=query),
                          headers={"User-Agent": ANDROID_UA}, timeout=timeout)
    except (urllib.error.URLError, OSError) as error:
        raise RuntimeError(f"Could not reach Google Fonts: {error}") from error
    css = css_bytes.decode("utf-8", "replace") if isinstance(css_bytes, bytes) else str(css_bytes)
    faces = _parse_faces(css)
    if not faces:
        raise ValueError(f"Google Fonts has no downloadable TTF for “{name}”.")
    target = Path(destination).expanduser() if destination else (
        paths.config_dir() / "fonts" / _safe_name(name))
    target.mkdir(parents=True, exist_ok=True)
    files = []
    seen = set()
    for face in faces[:6]:
        weight = re.sub(r"[^0-9a-zA-Z]", "", face["weight"]) or "400"
        style = re.sub(r"[^a-z]", "", face["style"].casefold()) or "normal"
        filename = f"{_safe_name(name)}-{weight}-{style}.ttf"
        if filename in seen:
            continue
        seen.add(filename)
        try:
            data = fetch(face["url"], headers={"User-Agent": ANDROID_UA}, timeout=timeout)
        except (urllib.error.URLError, OSError) as error:
            raise RuntimeError(f"Could not download {name} ({filename}): {error}") from error
        if len(data) < 100 or data[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"ttcf", b"true"):
            raise ValueError(f"Google Fonts did not return a TTF file for {name}.")
        path = target / filename
        path.write_bytes(data)
        files.append({"path": str(path), "weight": str(face["weight"]),
                      "style": face["style"], "family": name})
    if not files:
        raise ValueError(f"No usable font files were downloaded for {name}.")
    return {"family": name, "directory": str(target), "files": files}


def _windows_fonts_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Microsoft" / "Windows" / "Fonts"


def _register_windows_font(target: Path, family: str, style: str, weight: str) -> None:
    import winreg

    label = family
    if str(weight) not in ("400", "normal"):
        label += f" {weight}"
    if style and style != "normal":
        label += f" {style.title()}"
    subtype = "OpenType" if target.suffix.casefold() == ".otf" else "TrueType"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          r"Software\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
        winreg.SetValueEx(key, f"{label} ({subtype})", 0, winreg.REG_SZ, str(target))


def install_system_fonts(files: list[dict], *, fonts_dir: str | Path | None = None,
                         register=None, broadcast: bool = True) -> list[str]:
    """Copy font files to the user's Windows Fonts folder and register them.

    Returns the installed paths.  On non-Windows systems the files stay in the
    portable folder and only their paths are returned (no system copy is attempted).
    """
    if os.name != "nt":
        return []
    target_dir = Path(fonts_dir).expanduser() if fonts_dir else _windows_fonts_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    installed = []
    for item in files:
        source = Path(item["path"])
        target = target_dir / source.name
        if source.resolve() != target.resolve():
            shutil.copy2(source, target)
        if register is not None:
            register(target, item.get("family", primary_family(item.get("family", ""))),
                     item.get("style", "normal"), item.get("weight", "400"))
        else:
            _register_windows_font(target, item.get("family", ""), item.get("style", "normal"),
                                   item.get("weight", "400"))
        installed.append(str(target))
    if installed:
        for path in installed:
            try:
                import ctypes
                ctypes.windll.gdi32.AddFontResourceW(path)
            except Exception:
                pass
        if broadcast:
            try:
                import ctypes
                from ctypes import wintypes
                ctypes.windll.user32.SendMessageTimeoutW(
                    wintypes.HWND(0xFFFF), 0x001D, 0, 0, 0x0002, 2000, None)
            except Exception:
                pass
        try:
            fonts.installed(refresh=True)
        except Exception:
            pass
    return installed


def font_face_css(family: str, files: list[dict]) -> str:
    """CSS @font-face rules that make downloaded fonts usable by the renderer."""
    lines = [f"/* mdprint installed font: {family} */"]
    for item in files:
        try:
            uri = Path(item["path"]).resolve().as_uri()
        except (OSError, ValueError):
            continue
        style = item.get("style", "normal")
        weight = item.get("weight", "400")
        fmt = "opentype" if item["path"].casefold().endswith((".otf", ".otc")) else "truetype"
        lines.append(
            f'@font-face {{ font-family: "{family}"; font-style: {style}; '
            f'font-weight: {weight}; src: url("{uri}") format("{fmt}"); }}')
    return "\n".join(lines) if len(lines) > 1 else ""


def add_font_faces(job, family: str, files: list[dict]) -> bool:
    """Append @font-face rules to the job's inline CSS; returns True when changed."""
    css = font_face_css(family, files)
    if not css:
        return False
    marker = f"/* mdprint installed font: {family} */"
    existing = job.css.extra_css or ""
    if marker in existing:
        return False
    job.css.extra_css = (existing.rstrip() + "\n" + css + "\n").lstrip("\n")
    return True


def install_family(family: str, job=None, *, destination=None, opener=None,
                   install_system: bool = True, fonts_dir=None, register=None,
                   broadcast: bool = False) -> dict:
    """Download *family*, optionally install system-wide and wire @font-face into *job*."""
    result = fetch_font_family(family, destination, opener=opener)
    if install_system:
        result["system_paths"] = install_system_fonts(
            result["files"], fonts_dir=fonts_dir, register=register, broadcast=broadcast)
    else:
        result["system_paths"] = []
    if job is not None:
        add_font_faces(job, result["family"], result["files"])
    return result
