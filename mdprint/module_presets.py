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
    # --- expanded tables ------------------------------------------------
    'No-band tables': ('tables', {'table_banding': 'off', 'table_rules': 'all'}),
    'Airy cell padding': ('tables', {'cell_pad_mm': 1.2, 'table_scale': 1.05}),
    'Dense grid tables': ('tables', {'table_scale': 0.85, 'cell_pad_mm': 0.35, 'table_rules': 'all'}),
    'Above-captioned tables': ('tables', {'table_caption': 'above', 'table_repeat_headers': True}),
    'Below-captioned tables': ('tables', {'table_caption': 'below', 'table_repeat_headers': True}),
    'Half-width tables': ('tables', {'table_span': 'half', 'table_wrap': 'left'}),
    'Full-width tables': ('tables', {'table_span': 'full', 'table_layout': 'auto'}),
    'Fixed column widths': ('tables', {'table_layout': 'fixed', 'table_column_min_mm': 12.0, 'table_column_max_mm': 48.0}),
    'Unbroken table rows': ('tables', {'table_row_break': 'avoid', 'keep_tables_together': True}),
    'Tinted header tables': ('tables', {'head_bg': 'e8eef5', 'table_rules': 'rows'}),
    # --- expanded code --------------------------------------------------
    'Framed code blocks': ('code', {'code_border': 'full', 'code_bg': 'faf8f3', 'code_pad_mm': 0.8}),
    'Soft-bg code blocks': ('code', {'code_border': 'none', 'code_bg': 'f4f6f8', 'code_pad_mm': 0.9}),
    'Large code type': ('code', {'code_block_pt': 9.0, 'code_scale': 1.1}),
    'Small code type': ('code', {'code_block_pt': 6.5, 'code_scale': 0.85}),
    'Tango highlighting': ('code', {'highlight': True, 'highlight_theme': 'tango'}),
    'Monokai dark code': ('code', {'highlight': True, 'highlight_theme': 'monokai', 'code_bg': '272822', 'code_ink': 'f8f8f2'}),
    'GitHub dark code': ('code', {'highlight': True, 'highlight_theme': 'github-dark', 'code_bg': '0d1117', 'code_ink': 'e6edf3'}),
    'Two-space tabs': ('code', {'tab_size': 2, 'inline_code_scale': 0.95}),
    'Generous ASCII padding': ('code', {'code_ascii_art': 'preserve', 'code_pad_mm': 1.2, 'code_border': 'left'}),
    'Auto-fit code lines': ('code', {'code_autofit': True, 'code_wrap': False, 'code_min_pt': 4.0}),
    # --- expanded blocks and figures ------------------------------------
    'Pull-quote emphasis': ('blocks', {'quote_scale': 1.15, 'quote_pad_mm': 1.2, 'quote_bg': 'f6f2e8'}),
    'Boxed quotes': ('blocks', {'quote_scale': 1.0, 'quote_pad_mm': 0.7, 'quote_bg': 'f2f4f7'}),
    'Dash list markers': ('blocks', {'list_marker': 'dash', 'list_indent_mm': 2.4}),
    'Alphabet list markers': ('blocks', {'list_numbers': 'alpha', 'list_marker': 'dot'}),
    'Tight list rhythm': ('blocks', {'list_step_mm': 1.2, 'list_item_gap_mm': 0.1}),
    'Loose list rhythm': ('blocks', {'list_step_mm': 1.8, 'list_item_gap_mm': 0.45}),
    'Inline definitions': ('blocks', {'dl_style': 'inline'}),
    'Compact figures': ('blocks', {'image_scale': 0.8, 'figure_captions': True, 'keep_figures_together': True}),
    'Coloured list markers': ('blocks', {'marker_color': '7a1f1f', 'list_marker': 'disc'}),
    'Roomy paragraphs': ('blocks', {'para_gap_mm': 1.2, 'block_gap_mm': 0.6}),
    # --- expanded typography --------------------------------------------
    'Loose leading': ('type', {'leading': 1.35, 'justify': True}),
    'Tight leading': ('type', {'leading': 1.02}),
    'Light body weight': ('type', {'weight': 350, 'heading_weight': 600}),
    'Heavy body weight': ('type', {'weight': 600, 'heading_weight': 850}),
    'Warm ink palette': ('type', {'ink_color': '2b2118', 'muted_color': '74685a'}),
    'Deep green accent': ('type', {'accent_color': '1f5c45', 'heading_color': '1f5c45', 'link_color': '1f5c45'}),
    'Plum headings': ('type', {'heading_color': '5a2a4a', 'accent_color': '7a3b66'}),
    'Proportional figures': ('type', {'figure_spacing': 'proportional-nums', 'small_caps': True}),
    'Standard ligatures': ('type', {'discretionary_ligatures': 'discretionary-ligatures'}),
    'Quiet headings': ('type', {'heading_decoration': 'plain', 'heading_weight': 600, 'headings_scale': 1.1}),
    # --- expanded reading layout ----------------------------------------
    'Three columns': ('page', {'columns': 3, 'column_gap_mm': 5, 'balance_columns': True}),
    'Three columns, ruled': ('page', {'columns': 3, 'column_rule': 'hairline', 'column_gap_mm': 5}),
    'Two columns, ruled': ('page', {'columns': 2, 'column_rule': 'solid', 'column_gap_mm': 7}),
    'Generous binding margin': ('page', {'binding_mm': 8}),
    'Bleed 3 mm': ('page', {'bleed_mm': 3}),
    'Baseline grid 5 mm': ('page', {'baseline_grid_mm': 5, 'baseline_snap_headings': True, 'baseline_snap_floats': True}),
    'Keep headings with next': ('page', {'keep_headings_with_next': True, 'text_wrap': 'pretty'}),
    'Sidenote margin 42 mm': ('page', {'sidenote_width_mm': 42}),
}

__all__ = ['BUILTIN_MODULES']
