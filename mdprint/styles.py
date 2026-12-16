"""Style catalog: load the selectable stylesheets and their :root variables."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import paths

#: The selectable stylesheets.  ``paths.resource_dir`` resolves to the source tree when
#: run from a checkout and to the extracted bundle (``sys._MEIPASS``) under PyInstaller,
#: so the catalogue is found in both.
STYLE_DIR = paths.resource_dir("styles")
BASE_CSS = "00_base.css"
CATALOG = "catalog.json"

_COMMENTS = re.compile(r"/\*.*?\*/", re.S)
_ROOT_BLOCK = re.compile(r":root\s*\{([^{}]*)\}", re.I | re.S)
_VAR = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;]+?)\s*;")
_AT_PAGE = re.compile(r"@page\s*\{[^{}]*\}", re.I | re.S)


def strip_comments(css: str) -> str:
    return _COMMENTS.sub("", css or "")


def strip_at_page(css: str) -> str:
    """Remove @page blocks (the generator injects an exact literal @page rule)."""
    out = _AT_PAGE.sub("", css or "")
    # nested / malformed @page blocks: cut from '@page' to the matching brace
    while True:
        m = re.search(r"@page\b", out, re.I)
        if not m:
            return out
        depth, end = 0, None
        for i in range(m.end(), len(out)):
            if out[i] == "{":
                depth += 1
            elif out[i] == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        out = out[:m.start()] + (out[end:] if end else "")


def parse_root_vars(css: str) -> dict[str, str]:
    """Collect every custom property declared in a :root block (last wins)."""
    out: dict[str, str] = {}
    for block in _ROOT_BLOCK.finditer(strip_comments(css)):
        for m in _VAR.finditer(block.group(1)):
            out[m.group(1).strip()] = m.group(2).strip()
    return out


@dataclass(frozen=True)
class Style:
    id: str
    name: str
    file: str
    family: str = ""
    description: str = ""
    face: str = ""
    usage: str = ""
    density: int = 3
    tags: tuple[str, ...] = ()
    default_columns: int = 2
    ref: str = "A7"                    # paper the base sizes are tuned for
    path: Path | None = None
    text: str = ""
    variables: dict[str, str] = field(default_factory=dict)

    # ------------------------------------------------------------------ helpers
    def var(self, name: str, default: str | None = None) -> str | None:
        return self.variables.get(name, default)

    def base_pt(self, default: float = 5.0) -> float:
        v = self.var("--mdp-body-size", "")
        m = re.match(r"^\s*(-?[\d.]+)\s*(pt|mm|cm|in)?", v or "")
        if not m:
            return default
        val = float(m.group(1))
        unit = (m.group(2) or "pt").lower()
        return {"pt": val, "mm": val * 72 / 25.4, "cm": val * 72 / 2.54,
                "in": val * 72.0}[unit]

    def as_dict(self) -> dict:
        d = {
            "id": self.id, "name": self.name, "family": self.family, "file": self.file,
            "description": self.description, "face": self.face, "usage": self.usage,
            "density": self.density, "tags": list(self.tags),
            "default_columns": self.default_columns, "ref": self.ref,
            "base_pt": round(self.base_pt(), 3),
        }
        return d


def style_dir(path: str | Path | None = None) -> Path:
    return Path(path).expanduser() if path else STYLE_DIR


def base_css_text(path: str | Path | None = None) -> str:
    """Base stylesheet from `path` if it has one, else from the package."""
    if path:
        f = Path(path) / BASE_CSS
        if f.is_file():
            return f.read_text(encoding="utf-8")
    f = STYLE_DIR / BASE_CSS
    if not f.is_file():
        raise FileNotFoundError(f"base stylesheet missing: {f}")
    return f.read_text(encoding="utf-8")


def base_vars() -> dict[str, str]:
    """The current :root defaults declared in 00_base.css."""
    return _base_variables(base_css_text())


@lru_cache(maxsize=1)
def _base_variables(css: str) -> dict[str, str]:
    return parse_root_vars(css)


FALLBACK_STYLE_TEXT = """/* mdprint fallback style: used only when no style catalogue is present. */
:root {
  --mdp-body-font: "Segoe UI", "Arial", sans-serif;
  --mdp-body-size: 5pt;
  --mdp-body-weight: 500;
  --mdp-leading: 1.14;
  --mdp-column-gap: 1mm;
  --mdp-para-gap: 0.22mm;
  --mdp-block-gap: 0.3mm;
  --mdp-heading-gap-above: 0.34mm;
  --mdp-heading-gap-below: 0.18mm;
  --mdp-h1-scale: 1.3;
  --mdp-h2-scale: 1.12;
  --mdp-h3-scale: 1.04;
  --mdp-code-size: 3.5pt;
  --mdp-ink: #111111;
  --mdp-accent: #224466;
  --mdp-margin-ratio: 0.028;
}
"""


def _fallback_style(folder: Path) -> Style:
    return Style(id="00-base-plain", name="Base Plain (Fallback)",
                 file="(built-in)", family="Fallback",
                 description="Plain fallback style, active because no style catalogue "
                             "was found.",
                 face="Segoe UI", usage="all formats", density=3,
                 tags=("fallback",), default_columns=2, ref="A7", path=None,
                 text=FALLBACK_STYLE_TEXT,
                 variables=parse_root_vars(FALLBACK_STYLE_TEXT))


def load_styles(path: str | Path | None = None, *, refresh: bool = False) -> list[Style]:
    """Read catalog.json and every referenced CSS file (cached per directory).

    If catalog.json is missing, a catalog is synthesised from the *.css files in
    the directory so a user's own styles folder keeps working.
    """
    d = style_dir(path).resolve()
    cached = _CACHE.get(d)
    if not refresh and cached and cached[0] == _style_stamps(d, cached[1]):
        return cached[1]
    from .typesetting import file_stamp

    cat = d / CATALOG
    catalog_stamp = file_stamp(cat)
    if not cat.is_file():
        files = sorted(d.glob("*.css"))
        raw = [_synth_entry(f) for f in files
               if f.name.lower() != BASE_CSS.lower()]
        if not raw:
            styles = [_fallback_style(d)]
            _CACHE[d] = (catalog_stamp, *(file_stamp(file) for file in files)), styles
            return styles
    else:
        raw = json.loads(cat.read_text(encoding="utf-8"))
        files = [d / item["file"] for item in raw]
    before_reading = (catalog_stamp, *(file_stamp(file) for file in files))
    styles: list[Style] = []
    for item in raw:
        f = d / item["file"]
        if not f.is_file():
            raise FileNotFoundError(f"style file listed in catalog not found: {f}")
        text = f.read_text(encoding="utf-8")
        styles.append(Style(
            id=str(item.get("id", Path(item["file"]).stem)),
            name=item.get("name", item.get("id", "")),
            file=item["file"], family=item.get("family", ""),
            description=item.get("description", ""), face=item.get("face", ""),
            usage=item.get("usage", ""), density=int(item.get("density", 3)),
            tags=tuple(item.get("tags", ())),
            default_columns=int(item.get("default_columns", 2)),
            ref=item.get("ref", "A7"), path=f, text=text,
            variables=parse_root_vars(text),
        ))
    _CACHE[d] = before_reading, styles
    return styles


def _synth_entry(f: Path) -> dict:
    stem = f.stem
    m = re.match(r"^(\d+)[-_](.+)$", stem)
    ident = f"{m.group(1)}-{m.group(2)}" if m else stem
    name = (m.group(2) if m else stem).replace("-", " ").replace("_", " ").title()
    return {"id": ident, "name": name, "file": f.name, "family": "local",
            "description": "local style, not in the catalogue"}


def _style_stamps(folder: Path, styles: list[Style]) -> tuple:
    from .typesetting import file_stamp

    catalog = folder / CATALOG
    files = [catalog]
    if catalog.is_file():
        files.extend(style.path for style in styles if style.path)
    else:
        files.extend(sorted(folder.glob("*.css")))
    return tuple(file_stamp(path) for path in files)


_CACHE: dict[Path, tuple[tuple, list[Style]]] = {}

# When no style is requested, prefer these ids if the catalogue offers them.
DEFAULT_PREFERRED = ("09-swiss-minimal", "07-pocket-reader", "swiss-minimal",
                     "01-ieee-compact")


def get_style(style_id: str | None, path: str | Path | None = None,
              *, refresh: bool = False) -> Style:
    """Find a style by id, numeric prefix, file name or (partial) name.

    An empty ``style_id`` returns the preferred default style of the catalogue.
    """
    styles = load_styles(path, refresh=refresh)
    if not styles:
        raise ValueError("no styles available")
    if not style_id:
        for wanted in DEFAULT_PREFERRED:
            for s in styles:
                if s.id == wanted:
                    return s
        return styles[0]
    key = str(style_id).strip().lower()
    for s in styles:
        if key in (s.id.lower(), Path(s.file).stem.lower()):
            return s
    for s in styles:                      # numeric prefix, e.g. "9" → 09-swiss…
        if re.match(rf"^0*{re.escape(key)}\D", s.id.lower() + "-"):
            return s
    hits = [s for s in styles if key in s.name.lower() or key in s.id.lower()
            or key in s.family.lower() or key in " ".join(s.tags).lower()]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(f"style {style_id!r} is ambiguous: "
                         + ", ".join(s.id for s in hits))
    raise ValueError(f"unknown style {style_id!r}; available: "
                     + ", ".join(s.id for s in styles))


def style_table(path: str | Path | None = None) -> str:
    """Plain-text table of the catalog, used by the CLI and the GUI."""
    rows = [("id", "family", "name", "pt", "density", "use")]
    for s in load_styles(path):
        rows.append((s.id, s.family, s.name, f"{s.base_pt():.2f}",
                     str(s.density), s.usage))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip()
                     for r in rows)
