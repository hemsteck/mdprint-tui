"""Build result data model."""
from __future__ import annotations

from .common import Path, dataclass, field, impose, preflight, source_map, table_preflight


@dataclass
class BuildResult:
    source: str
    mode: str
    style: str
    style_name: str
    print_pdf: str
    reader_pdf: str = ""
    instructions: str = ""
    instructions_path: str = ""
    css_path: str = ""
    html_path: str = ""
    job_path: str = ""
    engine: str = ""
    logical_pages: int = 0
    padded_pages: int = 0
    sheets: int = 0
    blank_slots: int = 0
    seconds: float = 0.0
    stats: dict = field(default_factory=dict)
    geometry: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    #: every image the Markdown referenced, resolved to a file on disk (for `--bundle`)
    assets: list[str] = field(default_factory=list)
    #: the durable originals that produced this PDF (a combined build: every chapter, in
    #: order; a plain build: the one input) — never the temporary merged file
    sources: list[str] = field(default_factory=list)
    dependency_stamps: tuple = field(default=(), repr=False)
    proof_key: str = field(default="", repr=False)
    plan: impose.Plan | None = field(default=None, repr=False)
    proof_report: preflight.Report | None = field(default=None, repr=False)
    content_findings: list[tuple[int | None, str]] = field(default_factory=list)
    font_notes: list[str] = field(default_factory=list, repr=False)
    table_hits: tuple[source_map.TableHit, ...] = field(default=(), repr=False)
    table_findings: tuple[table_preflight.TableFinding, ...] = field(default=(), repr=False)

    def as_dict(self) -> dict:
        return {key: value for key, value in vars(self).items()
                if key not in {"proof_key", "dependency_stamps", "plan", "proof_report", "font_notes", "table_hits", "table_findings"}}

    def summary(self) -> str:
        g = self.geometry
        bits = [f"{Path(self.print_pdf).name}"]
        if self.reader_pdf:
            bits.append(f"Reading pages: {Path(self.reader_pdf).name}")
        bits.append(f"{self.logical_pages} logical pages → {self.sheets} sheets "
                    f"({g.get('cols')}x{g.get('rows')} per printed side)")
        return " | ".join(bits)
