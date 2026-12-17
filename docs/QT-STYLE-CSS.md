# Style and CSS in mdprint Qt

Qt is the desktop interface. **Dense** is mdprint’s built-in PDF renderer. It measures and places blocks in explicit columns, including tables that span two or three columns. New Qt jobs use Dense. Select **Output → PDF renderer → Vivliostyle**, **Chromium**, or **WeasyPrint** for the stylesheet-based rendering path. **Auto** chooses an available CSS renderer. [Qt defaults](../mdprint/qt_gui/app.py) · [Typesetting paths](../mdprint/typesetting.py)

## What Qt exposes today

Qt exposes **129 style settings and four related path settings** from the shared field table. Use **Show all settings** or search by name. Numeric settings pair their text entry with a slider where the field defines a range. Colour settings have a picker, and a style field's context menu can restore its default. **Style → CSS workspace** opens to searchable effective values and shows their source layers. Edit both override maps and inline CSS there, then inspect or save the assembled stylesheet. The style gallery renders the selected style with the current renderer and document, or uses sample text if no document is open. [Fields](../mdprint/fields.py) · [Qt form](../mdprint/qt_gui/settings.py) · [Setting explanation](../mdprint/setting_info.py)

| What you want to do | Current Qt control | Effect |
|---|---|---|
| Select a built-in or local style | **Style → Style**, plus **Output → Style folder** | CSS renderers load the style rules. Dense uses applicable catalogue defaults for geometry, such as column count, margins, and gap. Two distinct style selections produced identical Dense input when geometry was fixed. |
| Choose body, heading, or code fonts | Search **Font family**, **Heading font**, or **Monospace stack**. Use **Output → Font folder** for local TTF and OTF files. | CSS renderers receive the font choices and local font rules. Dense uses its own font families. |
| Edit CSS | Search **CSS overrides (text)** or **CSS file**. **Disable base CSS** and **Disable style CSS** control the layers. | The CSS path loads the base and selected style, adds generated print and settings rules, and appends the CSS file and inline CSS. Normal cascade rules determine the final result. Dense uses its own stylesheet. |
| Edit individual CSS variables | Open **Style → CSS workspace**, then choose **Content overrides** or **CSS overrides**. Scripts can use `--css-var NAME=VALUE`. | The CSS path emits the generated settings, then the content map followed by the CSS map. The effective table covers top-level `:root` declarations, including their `!important` priority. Conditional and selector-specific rules still need proof verification. |

Style presets own type, page margins, content columns, colours, running heads, numbering, watermarks, inline CSS, and variable values. The job owns the renderer and file paths for styles, fonts, extra CSS, and the Markdown vault. Imposition presets own stock, duplex, folding, and physical marks. [Preset ownership](../mdprint/preset_scope.py) · [Stylesheet assembly](../mdprint/cssbuild.py)

## Inventory by setting group

Keys in the table use the `content.` prefix unless a full key is shown. The CSS path is where the last column's controls are read. Rendering can still vary between Chromium and WeasyPrint for features such as line breaking, floats, and fragmentation. The exact labels and accepted values are in the [settings reference](SETTINGS.md).

| Settings group | Applied by Dense or shared across renderers | CSS path |
|---|---|---|
| **Style** | css.style_id supplies geometry defaults and the catalogue identity. | boxes. The chosen stylesheet supplies fonts, decoration, and visual defaults. |
| **Layout** | columns, column_gap_mm, margin_mm, margins_explicit, bleed_mm. Edge safety affects derived margins when explicit margins are empty. Dense has a fixed heading keep. | column_rule, balance_columns, sidenote_width_mm, binding_mm, text_wrap, spacing_preset, scale_all, keep_headings_with_next, keep_figures_together, keep_quotes_together, keep_lists_together, measure. |
| **Body text** | text_direction sets direction and column order. body_size_pt and leading set type and rhythm. Dense defaults to 7.5 pt and 1.14 when left empty. | weight, body_font, mono_font, font_features, letter_spacing, small_caps, justify, hyphenate. |
| **Headings** | headings_scale, chapter_breaks. Dense applies heading_gap_mm **after** headings even though Qt labels it **Space above**. | heading_font, heading_weight, heading_leading, heading_transform, heading_color, heading_decoration, heading_gap_below_mm, section_numbering. |
| **Paragraphs** | para_gap_mm sets separation after ordinary Dense blocks. | first_line_indent_mm, widows, orphans, block_gap_mm, drop_caps. |
| **Lists** | Ordered, unordered, and definition lists retain their structure with fixed Dense styles. | list_scale, list_indent_mm, list_step_mm, list_marker, marker_color, list_numbers, list_item_gap_mm, dl_style. |
| **Code** | code_scale, tab_size, code_caption. code_min_pt acts as a floor on Dense's code size. Dense always wraps long lines. | inline_code_scale, code_autofit, code_wrap, highlight, highlight_theme, code_line_numbers, code_highlight, code_font_ratio, code_bg, code_border, code_pad_mm, code_pad. Highlighting depends on Pygments and the fence language. |
| **Tables** | table_scale. wide_table_flow selects compact or prose-below in Dense and Vivliostyle. table_caption controls whether a caption appears. Dense places it above even when **below** is selected. Dense chooses spans by measured content and sets fixed padding, header shading, and rules. | table_banding, cell_pad_mm, cell_pad, head_bg, table_layout, keep_tables_together, table_spacing, table_rules, table_width_from_dashes, table_wrap, span_wide_tables, span_min_table_cols. Vivliostyle also applies table_page_floats to compact captioned tables spanning multiple columns. |
| **Quotes and figures** | figure_captions. Dense renders quotes and local images with its own styling. | quote_scale, image_scale, quote_pad_mm, quote_pad. |
| **Colour** | Dense uses a fixed palette. | accent_color, ink_color, muted_color, rule_color. |
| **Scaling** | Dense uses explicit sizes and its own defaults. | auto_scale, scale_mode, scale_override, scale_exponent, scale_spacing. |
| **Document** | caption_numbers, title_block, frontmatter_mode, toc, toc_title, toc_page_numbers, footnotes, markdown_flavor, markdown_comments, markdown_embeds, footnote_marker, doc_lang, smart_quotes. named_blocks and sidenotes affect the markup. footnote_numbers affects inline references. The shared PDF stage applies sheet.page_numbers, sheet.page_labels, sheet.running_head, sheet.running_head_position, sheet.running_head_rule, sheet.page_offset, and sheet.watermark. | sidenote_side, footnote_separator, footnote list numbering, the margin placement of sidenotes, and custom presentation of named blocks and the contents list. |
| **CSS and job paths** | css.style_dir chooses the catalogue. vault_dir is used by Markdown embed resolution. | css.font_dir, css.extra_css_file, css.extra_css, css.disable_base_css, css.disable_style_css, and the two variable maps css.variables and content.variables. |

