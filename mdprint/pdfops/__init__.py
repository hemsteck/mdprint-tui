"""PDF post-processing facilities behind a stable package facade."""
from .common import LIGHT, REPRO_DATE, VERY_LIGHT
from .guides import _dashed_line, _solid_line, draw_cell_marks, draw_grid_guides
from .heads import (
    _head_geometry,
    _number_geometry,
    _prefixes,
    add_blank_first,
    add_watermark,
    apply_outline,
    chapters_by_page,
    format_running_head,
    metadata_from_frontmatter,
    native_outline_pages,
    resolve_outline_pages,
    stamp_page_numbers,
    stamp_running_heads,
)
from .inspect import (
    count_pages,
    fixed_dates,
    normalise_ids,
    normalize_to,
    open_pdf,
    page_sizes_mm,
    reproducible,
    size_matches,
    stamp_dates,
)
from .labels import (
    _boundary,
    _label_for,
    apply_page_labels,
    frontmatter_body_start,
    roman_numeral,
    stamp_page_labels,
)

__all__ = ['LIGHT', 'REPRO_DATE', 'VERY_LIGHT', 'reproducible', 'fixed_dates', 'stamp_dates', 'normalise_ids', 'open_pdf', 'count_pages', 'page_sizes_mm', 'size_matches', 'normalize_to', 'roman_numeral', 'frontmatter_body_start', '_boundary', '_label_for', 'apply_page_labels', 'stamp_page_labels', '_number_geometry', 'format_running_head', 'chapters_by_page', '_head_geometry', 'stamp_running_heads', 'stamp_page_numbers', 'metadata_from_frontmatter', 'native_outline_pages', 'resolve_outline_pages', '_prefixes', 'apply_outline', 'add_blank_first', 'add_watermark', '_dashed_line', '_solid_line', 'draw_grid_guides', 'draw_cell_marks']
