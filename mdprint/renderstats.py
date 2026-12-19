"""`RenderStats`: the counters and warnings one render collects.

Split out of `mdrender.py` (which fills it) and `mdpasses.py` (which also fills
it), so the passes can import it without importing the module that imports them
— the circular-import trap the one-module version had.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RenderStats:
    code_blocks: int = 0
    wide_code_blocks: int = 0
    shrunk_code_blocks: int = 0
    headings: int = 0
    footnotes: int = 0
    images: int = 0
    tables: int = 0
    wide_tables: int = 0
    span_widths: list[int] = field(default_factory=list)   # text columns each table spans
    tasks: int = 0
    chars: int = 0
    words: int = 0
    # ---- markdown dialects (GitHub alerts, Obsidian callouts and syntax) --------------
    dialect: str = "commonmark"                     # what the job rendered as
    detected: str = "commonmark"                    # what the source looked like
    callouts: int = 0
    callout_kinds: dict = field(default_factory=dict)
    highlights: int = 0
    tags: int = 0
    wikilinks: int = 0
    emojis: int = 0
    geojson_maps: int = 0
    stl_models: int = 0
    wikilink_targets: list[str] = field(default_factory=list)
    embeds: int = 0
    pdf_embeds: int = 0
    comments: int = 0
    blockrefs: int = 0
    markdown_warnings: list[str] = field(default_factory=list)
    embed_warnings: list[str] = field(default_factory=list)
    embed_stamps: dict = field(default_factory=dict)
    # ---- caption numbers and the references to them -----------------------------------
    caption_numbers: int = 0                        # captions that carried a number
    references: int = 0                             # `@fig:x` / `@tbl:x` seen
    references_found: int = 0                       # labelled captions a reference could reach
    reference_warnings: list[str] = field(default_factory=list)
    #: `^^[…]` notes put in the margin
    sidenotes: int = 0
    frontmatter_keys: list[str] = None  # type: ignore[assignment]
    frontmatter: dict = field(default_factory=dict)
    outline: list = field(default_factory=list)     # [[level, title], …] for PDF bookmarks
    outline_ids: list[str] = field(default_factory=list)
    lang: str = "en"                                # BCP-47 tag of the rendered document

    def as_dict(self) -> dict:
        d = self.__dict__.copy()
        d["frontmatter_keys"] = list(self.frontmatter_keys or [])
        d["outline"] = [list(item) for item in self.outline]
        d["frontmatter"] = dict(self.frontmatter)
        d["span_widths"] = list(self.span_widths)
        return d