I tested the generated renderer input. With geometry fixed, changes to font stacks, raw CSS, a variable override, balancing, highlighting, and the selected style left Dense input identical. Type-size changes affected it. The CSS path included the test declarations in its stylesheet. [Dense settings](../mdprint/dense_content.py) · [Block placement](../mdprint/dense.py) · [Geometry](../mdprint/geometry.py) · [Markdown processing](../mdprint/mdrender.py) · [PDF finishing](../mdprint/pipeline.py)

## Verified on a combined Vivliostyle packet

| Qt control | Effect checked in the PDF |
|---|---|
| **Column rule** | **None** leaves prose gutters clear. **Solid** adds strokes in those gutters. Table bands have their own layout. |
| **Table caption** | **Above** places the caption before the header. **Below** places it after the last row. |
| **Code caption** and **CSS workspace → CSS overrides** | The caption stays below the listing. Both an absolute code size and a CSS `calc()` expression change the printed code size. For expressions, block-width estimates use the generated size and Vivliostyle resolves the expression when it renders. |
| **Keep headings with next** | A heading near the foot of the page moves with its paragraph when enabled. The same heading can stay at the foot when disabled. |
| **Combine into one PDF** | The next source starts on a new reading page. Within a source, a table can share a row with the next section's heading and lead paragraph. The table comes first in the document structure. |

Hover a setting or open **Explain setting** to see renderer-specific behavior for the annotated font, CSS, layout, code, and table controls. The [combined-packet test](../tests/test_vivliostyle.py) checks PDF text placement, code size, and printed rule shapes.

## Roadmap for style and CSS

1. **Make every control tell the truth.** Use the field table to publish renderer capabilities to Qt. Show which controls apply, which apply partially, and which need a different renderer. Fix the heading-gap and caption-position mismatches. Derive the setting explanation from the active renderer, and include that renderer in the proof and PDF metadata.
2. **Bring the existing styles into fluid layout.** Resolve font files, family and weight, body and heading sizes, line height, spacing, and margins before measuring a block. Add table padding, rules, shading and alignment, then list rhythm, code styles, and colour. Use the same values for measurement and drawing. Add explicit page-balance and keep rules so style controls can shape where blocks land.
3. **Restore desktop style tools.** Add a style gallery using text from the current job, a font picker with installed and embedded faces, colour swatches, unit-aware controls, and a one-field reset to the preset value. Group the Style tab by typography, page, blocks, and document so users can browse as well as search.
4. **Verify custom CSS in the proof.** The workspace now includes an inline editor, variable grids, syntax and page-geometry diagnostics, and stylesheet export. Extend the proof checks to surface selector-specific overrides and text overflow caused by custom CSS. Keep arbitrary stylesheets in the CSS renderer and make the choice visible in the proof.
5. **Verify the same job from preview through export.** Render a fixture with headings, tables, code, footnotes, and figures. Verify each supported field changes the expected PDF font, placement, or drawing. Round-trip raw variables and inline CSS in a saved style recipe while preserving preset ownership. Confirm that the final proof and saved PDF use the same style, widths, and fonts.

See the [overall Qt roadmap](QT-ROADMAP.md).
