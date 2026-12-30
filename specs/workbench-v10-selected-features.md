# Workbench v10 selected features

Complete implementations on top of Print quality v9:

1. **Live Layout Inspector / grid overlay (22)** — `mdprint/qt_gui/v10_overlays.py` `LayoutInspectorOverlay`: measures visible sidebar columns and proof regions with pixel widths, min/max constraints, gaps, dock names; selection, mouse drag and keyboard resize dispatch to `resizeDocks`; live drag readout and double-click reset; accessible names.
2. **Proof loupe & measure tool (31)** — `ProofLoupe`: floating magnifier over proof panes with zoom 1–6×, px/mm/pt rulers, RGB/hex colour picker, right/bottom gap measurements, pin/clear readout and cursor-following event filter.
3. **Storyboard workflow timeline (33)** — `v10_storyboard.py`: painted stage cards for Import→Style→Proof→Impose→Print with panel groups, drag reorder, `move_stage`, scrub slider/prev/next, optional focus mode showing only stage panels, per-job saved order/current stage.
4. **Dense-table continuation planner UI (122)** — `v10_panels.py` `DenseTablePlannerPanel`: rows-per-chunk and companion-prose template with placeholder formatting (`{marker} {table} {start} {end} {total} {caption}`), mixed-width band and rewritten chunk preview, apply to Markdown, undo/redo stacks and history list.
5. **Web clipper and source inbox (131)** — `v10_tools.py` + `SourceInboxPanel`: URL/HTML/Markdown/text/PDF clipping with title/date/description/front-matter provenance, HTML tables/code/headings/lists/images converted to Markdown, image localisation to `.assets` (including data URIs/remote via opener), inbox list/preview/import into job/delete.
6. **Worksheet, quiz and fold-card generator (133)** — `v10_tools.worksheet_markdown` + `WorksheetGeneratorPanel`: quiz, answer-grid, flashcards, fold-card grid, zine panel templates; question/options count, page breaks every N, answer key and separate answer-key edition file; preview and save.

Tests: `tests/test_workbench_v10.py`; screenshots: `out/final/v10-*.png`.
