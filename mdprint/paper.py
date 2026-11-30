"""Paper formats and unit helpers. All lengths are millimetres unless stated."""
from __future__ import annotations

from dataclasses import dataclass

from .units import MM_PER_IN, PT_PER_MM, parse_mm  # noqa: F401  (re-exported for callers)


@dataclass(frozen=True)
class Paper:
    key: str
    name: str
    w_mm: float
    h_mm: float

    @property
    def landscape(self) -> tuple[float, float]:
        return (max(self.w_mm, self.h_mm), min(self.w_mm, self.h_mm))

    @property
    def portrait(self) -> tuple[float, float]:
        return (min(self.w_mm, self.h_mm), max(self.w_mm, self.h_mm))


_PAPERS = [
    Paper("A7", "DIN A7", 74.25, 105.0),
    Paper("A6", "DIN A6", 105.0, 148.5),
    Paper("A5", "DIN A5", 148.5, 210.0),
    Paper("A4", "DIN A4", 210.0, 297.0),
    Paper("A3", "DIN A3", 297.0, 420.0),
    Paper("A2", "DIN A2", 420.0, 594.0),
    Paper("B5", "DIN B5", 176.0, 250.0),
    Paper("A4L", "DIN A4 quer (landscape)", 297.0, 210.0),
    Paper("LETTER", "US Letter", 215.9, 279.4),
    Paper("LEGAL", "US Legal", 215.9, 355.6),
    Paper("TABLOID", "US Tabloid / Ledger", 279.4, 431.8),
]
PAPERS: dict[str, Paper] = {p.key: p for p in _PAPERS}
# Convenience aliases used by CLI/TUI input fields.
ALIASES = {
    "A4-Q": "A4L",
    "A4L": "A4L",
    "A4LANDSCAPE": "A4L",
    "A4-L": "A4L",
    "DINA4": "A4",
    "DINA5": "A5",
    "DINA6": "A6",
    "DINA7": "A7",
    "USLETTER": "LETTER",
    "US-LEGAL": "LEGAL",
}


def paper(name: str) -> Paper:
    key = str(name).strip().upper().replace(" ", "")
    key = ALIASES.get(key, key)
    if key not in PAPERS:
        raise ValueError(
            f"Unknown paper format {name!r}. Known: {', '.join(sorted(PAPERS))}"
        )
    return PAPERS[key]


def mm_to_pt(mm: float) -> float:
    return float(mm) * PT_PER_MM


def pt_to_mm(pt: float) -> float:
    return float(pt) / PT_PER_MM


#: ``parse_mm`` lives in ``mdprint.units`` (one unit table for the whole program) and is
#: re-exported above so existing ``from .paper import parse_mm`` callers keep working.


def grid_fit(page_w_mm: float, page_h_mm: float, sheet_w_mm: float, sheet_h_mm: float,
             gap_mm: float = 0.0, allow_rotate: bool = False) -> tuple[int, int, bool]:
    """Deprecated: the grid search lives in :func:`mdprint.geometry.split_grid`.

    Kept as a thin wrapper because a caller outside the package may still import it;
    it is not used by mdprint itself (``geometry._fit_grid``/``split_grid`` owns the
    grid choice and scores candidate cells against the ISO aspect).
    """
    def fit(pw, ph):
        cols = int((sheet_w_mm + gap_mm) // (pw + gap_mm))
        rows = int((sheet_h_mm + gap_mm) // (ph + gap_mm))
        return max(cols, 0), max(rows, 0)

    c0, r0 = fit(page_w_mm, page_h_mm)
    best = (c0, r0, False)
    if allow_rotate:
        c1, r1 = fit(page_h_mm, page_w_mm)
        if c1 * r1 > c0 * r0:
            best = (c1, r1, True)
    return best
