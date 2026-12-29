"""Built-in style module presets (Qt-free data).

Each entry maps a preset name to ``(scope, settings)``. ``scope`` is a key of
``preset_scope.STYLE_MODULES``; ``settings`` uses the content field names
(without the ``content.`` prefix) and must stay inside ``preset_scope.module_keys``.
``tests/test_module_presets.py`` checks every entry against the field table.
"""
from __future__ import annotations

BUILTIN_MODULES: dict[str, tuple[str, dict]] = {
    # --- tables -----------------------------------------------------------
    'Ruled tables': ('tables', {'table_rules': 'all', 'table_banding': 'shade'}),
    'Compact tables': ('tables', {'table_scale': 0.9, 'cell_pad_mm': 0.4}),
    'Open tables': ('tables', {'table_scale': 1.0, 'cell_pad_mm': 1.0}),
    'Row-rule tables': ('tables', {'table_rules': 'rows', 'table_banding': 'off'}),
    'Accent-banded tables': ('tables', {'table_rules': 'rows', 'table_banding': 'accent'}),
    'Repeating header tables': ('tables', {'table_repeat_headers': True, 'table_continuation_caption': True}),
    'Whole-page tables': ('tables', {'keep_tables_together': True}),
    'Auto-width tables': ('tables', {'table_layout': 'auto', 'table_width_from_dashes': True}),
    # --- code -------------------------------------------------------------
    'Wrapped code': ('code', {'code_wrap': True, 'code_line_numbers': False}),
    'Numbered code': ('code', {'code_line_numbers': True, 'code_caption': True}),
    'Compact code': ('code', {'code_scale': 0.9, 'code_pad_mm': 0.5}),
    'Left-rule code': ('code', {'code_border': 'left'}),
    'Highlighted code': ('code', {'highlight': True, 'highlight_theme': 'friendly'}),
    'ASCII-art safe code': ('code', {'code_ascii_art': 'preserve', 'code_wrap': False}),
    # --- blocks and figures ----------------------------------------------
    'Keep blocks together': ('blocks', {'keep_figures_together': True, 'keep_quotes_together': True, 'keep_lists_together': True}),
    'Airy paragraphs': ('blocks', {'para_gap_mm': 1.6, 'block_gap_mm': 0.8}),
    'Indented paragraphs': ('blocks', {'para_gap_mm': 0.0, 'first_line_indent_mm': 4.0}),
    'Roman lists': ('blocks', {'list_numbers': 'roman'}),
    'Square list markers': ('blocks', {'list_marker': 'square'}),
    'Figure captions': ('blocks', {'figure_captions': True}),
    'Drop-cap opening': ('blocks', {'drop_caps': True}),
    'Stronger widow control': ('blocks', {'widows': 4, 'orphans': 4}),
    # --- typography -------------------------------------------------------
    'Justified and hyphenated': ('type', {'justify': True, 'hyphenate': True}),
    'Uppercase headings': ('type', {'heading_transform': 'uppercase', 'heading_gap_mm': 0.6}),
    'Small-caps headings': ('type', {'heading_transform': 'small-caps'}),
    'Chapter dividers': ('type', {'chapter_breaks': True, 'chapter_dividers': True}),
    'Numbered sections': ('type', {'section_numbering': True}),
    'Tabular figures': ('type', {'figure_spacing': 'tabular-nums'}),
    'Accent blue': ('type', {'accent_color': '1f3a5f', 'heading_color': '1f3a5f'}),
    # --- reading layout ---------------------------------------------------
    'Two columns': ('page', {'columns': 2, 'column_gap_mm': 6, 'balance_columns': True}),
    'Single column, airy': ('page', {'columns': 1, 'spacing_preset': 'airy'}),
    'Tight spacing': ('page', {'spacing_preset': 'tight'}),
    'Balanced text wrap': ('page', {'text_wrap': 'balance'}),
    'Pretty text wrap': ('page', {'text_wrap': 'pretty', 'keep_headings_with_next': True}),
    'Baseline grid 4 mm': ('page', {'baseline_grid_mm': 4, 'baseline_snap_headings': True}),
}

__all__ = ['BUILTIN_MODULES']
