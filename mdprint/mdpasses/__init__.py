"""Markup passes behind a stable package facade."""
from .blocks import (
    _bibliography,
    _named_block_renderer,
    _named_classes,
    _reference_plugin,
    _sidenote_plugin,
    _tasks,
    _use_named_blocks,
    canonical_label,
    slugify,
)
from .common import _BREAK, NAMED_BLOCKS
from .quotes import _convert_line, _convert_prose, _primary_subtag, _quote_opens, smart_quote_body
from .tables import (
    _alpha,
    _caption_lines,
    _captions_of,
    _clean_footnote_labels,
    _drop_caps,
    _figures,
    _heading_ids_and_toc,
    _is_delimiter_row,
    _is_image_only,
    _roman,
    _split_row,
    _table_widths,
    _tables,
    split_caption_label,
)

__all__ = ['NAMED_BLOCKS', '_BREAK', 'slugify', '_tasks', '_bibliography', '_named_block_renderer', '_named_classes', 'canonical_label', '_reference_plugin', '_sidenote_plugin', '_use_named_blocks', '_split_row', '_is_delimiter_row', '_table_widths', 'split_caption_label', '_captions_of', '_is_image_only', '_caption_lines', '_tables', '_clean_footnote_labels', '_alpha', '_roman', '_figures', '_drop_caps', '_heading_ids_and_toc', '_primary_subtag', '_quote_opens', '_convert_prose', '_convert_line', 'smart_quote_body']
