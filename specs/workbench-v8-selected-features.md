# Workbench v8 selected features

Implemented on top of UI v7:

1. **GitHub topic collections & richer search filters** (item 67)
   - `mdprint/github_import.py`: `normalise_topic`, `parse_search_query` (`topic:foo`, `#foo`), `build_search_query` (`stars:>=N`, `pushed:>=date`, `archived:`, `license:`, `language:`), `updated_cutoff`; search results include topics/language/license/updated/archived/forks.
   - GitHub dialog: topic filter field, removable topic chips, min stars/updated/archived/license/language filters, saved search collections (`github/search_collections`), search preview summary & selected repo metadata; CLI `--topic`, `--min-stars`, `--updated`, `--archived`, `--license`, `--language`.
2. **Per-file merge planning** (item 69)
   - `merge.merge_sources(..., page_breaks=None, front_matter_index=0)` and `merged_markdown`/`Document` honour `job._merge_page_breaks` and `job._merge_front_matter`; combined files still flow with no breaks by default.
   - `mdprint/qt_gui/merge_planner.py`: View → Merge planner dock with drag reorder, Move up/down, per-file “break before” checkboxes, front-matter source combo, visual `FlowMapWidget` (headings, estimated pages/page starts, flow/break joins, front star, missing files), Apply merge plan, reorder helper and activity record.
3. **Smarter GitHub import updates** (item 70)
   - `mdprint/github_update.py`: `find_existing_import`, `preview_repository_update` (git blob SHA comparison: added/changed/removed/unchanged, files to fetch, manual exclusions), `update_repository` (downloads only changed/new Markdown and changed/new referenced assets, updates `_github.json`, preserves manual exclusions, reports `updated`/`changes`).
   - GitHub dialog: incremental checkbox (default on), local existing-import detection, Preview updates button and changed-tree summary label; incremental fetch updates job inputs (`_update_job_inputs`) replacing old import-root inputs and emitting `job_changed` for rebuild.
4. **Visual style-module composer** (item 75)
   - `mdprint/qt_gui/module_composer.py`: Module composer dock with `ModuleGraphWidget` (scope columns, nested child nodes, dependency arrows, conflict highlighting), module add/remove/move/nest/unnest, conflict detection from overlapping preset fields, live rendered HTML sample using composed job CSS variables, Apply stack wiring through `ModulesPanel.set_modules`.
5. **AI block-layout assistant + multi-turn AI style copilot** (items 82 & 81)
   - `mdprint/qt_gui/ai_block_assistant.py`: `extract_blocks`, `suggest_block_layouts` (wide table, gallery grid, quote band, two-column compare, callout highlight, code focus, stacked fallback), thumbnails, guidance, one-click Apply (CSS + source snippet).
   - `mdprint/qt_gui/ai_copilot.py`: `propose_style_changes` validated via `ai_styles.apply_ai_settings`, multi-turn memory, explanations; AI style copilot dock with transcript, per-change Accept checkboxes/buttons, before/after previews, Apply accepted changes, Revert last applied.
6. **AI auto-layout variant generator** (item 89)
   - `mdprint/qt_gui/layout_variants.py`: `generate_layout_variants` (six recipes, prompt keyword ranking, candidate jobs), `estimate_metrics` (pages, sheets, ink coverage, columns, body pt), Layout variants dock with painted thumbnails, card list, metrics comparison table, sample preview, one-click apply selected variant.
7. **Verification**
   - `tests/test_workbench_v8.py` covers GitHub filters/dialog, merge planner core/GUI, incremental updates, module composer core/GUI, AI copilot & block assistant core/GUI, layout variants core/GUI.
   - Fresh screenshots under `out/final/v8-*.png`; startup probe and suites run before final push.
