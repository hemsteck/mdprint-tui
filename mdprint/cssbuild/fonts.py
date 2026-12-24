"""@font-face generation for locally dropped-in font folders."""
from __future__ import annotations

import re
from pathlib import Path

from .values import FONT_EXT


def _face_rules(font_dir: str | Path | None) -> str:
    """@font-face rules for every font file in a folder (family = file stem)."""
    if not font_dir:
        return ""
    d = Path(font_dir).expanduser()
    if not d.is_dir():
        raise FileNotFoundError(f"font_dir does not exist: {d}")
    rules: list[str] = []
    for f in sorted(d.iterdir()):
        if f.suffix.lower() not in FONT_EXT:
            continue
        stem = f.stem
        weight, style = "normal", "normal"
        low = stem.lower()
        for name, w in (("black", 900), ("heavy", 900), ("extrabold", 800),
                        ("semibold", 600), ("demibold", 600), ("medium", 500),
                        ("light", 300), ("thin", 200), ("bold", 700)):
            if name in low:
                weight = str(w)
                break
        if "italic" in low or "oblique" in low:
            style = "italic"
        family = re.sub(r"[-_](bold|italic|oblique|light|regular|medium|black|thin|"
                        r"semibold|extrabold|heavy|demibold)$", "", stem,
                        flags=re.I).replace("_", " ")
        uri = f.as_uri()
        rules.append(f'@font-face{{font-family:"{family}";src:url("{uri}");'
                     f"font-weight:{weight};font-style:{style};font-display:block;}}")
    return "\n".join(rules)
