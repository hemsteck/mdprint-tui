# UI v7 selected workbench features

Implemented on top of UI v6:

1. **Layout block palette shelf** (`mdprint/qt_gui/block_shelf.py`)
   - View → Block palette shelf dock; templates: Callout box, Two-column compare, Gallery grid, Ledger table, Quote band.
   - Live QPainter thumbnails per card, searchable list with counts, click to insert and drag with `application/x-mdprint-block-template` mime onto Outline or Proof drop targets (`BlockTemplateDropFilter`).
   - `insert_block_template()` appends Markdown to the active source, appends the template CSS class rules to `job.css.extra_css` through `settings._edit` (deduplicated), records a `block` activity event and reports the target.
2. **Proof page thumbnail rail** (`mdprint/qt_gui/proof_page_rail.py`)
   - View → Proof page rail dock in the left sidebar; vertical filmstrip of proof pages with ink-coverage tint, page number, sheet/imposition tag and issue badge count.
   - Issue data from `preflight.items` (`face` → page, `level`, `text`); counts per warning type in row text.
   - Hover magnifies the page preview and caption; click/`jump_to_page()` opens the proof at that page; `filter_combo`/`filter_by()` filters pages by warning type; page count from proof result, plan or reader.
3. **“What changed” proof diff overlay** (`mdprint/qt_gui/proof_diff_overlay.py`)
   - View → Proof diff overlay dock; compares current proof reading signatures against `host.previous[source]`, with PDF low-res region diff when available and deterministic fallback regions.
   - Transparent `ProofDiffCanvas` over the proof preview: heatmap rects coloured by weight, blink timer, opacity, overlay toggle, and 0–100 side-by-side before/after split slider.
   - Previous/Next change navigation wraps changed pages, updates position label and jumps the proof viewer to the page; `analyze_signatures()` exposed for direct diff models.
4. **Reference image palette & typography studio** (`mdprint/qt_gui/reference_studio.py`)
   - View → Reference palette studio dock with image drop area and file chooser.
   - Extracts dominant colours, named theme tokens (bg, surface, ink, line, accent, warning, dark), WCAG contrast-safe pairings with AA/AAA levels and a suggested type scale (body/small/H3/H2/H1, ratio, headings scale, style hint).
   - Specimen preview card + swatches; **Apply theme tokens** updates UI Scale & Theme Studio tokens/accent; **Apply style tokens** updates body size, heading scale and heading colour through settings plus `--mdp-accent`/`--mdp-ink` job CSS variables and records a `reference` activity event.

Feature tests live in `tests/test_qt_access_suite.py` under `QtAccessibilityTest`.
