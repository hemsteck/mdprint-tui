"""Imposition plan data models."""
from __future__ import annotations

from .common import FaceGrid, Geometry, cached_property, dataclass, field


@dataclass
class SheetPlan:
    index: int
    faces: list[FaceGrid]
    signature: int = 0

    def page_numbers(self) -> list[int]:
        return [p for face in self.faces for row in face for p in row if p]


@dataclass
class Plan:
    mode: str
    page_count: int
    padded: int
    per_sheet: int
    geom: Geometry
    sheets: list[SheetPlan] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    fold_lines: list[dict] = field(default_factory=list)
    cut_lines: list[dict] = field(default_factory=list)
    template_note: str = ""
    #: booklet creep: (sheet, face, row, col) -> mm the placed page moves toward the spine
    creep: dict = field(default_factory=dict)
    #: estimated spine thickness in mm (needs sheet.paper_thickness_mm)
    spine_mm: float = 0.0
    #: pages per signature when the booklet is split into several (0 = one signature)
    signature_pages: int = 0
    #: spine thickness of a single signature, in mm
    signature_spine_mm: float = 0.0
    signature_sizes: tuple[int, ...] = ()

    @property
    def sheet_count(self) -> int:
        return len(self.sheets)

    @property
    def blank_slots(self) -> int:
        total = sum(len(f) * len(f[0]) for s in self.sheets for f in s.faces)
        return total - sum(len(s.page_numbers()) for s in self.sheets)

    @cached_property
    def faces_by_page(self) -> dict[int, list[int]]:
        """One-based logical page to zero-based PDF faces."""
        mapping: dict[int, list[int]] = {}
        index = 0
        for sheet in self.sheets:
            for face in sheet.faces:
                for number in {number for row in face for number in row if number}:
                    mapping.setdefault(number, []).append(index)
                index += 1
        return mapping

    def as_dict(self) -> dict:
        return {
            "mode": self.mode, "page_count": self.page_count, "padded": self.padded,
            "per_sheet": self.per_sheet, "sheets": self.sheet_count,
            "faces_per_sheet": len(self.sheets[0].faces) if self.sheets else 0,
            "blank_slots": self.blank_slots, "notes": self.notes,
            "template_note": self.template_note,
        }
