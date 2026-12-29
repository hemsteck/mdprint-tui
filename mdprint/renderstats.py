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
    span_widths: list[int] = field(default_factory=list)
    tasks: int = 0
    chars: int = 0
    words: int = 0
    dialect: str = 'commonmark'
    detected: str = 'commonmark'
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
    caption_numbers: int = 0
    references: int = 0
    references_found: int = 0
    reference_warnings: list[str] = field(default_factory=list)
    sidenotes: int = 0
    frontmatter_keys: list[str] = None
    frontmatter: dict = field(default_factory=dict)
    outline: list = field(default_factory=list)
    outline_ids: list[str] = field(default_factory=list)
    lang: str = 'en'

    def as_dict(self) -> dict:
        d = self.__dict__.copy()
        d['frontmatter_keys'] = list(self.frontmatter_keys or [])
        d['outline'] = [list(item) for item in self.outline]
        d['frontmatter'] = dict(self.frontmatter)
        d['span_widths'] = list(self.span_widths)
        return d
