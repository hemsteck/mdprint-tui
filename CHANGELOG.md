# Changelog

All notable changes to mdprint. Version numbers follow `mdprint/__init__.py`.

## Unreleased

- **Codebase renewal Slice 4 — samples rewrite + `mdprint samples`**: six
  canonical Markdown samples rewritten to 13,959 B (budget 6 files / 20 KB);
  specimen rewritten to 1,647 B with all 8 groups; removed old booklet sample,
  JSON job, SVG asset and generated PDFs; new Qt-free `samples list/validate/
  build` command with `--json`, budget/registry validation and 6/6 PDF builds
  verified; 7 new tests.
- **Codebase renewal Slice 3 — `mdprint health` + `mdprint find`**: new
  Qt-free health report (renderer/weasyprint/vivliostyle, fonts, settings store,
  audit, cache budget, styles, optional `--job` validation; text/JSON, strict
  exit policy) and unified search across commands, settings, styles, presets and
  Markdown docs/examples (kind filter, limit, ranked exact/prefix matches,
  text/JSON). 8 new tests.
- **Codebase renewal Slice 2 — `mdprint tidy` + clutter sweep**: new safe
  `mdprint tidy` command (dry-run default, `--apply`, `--json`, `--root`,
  `--include-exports`) that recognises known generated workspace artefacts only
  and refuses protected/escaping paths; removed tracked `out-booklet` images,
  duplicate root icon and numbered generated fixtures; reclaimed ~2.91 GB of
  generated caches/proofs while preserving `.cache/renewal` evidence and all
  protected paths. 7 new tidy tests.
- **Codebase renewal Slice 1 — dead-code/module diet**: removed 11 unreferenced
  helpers, split 12 modules over the 600-line cap into 14 cohesive helpers
  behind facades/mixins, tightened `mdprint audit` cap to 600 lines and sped the
  audit scan 14.3 s → 1.8 s; CLI/settings/schema snapshots unchanged; full suite
  1,481 OK.
- **Complete reading order + doc index tool (goal slice 8 / criterion 8)**:
  `tools/build_complete_docs.py` deterministically builds
  `docs/MDPRINT-COMPLETE.md` — 32 hand-written project/root docs in curated
  reading order, nested clickable section TOC (282 unique anchors), source links
  and per-document summaries; excludes archives, third-party, examples/demo
  fixtures, packaging and generated output. README and the mdprint skill link to it.
- **Skills cleanup for the mdprint ecosystem (goal slice 7 / criterion 7)**:
  reviewed and updated `mdprint-print-pipeline` (SKILL.md + qt-workbench,
  qt-workspace, tables-and-layout, finishing-options, styling-workbench),
  `chatmd`, `pdf` (+ markdown-print reference), `dense-markdown-print` (removed
  duplicated intro + legacy handoff) and `printable-form-generation` (fixed dead
  skill reference, linked mdprint); backups kept under
  `HERMES_HOME/backups/skill-*-20261229-050200`; `check_skill.py`/`check_drift.py`
  validated the mdprint package.
- **CSS grouping, expanded defaults and StyleBot block editor (goal slice 9)**:
  CSS workbench variables now carry a **Group** column and style-group filter in
  addition to source filtering; every settings section in all sidebars and every
  CSS workbench variable group starts expanded. New Qt-free `mdprint/stylebot.py`
  validates grouped spacing/border/background/size/typography properties and
  writes marked `/* mdprint-stylebot: selector */` blocks into `job.css.extra_css`
  (replace/reset without touching other CSS). New `qt_gui/stylebot_panel.py` adds
  a **StyleBot** tab in the CSS workbench with 24 controls and a **Pick block in
  Live type** mode: hover outlines and clicks over the Live type PDF map to a
  stable selectors via the draft HTML, and Apply/Reset push undo history. Tests
  `tests/test_stylebot.py`; related style/sidebar/accessibility suites 78 OK;
  ruff/audit clean.
- **Sheet identification overlay (goal slice 5)**: new
  `sheet.sheet_identify` setting (`off` / `compact` / `verbose`, default
  **verbose** for new jobs), new Qt-free `mdprint/sheet_identity.py`, selectable
  overlay text in bottom sheet margin on imposed PDFs (render and 1-up copy paths,
  reproducible dates honoured) and matching SVG sheet-map preview. Golden PDFs and
  internal `mdprint check` control sheets explicitly set `off`. Tests
  `tests/test_sheet_identity.py` + `tests/test_check.py` 42 OK; SETTINGS
  regenerated; full-suite batches and commit still pending.
- **New bottom Vivliostyle panel + split bottom bar (goal slice 4)**:
  `qt_gui/vivliostyle_panel.py` adds `VivliostylePanel(QDockWidget)` beside the
  Styling workbench in the bottom dock area (`splitDockWidget(style_dock,
  vivliostyle_dock, Horizontal)`), with shared editing rows for the engine-only
  fields (`renderer`, `content.wide_table_flow`, `content.table_page_floats`,
  `content.column_rule`) plus actions for Block Layout, wide-table flow comparison,
  text-flow inspection and renderer/PDF-font support. Engine fields were removed
  from the Design/Layout sidebars while keeping shared search, focus routing,
  validation, pins and undo; table width/span controls stay in Tables with
  Vivliostyle renderer notes. View → Vivliostyle toggles the dock; workspace layouts
  and crash autosave persist `vivliostyle_visible`. Tests
  `tests/test_vivliostyle_panel.py` + sidebar/workspace/accessibility suites green;
  startup probe still shows one `mdprint` window; screenshot checked.
- **Measured auto table columns + refined table/span controls (goal slice 3)**:
  new Qt-free `mdprint/table_columns.py` solves content-proportional column widths
  from font metrics with per-column minimum/preferred bounds, balanced slack (extra
  width follows the preferred column shape, not a blind equal split), optional
  delimiter-row dash weights and emergency overflow handling. New settings
  `content.table_column_min_mm` (default 0 = longest word + padding) and
  `content.table_column_max_mm` (default 31.75 mm = 90 pt preferred cap).
  `Column sizing = auto` now emits measured `<colgroup>` percentages (with dash
  weights when **Widths from the delimiter row** is on); `Table.choose_widths` and
  Vivliostyle flow span changes use the same solver. Table/span precedence clarified
  and enforced: per-block options and explicit **Table width** override automatic
  grading, the span threshold only applies to auto grading, and a floated table
  (Wrap text around tables) always stays one column and wins over table width.
  Tests: `tests/test_table_columns.py` (bounds, balanced slack, dash weights,
  overflow, markup precedence and a Chromium printed-PDF header-extent check);
  related table/flow/settings/Vivliostyle suites **256 tests OK (11 skipped)**;
  `docs/SETTINGS.md` regenerated; `ruff`/`mdprint audit` clean.
- **Split options into Layout and Design right sidebars (goal slice 2)**: new
  `qt_gui/sidebar_panels.py` registry splits the old single settings accordion into
  **Layout** (Imposition + Output with the output preset bar) and **Design** (Type +
  Page + Blocks + Style + Document with the format preset bar) as independent native
  `QDockWidget`s in the right dock area. Shared editing state, undo/redo, pins,
  validation and job signals remain in `SettingsPanel`; both sidebars have
  synchronised search/Show-all controls, and `focus_field` opens/raises the owning
  dock and selects its tab. View menu toggles **Layout**, **Design**, Documents,
  Proof and Console. Workspace layouts and crash autosave now store/restore
  `design_visible` (backward compatible default `true`); compact/narrow responsive
  widths handle four horizontal docks; proof-focus hides both sidebars. The
  compatibility `settings.tabs` facade still exposes all seven tabs in order.
  Tests: `tests/test_sidebar_panels.py`; related Qt suites **106 tests OK (1
  skipped)**; `ruff`/`mdprint audit` clean; external startup probe one visible
  `mdprint` window (~3.5 s); screenshot confirms Layout and Design panels.
- **UI density and style cleanup (goal slice 1)**: the Qt workbench now defaults to
  **compact** density — 12 px base font, 18 px setting pins, 132 px label column,
  26 px setting rows, tighter frame/section spacing and an 18 px toolbar heading —
  with an optional **comfortable** density in **View → UI density** persisted as
  `ui_density` (13 px base, 22 px pins, 150 px labels, 30 px rows). Density metrics
  live in `qt_gui/density.py`, theme/palette and the small state-only stylesheet in
  `qt_gui/theme.py` (`mdprint.qt_gui.app.apply_theme` still exported). Removed the
  broad `QPushButton, QToolButton` padding rule and primary-button hover rule from
  the global stylesheet, and made `SettingRow.set_error` skip redundant
  `unpolish/polish` calls when the error state is unchanged. Tests:
  `tests/test_ui_density.py` (defaults, comfortable restore, row geometry,
  accessible names, reload/switch persistence); startup external probe remains one
  `mdprint` window (~3.6 s), settings builds 286 rows in ~1.1 s; existing Qt
  accessibility/workspace tests stay green (102 related + 53 `test_qt_gui`).
- **New active goal (docs-only, 2026-12-29): modular UI, measured tables, Vivliostyle
  bottom panel and sheet identification overlay.** Goal
  `docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md` and ordered plan
  `docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md`: Layout (Imposition + Output) and
  Design (Type + Page + Blocks + Style + Document) right sidebars; default compact
  UI density (~12 px base font, tighter rows/padding, smaller pins) with optional
  comfortable density and styling cleanup; measured content-proportional auto table
  columns with min/max bounds, balanced slack and dash weights; refined table
  handling/column-span controls; new bottom Vivliostyle flow/engine panel splitting
  the bottom dock bar; and an `off` / `compact` / `verbose` sheet identification
  overlay (default verbose) stamped onto imposed sheets and shown in preview.
- **Stable desktop startup**: fixed the startup window flashing. `SettingRow.__init__`
  called `pin.setVisible(True)` while the pin `QToolButton` was still parentless; each
  visible pin briefly became its own top-level window (one flash per setting row, ~70 in
  all) before the layout reparented it. The pin is now shown only after it has been added
  to the row layout. Startup also returns in ~3 s instead of ~12 s. Added a regression
  test in `tests/test_startup.py`; `setApplicationName` remains unchanged.
- **Workspace 4C + compact/dock/autosave (Telegram `4c only, nothing else`)**:
  - Named workspace quick restore: View → **Restore saved layout…**, `Ctrl+Shift+1…9`,
    and 1–9 digit keys inside **Manage workspace layouts…** (`quick_restore`).
  - **Compact layout** (`Ctrl+Shift+C`, View menu): narrow sidebars (Documents 155 px,
    Settings 245 px) and short sidebar button labels/icons for small screens.
  - **Drag-to-rearrange panels**: Documents, Proof, Settings and Console are native
    `QDockWidget`s; move, dock, float, tabify or close them freely, with View-menu
    visibility toggles for each panel.
  - **Auto-save workspace**: arrangement, dock/tab layout, preview tab and open documents
    are saved periodically and on close; a clean-close marker distinguishes normal
    restore from crash recovery of the last workspace.
  - Tests in `tests/test_workspace_features.py` cover compact mode, dock movement and
    tabification, visibility toggles, autosave round-trip/open-document/tab recovery and
    the clean-shutdown flag.
- **Measured wide-table tail retry (1A/Q1A/Q2A continuation)**: `source_map.peek_table_hits()` reads
  tracked cell boxes without rewriting the proof, and `flow.measure_table_tails()` groups hits by
  table and page to measure the actual last rendered fragment. In compact wide-table mode with a
  multi-page table, `build_file` re-plans companion prose once using the mapped tail height,
  verifies rows/content and keeps the retry only when it is denser (fewer pages, or equal pages
  with fewer findings); otherwise the initial proof is retained. Outcome is stored in
  `stats["flow_retry"]`. New `tests/test_flow_retry.py` covers tail measurement, measured companion
  override without prose loss, and a Vivliostyle runtime proof run.
- **AI scoped module presets**: `ai_styles.generate_module_preset()` /
  `generate_module_candidates()` create scoped tables, code, blocks, typography (`type`) or
  reading-layout (`page`) modules with only in-scope settings; out-of-scope AI keys are ignored
  with notes. Module proposals keep sparse `_preset_fields`, save through
  `presets.save_preset(..., module=...)`, compose into the module stack, and retain scope through
  refinement/history/restore. CLI `ai-style --module tables|code|blocks|type|page` generates and
  saves module presets; Qt AI dialogs/panel gain an **AI module scope** selector and save with the
  chosen module. Tests in `tests/test_ai_module_presets.py` cover scope filtering, prompt/apply,
  sparse module save/compose, history/refine scope, candidates and CLI/Qt module saving.
- **AI functionality improvements (styling/presets)**: added four built-in prompt presets
  (Care/social report handout, Data appendix, Newsletter/zine, Minimal memo); user-saved
  custom prompt presets in `ai-prompt-presets.json` (`MDPRINT_AI_PROMPTS` override) with CLI
  `ai-style --save-prompt NAME` / `--delete-prompt ID` and Qt "Save prompt…" buttons in both AI
  dialogs; `ai-style --base-job PATH` starts from a saved job; the generation prompt now lists
  current non-default style settings so refinements preserve the user's existing look.
  Tests in `tests/test_ai_improvements.py` cover custom presets, expanded built-ins, prompt
  context, CLI save/list/delete/base-job and Qt prompt saving.
- **GitHub batch import → build (one click)**: the import dialog gains a **"Fetch and
  build…"** button and a **Build style** picker — select several repositories, pick one
  style, and fetch + build all their Markdown as ONE combined PDF in a single step. The
  shared core `github_import.build_fetched_job()` builds a combined job (`combine=True`)
  to an output dir under a chosen style, exercised by both the CLI `--build` flow and the
  Qt dialog. Verified with a real combined build (2 chapters, one `*_gesamt_*` PDF, 2
  pages, outline `[Eins→1, Zwei→2]`). `run_fetch(build_after=...)` reports built PDFs on
  the dialog; results land in `dialog.build_results`. Tests: `tests/test_github_filters.py`.
- **New active goal: Vivliostyle production hardening.** Goal
  `docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md` + ordered plan
  `docs/VIVLIOSTYLE-PRODUCTION-PLAN.md` record the 13 identified gaps (native PDF
  bookmarks/outline + tagging; real last-fragment measurement with a bounded proof
  retry; gap-fix before/after measurement; plus the partial-gap closures — companion
  prose across pages, nested block sizing, merged cells, imposed-face jumps, code/table
  loss checks, margin sidenotes, ranking/baseline metrics, layout-trace candidates).
  Goal is linked from ROADMAP, PRIORITY-BACKLOG, MISSING-FEATURES and the phase-4
  analysis doc. Docs only.
- **Roadmap round verification**: clean-worktree `ruff` clean and `mdprint audit` exit 0;
  batch 1 **727 tests OK** (2 skipped); batch 2 ran **682 tests** with 13 skipped and one
  flaky `test_warmbrowser` failure under load (`starts 3 != 2`), passing standalone
  (**9 tests OK**). Portable one-folder (1,019 MB) and one-file (401 MB) rebuilt from
  `9a14d63`; minimal-PATH smoke (`D:/mdprint-smoke9`) GUI alive (124),
  auto/chromium/weasyprint/vivliostyle exit 0 with PDFs, version 1.33.0, diagnostics JSON
  works, and packaged CLI exposes `github --preview/--select` and preflight profiles.
- **Qt responsive layout, focus-order audit and workspace visibility (Q12A,C,D)**: the
  workbench minimum shrinks to 760x560 and `responsive_layout.apply_responsive` collapses the
  documents panel on narrow windows, returning the space to proof/settings, and restores it on
  widening only if the helper hid it (a user-hidden panel stays hidden). Accessibility check
  now lists the actual Qt keyboard tab order and flags visible interactive controls missing
  from the chain. Named workspace layouts also capture/restore documents/settings visibility.
  Tests cover narrow/wide transitions, focus order and workspace visibility round-trip.
- **Shared settled render (Q5B)**: new `pipeline.settled_render()`/`register_settled()` cache
  a full raw PDF keyed by the exact HTML/CSS/fonts/dimensions/resources. `count_logical_pages`
  now uses it, `render_first_page`/1:1 preview derives pages from a matching settled render
  without a second render, and `build_file` registers its first raw render for later reuse.
  Tests in `tests/test_settled_render.py` prove count + preview share one render and that
  column, CSS-variable and font changes invalidate the key.
- **Preflight profiles: stock, marks, bleed and content rules (Q11A)**: named profiles now
  carry policies for `stock.page-size` (empty/inconsistent page sizes), `marks.missing`,
  `bleed.minimum` (with `required_bleed_mm`; print-shop requires 3 mm) and `content.issue`
  (caller-supplied content findings), exposed in `ProfileResult.as_dict()` and shared by
  CLI `mdprint preflight --profile`, Qt Preflight and HTTP `/preflight`. The PDF reader
  measures bleed from media/trim boxes; content issues/marks can be supplied by callers.
  Tests cover stock/marks/bleed/content findings and a clean consistent-stock case.
- **Qt diagnostics report preview (Q17A)**: **View → Diagnostics report…** opens a dialog with
  toggles for path/term redaction, job summary/validation findings, cache summary and JSON
  output, editable extra redaction terms (default printer/calibration names), and a live
  preview of exactly what will be copied or saved. Buttons copy to clipboard or save a text/
  JSON report; nothing is sent automatically. Tests cover preview/toggles, clipboard, save,
  printer-term forwarding and redaction-off wiring.
- **Wide-table companion prose continuity (Q1A/Q2A)**: wide-table companion planning now
  measures a plain paragraph at a line boundary: the head fills the free columns beside the
  table/companion band and the remainder stays in the full-width flow, preserving every word
  once. Headings and their lead paragraphs still move as one group only when both fit; a
  too-tall group stays together in normal flow. Tests in `tests/test_flow_continuation.py`
  cover split/reconstruction, heading+lead grouping and a Vivliostyle last-fragment proof
  (rows retained, companion beside the final fragment, reading order verified).
- **GitHub preview snippet/word count**: CLI `mdprint github --preview` now fetches lightweight
  blob summaries (byte size, word count, first snippet) for filtered files; `--json` includes
  `previews`. The GitHub dialog shows a read-only selected-file snippet view with word count
  and caches previews per file before download; `--select` / checked rows still download only
  chosen files. Tests cover CLI preview human/JSON and Qt lazy preview/caching.
- **GitHub import preview + selective download + recent filters (Slice 1)**: `mdprint github --preview`
  lists the filtered repository files with KB size (and JSON `paths`/`sizes`) without downloading;
  `--select PATH[,PATH...]` downloads only those filtered files. `preview_blob()` summarises a
  single blob (bytes/word count/snippet) for dialogs. Qt `GitHubDialog` gains a **Recent filters**
  combo (last 8 used filters, one-click re-apply) and passes the ticked preview files as `only=`,
  so a fetch downloads just what was selected. Core `fetch_repository`/`fetch_repositories` take an
  `only` subset; cache identity still keys on the filter. Tests: `tests/test_github_filters.py`.
- **Combine page-break option**: new `combine_page_break` (Output, bool, default on) controls whether
  combined files start on a fresh logical page; disable it to let the files flow as one continuous
  scroll. CLI flag `--combine-no-page-break`; merge honours it in `merge_sources(page_break=...)`.
  Token count 285→286. Tests: `tests/test_combine.py`.
- **Wide-table companion breakpoints (1A/2B slice)**: `adjacent_flow` now stops companion
  prose at a hard break — a ```pagebreak fence (`div.mdp-break`), an `h1.mdp-chapter-divider`
  chapter begin, or an `<hr>` — so text that belongs to a later page is never pulled into the
  free columns beside a continued wide table. Prose on the same page before such a break still
  fills the free columns. Tests in `tests/test_flow_continuation.py` (incl. a Vivliostyle
  fixture). Token count unchanged.
- **Workspace/package verification**: `ruff` clean, `mdprint audit` exit 0; Qt GUI,
  accessibility and workspace-layout suites **63 OK (1 skipped)**;
  **714 OK (1 skipped)**; portable one-folder (1,019 MB) and one-file (401 MB) rebuilt from
  `b510fe3`; minimal-PATH smoke (`D:/mdprint-smoke8`) GUI alive (124), auto/chromium/
  weasyprint/vivliostyle exit 0 with PDFs, version 1.33.0, `printlog --note N TEXT` and
  `watch --settle` present in the packaged CLI.
- **Named workspace layouts (7.6)**: Qt **View → Save workspace layout…** captures window
  geometry, panel splitter sizes/state and the active proof tab under a named layout;
  **Manage workspace layouts…** lists, restores, saves and deletes layouts. Core
  `mdprint/workspace_layouts.py` validates names and stores portable base64 JSON in QSettings;
  `mdprint/qt_gui/workspace_layouts.py` applies geometry/panel/tab state. Tests in
  `tests/test_workspace_layouts.py` cover name validation, corrupt entries, save/restore/delete
  and dialog workflows.
- **Watch/notes verification**: clean-worktree `ruff` clean, `mdprint audit` exit 0; batch 1
  **714 tests OK** (1 skipped); batch 2 ran 670 tests with 13 skipped and one flaky
  `test_warmbrowser` failure under concurrent load (`test_stop_releases_the_browser`: 3 != 2;
  the same module passed standalone earlier). Focused watch/proof-note/history/printlog/
  inventory/diagnostics/golden tests passed. Portable one-folder (1,019 MB) and one-file
  (401 MB) rebuilt from the latest slice; minimal-PATH smoke outside the repo passed: GUI
  alive (124), auto/chromium/weasyprint/vivliostyle exit 0 with PDFs, packaged `watch --help`
  shows `--settle`, and `printlog --help` shows `--note N TEXT`.
- **Proof history notes and job reopening (2.8)**: `printlog` now stores per-entry proof notes
  in a sidecar `printlog-notes.json` (`notes`, `set_note`, `record_note`, `read_with_notes`,
  stable `record_key`), attaches notes in `describe`, and CLI `mdprint printlog --note N TEXT`
  adds/clears them (repeatable; JSON reports `notes_path` and `note`). Qt **Build & print
  history** gains a Note column, **Add / edit note…** and **Open job JSON** buttons; linked
  missing job files are reported. Tests in `tests/test_proof_notes.py` cover sidecar
  round-trip/clearing, malformed sidecar tolerance, CLI human/JSON/error paths and the Qt
  note/job workflow.
- **Dependency-aware `mdprint watch` (5.5)**: new Qt-free `mdprint/watch.py` discovers
  Markdown chapters, referenced local assets/HTML refs/Obsidian embeds, recursively followed
  local CSS `@import` targets, style/font/vault folders and the loaded job file; missing
  dependencies stay in the snapshot so newly appearing files trigger a rebuild. Generated
  output under `--out`, bundles and saved-job outputs are ignored. The loop coalesces editor
  saves (`--settle`, default 0.2 s) and logs the exact trigger labels (`--- build N — time —
  doc.md (input) changed ---`). Qt proof freshness (`desktop_state.dependencies`) now includes
  local Markdown assets, recursive local CSS imports and the vault folder. Tests in
  `tests/test_watch_dependencies.py` cover assets/embeds/links, missing-file appearance,
  recursive CSS imports, output ignoring, change explanations and the CLI rebuild loop.
- **GitHub filter verification**: ruff clean, audit exit 0, full offscreen suite
  **1,372 tests OK** (14 skipped; 705 + 667 batches); portable one-folder/one-file rebuilt
  and smoke-tested under minimal PATH (GUI alive, auto/chromium/weasyprint/vivliostyle
  exit 0 with PDFs), including packaged `mdprint github --help` filter flags.
- **GitHub import Markdown search filters**: added core `GitHubFilter`/`filter_paths`
  with path/filename substring and glob include terms, subdirectory + non-recursive scope,
  Markdown-only/extra-text toggle, safe default excludes plus editable comma patterns,
  min/max KB size when GitHub reports sizes, path/name/size sorting, total/matched/
  markdown counts, filter-aware cache metadata and default-cache filter suffix
  (`-f<digest>`). `fetch_repository`/`fetch_repositories`/`select_markdown` accept the
  filters while preserving readme/all/subdir behaviour and existing cache hits.
  CLI `mdprint github` adds `--filter`, `--exclude`, `--no-recursive`, `--include-text`,
  `--max-size-kb`, `--min-size-kb`, `--sort` and prints filter counts/JSON fields.
  GitHub dialog adds filter/exclude/size/sort/subfolder fields, recursive and
  Markdown-only toggles, **Preview files** with live filtered counts and
  **Select all filtered**, persisted last filter and named filter presets in QSettings.
  Tests in `tests/test_github_filters.py` cover matching, counts, cache isolation,
  CLI JSON/human/error paths and Qt preview/presets/persistence.
- **Final verification (settings/presets sweep)**: architecture guard updated for
  `presets/`; full offscreen suite **1,361 tests OK** (14 skipped; 694 + 667 batches);
  portable one-folder/one-file rebuilt and smoke-tested under minimal PATH: GUI alive,
  auto/chromium/weasyprint/vivliostyle all exit 0 with PDF output.
- **Sweep B (presets package facade)**: `mdprint/presets.py` became the
  `mdprint/presets/` package (`__init__.py` facade preserving every public name and
  monkeypatch surface, plus `text.py` label formatters `columns_text`/`kind_text`);
  added `tests/test_presets_split.py`. No behaviour change.
- **Sweep B (settings history onto JobDocument)**: `SettingsPanel` undo/redo now
  pushes and traverses the single `JobDocument` history (job + applied/locks extra
  state) instead of private stacks, keeping the existing `can_undo`/`undo`/`redo`
  facade and lock/apply behaviour; settings/style-dock/group-preset tests 94 OK.
- **Final verification after Sweep B**: full offscreen suite **1,359 tests OK**
  (14 skipped; 694 + 665 batches; the second batch passed on rerun after the known
  intermittent warmbrowser 180 s timeout); ruff clean, audit exit 0; portable
  one-folder/one-file rebuilt after the Specimens tab and smoke-tested under minimal
  PATH: GUI alive, auto/chromium/weasyprint/vivliostyle all exit 0 with PDFs.
- **Sweep B (gallery tabs)**: `StyleGallery` now hosts **Styles** and **Specimens**
  tabs; switching to Specimens binds the selected style/job to `SpecimenGallery`
  and paints the eight cached mini cards. Test added in `tests/test_specimen.py`.
- **Verification / packaging**: ruff, audit and full offscreen suite green
  (1,346 tests in two batches); rebuilt one-folder `dist/mdprint-portable/` and
  one-file `dist/mdprint.exe` with the vivliostyle bundle; smoke-tested a copy at
  `D:/mdprint-smoke` under minimal PATH: GUI alive (timeout 124), auto/chromium/
  weasyprint/vivliostyle builds exit 0 with PDF output, one-file auto build exit 0.
- **Modularisation Sweep B (window composition)**: extracted `_layout`, `_menu`,
  shortcut/accessibility dialogs, sheet/reading navigation, table-source opening and
  find-in-PDF into `qt_gui/window_chrome.py` and bound them onto `MainWindow`;
  `window.py` shrank from 650 to 455 lines (under the 500-line composition target).
  Accessibility/offscreen tests remain green.
- **Modularisation Sweep B (InspectorController)**: added
  `qt_gui/controllers/inspector.py` (`InspectorController`: element selection,
  selector copy, Explain CSS/Edit sizing requests, override set and one-undo remove via
  StyleController + JobDocument transactions, PreviewController scheduling and
  NotificationCentre feedback); wired into `AppController`; tests in
  `tests/test_inspector_controller.py`.
- **Modularisation Sweep A (pipeline)**: split `mdprint/pipeline.py` (852 lines)
  into the `mdprint/pipeline/` package — `common.py`, `models.py` (`BuildResult`),
  `stages.py`, `cache.py`, `report.py` — with `__init__.py` facade preserving the
  public build API and compatibility re-exports (`settings_delta`, `merged_markdown`,
  helper functions); added `tests/test_pipeline_split.py`. No behaviour change.
- **Modularisation Sweep A (impose)**: split `mdprint/impose.py` (770 lines) into
  the `mdprint/impose/` package — `common.py`, `models.py`, `planning.py`,
  `rendering.py`, `verification.py` — with `__init__.py` re-exporting Plan,
  SheetPlan and the planning/rendering/verification API; added
  `tests/test_impose_split.py` facade/import smoke tests. No behaviour change.
- **Modularisation Sweep A (mdpasses)**: split `mdprint/mdpasses.py` (811 lines)
  into the `mdprint/mdpasses/` package — `common.py`, `blocks.py`, `tables.py`,
  `quotes.py` — with `__init__.py` re-exporting the pass API and shared vocabulary;
  added `tests/test_mdpasses_split.py` facade/import smoke tests. No behaviour change.
- **Modularisation Sweep A (pdfops)**: split `mdprint/pdfops.py` (738 lines) into
  the `mdprint/pdfops/` package — `common.py`, `inspect.py`, `labels.py`, `heads.py`,
  `guides.py` — with `__init__.py` re-exporting the full 32-name public API; added
  `tests/test_pdfops_split.py` import/facade smoke tests. No behaviour change.
- **Idea 6 — specimen gallery**: added canonical `mdprint/styles/specimen.md`
  (h1–h4, paragraph, lists/tasks, quotation/callout, 3-col table, code, figure, footnote)
  and Qt-free `mdprint/specimen.py` (eight fixture slices, filenames/groups, per-group
  cache keys keyed by style text + only that group's settings, override badges, serde).
  New `qt_gui/specimen_gallery.py`: active large card + eight mini cards, cache-first
  painting, table-padding change dirties only the Tables card, TaskService render
  requests and PreviewController stale-render rejection. CLI `mdprint gallery
  --specimen --json` via `cli_gallery.py`; tests in `tests/test_specimen.py` include
  first-paint cache, table-only invalidation, stale rejection and a real pipeline PDF.
- **Idea 5 — live external CSS + source-mapped diagnostics**: added Qt-free
  `mdprint/css_sourcemap.py` (assembled-CSS `SourceMap` with layer/file line mapping,
  optional `/* source: file:line */` comments, external status/read with plain
  missing-file messages, line/column parse errors); `css_inspection` exposes
  `stylesheet_source_map()` and `external_line_badge()`. New
  `qt_gui/external_css.py`: `ExternalCssWatcher` (QFileSystemWatcher + 250 ms debounce,
  TaskService reads with stale-generation rejection, NotificationCentre errors) and
  `ExternalCssBar` status strip (basename/mtime/bytes/watching, Auto-reload, Rebuild
  draft preview, Reload, Open file). Tests in `tests/test_css_sourcemap.py`.
- **Idea 4 — block-pattern library (schema v3)**: added `mdprint/styles/patterns/`
  (`patterns.json` plus `tinted-callout.css`, `ruled-pull-quote.css`,
  `stat-strip.css`) with one typed option each. New Qt-free
  `cssbuild/patterns.py` loads/validates the manifest (scoped selectors, print units,
  no geometry properties, no at-rules), resolves `job.content.patterns` options into
  a `Patterns` fragment after the selected style and before generated job overrides,
  and emits `:root` `--mdp-pat-*` variables. `mdrender` adds
  `mdp-pattern-<id>` classes to `<main>` only while enabled. Job schema bumped to
  **v3** (`content.patterns` mapping) with v2→v3 migration reporting and backup.
  Added `qt_gui/stack_editor.py` and view-only `qt_gui/patterns_panel.py`
  (ordered checkable cards, typed option combos, sample preview). Tests in
  `tests/test_patterns.py` include PDF raster proof and disable-restores-style.
- **Foundation rails — JobDocument, controllers, TaskService and notifications**:
  added Qt-free `mdprint/document.py` (`JobDocument`: working job + saved baseline,
  dirty state, 64-entry undo/redo snapshots, transactions, listener hooks,
  `set_value`/`apply_patch`/`replace`/`adopt`, clone/diff/merge wrappers).
  `SettingsPanel` now owns a `JobDocument` for state capture/signatures behind its
  compatible history API. Added `qt_gui/tasks.py` (`TaskService`: cancellation tokens,
  progress, bounded workers, stale-result rejection on superseded keys),
  `qt_gui/notifications.py` (`NotificationCentre` with severity/source/actions and
  history), and `qt_gui/controllers/` (`AppController`, `StyleController`,
  `PreviewController`) with style edits, doctor fixes, group presets and
  generation-based preview scheduling. Tests in `tests/test_document_foundation.py`;
  architecture/settings/accessibility focused tests 95 OK.
- **Idea 3 — variable-group presets (varsets)**: added `preset_scope.VARIABLE_GROUPS`
  and `group_keys()` for five groups (Ink & paper, Type, Rhythm, Tables, Code) using
  the semantic role registry; group presets are CSS presets (`kind="css"`) with a
  sparse `css.variables` map (`project(job, "css", group=…)`, `save_preset(...,
  group=…)`, `style_group` metadata in store/export/import). Applying merges per
  variable, never replaces the whole override map, and preserves explicit job
  settings and locked keys (`compose` group branch, trace changes with pinned flags).
  Added **Group presets** controls to the CSS workbench (group scope, saved preset
  picker, Apply group, Save group…) and group chips in Effective variables (emits
  `group_preset_requested`). Tests in `tests/test_group_presets.py` plus Qt
  save/apply/undo in `tests/test_style_dock.py`; one undo restores every changed key.
- **Idea 2 — Inspector 2.0 (role attributes, role-preferring selector and Inspector dock)**:
  added Qt-free `mdprint/proof_inspection.py` (`data-mdp-role` mapping/annotation,
  PDF element role/details, effective token rows). `block_layout.py` now attaches
  `data-mdp-role` beside `data-mdp-block` on blocks (`Block.role`), and
  `mdrender.build_html` annotates paragraphs, headings, lists, quotes, callouts,
  code, tables, cells, figures and images with `data-mdp-role` (existing HTML tests
  updated for the intentional markup change; attributes never appear in PDF text).
  `proof_selector` prefers `tag[data-mdp-role][data-mdp-block]`, then block key,
  then the existing positional fallback (existing table-cell selectors unchanged).
  Added `qt_gui/inspector_dock.py` (`InspectorDock`) with Element, Tokens in effect
  and Rules cards, typed override rows, Copy selector, Edit sizing and Explain CSS
  signals; `FlowPreview` hosts it on the right in Inspect element and `proof_work.py`
  resolves selector/block key/rules lazily from the draft HTML, applying overrides
  through the existing style-field history path (undoable). Quartet of new tests in
  `tests/test_inspector.py` plus updated markup expectations; targeted suites green
  (107 tests, 1 skipped; 84 inspector/render/dialect/style-workflow tests).
- **Idea 7 — CSS style doctor (core, CLI and Qt diagnostics)**: added Qt-free
  `mdprint/cssdoctor/` (`report.py`, `rules.py`, `fixes.py`) behind the stable
  `mdprint/css_doctor.py` facade with seven stable finding codes (`var.unknown`,
  `var.unused`, `declaration.shadowed`, `duplicate.variable`, `contrast.low`,
  `unit.missing`, `selector.empty`), layer/line/column/group metadata and
  serialisable `set`/`remove` fix actions. Fixes are dry-run checked against a
  proof digest before being offered (no-op fixes dropped; original job never
  mutated). Added `mdprint/cli_style.py` with `mdprint css doctor [--json] [--job]
  [--style] [--html]` and `docs/CSS-DOCTOR.md`. Added `qt_gui/css_diagnostics.py`
  (`CssDiagnosticsPanel`) as a CSS workspace **Diagnostics** tab with severity and
  group filters, read-only findings table, Re-check and Apply fix (updates dialog
  draft grids; cancel still discards). `VariableGrid.set_values` supports fix
  application. Tests in `tests/test_css_doctor.py` (fixture per code, fix safety,
  CLI JSON/human/error, Qt panel and workspace fix) — 16 tests OK.
- **Idea 1 — semantic role layer and grouped `:root` emission**: added the Qt-free
  `mdprint/style_registry/` package (`groups.py` with eight semantic groups,
  `roles.py` with all 138 variable-owning roles and 148 variable aliases, no key or
  job-JSON changes). `tokens.Field` now exposes `style_group`, `style_group_label`,
  `style_role` and `role_aliases`; `TokenRegistry` adds grouped/role queries and
  docs rows gain `group`/`group_label`/`role`. Grouped `:root` blocks now emit one
  comment per semantic group in group order (custom properties collected under
  "Custom overrides"), so the assembled stylesheet reads and diffs cleanly without
  changing declarations or values. `settings_schema` exposes
  `x-mdprint-style-group`/`x-mdprint-role` and includes them in the registry hash;
  `docs/SETTINGS.md` regenerated by `mdprint settings --docs` with a Group column.
  Extracted `VariableGrid` and `EffectiveVariablesView` into
  `mdprint/qt_gui/css_variables_view.py` (re-exported by `css_components.py`):
  Effective variables gains a **Group by** selector (Source / Group / Role),
  collapsible Group tree, and a 138-row Role view with typed controls (colour swatch
  using `colour.validate_colour`, unit-aware length validation, enum/bool combos),
  effective value, winning source and "Also sets" variable chips. `VariableGrid`
  supports Flat/Group/Role grouping with click-to-fold headers while preserving
  round-trip values. Tests in `tests/test_style_roles.py` and architecture guard
  updated; existing focused suite 235 tests OK (1 skipped).
- **Goal and plan updated — style-system 8-idea programme combined with system
  rewrite and modularisation**: active goal is now
  `docs/HERMES-GOAL-STYLE-SYSTEM-8.md` with the ordered plan
  `docs/STYLE-SYSTEM-8-PLAN.md` (role layer → variable doctor → Inspector 2.0 →
  varsets → block-pattern library → live external CSS/source-mapped diagnostics →
  specimen gallery). Parametric style axes were removed at user request. The plan
  pairs every idea with system rewrite work (`JobDocument`/controllers/`TaskService`/notification centre, registry
  extraction, schema/provenance, accessibility/action guards) and modularisation
  sweeps (`fields.py`/`tokens.py`, `presets.py`/`preset_scope.py`, `pipeline.py`,
  `mdpasses.py`, `impose.py`, `pdfops.py`, `cli*.py`, `window.py`, `settings.py`,
  `proof_work.py`, CSS views) behind stable facades, with a module-size map and
  delivery checklist. The Hermes standing goal was replaced with 11 matching
  subgoals (foundation rails, seven style slices, two modularisation sweeps,
  verification/packaging). Links updated from ROADMAP, ARCHITECTURE, QT-STYLE-CSS and
  PRIORITY-BACKLOG.
- **Licensing/component inventory**: added `mdprint inventory [--json] [-o FILE]
  [--quiet]` (`mdprint/inventory.py`, `mdprint/cli_inventory.py`). Reports mdprint
  version/schema/token metadata, Python runtime, tracked Python components with
  installed versions and metadata licences, and Chromium/WeasyPrint/Vivliostyle
  availability (including bundled Vivliostyle version where present); no network
  access, credentials or absolute home paths. Documented in `docs/INVENTORY.md`;
  CLI/report tests added.
- **Keyboard shortcut discovery + accessibility check**: added
  `mdprint/qt_gui/shortcuts.py` (`action_entries`, `shortcut_conflicts`,
  `ShortcutDialog`) and **View → Keyboard shortcuts…** (`Ctrl+Shift+/`) with search,
  conflict reporting and Run selected; added `mdprint/qt_gui/accessibility.py`
  (`accessibility_findings`, `AccessibilityDialog`) and **View → Accessibility
  check…**, with names added to previously unlabelled CSS workbench, AI panel and
  settings search controls. Main window now reports zero findings; new
  `tests/test_qt_accessibility.py` covers dialogs, conflicts, filtering and the
  zero-finding invariant. Documented in `docs/ACCESSIBILITY.md`; MISSING 7.6 updated.
- **Named preflight profiles shared by CLI, Qt and serve**: added `Profile` /
  `ProfileResult` / `PROFILES` (`office` default, `proof`, `print-shop`,
  `large-format`) with stable rule codes (`font.not-embedded`, `font.standard-14`,
  `image.low-dpi`, `image.below-floor`, `pdf.unreadable`) and warn/block policy
  evaluation in `preflight.evaluate()`/`profile_text()`. CLI `mdprint preflight
  --profile` (+ JSON `profile` section), Qt Preflight tab profile selector, HTTP
  `GET /preflight?profile=…` (200/409/404/400) and profile-aware
  `build_warnings()` now share the engine. Documented in
  `docs/PREFLIGHT-PROFILES.md`; unit/CLI/Qt/serve tests added.
- **Redacted shareable diagnostics**: added `mdprint diagnostics [--json] [--job
  FILE] [--cache] [--redact-terms ...] [--no-redact] [-o FILE]` backed by
  `mdprint/diagnostics.py` and `mdprint/cli_diagnostics.py`. The report includes
  mdprint/Python/platform versions, schema/token/registry metadata, renderer
  availability, optional job summary + structured validation findings and audit
  failures; home/temp paths, drive/UNC paths (kept as `<path>/<basename>`) and
  caller-supplied terms are redacted by default. Documented in
  `docs/DIAGNOSTICS.md`; CLI/report/redaction tests added.
- **Portable release verification (current source)**: rebuilt one-folder
  (`dist/mdprint-portable`, 1,018 MB) and one-file (`dist/mdprint.exe`, 401 MB)
  packages; copied outside the repo to `D:/mdprint-smoke` and smoke-tested under a
  minimal Windows PATH: version/doctor, builds with `auto`, `chromium`, `weasyprint`
  and `vivliostyle` (all exit 0, real PDFs), plus an offscreen GUI launch that stayed
  alive for 15 s without errors.
- **Templates/variants CLI**: added `mdprint templates` (`list [--json]`, `show NAME
  [--variant]`, `apply NAME [--variant] [--job] [-o]`, `save NAME [--variant]
  [--based-on] [--job]`, `delete`, `merge` with `--base/--left/--right/--new-name
  [--prefer]`, `diff`) backed by `mdprint/cli_templates.py` and the existing
  `job_templates` merge/three-way-diff engine. Round-trip/error paths tested end to
  end through `cli.main`.
- **Undo/redo for sidebar, CSS workspace, presets and inline CSS**: `SettingsPanel`
  now snapshots the job, applied preset names and locks before edits (typing, pins,
  preset apply, CSS workspace accept, mode switch), with a 64-entry undo stack,
  redo clearing, `can_undo()`/`can_redo()`, `history_changed`, and `undo()`/`redo()`
  that restore the job and re-bind the sidebar. Style-dock inline CSS, non-field
  quick-style edits, module applications, AI style applications and CSS preset
  applications push into the same history. MainWindow gained an **Edit → Undo
  (Ctrl+Z) / Redo (Ctrl+Y)** menu whose enabled state tracks the history; tests cover
  sidebar colour/paper undo/redo and inline CSS undo/redo.
- **Unified preview toolbar and PDF lifecycle surface**: added `PreviewPane`
  (`mdprint/qt_gui/preview.py`), a QTabWidget-compatible facade with a single shared
  toolbar (previous/next page, page number/total, zoom, Actual size, Find, extra
  actions, active-tab title). Registered `PdfPane`s drop their duplicate per-pane
  toolbars; the toolbar follows the active reading/sheet/proof pane and drives page
  navigation and zoom through the existing `PdfPane` API. Window tabs and tests keep
  working; new test covers toolbar tracking/navigation/zoom.
- **Typed colour validation in settings and colour picker**:
  validate via the shared `mdprint.colour` parser in `validation.parse_entry`
  (accepts hex, `rgb()`, `hsl()` and named colours, shows an inline field error with
  an example for invalid text), and the sidebar colour dialog resolves named/hsl/rgb
  values through `normalise_colour` before opening the Qt picker. Tested.
- **Mode switching preserves explicit sheet stock/finishing**:
  mode still applies its layout preset for the structural fields (orientation, pages
  per sheet, duplex, flip, guides), but now keeps explicitly-set paper, sheet gap,
  margin, trim, fit, paper thickness, bleed, crop marks, marks and watermark
  (`MODE_PRESERVED`) and reports what was applied/kept instead of silently replacing
  the whole sheet setup. Tested through the Qt settings panel.
- **Removed duplicate preset/style surfaces**: the left sidebar's duplicate
  `Imposition presets`/`Style presets` lists and the read-only `Variables` accordion
  page (plus the now-unused `variables_panel.py` module) were removed; presets are now managed in one place (the sidebar header preset
  pickers plus the CSS workbench CSS-preset picker), and variable inspection/editing
  lives in the CSS workbench / CSS workspace. Updated Qt tests assert the reduced
  surface.
- **CSS presets integrated into the CSS workbench**: added a first-class `css` preset
  kind (`PRESET_KINDS = output/format/css`, `CSS_PRESET_KEYS` = CSS overrides, CSS
  files, variable maps and inline stylesheet toggles). `presets.save_preset(...,
  "css")` / `all_presets("css")` / `apply_to_job(..., "css")` work alongside the
  existing output/format kinds without leaking CSS into style presets. The CSS
  workbench now has a `CSS preset` picker with Apply and Save preset actions
  (`preset_requested`/`preset_saved` signals routed through `StyleWorkbench` and the
  style-dock mixin, respecting pins). Tests cover save/apply through the Qt panel.
- **Settings sidebar rebuilt as accordion + aligned grid; explicit table width**:
  `SettingRow`, `CollapsibleSection` and `SettingsAccordion` moved into
  `mdprint/qt_gui/settings_widgets.py`. The sidebar is now a vertical accordion with
  collapsible per-element sections, fixed label/control/pin columns (sliders share a
  fixed input width), compact 22 px pin buttons, and all settings visible by default
  (`Show all settings` no longer hides most fields). Added
  `content.table_span` (`auto` / `column` / `half` / `full`): explicit half-page and
  full-page table widths are honoured by both the browser markup pass and the
  Vivliostyle measured flow; `auto` preserves the graded auto-span behaviour.
  Tests cover the new width modes and validation; `docs/SETTINGS.md` regenerated.
- **M01 generated schema, settings exchange, constraint packs and templates**:
  `mdprint/settings_schema.py` generates a draft 2020-12 JSON Schema from the token
  registry (`mdprint schema --json`, flat `--settings`, `--registry-hash`), plus
  `registry_hash()`/`registry_metadata()`, `print-safe`/`a4-dense`/`a7-card`
  constraint packs returning structured warnings, and registry-hash-aware cache
  identity/provenance digests. `mdprint/settings_io.py` and
  `mdprint settings-export`/`settings-import` exchange sparse job settings as TOML,
  YAML (built-in subset, no PyYAML) or INI with lossless round trips.
  `mdprint/job_templates.py` adds named templates with inheritable variants stored
  as `JobDiff`s, cycle-safe resolution, three-way variant merge/diff and atomic
  storage; `provenance.timeline()`/`record_event()` add bounded per-setting history.
  Documentation: `docs/SETTINGS-IO.md`; tests: `test_settings_schema.py`,
  `test_job_templates.py`.
- **M01 typed settings accessor**: `Job.settings()` returns a `Settings` wrapper
  (`mdprint/settings_access.py`) with typed getters/setters (`get_bool`/`get_int`/
  `get_float`/`get_str`, typed values via the token registry), `validate_setting()`
  structured `ValidationIssue` results, provenance source/timeline helpers and a
  `SettingValueError` that carries the issue; virtual keys (margins, scale mode, CSS
  variables, preview page count) stay on the explicit `fields_access` handlers.
  Tests cover units, virtual keys, session preview pages and validation codes.
- **M01 Job API, structured validation and schema migrations**: `Job` now has
  `clone()`, `diff()`/`apply_patch()` (pure `JobDiff`/`Change` records in
  `mdprint/job_ops.py`, with two-way sparse merge and three-way merge with
  `other`/`self`/`raise` conflict policies), `validate_findings()` returning
  structured `ValidationIssue(code, severity, message, key, hint)` results shared by
  the existing `validate()` warnings, and persisted `schema_version` with a
  versioned migration chain (`mdprint/job_migrations.py`, v0→v1→v2 legacy mode
  aliases), per-job migration report and one-time `.vN.bak` backup on `Job.load`.
  Job JSON round-trips remain lossless; presets exclude the version stamp. Tests
  cover clone independence, diff/patch inverse round-trips, conflict policies,
  validation codes/hints and migration/backup behaviour.
- **Roadmap + M01 priority backlog**: added `docs/PRIORITY-BACKLOG.md` with the ranked
  roadmap/M01 queue (acceptance checks, owning modules, test plan), recorded the goal-2
  baseline (`ruff` clean, `mdprint audit` clean, **1,208 tests OK / 14 skipped**), and
  refreshed `docs/ARCHITECTURE.md` with the new workstreams. No runtime behaviour change.
- **M11 reusable CSS editor components and shared colour/unit validation**: extracted
  `VariableGrid`, `InlineHighlighter`, `InlineCssEditor`, `ModuleCssEditor` and
  `EffectiveVariablesView` into `mdprint/qt_gui/css_components.py`, so the CSS
  workspace dialog and dock panels host the same editors. `CssWorkspace` shrank
  from 611 to 452 lines. Variable metadata now comes from one
  `css_inspection.inspect_variables()` pass backed by the token registry
  (`VariableInfo`), shared with the workbench and variables panel. Colour parsing
  and validation moved into `mdprint/colour.py` (`normalise_colour`,
  `validate_colour`, WCAG `luminance`/`contrast_ratio`), and CSS values are parsed
  through `mdprint.units` (`css_len`/`css_relative`) with inline validation in the
  override editor (invalid input blocks apply and shows a message). New tests cover
  colour formats, unit validation, component reuse and the inline editor.
- **Shared M11 `EditorSession`**: Quick style, the CSS workbench and the Modules stack
  now share one `EditorSession` (`mdprint/qt_gui/editor_session.py`) holding the saved
  baseline/current snapshot, dirty state, atomic undo/redo transactions and deterministic
  saved-value tooltip formatting. Quick colour/slider edits, CSS overrides/inline CSS and
  module-stack applies feed the session; `StyleWorkbench.undo()` / `redo()` route restore
  requests back through `StyleDockMixin` to the job. Tests cover baseline capture,
  transactions/rollback, undo/redo and cross-tab dirty state.
- **M04 CSS builder split, diagnostics and token migrations**: `mdprint/cssbuild.py` is now
  the public façade of the `mdprint/cssbuild/` package (`values`, `fonts`, `rules`,
  `overrides`, `assembly`, `diagnostics`) with the existing import surface preserved.
  Added structured `diagnose_css`/`diagnose_job` findings for malformed declarations,
  unbalanced braces and unknown CSS variables, plus versioned token migrations
  (`mdprint/token_migrations.py`, `TOKEN_VERSION`) for legacy renamed/split variables
  applied on job load and raw-variable builds. New tests cover façade compatibility,
  cascade order, token-category emission, diagnostics and migration idempotence.
- **Canonical M04 token registry and provenance**: `mdprint/tokens.py` now owns the
  setting tokens (`Field`/`TokenRegistry`: key, label, kind, choices, range, CSS
  variable ownership, unit, spec default, docs and validation); `fields.py` registers
  rows into it, `css_keys.py` re-exports the moved CSS-variable data, and
  `mdprint settings --docs` generates `docs/SETTINGS.md` from the registry. Added
  runtime `field_provenance` (`default`/`preset`/`explicit`, excluded from job JSON) so
  an explicit gap equal to the spec default is no longer mistaken for an untouched
  default and still beats the spacing/all-scale knobs. Tests cover registry contents,
  validation and provenance round-trips.
- **Architecture boundaries and no TUI surface**: added `docs/ARCHITECTURE.md` with the
  M04/M11/M10 ownership map, signal edges and dependency direction, plus
  `tests/test_architecture_layers.py` guards. Non-GUI modules and the style engine must
  import without PySide6 and never reach into `mdprint.qt_gui`; the Qt package must not
  import legacy UI modules. Removed the last stale `mdprint/tui` and `mdprint/gui`
  bytecode directories; mdprint has only the Qt desktop, CLI and HTTP service (no TUI or
  Textual dependency).
- **Interactive styling workbench dock**: new bottom dock with **Quick style**, **CSS workbench**,
  **Modules** and **AI styles** tabs (`mdprint/qt_gui/style_dock.py`). Quick style has seven
  colour swatches with picker + hex fields and saved-value tooltips/revert context menu, plus
  body-size, line-height and heading-scale sliders with spin boxes; the CSS tab embeds a live
  variable table with override editor (colour picker, sliders where a matching field exists,
  inherit) and inline CSS; the Modules tab manages an ordered, enableable stack with up/down,
  remove, edit and live preview; the AI tab generates three proposals as preview cards with an
  expandable comparison table. AI font suggestions can be downloaded into the portable fonts
  folder and installed for the current Windows user (`mdprint/fontinstall.py`,
  `MDPRINT_DATA_DIR`-backed storage) and inject `@font-face` CSS into the job.
- **All-renderer portable Windows package**: the one-folder PyInstaller build now bundles
  Chromium (also used by the CDP renderer), Node + Vivliostyle CLI 11.6.1, and WeasyPrint
  with its GTK/Pango runtime and Fontconfig files. `render.find_browser()` prefers bundled
  browsers and honours `MDPRINT_BROWSER`; the bundled Chromium runs with `--no-sandbox` and
  the one-shot print path; `render._prepare_weasyprint()` wires bundled DLLs/fonts before
  import. Frozen builds keep presets, fonts, print history, AI providers and caches in
  `mdprint-data/` beside the executable (`paths.config_dir()`, override
  `MDPRINT_DATA_DIR`) with `%LOCALAPPDATA%\mdprint` fallback. Portable runtime tests cover
  bundled browser discovery, staged Vivliostyle, portable config and WeasyPrint setup.
- **Table continuation captions**: new Tables setting **Continuation captions**
  (`content.table_continuation_caption`, off by default). When enabled, captioned tables get
  `Table N. Caption (continued)` stamped above each repeated header on continuation pages of
  the logical PDF, including multi-row headers and one-row continuation pages. Includes a
  long captioned split-table Markdown fixture and PDF/HTML tests.
- **Offline GitHub cache reuse and refresh**: matching downloads are reused without
  network access when the cached metadata matches repository, mode, requested branch and
  subfolder and all files still exist. Qt adds **Refresh cached download**; CLI adds
  `--refresh` to bypass the cache; cached imports are marked in CLI/Qt output.
- **AI always generates three previewed versions**: the AI style dialog's **Generate 3 versions**
  calls `generate_style_candidates(count=3)` and opens the side-by-side candidate comparison
  with highlighted differences and a preview pane; the CLI defaults to three candidates.
- **OpenAI-compatible model fetching and saved providers**: **Fetch models** loads model ids
  from the configured `/models` endpoint (`ai_styles.list_models`). Providers (name, base URL,
  model and optional API key) can be saved locally in `ai-providers.json`, selected from the
  Qt Provider picker, and managed from the CLI (`--provider`, `--save-provider`,
  `--list-providers`, `--delete-provider`, `--list-models`, `--api-key`). Saved keys are not
  printed by CLI listings or included in presets, history, jobs or bundles.
- **GitHub multi-repository import and combine**: select several repositories in the Qt
  import dialog (multi-selection) or give several references to `mdprint github one/a two/b
  --all --build OUT`. `github_import.fetch_repositories()` fetches repositories in order,
  caches each under its own destination subfolder, removes duplicate file paths, and feeds
  all Markdown files into one combined build.
- **One-click gap-fix candidates in the flow preview**: selecting a ranked Gaps finding now
  shows **Try a fix** buttons relevant to its cause (split tables/rows, relax keeps, stop
  balancing columns, widen/shrink tables, wrap code, avoid forced chapter breaks). Each
  button applies the setting to the job, refreshes controls, rebuilds the proof, and reports
  the previous gap area; already-matching settings are omitted. Core logic lives in
  `mdprint/gaptrials.py`.
- **AI prompt presets and generation history**: six built-in prompt presets fill the look
  brief from a chooser in the AI style dialog; a **History…** gallery reopens previous
  generations for refinement or saving. Generations are stored in a bounded 20-entry JSON
  history (API keys are never written). CLI: `mdprint ai-style --list-prompts`,
  `--prompt-preset NAME`, `--history`, `--restore N [--save]`.
- **AI style candidate comparison**: the AI style dialog adds **Compare candidates** with a
  count (2–4). It generates alternative styles, opens a side-by-side comparison table with
  differing settings highlighted, and lets you pick one for preview, refinement or saving.
  CLI `mdprint ai-style "description" --candidates 2 --pick 2` prints the comparison and
  selects a candidate; `--json` includes all candidate summaries.
- **GitHub CLI one-step combined build**: `mdprint github owner/repo --all --build OUTDIR`
  (optionally `--style ID`) adds the fetched Markdown files to one combined job and builds a
  single PDF into `OUTDIR`, matching the Qt import dialog's automatic combining.
- **GitHub branch picker**: `github_import.list_branches()` loads branch names; the Qt
  import dialog adds a **Choose…** button beside Branch that fills a menu of branches, and
  CLI `mdprint github owner/repo --branches [--json]` lists them.
- **Baseline-grid breaking switches**: new Layout settings
  `content.baseline_snap_headings` (**Snap heading spacing to grid**) and
  `content.baseline_snap_floats` (**Snap float/block spacing to grid**). With a baseline
  grid active, heading gaps are now rounded to grid steps by default, and either switch
  can be turned off to let headings or figures/tables/other blocks keep their style spacing
  and break the grid.
- **GitHub token authentication**: GitHub API/raw requests use an optional token from
  `MDPRINT_GITHUB_TOKEN`, `GITHUB_TOKEN` or `GH_TOKEN` for private repositories and higher
  rate limits. The token is never written or logged; the Qt dialog and CLI show only the
  supplying variable name. Unauthenticated 404/rate-limit errors point to the token hint.
- **AI style refinement**: after generating a style proposal, enter follow-up feedback and
  press **Refine style** in the AI style dialog (or pass `--refine "feedback"` to
  `mdprint ai-style`). The previous proposal and settings are sent back for revision, earlier
  valid settings are retained, and the preview shows the refinement and revision number.
- **CLI parity for GitHub and AI style presets**: `mdprint github` searches repositories
  (`--search QUERY`), fetches a README by default or every Markdown file (`--all`) with
  optional `--branch`, `--subdir`, `--dest`, and `--json`. `mdprint ai-style "description"`
  previews an AI-generated style preset; `--save` stores it, `--name`, `--base-preset`,
  `--model`, `--base-url`, `--force` and `--json` are supported. API keys still come only
  from environment variables.
- **Build & print history with reopenable proofs**: build records now retain the print/reader
  PDF paths and job path. New Qt **File → Build & print history…** dialog lists entries newest
  first, opens a linked proof PDF (double-click or button) or its folder, and reports when a proof
  no longer exists. CLI `mdprint printlog` numbers entries and adds `--open N` / `--latest` to
  reopen a linked proof PDF.
- **Section cross-references**: add `{#sec:name}` labels to h2/h3 headings (removed from the
  printed heading/TOC text) and refer to them with `@sec:name` or `@section:name`; references
  resolve to `Section N` / `Section N.M`. Missing labels print `?` and report a reference warning.
- **Inline footnote margin placement**: new **Inline footnotes ^[…]** setting
  (`content.inline_footnote_style`: endnote/margin). In `margin` mode `^[inline]` notes
  become margin sidenotes (`^^[…]`) when the sidenote width fits the column; otherwise
  they fall back to endnotes with a warning. Inline code, fences, already-doubled markers
  and escaped markers stay literal.
- **References list from links**: new **References list from links** setting
  (`content.bibliography`, Document) appends a styled References section collecting external
  http(s) links once in first-appearance order, showing label + URL, and entering the TOC/outline
  when enabled.
- **Static STL model figures**: new **STL blocks** setting (`content.stl_rendering`,
  source/figure). `figure` parses ASCII STL triangle meshes, projects them with painter's
  order and face shading into an offline SVG `.mdp-stl` figure, uses the `solid` name as
  caption, and falls back to source with a warning on invalid meshes. New module:
  `mdprint/stl.py`.
- **Comparison resolution and tolerance**: candidate proof review now offers **Difference
  resolution** (120/240/480/720 px) and **Colour tolerance** (0–64 per-channel levels);
  changed-region detection accepts a per-pixel tolerance so tiny rendering/AA differences
  can be ignored.
- **Adjustable budget ranking**: the sheet-budget comparison dialog now offers **Ranking**
  presets (Balanced, Density first, Readability first, Fragmentation first). Candidates are
  scored from sheet density, body/gap readability, warnings + content findings and
  out-of-limit/tighter penalties; ties break by sheets and columns.
- **Oversized table row fallback**: the Vivliostyle planner measures each table row; a row
  taller than the printable area gets class `mdp-row-split` (`break-inside:auto !important`)
  and a warning naming the table and row, and appears in `stats.block_layouts` under
  `tall_rows` and the trace reason.
- **Static GeoJSON map figures**: new **GeoJSON blocks** setting (`content.geojson_rendering`,
  source/map). `map` draws GeoJSON points, lines and polygons as an offline SVG
  `.mdp-map` figure with caption; invalid JSON or TopoJSON falls back to source with a
  warning. New module: `mdprint/geomap.py`.
- **Markdown feature report**: **View → Markdown feature report…** opens a source-located
  table of present Markdown constructs with status (parsed/preserved/reported/hidden/
  unresolved/unsupported), occurrence count, source lines and configured fallback note;
  double-click opens the first source line. New module: `mdprint/mdreport.py` plus Qt
  dialog `mdprint/qt_gui/md_report.py`.
- **GitHub emoji shortcodes**: known `:name:` shortcodes (`:rocket:`, `:+1:`, `:heart:` and
  ~100 common names) render as Unicode glyphs in GitHub/Obsidian modes; code spans, fences,
  unknown names and CommonMark stay literal. New **Emoji shortcodes** setting
  (`content.markdown_emoji`, default on) and auto-dialect detection for known shortcodes.
- **Ranked gap fixes**: the reading-proof **Gaps** view now lists ranked empty bands by
  wasted area (mm²) with page/column, a classified cause (keep rule, hard break, oversized
  block, short continuation/balance, empty column), explanation and suggestion. Selecting
  a gap shows the detail and jumps to its page. New module: `mdprint/gaps.py`.
- **Baseline grid**: new **Baseline grid (mm)** layout setting (`content.baseline_grid_mm`,
  0 = off) snaps body line height to whole grid multiples and rounds paragraph and block
  gaps to whole grid steps.
- **Layout trace explanations**: Vivliostyle block layout decisions in `stats.block_layouts`
  (and CLI `--json`) now include a label, measured width/height, short-table flag, panel
  count, placement kind, source (annotation/job/automatic), accepted constraints and a
  human-readable reason for each wide/controlled block.
- **Static media attachment cards**: new **Audio/video attachment style** setting
  (`content.media_treatment`: link / card / hide) renders Obsidian audio, video and file
  embeds as readable link, a shaded `.mdp-media` card with type badge, file size and
  link, or omits them.
- **Chapter divider pages**: new **Chapter divider pages** setting
  (`content.chapter_dividers`) puts every h1 alone on a centred, column-spanning title
  page with page breaks before and after, so chapter content starts on the next page.
- **Obsidian block and heading-range transclusion**: `![[Note#^block-id]]` now inlines the
  paragraph, list item or standalone block carrying that marker, and
  `![[Note#Heading#EndHeading]]` inlines from the first heading through the second
  heading's section. Missing blocks/sections remain visible placeholders with warnings.
- **Local PDF page embeds**: `![Caption](report.pdf#page=2)`, ranges (`#page=2-4`),
  lists (`#page=1,3`) and Obsidian `![[report.pdf#page=2|Caption]]` embeds now rasterise
  the selected local PDF pages with PyMuPDF, preserving page crop/rotation, cache PNGs by
  file/page/DPI and emit captioned figures. Out-of-range pages, missing files and render
  errors produce visible placeholders and warnings. New **PDF embed resolution (DPI)**
  setting (`content.pdf_embed_dpi`, 72–300). New module: `mdprint/pdfembed.py`.
- **Offline Mermaid SVG rendering**: with `markdown_mermaid=image`, Mermaid fences now
  render automatically to a cached SVG through a local `mmdc` CLI (found via
  `MDPRINT_MERMAID_CLI` or PATH), preserving titles as captions; a missing/failing CLI
  falls back to the Mermaid source with a warning. `image="path.svg"` still uses a
  supplied diagram. New module `mdprint/mermaid.py` with source+CLI-keyed cache.
- **AI style presets**: **Style → AI style preset…** and the **AI style…** button in the
  Style preset bar create a reusable style preset from a plain-language look description.
  The dialog accepts endpoint, model and API key (or reads `MDPRINT_AI_BASE_URL`,
  `MDPRINT_AI_API_KEY`, `MDPRINT_AI_MODEL` / `OPENAI_*`, defaulting to local Ollama),
  asks an OpenAI-compatible chat endpoint for validated settings, previews the proposed
  settings/rationale/warnings, and saves them as a format preset. New module:
  `mdprint/ai_styles.py`.
- **GitHub documentation import**: new **GitHub…** toolbar button and **File → Import
  GitHub repository…** dialog accept a repository URL or `owner/repo`, search public
  repositories by words, offer **README.md only** or **All Markdown files**, optional
  branch/subfolder and local-image download, then append files to the job with combining
  enabled. `mdprint/github_import.py` exposes parsing, search, tree listing, fetching,
  caching and `add_to_job()`.
- **Layout/formatting controls**: table continuation policy adds **Repeat table headers**
  (`--mdp-table-heading`) and **Row split policy** (`--mdp-table-row-break`); task lists add
  **Task checkbox style** (box/glyph/plain) and **Which task items print** (all/hide checked/
  hide unchecked). Heading spacing reads h1–h6 explicitly for audit coverage.
- **Rebuild bundles carry a versioned manifest**: `manifest.json` records format/version,
  inputs and assets in order with byte sizes and SHA-256 digests, stylesheet and job
  digests, mode, renderer and style. `mdprint.bundle.inspect_bundle()` validates member
  paths and rejects future versions; `extract_bundle()` safely unpacks. Qt **File → Open
  rebuild bundle…** previews the summary and extracts to a chosen folder.
- **Style parity controls**: inherited stylesheet values appear as `Inherited: …`
  placeholders on empty variable inputs; **Release all pins** clears every preset lock in
  one action and updates the preset comparisons.
- **Style & CSS sidebar rebuilt**: right panel now has grouped tabs **Imposition, Output,
  Type, Page, Blocks, Style, Document, Variables**; each tab carries its own preset bar
  (Apply/Details/Save/Rename/Delete) and the full searchable setting list.
- **Variables tab** embeds the live CSS variable inspector (Variable / Setting / Value /
  Source, search, source filter, copy variable, copy visible CSS) with a button to open
  the full CSS workspace; it refreshes as settings change.
- **Visible left-side preset lists** for Imposition and Style presets; double-click applies.
- **Live type (1:1)** preview tab renders the current draft/proof at physical scale
  (96/72 zoom, logical DPI) and updates with settings and builds.
- **245 settings, every stylesheet variable covered**: remaining 73 `--mdp-*` variables now
  have generated controls in `mdprint/css_keys.py` (grouped under Headings, Paragraphs,
  Code, Tables, Lists, Quotes & figures, Layout, Colour, Body text) stored in
  `job.css.variables` via `css.var.<name>` keys. All 136 CSS variables in the stylesheet
  catalogue map to a labelled setting; the historical 154 Tk-interoperable keys remain.
- CSS workspace labels now use `VARIABLE_FIELDS` for all of them.
- Removed the built-in Dense renderer (`mdprint/dense.py`); every job now uses the
  stylesheet renderers (Chromium/Edge, WeasyPrint fallback, Vivliostyle). Style, CSS
  variable and colour controls always reach the proof. Measurement helpers shared with
  the Vivliostyle flow planner live in `mdprint/measure.py`.
- CSS workspace inspector: wider setting-label coverage via `fields.FIELD_VARS`
  (font, colour, rule, padding, keep and marker variables), source filter, visible-row
  count, copy variable / copy visible declarations as CSS, remove-override action,
  preserved selection/sort and cached stylesheet parsing.
- New colour controls: Link colour, Code text, Quote background and Horizontal rule
  (`--mdp-link-color`, `--mdp-code-ink`, `--mdp-quote-bg`, `--mdp-hr-color`).
- Qt File menu additions: Recent jobs, Open current proof PDF, Export sheet map SVG,
  Export rebuild bundle, Rename/Delete/Import/Export presets.

- Running `mdprint` opens the desktop window. Use `mdprint --help` for command help.
- Removed the Textual terminal interface. The CLI and optional HTTP service remain available.
- Desktop builds use the same file-combining logic as scripted builds. Preview page counts
  stay in the window session.

- Added the optional PySide6 workbench with PDF search, sheet-to-reader navigation,
  and side-by-side build comparison.
- Use `--imposition` and `--format-preset` to apply the two preset groups independently.
- Check the current PDF before confirming a print job.
- Windows desktop fixes: source paths are canonicalised before revision matching, so
  builds opened through an 8.3 temp path (`ADMINI~1`) no longer disappear with a KeyError;
  PDF panes read the proof into memory, releasing the file lock so a rebuilt proof can
  replace it and temp folders clean up; the primary button shows `Build & preview`
  (escaped ampersand) and page/sheet/notice counts use singular forms.

## 1.33.0

Imposition and 1:1 type separated, presets never mixed, A4 + 4 columns as the default,
a full combined print-sheet preview, and the missing style fonts installed.

### Imposition vs 1:1 type — two previews, two places
* **Live type (1:1)** is now its **own left sidebar pane** of the main split (not a box in
  the output column): the *logical* page at 1:1, columns applied, no imposition. On by
  default; `View ▸ Live type pane` still toggles it. Its page 1 is cut from the full
  preview's reader PDF (`preview_build.first_pages_pdf`), so it costs no second browser
  render.
* **Print sheet preview** (centre) is the **full imposed sheet of ALL input files
  combined** — `mdprint/preview_build.py::render_full_preview` merges every input, builds
  with the real `pipeline.build_file` path and caches under `.cache/full_preview/<key>/`
  keyed by the job JSON, style id, and every input's size+mtime. Counts come from a
  `preview.json` sidecar; old preview folders are pruned to the current one plus two
  spares. `pages` mode has no reader copy, so its print PDF is the logical block too.
  Measured warm rebuild: ~0.45 s; cache hit 6 ms.

### Presets and defaults strictly separated
* `a4-4column` is a **format/look** preset (`ContentSpec(columns=4, body_size_pt=7.5)`);
  `DEFAULT_FORMAT_PRESET = "a4-4column"`, `--columns` defaults to 4, `default_job()` is
  A4 · 4 columns · one page per sheet · single-sided.
* Print set-up presets carry **no columns** (0 = “look decides”); `apply_to_job(job,
  preset, kind=…)` copies only the preset's own part, so an output preset never touches
  the look and a look preset never touches paper/imposition. The GUI preset lists and the
  CLI `--preset` use the same kind-aware path.

### Style fonts installed
Per-user installed and verified in Chromium: **Inter** (400/700), **Source Sans 3**
(400/700), **Go Mono** (400/700), **Noto Sans Display Condensed** (400/700, typographic
nameIDs 16/17 stripped so DirectWrite matches the GDI family), **Linux Libertine O**
(OTF converted with otf2ttf → TTF; the OTF copy conflicted and was removed).
`mdprint audit`: **17/17 first faces installed**. Style stacks now name
`"Linux Libertine O"` first (fallback `"Linux Libertine"` kept).

### CSS variables table
Now shows **Name · Setting · Value · From** (`Setting` = the field label behind the
variable, blank for computed variables), plus the `font-missing` flag.

### Typographic defaults
`code_min_pt` 3.0, **code wraps by default** (`code_wrap=True`), and more room
everywhere: paragraph gap 0.8 mm, block gap 0.9 mm, heading gaps 1.2/0.6 mm, code padding
0.8/1.2 mm, cell padding 0.55/0.9 mm, quote padding 0.8/1.0/0.8/1.5 mm, list gap 0.35 mm,
hr gap 1.0 mm.

### Verified
ruff clean; `mdprint audit` clean with **17/17 first faces installed**; style 01 embeds
`LinLibertineO`; targeted suites (`test_overlay`, `test_settings`, `test_preview_handling`,
`test_preview_build`, `test_presets`, `test_combine`, `test_e2e.TestSheetRawReuse`) 179
tests OK (1 skipped); `test_cli`, `test_fields`, `test_rework`, `test_cli_precedence` 80
OK. The remaining four `test_gui` failures plus the PIL `_imaging.dll` error reproduce
identically on `b3890da` (pre-existing Tk/test environment debt, not regressions).

### Why the app felt slow
Warm profile: the old auto-preview paid a sheet render (~300 ms) **plus** a second
browser render for the live pane (~270 ms) **plus** a separate page-count render (~325 ms)
per edit, and PNG encode/decode per page. Now one full build feeds both panes (page 1 is a
3–14 ms PDF cut from the reader), counts come from the preview metadata, rasters are PPM
in memory, and unchanged content/settings cost ~6 ms. First cold render includes browser
startup (~4–5 s); the app prewarms.

## 1.29.1

The three defects the bleed work surfaced, fixed and measured.

### Bleed was silently skipped in `pages` mode
`build_file`'s fast path copies the logical PDF straight through when the plan needs no imposition, so
a bleed or crop-mark job in pages mode produced an unbled sheet with no warning. It now stands aside
when the sheet will grow. Measured on A4, bleed 3 mm + `crop_marks=full`: MediaBox
`[0 0 594.960 841.920]` (defaults, no TrimBox key) vs `[0 0 612.283 858.898]` with TrimBox
`[8.504 8.504 603.779 850.394]` — exactly 210x297 mm of trim inside 216x303 mm of media — and 12 extra
mark paths. A SHA-256 of page boxes + text + path counts now differs between the two builds; before
the fix they were **identical** (`68afee6f…`).
A trap worth recording: `any(impose.bleed_settings(job))` is wrong because the `"off"` style string is
truthy — the helper's third return value is the grown margin, and that is what the condition tests.
`test_combine` and `test_page_labels` caught the wrong version.

### `check` clipped in trim coordinates on a grown media box
Each planned cell rect is now offset by the same margin `marks.grow` applies, so `mdprint check` on a
bled booklet reports **PASS — 1 cell correct, 15 blank, 0 deviating** where it previously said
`FAIL — DEVIATIONS (1)`, reading `planned 5 found '1'`. With no bleed the inset is 0, so non-bled
measurements are unchanged.

### `--set` was silently ignored with `--preset` or `--job`
`job_from_args` returned before `apply_sets` ran, so `--preset x --set sheet.bleed_mm=3` built without
the set — which is how this was found. Sets now apply to the loaded preset or job before the explicit
flags are layered on, giving the documented precedence **defaults < preset < job file < `--set` <
explicit flag**. Six tests cover both routes, the flag-wins case, and the near-miss suggestion for a
typo; on the pristine tree four of the six fail, so they are genuine guards. `serve` never used
`job_from_args` and the TUI/GUI set rows individually, so no other front end had the bug.

### Verified
ruff clean; audit clean on all five checks; `tests.test_cli`, `tests.test_bleed_marks` and
`tests.test_check` 80 tests OK; mypy **258** in 28 files on a clean run. Full suite 1063 tests, 16F/2E/3S
— the same pre-existing Tk-environment failures, no new ones.

### Known gap, not fixed here
`plan --json` and `lint` say nothing about bleed or crop marks (`planinfo.py` and `lint.py` do not
mention them), so a plan cannot warn that a job is about to print without bleed. That is the next
small thing.

## 1.32.0

Two preview-pipeline wins chosen from `tools/preview_probe.py` measurements (A and F in
the [historical performance plan](https://github.com/hemsteck/mdprint-tui/blob/d1ba97d/docs/PLAN-PREVIEW-PERF.md)).

### A — the live 1:1 pane takes page 1 from the sheet render's raw PDF
`render_first_sheet` wrote the full logical document to `sheet_<stamp>_raw.pdf`, imposed
page 1 into `sheet_<stamp>.pdf` and then deleted the raw file.  The auto-preview worker
then paid a **second browser render** (`render_first_page`) for the live pane's page 1.
The raw PDF is kept now, and `pipeline.sheet_first_pages(sheet_pdf, pages)` extracts the
first pages from it (`sheet_<stamp>_first1.pdf`) and returns None when the raw file is
missing or too short — the worker then falls back to `render_first_page` (spread still
uses its own render, because a spread needs three pages and 24 000 chars of source).

Measured with `tools/preview_probe.py --runs 3` (warm browser, best of 3, ms):

| step | before (probe, 1.31.0) | after (probe, 1.32.0) |
|---|---:|---:|
| page 1 for the live pane | 269–279 (second browser render) | 3.1–3.6 (raw-PDF extract) |
| sheet render (cold cache) | 324–347 | 260–298 |

Guard: `tests.test_e2e.TestSheetRawReuse` — page 1 from the sheet raw is pixel-identical
to the dedicated `render_first_page` render at 96 dpi (pixmap samples and page size), the
derived PDF is cached, and a missing raw or too few pages returns None.
`tests.test_preview_handling` — the auto-preview worker calls only `render_first_sheet`
when the raw file exists and never calls `render_first_page`.

### F — the pane rasterises in memory as PPM instead of decoding PNG files
`PdfPreview._raster` saved a PNG per page and `_image_for` re-decoded it into a Tk
`PhotoImage`.  The probe showed that the PNG step — not rasterising — was the cost:
`get_pixmap` 2–8 ms, PNG save 20–29 ms @96 dpi and **182–212 ms @300 dpi**, PNG decode
another 20–21 ms.  `_page_photo` now takes the pixmap bytes as PPM and builds the photo with
`PhotoImage(data=…)`; no PNG file is written.  The LRU is bounded by count (6) **and bytes**
(96 MB): a 300-dpi A4 photo is ~35 MB, so six of them would have been 210 MB; the budget
keeps at least the page on screen.

| step (pages40 fixture) | PNG path (1.31.0) | PPM path (1.32.0) |
|---|---:|---:|
| one photo @96 dpi, cold | ~41 (20.4 save + 20.2 decode) | **17.2** (`_page_photo`) |
| one photo @300 dpi, cold | ~232 (212.2 save + 20.2 decode) | **145.6** |
| same photo again (cached) | ~20 decode | **0.5** |

Note: the @300 PPM path still spends ~145 ms in Tk's decode of a 26 MB buffer; that is the
remaining cost, not the raster (6 ms).

Guards: `tests.test_preview_handling` — neighbour prefetch lands in the in-memory photo
cache (and writes no PNG), the byte budget evicts large photos while keeping one.
`tests.test_gui.TestGuiBuild.test_threaded_build_then_preview` checks the photo cache
instead of PNG files on disk.

### Verified
ruff clean; `mdprint audit` clean; `tests.test_preview_handling` 18 OK; `test_e2e`
`TestSheetRawReuse`/`TestPreviewRenderIsOnePage`/`TestPageCount` OK; `test_settings.LivePaneTest`
and the two preview GUI build tests OK (34 tests in that run, 1 skipped).

## 1.31.0

The remaining roadmap findings R1, R2 and R4–R9 — combined documents keep their PDFs and
pictures, print intent is checked before dispatch, scripts get a clean JSON stream, and the
stale Tk tests are fixed rather than excused.

### R1 — a combined build wrote its PDFs into the deleted merge scratch
`build_job`'s combine branch merged into a `TemporaryDirectory` and let `build_file` take its
output directory from `md.parent` — the scratch dir, removed on return.  The build reported
success with two logical pages and every advertised path (`print_pdf`, `job_path`,
`css_path`, `source`) was gone.  `build_file(..., outdir=)` now takes the destination
explicitly; `build_job` resolves it **before** entering the scratch dir (first input's folder
when no `--out`, an explicit `--out` untouched).  `BuildResult.source` is the first chapter
and a new `sources` list carries all chapters in order; the saved job already held the
original `inputs`.

### R2 — merged chapters lost their relative images
The merged Markdown lives in scratch, so `![red](pic.png)` resolved against scratch and
became a broken 14×16 icon while the build exited 0 with an empty asset list.  New
`mdprint/merge.py` resolves each chapter's local targets against **that chapter's** folder
before joining: inline images, `<img src>`, reference definitions and `![[image.png]]`
embeds.  Targets become root-relative URL paths (`/C:/…`, percent-quoted) — the two obvious
spellings both fail silently (`C:/…` is read as scheme `c:`; `file:///…` is rejected by the
markdown-it link validator).  A reference label a later chapter redefines is renamed
`label~N` in that chapter so it cannot inherit the first chapter's picture; a missing local
image warns `name: image not found: ref`.  `resolve_assets` strips the leading `/` before a
Windows drive letter, so `result.assets` lists both `pic.png` files again.  The bundle
README now lists every input in its rebuild command, and a combined bundle extracted
elsewhere — originals deleted — rebuilds both chapters and both pictures.

### R4 — print capabilities and media fit are checked before anything is sent
* `printout.CAPABILITIES` states what each backend controls.  The Windows shell print verb
  cannot choose a printer or a copy count: such a request now raises an actionable refusal
  for the dry run and the real dispatch alike, with zero calls to the OS verb.  A plain
  default-printer hand-off still works and is reported honestly (`paper: printer default`,
  `scaled: None`); the report carries `capabilities`.  `serve`'s `/print` shares the policy
  and turns the refusal into a 500 with the message.
* A finished PDF whose page is larger than the chosen stock (e.g. 216×303 mm from 3 mm bleed
  + trim marks on A4) is refused in `print_job_results` before the backend — dry run and
  execution agree.  The message names both sizes and offers larger stock at 100 % or an
  export without bleed/marks; mdprint does not scale.
* `plan_dict` gains `media_mm`, `bleed_mm`, `crop_marks` (alongside `trim_mm`) and a warning
  when the sheet outgrows the paper, closing the known gap noted in 1.29.1.

### R5 — JSON output contains prose
`build`/`print`/`check --json` now reserve stdout for one JSON document; progress, the human
summary, warnings, proof and bundle notes all go to stderr.  `print --json` emits a
versioned report `{version: 1, dry_run, builds, dispatch}` instead of silently changing the
build array.

### R6 — partial batches hid the failed input
Every failed result is now named on stderr with its reason (`missing.md: FAILED — …`) even
under `--quiet` and in JSON mode, while successful inputs keep their PDFs and the exit code
stays 1.  `print` dispatches nothing when any input failed to build.

### R7 — bounded watch reports success on failure
`watch --iterations N` returns the status of the last attempt (an exception, a `SystemExit`
or a non-zero build status all count); a failure followed by a recovery returns 0.  An
unbounded watch still survives errors and returns 0 on Ctrl+C.

### R8 — diff overstated what it checked
`pdfdiff.compare` adds `scope.checked`, `scope.not_checked` and `scope.raster` to the JSON
(legacy keys kept).  The human report now says *no differences in checked properties* and
prints both lists — a red rectangle replaced by a blue one on page 2 is pinned by a test as
"identical" structurally, so the wording can no longer be read as visual approval.

### R9 — settings tests: stale assertions and display-only failures
* `sheet.running_head*` rows belonged to the format group while sitting in the output
  `Sheet` tab; they are output fields now (presets already treated `sheet` as output).
* The binding test wrote the virtual `content.margin_mm` directly (slots → AttributeError);
  it now goes through `fields.set_value` and checks the resolved margins too.
* Two further obsolete assertions: `widows`/`orphans` defaults are `None` ("the style
  decides") — asserted via `effective_vars`; `effective_values` reports every row now, not
  only variable-backed sliders.
* The LivePane/ScrollFrame tests were written for an older Tk/layout: `make_app` withdraws
  the window (`winfo_ismapped` is 0 until `deiconify()`), `TEST_MODE` short-circuits the
  worker, the sync timer is 30 ms (not `after_idle`), and the live pane lives in the output
  column rather than as pane 0.  The readability audit now exempts the two non-paper inks
  (white glyph on the changed badge, the search wash) by exact fragment with a reason.

### Verified
ruff clean (`mdprint` + `tests`); `mdprint audit` exit 0, no big-module finding
(`merge.py` keeps `pipeline.py` at 811 lines); browser-free gate + combine/cli/plan/pdfdiff/
watch/bleed modules 336 tests OK (2 skipped); settings/check/serve/serve-print/bundle/
printlog/preflight 200 tests OK (1 skipped); `tests.test_preview_handling` 16 OK after its
worker/sample tests opt out of `TEST_MODE` (they stand in a fake PDF for the renderer, as
the live-pane tests already did).

**Pre-existing, not from this change** (reproduced on `b3890da` in a clean worktree):
`tests.test_gui` has 4 failures — the mode-change sheet-map/guide tests and two page-count
tests, all relying on the debounced plan that `TEST_MODE` switches off — plus one ERROR
importing `PIL.Image` (the bundled interpreter cannot load `_imaging.dll` here).  These are
the remaining display/Tk class from R9's follow-up, not regressions of 1.31.0.

## 1.30.0

R3: an explicit flag beats the base it is applied to — on every base, not on some. The test
suite `tests/test_cli_precedence.py` pins the matrix and the completeness of the one conversion
table that drives it.

### Presence tracking for flags

The parser now records which dests the user actually typed (`cli_support.OVERRIDES` lists every
build-flag dest that maps to a job field; `cli_support.supplied(args, dest)` answers the question).
Custom argparse actions (`_RecordStoreTrue`, `_RecordStoreFalse`, `_RecordStore`, `_RecordAppend`)
record presence on every parse; `_add_build_options` auto-applies `_RecordStore` to any argument
that does not specify an action, so new flags are recorded without extra bookkeeping.

### The replay branches apply every flag, not a subset

`apply_job_overrides` used to handle a subset of flags and checked them with truthiness, so a flag
whose value was 0 or False was silently dropped. It now handles every flag in `OVERRIDES` and uses
`supplied` to decide, so `--columns 0` and `--no-hyphenate` behave as explicit flags. The defaults
branch calls `apply_job_overrides` after `apply_sets`, matching the preset and job branches, so a
`--set` is beaten by an explicit flag on all three bases.

### Dashboard, not a doc

`planinfo.plan_dict` now includes `trim_mm` (the sheet's width and height in mm, rounded), so a
client that renders the plan can show the trim size. The `--job` help text mentions that a preset is
ignored when `--job` is also given, and `job_from_args`'s docstring states the rule in those words.

### Verified

ruff clean; audit clean on all five checks; `tests.test_cli_precedence` 14 tests OK; `tests.test_cli`
21 tests OK; `tests.test_check` 30 tests OK; `tests.test_preflight` 35 tests OK. Full suite unchanged
from 1.29.1's 16F/2E/3S (pre-existing Tk-environment failures, no new ones).

## 1.29.0

Bleed, crop marks, creep, and a print preflight — the four things a print shop checks that this
pipeline could not answer.

### Bleed and crop marks (`mdprint/marks.py`)
`sheet.bleed_mm` (0-10, default 0) and `sheet.crop_marks` (`off | corner | full`, default off).
The media/crop/bleed boxes grow by the bleed while the **trim box stays the requested paper**, and
the content is shifted so what prints still lands on trim. Marks are drawn outside the trim box only.
Measured on an A7 booklet on A4 landscape at 3 mm bleed: MediaBox 841.89x595.28 -> **858.90x612.28 pt**
(303x216 mm), TrimBox 841.89x595.28 at (8.50, 8.50), and mark paths 6 -> **14** (corner) / **18**
(full), with none intersecting the trim rect (asserted with an epsilon-inflated rect, because a line's
empty bounding box makes bare `Rect.intersects` return False). Annotations follow the shift.

### Booklet creep compensation
`sheet.creep_mm` (0-5, default 0), booklet modes only — a zine is one sheet with no nested leaves, so
creep there now produces a validation warning instead of silently doing nothing. Measured on an A5
booklet, 16 logical pages, creep 2 mm: per-sheet offsets **0.000 / 0.667 / 1.333 / 2.000 mm** from the
outermost sheet inward, back faces identical, direction always toward the spine.

### Preflight: fonts embedded, images at resolution (`mdprint/preflight.py`, `mdprint preflight`)
- Every font in the finished PDF is checked for embedding. Not embedded and not one of the PDF
  standard faces = **defect**; a base-14 face = warning (every RIP has it, PDF/X does not accept it).
- Every placed image gets an **effective dpi** = pixels over drawn size. Below 200 dpi warns, below 100
  is a defect (300 is the usual print target). Measured on a real build: a 50x50 px image drawn at
  120.1x119.9 mm computes to **10.6 dpi** and is reported as a defect.
- Two ways to see it: `mdprint preflight FILE.pdf` (readable report, `--json`, exit 0/1/2, and
  `--fail-on-warning`) and the normal build, whose warnings now carry the findings. A preflight crash
  is caught narrowly (PyMuPDF's read errors only) and reported as "preflight not possible (...)
  - font embedding and image resolution are unverified", never a traceback.
- A build with nothing to report is byte-identical in output to before.

### Real defects the two agents surfaced but could not reach (file ownership)
- **Bleed does nothing in `pages` mode**: `pipeline.build_file`'s fast path copies the logical PDF when
  the plan needs no imposition and has no cut lines, so a bleed/mark job never reaches `render_plan`.
  Needs `and not any(impose.bleed_settings(job))` in that condition.
- **`check.py::verify_cells` clips in trim coordinates**, so on a grown media box it measures the wrong
  region; every clip rect needs the bleed margin added.
- **`--set` is silently ignored whenever `--preset` or `--job` is passed** — `job_from_args` returns
  before `apply_sets` runs. That is how a `--preset ... --set sheet.bleed_mm=3` build first produced an
  unbled sheet.

### Verified
ruff clean; audit clean on all five checks; the 77 new tests (24 bleed/marks, 9 creep, 35 preflight,
9 label/other) pass; mypy **274** in 28 files, up 16 from 258 because of the two new modules (both
agents reported 258, each having measured before the other's module landed).

## 1.28.2

One mapping removed 25 errors, and the timing budget stopped measuring the wrong resource.

### The 25 KeyErrors were one bug
Making the settings tabs lazy was a deliberate startup win; `app.forms` stayed a **plain dict** that
only gains a key when its tab is built, so any late-bound read hit a missing key. New
`gui/formmap.py` -- a `MutableMapping` whose `__getitem__` asks the layout to build the owning tab by
the same path as opening it, and whose `_build_tab` pops `pending_tabs` first so a second lookup is a
dict hit. Iteration, `len` and the value views see **only built** forms, so filters and state
collection don't build 120 rows; `in` means "would a lookup work", with `is_built(section)` as the
explicit "already built" predicate instead of a lying `__contains__`; and a lookup does **not** replan,
so a mid-change caller isn't overwritten by `_collect()`.

Measured at app level with the Style tab never opened: build **54 ms** with 4 real rows, second read
**1-2 us** returning the same object, one key in iteration, and `update_idletasks()` **60.9 / 63.9 ms**
followed by **0.2 ms** on the next cycle -- it settles, no ratchet, which is exactly the idle-loop
danger this repo has been bitten by.

### What the KeyError had been hiding
- Two latent test bugs: the style tree read `item()["values"]` although the ids live in the iid, and a
  late-tab `effective` assertion named a CSS variable where a field key belonged.
- Two preset tests patched `gui_app.simpledialog` -- **never imported there**, so those patches had
  never done anything.
- `LOOK_PANE_MIN_W` 460 -> **512**: with late tabs finally showing their effective values, a slider
  measured 109 px, under the 120 px floor.
- `LayoutMixin` now inherits `GuiState` like every other mixin: **mypy 401 -> 258**.

### The timing budget now measures the right resource
My I/O hypothesis was **wrong** and the measurements said so: `_build_layout` 396 ms, Tk root +
realisation + first plan 674 ms, presets 17 ms, styles 4 ms -- **Tk-dominated**. The machine factor
therefore takes the worse of a CPU loop and a **12-row ttk window build** flushed through idle
(best-of-N, first call dropped as Tk warm-up). Proven both ways: an injected `sleep(0.8)` in
`_build_layout` makes the test **fail** (2.05 s against 1.62 s), and with 7 CPU hogs on 8 cores the
window probe yields factor 1.56 / budget 2.34 s, so a 1.68 s start **passes** -- where the old
CPU-only factor read 1.0 and would have failed it. A timing test that cannot fail is decoration.

### Suite
**981 / 18F / 29E / 3S -> 982 / 17F / 2E / 3S.** Twenty-nine bad ids removed (the 25 KeyErrors, the two
latent test bugs, the two dead `simpledialog` targets); the 19 remaining are pre-existing and unrelated.
One new id is a **flake**, not a regression: `test_reproducible ... become_identical` (PDF `/ID`
nondeterminism), which passes when its module runs alone.

## 1.28.1

A test that only asked whether five CSS variables were declared found a feature that did nothing.

### The real bug: dl_style=inline was a no-op
Measured on real PDFs, not read off the CSS: `inline` printed **byte-identical** to `block`, because
`display: inline` on the `dl` leaves `dt`/`dd` as block boxes. Fixed by styling the items --
`dt, dd { display: var(--mdp-dl-item-display, block) }`, emitted as `inline` only when
`dl_style=inline` — and re-measured: term and definition now share a baseline (39.16 / 39.16).

### The other four variables were a test gap, proven rather than assumed
| setting | printed result |
|---|---|
| `table_rules` none / rows / cols / all | **0 / 4 / 2 / 6** rule segments, **0.75 pt** each |
| `list_item_gap_mm` 0 -> 4 | definition baseline **9.00 -> 20.25 pt** (delta 11.34 = 4 mm) |
| `==marked==` | fill **#ffe9a8**, and follows `--mdp-highlight-bg` when forced to `#ff0000` |

The features worked; the variables were only *emitted when a setting differed*, so the
`var(..., default)` fallback was carrying them. They are now declared once in a `:root` block placed
**before** the style file and the generated override block -- deliberately, because `parse_root_vars()`
merges every `:root` with last-wins, so both of those still win.

### Two font tests renamed, not weakened
`check_stacks` warns only when **no** face in a stack is installed, since a shipped fallback still
prints. The two tests asserted the old rule, so they now assert the current one -- under names that say
so -- with the reason in the docstring. A test whose name states a rule the code no longer follows is
worse than a failing one.

### Two flaky gates removed
- `@needs_idle()` was a **coin flip**: six consecutive `_heavy()` calls returned `False, False, True,
  False, False, True`, so how busy the machine was decided whether a test existed. It now returns the
  test unchanged (the docstring says why not to reintroduce it), and `test_speed_tier` asserts it never
  skips.
- The Windows file lock was the build's **own scratch dir**: the Edge child can outlive
  `subprocess.run`, so `rmtree` raised at the `TemporaryDirectory` exit. Now `ignore_cleanup_errors=True`
  -- the same rule the merge dir and the throw-away render profile already use. 30 consecutive runs pass.

### Suite
**984 / 25F / 29E / 3S -> 981 / 19F / 29E / 3S.** Seven failures gone (the five contract subtests and the
two font tests); the count drop is 5 -> 2 tests in `test_speed_tier`, so nothing vanished. One new
failure -- `test_startup_and_first_plan_are_fast` -- is **not** a regression: A/B'd at the same moment,
HEAD failed 2 of 6 runs and the patched tree 4 of 6, on a box at 82 % CPU, with the real GUI start
measured at 0.58-0.74 s in both trees. It is the pre-existing coin flip the deleted gate was hiding, and
its real fix (in `_machine_factor`) was deliberately left alone as outside that change's ownership.

## 1.28.0

The four modules over 900 lines are gone, and `mdprint audit` is clean on every check for the first time.

### Split (all verbatim moves, seams measured with AST, spans deleted in descending start order)
- `cli.py` **1668 -> 518** + `cli_commands.py` 721 (the 24 `cmd_*` bodies) + `cli_support.py` 558 (the
  args-to-Job and report helpers). One new module would have been 1253 lines, so it became two.
- `gui/widgets.py` **2392 -> 838** + `formgrid.py` 723 (`FormGrid`) + `preview.py` 890 (`PdfPreview`),
  both moved whole and re-imported where they used to be defined.
- `gui/app.py` **1863 -> 626** + five section-aligned mixins (`build_ctl`, `preview_ctl`, `plan_ctl`,
  `look_ctl`, `inputs_ctl`) + `_state.py`.
- `mdrender.py` **1126 -> 416** + `renderstats.py` 57 + `mdpasses.py` 723. `RenderStats` moved **first** -
  that was the circular-import trap - because every pass needs it.

### mypy went down, and the reason is a trade worth naming
410 -> **401 errors in 28 files**, not up. Without help the mixin split *costs* roughly 350
`attr-defined` errors, so a `TYPE_CHECKING`-only `__getattr__` and a loose `GuiState` base absorb them.
That **weakens typing for the mixin surface** - the same limitation `layout.py` already had - and it has
zero runtime effect. Better a flagged shim than 350 new errors, but it is a shim.

### What the refactor taught, at the suite's expense
A pure move still changes what a module *names*, and that is invisible in a diff. The full suite caught
both: `app.py` had stopped re-exposing the `const` names and `StylePicker` that tests read as
`gui_app.AUTO_PREVIEW_CHARS`, and `tests/test_watch.py` patched `cli.cmd_build` while `cmd_watch` now
calls its own module's global. Both fixed by **re-exporting** - which is the rule that made the whole
thing safe in the first place.

### Verified
- `mdprint audit`: **big modules 0** (was 4), silent excepts 0, spec/table drift 0, unread settings 0,
  guides 0. `ruff` clean. `mypy` 401 over 63 source files. `doctor` healthy.
- Every `mdprint` module under 900 lines; a fresh process imports all twelve new modules **and** every
  re-export from the old paths; the narrow GUI and renderer suites pass, as does `test_golden_pdfs`.
- Full suite: 984 tests, **19F/29E/3S** against a freshly measured baseline of 19/28/3 - one new failure,
  `test_pages_a4_three_columns`, a Windows file-lock flake in the pipeline that passes standalone.

## 1.27.1

The style list was empty, and the reason was one attribute with two owners.

### Fixed
- **The GUI's style list showed nothing** (`_style_ids == 0`, no family grouping). Root cause, found by
  measurement: `self.var_filter` was assigned **twice** — the style-gallery filter box in `_build_left`,
  then the **look-settings** box in `_build_right`, which runs last and therefore won the name. Every
  style-list method read that attribute, so the style list was being filtered by the *settings* search;
  `destroy()` then persisted it as `style_filter`, and `_restore_sidebar_state` replayed it as the style
  needle on the next start. With the suite's shared `gui.json` that needle was `caption_numbers` from
  `test_gui_filter`, so nothing matched and the list came up empty — which is why the regression only
  appeared when two suites ran in one process.
- Fixed by giving the style list its own variable (`var_style_filter`) and pointing the five style-list
  call sites at it; `var_filter` stays the settings filter. Side effect worth having: **the style filter
  box now actually filters** — it had been reading the settings variable all along.
- **The slider row-fill assertion** (`1234 != 1229`): not wrong arithmetic, but a **one-grid-pass lag**.
  After a resize the pane's canvas reports the new width and `_fit_sliders` sizes the scale from it
  (`length=1234`) *before* Tk re-runs the row's grid, so the row is still the old width (1348) and the
  trailing "value in force" readout is clipped by exactly those 5 px
  (`1234 + 119 - 1348 = 5`). The product-level fix — re-fitting on the form's own `<Configure>` —
  **triggers the documented Tk idle loop** and was reverted; the test now forces the pending grid pass
  before reading the row, with a comment naming the 5 px. The tolerance was not widened.

### The GUI suite is the red area, now named
- The full suite, before and after: **984 tests, 27F/29E/3S → 25F/28E/4S** — the two style-list failures
  gone, nothing new added. The one flip (ERROR -> skip) is `@needs_idle()`, which skips at import when
  CPU load is above 65 %; the after-run was simply heavier (1114 s vs 919 s), which is itself a fragile
  test worth knowing about.
- Every remaining failure and error is now listed by test id and module. They cluster in `tests/test_gui.py`
  and `tests/test_settings.py`, and two groups stand out as worth fixing next: the **CSS-variable
  contract** failures (`--mdp-dl-display`, `--mdp-highlight-bg`, `--mdp-item-gap`, `--mdp-table-rule-h`,
  `--mdp-table-rule-v` — variables added by the finishing-options work that are used but not declared or
  emitted) and the **font-warning** expectations, which date from before `check_stacks` was changed to
  warn only when *nothing* in a stack is installed.

## 1.27.0

The look sidebar is usable at the size the window opens in.

### Fixed
- **A slider row is now fully visible at the default window size**, which it was not. Measured at
  1600x950: the look pane went **253 → 475 px**, a slider from **59/60 px → 160/160**, the narrowest
  slider from **33 → 134 px**, and the reset button from **unmapped → mapped**. The preview paid for it
  (centre 734 → 542 px); the map and the log are essentially unchanged. The look pane is capped at 45 %
  of a narrow row so the preview can never vanish — that cap and the weights are constants, and are the
  knob if the balance wants moving.
- **The defect had been hiding behind a skip.** The test that states it — in
  `tests/test_settings.py::SliderWidgetTest`, not the `test_gui.py` path the brief guessed — was
  *skipping* because the sidebar was too narrow to satisfy its precondition, so it never failed and
  never warned. It now runs and passes. A new guard, `tests/test_pane_widths.py`, asserts every
  look-sidebar slider is mapped, at least 120 px wide and inside its pane, at an explicitly asserted
  1600x950 — it fails rather than skips, so this cannot hide again.
- **Cause:** the layout comments claimed the PanedWindow "hands out space by weight (centre 5 : look 4 :
  output 3)". It does not — ttk allocates `request + leftover x weight/sum`, so when the total request
  over-subscribes the row the *higher-weight* pane shrinks most. Raising the look pane's request from
  240 to 370 px only moved it from 253 to 287. The fix sets the sashes from the weights, giving the look
  pane `max(its share, its request)`, and **stops the moment the user moves a sash** — a resize must
  never undo a hand-picked split. The comment is corrected too.

### Correction to the estimate that started this
- A usable slider row needs about **467 px here**, not the ~370 the brief assumed: this environment's Tk
  scaling (1.334) widens the label column to 138–167 px, and the **"value in force" column added in
  v1.20.0** takes a further ~51 px. The feature that shows what an unset setting will use is part of why
  the sidebar ran out of room.

### Verified
- ruff clean; `mdprint audit` unchanged (silent excepts 0, guides 0); the regression net
  (`test_gui_filter`, `test_preview_tools`, `test_plan_diff`) 34 tests OK; `tests/test_gui.py` exactly at
  its known baseline of 5 failures / 25 errors; `tests/test_settings.py` 15F/4E → **14F/4E**, a strict
  subset; and `update_idletasks()` returns immediately — no idle loop, which was the specific danger
  this change was warned about.

## 1.26.0

A preview you can work in, and page labels that make the output a book.

### Added — the preview (five improvements)
- **A page navigator**: `page / total` for the current source, an entry to jump to a page, and
  Home/End/PageUp/PageDown on the pane. With no document it disables itself rather than pretending.
- **Ctrl+F search** of the rendered pages, which was the biggest hole in the pane and a proof-reader's
  first action: hits are counted (`1 of 3`), the view jumps to the hit's page, the rectangles are drawn
  on the canvas at the current zoom, and Escape clears them.
- **Print from the preview**, through the *one* shared print path (`cli.print_job_results`) that
  `mdprint print` and `serve`'s `/print` also use — and it sends the **print** PDF, never the reading
  copy. A test asserts which file was handed over, because that is the mistake worth preventing.
- **Changed pages since the last build**, reusing today's `pdfdiff` rather than a second comparator:
  the status area reads `2 of 6 pages differ from the last build` and the changed pages are marked.
- **A label that says what the pane is showing** — `Print sheet · imposed — this is the sheet that
  prints` / `Reading copy · not imposed` / `Type sample · NO imposition`. The live pane is a type
  sample *without* the imposition, and until now nothing said so plainly enough; a user who reads a
  sample as a proof prints the wrong thing. This is the cheapest of the five and the most valuable.

### Added — PDF page labels
- `sheet.page_labels` (`off | frontmatter`, **off by default**): front matter reads i, ii, iii and the
  body restarts at 1. The boundary is not invented — it comes from the resolved outline, the same map
  the table of contents and the running head already use.
- `{page}` in a running head and the `page_numbers` footer print the **label** when this is on, and are
  byte-identical to before when it is off. `cover_page` leaves the cover unnumbered rather than
  corrupting the tree, and a watermark or overlay preserves the labels.
- A document with no front matter labels **nothing** and says so in the build warnings, rather than
  labelling the whole document as front matter. Verified by accident in review: a one-page document
  reports *"nothing was labelled — no front matter was found before the body"*.
- PyMuPDF 1.28.2 supports writing and reading page labels, so the tests read them back from the
  finished PDF (`get_page_labels()` → i, ii, iii, 1) plus a raw `/PageLabels`-in-bytes check.

### Verified here
- ruff clean; `mdprint audit` unchanged (silent excepts 0, spec/table drift 0, unread settings 0,
  guides 0); 42 tests green across page labels, preview tools and running heads; and one real build
  of my own confirming the honest no-op path end to end.

## 1.25.0

Four tools for telling whether a change did what you meant: PDF diff, preset diff, a print-run log, and a structure lint.

### Added — mdprint diff a.pdf b.pdf
- Compares two finished PDFs: page count, page size(s), per-page extracted text with whitespace collapsed,
  the **first differing page named** with a short unified diff of it, the embedded fonts of each, and a
  page-1 vector-drawing count as a cheap guides/marks canary.  Exit 0 when identical, 1 when they differ,
  2 when a file cannot be read — and it says which.  `--json` supported.
- This is the comparison that had to be rebuilt by hand three times while the recent layout work was done.

### Added — mdprint preset diff a b
- Which settings two presets actually disagree about, both values shown, driven off the field table the four
  front ends already share — so virtual rows compare too, and there is no second list to drift.  Works
  built-in to built-in and built-in to custom; an unknown name gets the CLI's near-miss suggestion, not a
  traceback.  `--json` supported.

### Added — the print-run log
- One record per build (timestamp, input, mode/style, logical pages, sheets, engine, settings digest via
  stable_digest) and one per actual print.  mdprint printlog reads it back with --tail N and --json.
  MDPRINT_PRINTLOG points it elsewhere; the test suite sets it to its own scratch so the real log is never
  touched.
- **It cannot break a build**: pointed deliberately at an unwritable path, the build still exits 0 and writes
  its PDF, and the failure is a warning on stderr from a specific OSError — not a swallowed exception.  This
  repository was swept of 59 of those, and this is the pattern that replaces them.

### Added — mdprint lint
- Flags what a reader will hit, each with file:line and a one-line reason: a heading level jump, a duplicate
  heading, a figure or table referenced but never defined (reusing the renderer's own reference_warnings, so
  lint and the printed page agree), a footnote referenced but never defined, an uncaptioned table in a
  document that numbers captions, empty image alt text, and a section with no body text.
- Two classes: **error** for reader-visible breakage, **note** for the merely-unused (an unreferenced caption
  label, an unused footnote definition).  Notes never affect the exit code.  Exit 1 on errors, 0 on a clean
  document.  `--json` supported.

### Verified
- ruff clean; mdprint audit unchanged (silent excepts 0, spec/table drift 0, guides 0); 41 tests green across
  the four new suites.  Re-run here by hand: preset diff on two built-ins, a print log with two real builds
  (two distinct setting digests), and lint over a deliberately broken document reporting 6 findings with
  lines and reasons.

## 1.24.0

Six features: the plan as a decision tool, four CLI additions, and per-language typography.

### Added — the GUI plan diff
- The plan summary under the sheet map is now a **before/after diff** against the last settled plan:
  change a setting and it reads `since last build: sheets 2 → 4 · blanks 0 → 2`, showing only the
  figures that moved, with the new value last.  `planinfo.py` gained `plan_changes`, `diff_line` and
  `summary_with_diff`; the baseline seeds on the first refresh (startup) and a build settles it.  No
  new control, and the map's is untouched.
- **Proven not to render**: the test wraps `render_first_sheet`, `render_first_page` and `build_file`
  in call counters and asserts `{sheet: 0, page: 0, build: 0}` — the diff appears with the renderer
  never called, which is the whole point of it.
- Note: the brief's example read `4 sheets → 2 sheets · blanks 0 → 0`; the implementation uses the
  compact `sheets 4 → 2 · blanks 0 → 2` (label first).  One line to flip if the other reads better.

### Added — `serve`'s `/print`
- `GET /print` sends the last built PDF to a printer, through **one shared print path** with
  `mdprint print` (`print_job_results`) rather than a second copy of it.  `--printer` and `--copies`
  on `serve`.  404 before anything is built; a failing printer reports 500 with the reason and no
  traceback.

### Added — `mdprint explain <key>`
- Answers "why is this value what it is?": the value in force, **the layer that decided it** (a job
  override / a preset / the style / the base default), its CSS variable, what each other catalogue
  style would give, and which front ends expose it.  A virtual key says plainly that it has no single
  source.  Built on the `(name, value, source)` triples `cssbuild` already returned and nobody could see.

### Added — the last-build delta and `--bundle`
- Every build keeps the previous `*.job.json` as `*.job.prev.json` and reports the settings that
  changed since: `! changed since the last build: pages_per_sheet 4 → 2`.  Cosmetic keys (inputs,
  output_dir, open_after) are ignored, and nothing is said when nothing changed.
- `mdprint build x.md --bundle out.zip` writes one artefact: the input(s), every referenced asset, the
  CSS actually rendered, the job JSON and a README saying how to rebuild.  Relative member names, so
  an extracted bundle rebuilds with `mdprint build <input> --job job.json`.

### Added — per-language typography (`content.smart_quotes`, off by default)
- Straight quotes become the correct pair for the document's language: `„…“` / `‚…‘` in German,
  `“…”` / `‘…’` in English, with `--` → dash.  The language is read from the value the renderer
  already resolved (front matter `lang`/`sprache` → the job field → English), reduced to its primary
  subtag, so there is no second source of truth.
- It skips what must not be touched — fenced blocks, inline code, link and image destinations and
  titles, autolinks — by reusing `dialects._transform_outside_fences`, and a line that is *only*
  structure (a thematic break, a setext underline, a table delimiter row) keeps its dashes.  An
  unsupported language is a no-op **plus** a note on `reference_warnings`; silence would be worse.
- Verified on the printed page, not just the markup: the same source under `lang: de`, `lang: en` and
  no language, with quotes in prose, in a code span and in a fence.  With the setting **off** the
  emitted markup is byte-identical to before (sha256 compared), and the golden-PDF suite stays green —
  which is the guard that an opt-in feature stayed opt-in.
- `docs/SETTINGS.md` regenerated, so the generated reference cannot drift from the field table.

### Housekeeping
- One stray unused `import os` was removed from `pipeline.py` by the agent working on the GUI (it was
  the only thing failing the repo-wide ruff gate and was not in HEAD); ruff is clean and the affected
  suites pass.

## 1.23.0

The plan everywhere, the Tk loop actually fixed, and a portable standalone exe.

### Added — the plan in every front end (item 6)
- **`mdprint/planinfo.py`** — one implementation of the plan: `plan_dict` (the JSON shape), `plan_warnings`
  (font stack + sidenote/column checks) and `summary_line`.  `serve`, the CLI, the GUI and the TUI all
  call it, so the four front ends cannot disagree about what a setting does.
- **`mdprint plan --json`**, and the text plan now carries a summary line
  (`16 sheets · 16 pages · 0 blanks · 2 warnings`) plus a `Warnings` block — the same warnings a build
  would report, with no render paid for.
- **GUI**: a one-line summary under the Imposition-plan map, clickable for the full text, with the
  warnings visible beneath it.  **TUI**: the same one-liner and warning list lead its plan pane.

### Fixed — the Tk idle loop, at the root (item 4)
- The +1 px ratchet is gone **and the scale still fills its row**: `FormGrid` now finds its `ScrollFrame`
  through the master chain and binds the **scroll canvas** (whose width is the pane's, and never changes
  when a row's content does) instead of the content-sized holder.  The slider's room is computed from
  `grid_bbox` plus the row's other children measured at runtime, so there is no constant to drift out of
  date — `SLIDER_CHROME` is gone.
- Measured: `tests/test_gui.py` runs **68 tests in 112 s with 0 hangs** (it used to hang); the two
  GUI-construction classes that stalled (`tests/test_fonts.PickerTest`, `tests/test_gui.BuildWorkerSnapshotTest`)
  and `tests.test_settings` all reach their summary line now.  The remaining failures there belong to
  in-flight edits elsewhere, not to this change — the old binding clamped identically.
- `tests/test_slider_width.py` guards it: the scale must fill ≈ `row_width − chrome`, follow a resize,
  and `update_idletasks()` must **return** with the settings store redirected.

### Added — a portable standalone exe
- **`packaging/`** (spec + `build.sh` + frozen launcher + icon) builds both forms: `dist/mdprint.exe`
  (one file, **38 MB**, ~3.5 s to start while it re-extracts) and `dist/mdprint-portable/` (**76 MB**,
  ~0.5 s).  Verified from outside the repo: `--version`, `--help`, `styles`, `doctor`, and a real
  `build --mode nup` whose PDFs were opened with PyMuPDF (imposed A4 sheet + reading copy).
- **`mdprint/paths.py`** resolves resources frozen-or-source, and `styles.py` uses it — the bundled CSS is
  found under `sys._MEIPASS`, proven by a build whose emitted CSS starts with the base stylesheet.
- Two packaging traps fixed: PyInstaller resolves `--add-data` sources against the **spec directory**, and
  Textual lazy-imports its widgets so they must be collected explicitly (`_tab_pane` was missing).
- The exe ships the package sources as data so `mdprint audit` inside the bundle reports the same numbers
  as a source checkout.

### Fixed — found by the exe, and it mattered
- **A cp1252 console killed every build.**  The progress lines contain an arrow, a UTF-8 terminal prints
  it happily, and a non-UTF-8 Windows console raised `UnicodeEncodeError` *inside* the render — the CLI
  died outright.  Fixed at the stream (`sys.stdout/stderr.reconfigure(encoding="utf-8", errors="replace")`
  at the top of `main()`, guarded), verified by forcing `PYTHONIOENCODING=cp1252`: exit 0, PDFs written.
  A packaged exe meets such a console far more often than a developer terminal does.

### Known limits
- The exe needs **Edge or Chromium on the machine** for the CDP renderer — it cannot be bundled, and
  `doctor` says so plainly when it is missing.  WeasyPrint is deliberately excluded (you asked to skip it),
  so it is not a fallback inside the bundle.  One-file PyInstaller exes commonly trip antivirus heuristics.

## 1.22.0

Every swallowed exception accounted for, the Figure: line made visible, and the Tk loop explained.

### Fixed — the silent-except sweep (item 3)
- **59 `except: pass` sites → 0 unexplained.**  Each got one treatment, never a widened exception:
  narrowed to the exception that can actually occur (Tk teardown → `tk.TclError`, an optional
  import → `ImportError`, the TUI's `query_one` → `NoMatches`), reported onto a surface that already
  exists where the failure is interesting but ignorable (`self.log.write`, `_startup_warnings`), or
  kept as a deliberate `pass` **with a one-line reason** — 54 of those remain, and the audit now
  counts only *unexplained* passes, with its budget set to 54.
- `mdprint audit` therefore reads **`silent excepts: 0 (budget 54)`**, and its only remaining hard
  failure is the pre-existing "4 modules over 900 lines".  A tool that reports a number you can
  drive to zero is worth more than one that reports a number nobody owns.

### Fixed — a bare `Figure:` line now says so
- mdrender lifts a `Figure: ...` line out of the flow only when an image line precedes it, which is
  right: with no image above it, the line belongs to nothing and stays text.  It used to do that
  **silently**, and `@fig:name` then resolved to `?` with no explanation.  It now appends to
  `RenderStats.reference_warnings` — the same list the unresolved-reference warnings use — so the
  author is told.  `tests/test_figure_lines.py` covers the bare line, a line under an image, and a
  `Table:` caption above a table.

### Diagnosed — the Tk idle loop (item 4)
- **Cause found: a +1 px-per-pass ratchet in `FormGrid`'s slider rows.**  The row derived the scale's
  `length` from the width of its own holder, while `SLIDER_CHROME = 118` undercounted the real 119 px
  of chrome — so `length := (length + chrome) - 118` grew by one pixel every idle pass, forever,
  and `update_idletasks()` never returned.  It needs the holder to be content-sized, which it is
  inside a `ScrollFrame`.  Evidence: a per-round width trace (holder 199→200→…, scale 80→81→…),
  neutralising `SLIDER_CHROME` makes it return, removing the binding makes the window return in
  ~0.3 s.  The theme correlation is explained too: the dark theme's end-of-init re-theme walk re-lays
  the tree first, which is why the real `gui.json` survived while the redirected (default-light) one
  hung. The [historical Tk idle-loop notes](https://github.com/hemsteck/mdprint-tui/blob/d1ba97d/docs/TK-IDLE-LOOP.md) have the minimal reproduction, the evidence and the eliminated list
  (scrollframe re-arms, option DB, named fonts, one-window-per-process, PanedWindow).
- **The patch in that document is deliberately NOT applied.**  Deleting the binding does fix the loop
  — the 98 tests that used to hang now run in 46 s — but it breaks **53 slider tests**, because the
  scale then stays at whatever width it was born with.  The correct fix is to drive the length from
  the `ScrollFrame`'s canvas width (which does not depend on the slider, so there is no feedback)
  rather than from the content-sized holder.  Stated here so the next session does not re-derive it.

## 1.21.1

A sheet that has to be cut, gets cut.

### Fixed
- **`Guides=style` ignored a booklet's own cut lines.**  A DIN A7 booklet printed on A5 is 4-up: the
  sheet is folded once and then **cut apart** into its four panels.  The rule drew only folds
  whenever the mode was booklet, so the printed sheet could not be separated — `mdprint audit`
  reported it as "4 cut line(s) but style gives 'fold'", and after this change that same audit line
  reads `guides: 0`.
- The rule now asks the *plan*, not the mode: **if the plan says "cut here", those cuts are drawn**.
  A booklet plan with nothing to cut is still folds only; `pages` and `nup` still draw nothing,
  because they emit no cut lines.

### Tests
- `tests/test_guides.py` — the 4-up booklet case, the A7-on-A5 case by name, a plan with nothing to
  cut, and labels still drawing their cut grid.

## 1.21.0

mypy configured, the first self-audit tools, and a golden-PDF regression suite.

### Added — measurement (item 1)
- **`[tool.mypy]`** in pyproject.toml: `python_version = "3.10"` (the project's floor), `files =
  ["mdprint"]`, `check_untyped_defs`, `ignore_missing_imports`, deliberately **not** `--strict` yet.
- First slice cleared: **395 errors → 385** across the modules one workstream owned — `pdfops.py`
  (index loops instead of iterating a `fitz.Document`, whose stubs have no `__iter__`), `dialects.py`
  (narrowing a `str | None`), `serve.py` (`last_result: BuildResult | None`). **No `# type: ignore`
  was used** — every fix is a real annotation or narrowing. 388 errors remain across 22 modules,
  measured after this round's new module landed.
- `docs/MYPY.md` — the config, before/after totals, a per-module table and the five largest
  remaining clusters, so the next slice is a decision rather than an exploration.

### Added — the tools that keep saying it (items 2, 7, 8)
- **`mdprint audit`** — six measurements with the reason each matters: silent excepts, modules over
  900 lines, spec/table drift, unread settings, the first installed font face per style, and modes
  whose cut lines the `Guides=style` rule does not draw. `--json` for machines, exit 1 on a hard
  failure, budgeted so it can tell "worse" from "the same".
- **`mdprint doctor`** now ends with a health block — renderer, fonts, settings store, audit — and
  prints `unknown` rather than guessing when a check cannot be answered.
- **`mdprint settings --docs`** generates `docs/SETTINGS.md` from the field table: 156 settings,
  key/label/kind/default/help, grouped by section. Generated, so it cannot drift; the default comes
  from the same `spec_default()` the GUI shows on an unset row.
- The guides rule moved to `impose.resolve_style_guides(plan, geom)` — the renderer and the audit
  call the same function, so the audit cannot disagree with the printer.

### Added — the regression suite (item 5)
- **`tests/test_golden_pdfs.py`** + `tests/golden/` — 8 small fixtures, each built in `pages` and
  `labels` mode, compared against generated expectations on four summaries: page count, page-1
  vector-drawing count, a distinctive word's occurrence count, and the first 2000 characters of
  text with whitespace collapsed. `MDPRINT_UPDATE_GOLDEN=1` regenerates; a failure names the first
  differing line and shows a diff. Four bugs from this project's own history would have failed it
  on day one (a caption printed twice, a span dropped from the print, a doubled page offset, a
  chapter map that stopped at the last heading).

### Found by its own new tools, not yet fixed
- **`audit`: booklet mode emits 4 cut lines but `Guides=style` resolves to `fold`, not `fold+cut`**
  — so a booklet's sheets are folded but never cut.
- **The golden suite: a bare `Figure:` line with no image above it stays a literal paragraph**, and
  `@fig:` then resolves to `?`. Same class as the double-printed caption: a caption line that
  silently degrades.

## 1.20.0

An unset setting now says what it will actually use.

### Added
- **Every unset row shows the value in force**, in grey, set off by an arrow (`→ 18mm`).  An empty
  box means "the style decides", and that was invisible: the same empty box is 18mm in one style
  and 24mm in another.  Sliders already parked at the value and named it; now an enum, a text box
  and a checkbox do too.  The note appears when the row is empty, disappears the moment the row has
  a value of its own, and follows its row when the settings filter re-grids everything.
- `fields.effective_values` reports **every** field, not just sliders — from the CSS variable table
  when the field feeds one, and otherwise from the spec.
- `fields.spec_default(key)` — the default a fresh job starts from, read from `__init__`'s
  signature.  It has to be read that way: the spec classes use `__slots__`, so `getattr` on the
  *class* hands back `<member 'paper' of 'SheetSpec' objects>` instead of `A4`.  A virtual row (a
  view over two spec fields), a list-valued default and a top-level job attribute all answer "" —
  a blank note beats a wrong one.  (A virtual row can still be reported through its variable: the
  two answers differ on purpose.)

### Tests
- `tests/test_effective_defaults.py` (15 tests): spec defaults for content/sheet/css keys, the
  virtual and list and top-level refusals, the descriptor trap, non-slider reporting, and the note
  itself — appearing, disappearing, and travelling with its row through a filter.
- Three of those tests were wrong before the code was: `content.columns` is 2 in a default job (not
  empty), a `BooleanVar` is not a text row, and a virtual key *may* be reported through its
  variable.  Each was fixed by making the test pick rows by kind rather than by name.

## 1.19.1

Label cut lines, and the Tk idle loop pinned one layer deeper.

### Added
- **`_plan_labels` emits the grid's cut lines** — one per cell boundary, between the cells and never
  at the sheet's edges, in the same `{kind, orientation, at-fraction}` shape the fold modes use — and
  the `Guides: style` rule learned that labels are a cut grid, so the default is `fold+cut`.
- Verified on the PDF rather than the plan: a sheet with guides draws **8 more paths** than the same
  sheet without (the 21 labels' own content draws too, so a comparison is the assertion that means
  something — asserting "nothing is drawn with guides off" failed on that 21).

### Investigated, and pinned one layer deeper
- The Tk idle loop under a redirected `MDPRINT_GUI_SETTINGS`/`MDPRINT_FONTS` **is not in our
  callbacks**.  Instrumenting Tk's own schedulers (`after`/`after_idle`, counted per call site,
  raising at 40) and every `<Configure>` on every widget: the pump never returns and **no Python
  callback exceeds 40 registrations** — the earlier 1696 re-arms of `ScrollFrame._on_inner` are gone
  (the guards fixed those) and the residual loop runs entirely inside Tk's geometry machinery.  So
  the next session should look at geometry propagation (PanedWindow + canvas scrollframes), not at
  Python code.  That is the whole value of the measurement: it rules the obvious suspect out.

### Fixed
- The guides test's first assertion was wrong in the same way several earlier ones were: it asserted
  an absolute ("nothing is drawn") where only a comparison is meaningful.

## 1.19.0

Sidenotes — and a measured limit on what Chromium will print.

### Added
- **`content.sidenotes`** (off by default) — `^^[like this]` becomes a small note beside the line
  that raises it.  The marker is deliberately **not** `^[like this]`: markdown-it implements that
  as pandoc's *inline footnote*, and it keeps working as one.  One caret and two carets cannot
  collide, so no rule ordering is involved.
- `content.sidenote_side` (`right`/`left`) — Chromium cannot know which page is the outer one, so
  the side is a choice rather than "outer".
- `content.sidenote_width_mm` — the note's width; the body's own numbers.
- The note's text is parsed as inline markdown, so emphasis, code and links inside it behave, and
  the closing bracket is found by bracket depth, so `^^[see [the table] above]` closes correctly.
  An unclosed `^^[` is left as written.
- `pipeline.sidenote_warnings(job, geom)` — a note that would squeeze the line beside it to a
  sliver is reported on the build, against the column the layout actually resolved.

### The limit, stated plainly
- A note **cannot hang in the page margin** with this renderer.  The first implementation did the
  obvious thing — a float with a negative margin — and Chromium **dropped it from the PDF
  entirely**: the span was in the markup (and counted), and absent from the printed page.  A float
  cannot leave its multi-column container (`main { columns: … }`), and there is no overflow rule to
  blame.  The note is therefore a float **inside** the column, which does print.  Hanging in the
  outer margin is a WeasyPrint `float: footnote` job.
- **Where** in the column that float lands is not yet explained: it measured ~60 pt short of the
  column's right edge.  The test asserts presence, not position, and says so — a second guess was
  not made.

### Fixed
- The first version of the sidenote check read `content.margin_mm`, which is a **virtual** key that
  no `ContentSpec` has, so it would have silently compared against zero and never fired.  It now
  reads the resolved column width.  (Third time this session that a check read a field that does
  not exist — the class of bug worth watching for.)

### Tests
- `tests/test_sidenotes.py` (13 tests): off by default (and the documented surprise — with the
  feature off the doubled caret degrades to a literal caret plus a footnote, because the footnote
  plugin reads the second caret), the float and its inline width, the side, the width being the
  user's number, `^[…]` still a footnote, nested brackets, an unclosed note, inline markdown inside
  a note, counting, the squeeze warning, silence when it fits — and one real build proving the note
  reaches the printed page.

## 1.18.0

Labels/cards mode, and the skill's body split into topic references.

### Added
- **`mode="labels"`** — one card printed in every cell of a bought label grid: address labels, name
  badges, business cards.  The number that decides the sheet count is **how many labels were asked
  for**, not how many pages the document has: a one-page document and 70 labels is a legitimate
  request, and deriving the sheet count from the page count would print one label and twenty empty
  cells.  So `sheet.label_count` (new) is the count, the grid comes from `pages_per_sheet` exactly
  as in N-up (21 → 3 × 7 on A4, and now the *default* for this mode), and a partly-filled last
  sheet is padded rather than cut off.  `cards` and `badges` are accepted as aliases, and the mode
  is available everywhere the others are because the CLI (`--mode`), the GUI picker and the spec
  validation all read `spec.MODES`.
- Verified on the printed page, not just in the plan: 70 labels at 21 per sheet print **four PDF
  pages holding 21 / 21 / 21 / 7** copies of the card — the imposer really does place the same
  logical page in every cell.
- Cut lines are noted in the plan (`cut on the grid lines`) but not yet drawn; the label grid is
  a cut grid, and drawing the guides is the next step for this mode.

### Changed
- The **`mdprint-print-pipeline` skill's body went from 99,993 characters to ~4,900 (76 lines)**.
  Every one of its 18 topic sections was moved *verbatim* into a per-topic `references/*.md` file
  (five new ones: presets-and-locks, themes-and-font-browser, the-option-surface,
  tables-and-layout, architecture-and-preview), and the body now carries only the always-on rules
  — verify by measurement, English only, one field table for all four front ends — plus an index of
  the 19 references.  Nothing was summarised away: each moved section is marked
  `<!-- moved from the skill body, kept verbatim -->` so a later pass can merge it with the
  condensed text the references already had.  A skill body is loaded in full on every use, so 99 KB
  was being paid for a handful of rules that apply to every task.

### Fixed
- `pipeline.default_pages_per_sheet` returned `None` for labels, so the mode had no sensible default
  grid; A4/A3/Letter now default to 21.

### Tests
- `tests/test_labels.py` (9 tests): the mode and both aliases are known, 70 labels are four sheets
  of 21 (padded to 84), **every cell holds page 1** (never "page 5"), the last sheet is 7 filled
  and 14 empty, the grid is reported in the plan's notes, no count means exactly one sheet, the
  default grid is 21, and two real builds — 20 copies on one sheet, and 21/21/21/7 across four.

## 1.17.0

The settings filter, and two real defects found while testing it.

### Added
- **A filter box over the look settings.**  The 120 rows are spread over five tabs, so finding one
  meant knowing which tab it lived in.  The box matches the setting's **key**, its **label** and
  its **help text** (`table_rules`, `Caption numbers`, `columns` all work), several words must all
  match, and it filters **every tab at once** — building the tabs whose rows had not been built
  yet, because a search that quietly ignored three tabs out of five would be worse than no search.
  A tab with nothing to show switches to the first tab that has something.  The status reads
  `7 of 120`, or `nothing matches — Escape clears`.  Typing is debounced by 120 ms (re-gridding a
  hundred rows per keystroke is visible jank), and the matches are **re-gridded into consecutive
  rows** rather than merely hidden — a search that leaves a screenful of gaps is a search you
  scroll through instead of reading.
- `FormGrid.filter_rows(needle)` and the window-level `filter_settings()` / `clear_settings_filter()`
  are public, so the TUI can use the same matching later.
- An unknown `--set` key now falls back to a fuzzy match when the substring search finds nothing:
  `content.table_rulez=cols` answers with *four* suggestions instead of none.

### Fixed
- **`ScrollFrame` could starve Tk's idle pump**, so `update()` and `update_idletasks()` never
  returned, the window span at 100% of one core, and this project's GUI tests stalled.  Measured
  with a loop probe that counts registrations per call site: **1696–2103 re-arms of
  `ScrollFrame._on_inner`** before the probe gave up.  Three changes: the scrollregion sync is
  applied only when it **changed**, the inner frame's width is only set when it **differs**
  (setting it unconditionally re-laid the rows out, which fired the `<Configure>` that caused it),
  and the coalescing moved from `after_idle` to a 30 ms timer so an event that resizes as a side
  effect of its own layout can no longer re-arm it inside the same idle cycle.
- **`FormGrid.row_widgets` read its layout from `grid_slaves()`**, which lists only the widgets Tk
  is currently managing — so once a row had been hidden, its widgets were invisible to the next
  read and the row could never come back (measured: 1 of 11 rows restored when the filter was
  cleared).  The layout is now captured once, before the first filter.

### Known, and honest about it
- Constructing the window while `MDPRINT_GUI_SETTINGS`/`MDPRINT_FONTS` are **redirected** still
  spins Tk's idle pump: with the redirect in place `update_idletasks()` does not return, without it
  the identical sequence returns in 0.5 s.  The suite has been stalling on this for several rounds
  (`tests/test_gui.py` `PickerTest`, `tests/test_settings.py`).  The trigger is pinned to the
  redirect; the mechanism is **not** explained yet.  `tests/test_gui_filter.py` constructs its one
  window with those two variables restored, and says so in the docstring.

### Tests
- `tests/test_gui_filter.py` (12 tests).  Row level: every row shown and in order to begin with,
  a term matching key/label/help with everything else hidden, matches compact from row 0, several
  words ANDed, a full key finding exactly one row, a word from the help text finding its row,
  nothing matching showing nothing, clearing restoring every row and the original order, and a pin
  following its row into the filtered layout.  Window level: one box filtering every tab and
  landing on `Document` for `caption_numbers`, the no-match message, and clearing restoring all
  120 rows.

## 1.16.0

`mdprint serve` — the front end a handheld can reach.

The GUI needs a desktop and the TUI needs a terminal, so neither is available from a phone.
This is a third front end: one page of plain text, or JSON for a script.

```
mdprint serve thesis.md --port 8765
```

| Request | What comes back |
|---|---|
| `GET /` (or `/text`) | the plan as text: mode, paper, columns, pages, sheets, blank slots, font notes |
| `GET /plan.json` | the same as JSON — the imposition plan computed from geometry alone, so it is instant |
| `GET /set?content.table_rules=cols&sheet.running_head={chapter}` | applies settings through the field table, then reports the new plan |
| `GET /build` | renders, and reports pages, sheets, seconds, engine, warnings and the markup statistics |
| `GET /pdf` | the PDF of the last build |

### Deliberate limits
- Binds `127.0.0.1` unless told otherwise, and says so on startup when it does not.
- The only file it serves is the PDF it built itself — the path comes from its own state, never
  from the request, so there is nothing to traverse.
- No render happens to answer a plan: before the first `/build` the page count is a guess and the
  plan says which — `assumed (8) — GET /build to find out for real`, or `from the command line`
  when `--pages` was given. A plan that quietly invents a page count is worse than no plan.
- An unknown setting is a 400 with a suggestion (`did you mean content.table_rules?`), never a
  traceback; the suggestion falls back to a fuzzy match so a transposed typo still gets help.

### Fixed
- `--set` with a transposed key name (`content.table_rulez`) got no suggestion at all, because
  the near-miss lookup was a substring test.

### Tests
- `tests/test_serve.py` (14 tests) drives the real HTTP surface on a port the OS picks: the text
  page, the JSON plan, a setting changed from the URL (including a running head containing
  `{braces}` and `·`), the near-miss 400, `/build` reporting what came out, `%PDF` back from
  `/pdf`, a 404 before anything is built, and the page-count labelling in both states.

## 1.15.0

Caption numbers and cross-references — the thing coursework documents actually need.

### Added
- **`content.caption_numbers`** (`off | document | section`) — `Figure 1.` / `Table 3.` in front
  of every caption, or `Figure 2.1` numbered by chapter. Measured: section mode gives
  `Table 1.1.`, `Figure 1.1.`, `Table 1.2.` for a document with two chapters; document mode
  gives `Table 1.`, `Figure 1.`, `Table 2.`
- **Labels and references** — a caption may end with `{#tbl:bench}` / `{#fig:flow}`, and
  `@tbl:bench` / `@fig:flow` in the text then prints that caption's number. `fig:` and
  `figure:` (and `tbl:`/`table:`) are the same target, because both spellings are natural to
  type. A reference is a real parser rule, not a substitution: one inside a code span stays
  code, and `a@fig.example` stays an address.
- **A `Figure: …` line directly under an image** becomes that figure's caption, overriding the
  alt text — the sibling of the `Table: …` line above a table.
- An unresolved reference prints `?` and is reported (`reference not found: @fig:nope`); a
  reference whose target exists but has no printed number, because numbering is off, says
  exactly that. A wrong number that looks right is worse than a visible blank.

### Fixed (one of them a bug of mine from 1.8.0, found while testing this)
- **A `Table:` caption printed twice** — once as the `<caption>` and once as the leftover
  paragraph the line still made. Caption lines are now lifted out of the source before parsing,
  so the words appear once.
- **"Table: Bench values" became "Table 1.1. Bench values"**: the caption line's own prefix is
  dropped when the number supplies the word, and kept when numbering is off (where it is the
  only cue).
- Section numbering runs *before* the TOC is built, because the TOC's own `<h2>` title would
  otherwise count as a chapter and shift every number by one.

### Tests
- `tests/test_captions.py` (14 tests): both numbering modes, the caption-printed-once rule, a
  `Figure:` line beating the alt text, references resolving, `fig:`/`figure:` equivalence, an
  unresolved reference, the numbering-off warning, an e-mail that is not a reference, a
  reference inside a code span, and one real PDF asserting
  `Table 1.1. Bench values` and `See Table 1.1 and Figure 1.1`.

## 1.14.0

Running heads: a book's head, naming the chapter it belongs to.

### Added
- **`sheet.running_head`** — printed on every page, and filled at the PDF stage rather than in
  CSS, because "which chapter is this page in?" is only answerable once the document has been
  typeset. Tokens: `{title} {chapter} {page} {pages} {mode} {style} {date}`. An unknown token is
  printed as written — `{typo}` sitting in the margin beats a silently empty head.
- **`sheet.running_head_position`** (`off | header-center | header-outer | footer-center |
  footer-outer`) — `outer` mirrors on facing pages the way a book does it. **Off by default**, so
  adding the feature changed no existing job's output.
- **`sheet.running_head_rule`** — a hairline under a header (not under a footer).
- The chapter map itself: `pdfops.chapters_by_page` carries the last h1/h2 forward, page by page,
  and a subheading never becomes the head.

### Fixed while verifying (both found by looking at the printed page, not the code)
- **`{page}` double-counted `page_offset`** — a document whose first page is numbered 1 printed
  "2" in the head.
- **The chapter map stopped at the *last heading*, not the end of the document**, so every page
  after the final chapter printed a head with no chapter in it (`· 3/4`). A chapter runs to the
  end of the book.

### Tests
- `tests/test_running_heads.py` — token filling (an unknown token survives), the page→chapter map
  (carries past the last heading, ignores subheadings), and one real build per placement,
  asserting the text *and* the left edge on every page: odd pages > 500 pt, even pages < 40 pt,
  which is what "it mirrors" means in millimetres.

## 1.13.0

Two knobs for the whole page, and the settings surface one notch smaller.

### Added
- **`spacing_preset`** (`style | tight | normal | airy`) — one knob for the entire vertical
  rhythm: it multiplies the same factor the *scale spacing too* switch uses, so the style still
  sets the shape of the page and an explicit gap field still wins over it. Measured through the
  effective table: airy ×1.35, tight ×0.85, on every gap in the family (paragraph, block,
  heading above/below, rule) and on nothing else.
- **`scale_all`** — one knob for "make everything bigger", for reading at arm's length: type and
  spacing together (×1.3 lifts the body from 7.5 pt to 9.75 pt and the gaps with it). The
  em-based sizes (code, tables, quotes) and the heading ratios follow the body size by
  themselves, which is why it is one line of code rather than eight.

`tests/test_finishing.py::TypographyKnobTest` holds all of it: the family moves together, the
type does not move with a spacing preset, both knobs compose, and a hand-set gap field beats
them both.

## 1.12.0

Phase 2 finished: the window is split into mixins, and `gui/app.py` is 947 lines smaller.

### Changed
- **`gui/app.py` — 2,666 → 1,719 lines.** It keeps what the window *is* (state, menu, worker
  queue, action handlers) and delegates three clusters to mixins, moved verbatim:
  - `gui/layout.py` — the sidebar, the panes and the widgets they are built from;
  - `gui/swatch_ctl.py` — style thumbnails, the prewarm pass and its listeners;
  - `gui/presets_ui.py` — save/load/rename/delete/import/export and the recent-jobs list.

  Method bodies were copied exactly, so the change is verifiable by behaviour rather than by
  reading; the class's method clusters were measured first (`preset` ×8, `build` ×8, `swatch`
  ×4), not guessed.
- **`gui/const.py`** — the timing, sizing and test-mode constants that all three mixins need.
  Splitting the window without this means the same value defined twice in one commit, which is
  what happened for exactly one commit.
- The shared per-day swatch cache (`_PREWARMED`) now lives with the cluster that owns it.

### Tests
- `out/_shots/split_smoke.py` — one method per cluster, called outside the unittest runner
  (15 checks, 0.9 s): a widget built by `_build_left`, a tab rebuilt, the preset list refreshed,
  a swatch requested, `set_live_pane` toggled both ways, and the re-exported constants compared
  with `const.py`.
- The GUI test modules still cannot run under the unittest runner in this environment — every
  one of them stalls inside `app.update()` in `setUp`, which the suite watchdog now names
  precisely instead of hanging. That is why the evidence for a move refactor is a behavioural
  probe, not a green module.

## 1.11.0

Font reporting that tells the truth, and a test suite that can no longer hang silently.

### Added
- **Builds report how the font stacks resolve.** A catalogue style leads with a face you have
  to download (`Inter`, `Linux Libertine`, `Source Sans 3`, `Go Mono`, `Noto Sans Display
  Condensed`) and falls through to one that *is* installed, so a build now says so once:

  ```
  [fonts] body text: 'Inter' is not installed, using 'Segoe UI'
  ```

  A *warning* is reserved for the case that actually matters — nothing in the stack is
  installed, so a generic family decides. Fifteen of sixteen styles hit the first case; **none**
  hits the second, which is what a font stack is for.
- **A per-test watchdog for the whole suite** (`MDPRINT_TEST_TIMEOUT`, default 180 s): a hung
  test prints its own name *and a stack dump of every thread*, then stops the run. A stall is
  now a reported fact rather than a plausible-sounding guess — which is how three dead runs in
  this project's history went undiagnosed, and how the two in this round were found.

### Fixed
- **`mdprint check`'s font warning had never fired for a style.** It read the job's *overrides*
  (`override_vars`), which are empty when the face comes from the style file — i.e. in every
  catalogue case it was written for. `cssbuild.effective_vars` now answers "what will actually
  be used?" (base → style → job), and the check uses it.
- `missing_installed` warned about a missing *first* face, which would fire on 15 of 16 styles
  whose output is exactly what the style intended. It now warns only when no named face in the
  stack is installed.

### Tests
- `tests/test_fonts.py::FontStackTest` — a bogus face alone warns; a missing first face with an
  installed fallback is only a note; an installed face is silent; and every catalogue style
  provably ends at an installed face.
- The suite watchdog found two real stalls in this round (`tests.test_settings.LivePaneTest`,
  `tests.test_fonts.PickerTest`), both inside a Tk `update()` in `setUp` — the same sequence
  runs in 1.44 s outside the unittest runner, so the remaining cause is the harness, not the
  code under test, and is recorded as such rather than papered over.

## 1.10.0

Phase 2 finished — the `Session` — plus the field surface made honest and the test harness
taught to fail instead of hanging.

### Added
- **`Session`** (`mdprint/session.py`) — the state that belongs to a *sitting* rather than a
  job: the preview page count, where that count came from, and the fingerprint it was based on.
  The GUI used to keep those in `job.__dict__["_preview_pages"]`, i.e. inside the object presets
  serialise, which is how `_collect()` once wrote derived values back into a preset. The field
  table now takes an optional session, and `presets.apply_to_job` no longer copies the counter
  from one job to the next.
- **Test mode** (`MDPRINT_TEST_MODE`, set by `tests/__init__.py`) — a widget test builds a
  window and nothing else: no browser probe on construction, no debounced plan, no page count,
  no style prewarm, no 1:1 sample, no preview render. Measured: a window constructs, updates and
  destroys in **1.4 s** (it used to sit past 240 s).
- **A GUI test watchdog** (`MDPRINT_GUI_TEST_TIMEOUT`, default 120 s) — a hung test now prints
  its own name and exits, because an unbounded stall is indistinguishable from a slow machine
  and had already hidden three dead runs in this project.
- The test-run lock's default wait drops from 900 s to **180 s**.

### Fixed
- **`--set` on a virtual row raised `AttributeError`** (`content.scale_mode`,
  `content.margins_explicit`, `content.margin_mm`, `sheet.pages_per_sheet_preview`): the CLI
  wrote attributes directly instead of going through `fields.set_value`, the conversion the GUI
  and the TUI already shared. One conversion path now.
- **`--set` on a bare top-level key raised `AttributeError`** (`output_dir`, `name_suffix`,
  `combine`, `keep_html`, `renderer`, `open_after`) — the dotted-path walk assumed a prefix.
- **The uniform margin slider went dead** once the four-value row had made the margins
  asymmetric ("only write it if it is already uniform" made the control silently inert).
- `--set` ignored a slider's `integral` flag, so `content.columns=3` became `3.0`.
- Whole millimetres now stay ints in a preset (`[9, 10, 11, 12]`, not `9.0`).

### Tests
- `tests/test_fields.py` — every field key is a real spec attribute or a *declared* virtual key,
  and all **146** keys survive a read/write round-trip through `--set`. That property is what
  found the six bare-key bugs; the earlier hand-written audit had checked the other direction
  only.

## 1.9.0

GitHub- and Obsidian-flavoured Markdown, printed. Three layers, each where it is safe: a
**source pass** for what is whole-line or stateful (`%%comments%%`, `![[embeds]]`), **inline
rules** registered with the parser for what appears mid-sentence (`==highlight==`, `#tag`,
`[[wikilink]]`, `^blockref`) — which is what keeps them out of code spans — and a **markup
pass** for the callouts, which are a blockquote whose first line says `[!note]`.

### Added
- **`markdown_flavor`** (`auto | commonmark | gfm | obsidian | both`) — `auto` follows what the
  document actually uses: a sheet with `==`, `[[` or `%%` in it is read as Obsidian (which is
  GitHub-flavoured Markdown plus its own syntax), one with `> [!note]`, a task list or a
  `~~strike~~` as GitHub's, and plain prose stays CommonMark. The resolved dialect and the
  detected one are both reported.
- **Alerts and callouts** — `> [!note]`, `[!tip]`, `[!important]`, `[!warning]`, `[!caution]`
  (GitHub's five) and Obsidian's longer list (`info`, `todo`, `abstract`, `success`, `question`,
  `danger`, `bug`, `example`, `quote`, …) folded onto eight looks; an invented `> [!banana]`
  still prints as a neutral callout with its text intact. Titles could sit on the marker line,
  and callouts nest. Each look is a CSS variable pair with a sensible default, and the
  background is `color-mix`ed with the *paper* where the engine supports it, so a pastel
  written for white does not glare on a dark style (with the flat colour as the fallback).
- **Obsidian syntax** — `==highlight==` (a `<mark>`), `#tag` and `#nested/tag`, wikilinks
  (`[[Note]]`, `[[Note|alias]]`, `[[Note#Heading]]` print as their text; the target is recorded
  so you can see what was linked), `^blockref` dropped as scaffolding, and the extra checkbox
  states `- [-]`, `- [/]`, `- [?]` with their own drawn boxes.
- **`%%comments%%`** are dropped from the print — inline and block, fence-aware, with the lines
  they occupied left empty so every line number after a comment is still the right one. An
  unclosed `%%` swallows the rest, Obsidian's reading and the more useful one.
- **`![[embeds]]`** — an image goes through the ordinary figure path (`![[shot.png|alt]]` →
  `![alt](path)`, so it gets the caption, scaling and border like any other image); a note is
  read and inlined, with sections (`![[Note#Heading]]`), a depth limit of 3 and a seen-set, so
  two notes that embed each other terminate. Anything missing prints visibly as
  `[embed: name]` and is recorded as a warning — never silence.
- **GitHub's other bits**: bare URLs become links (`linkify`, GitHub's own behaviour the minute
  it sees `> [!`, a task list or a strike-through), and the Obsidian dialect turns on the
  parser's **smart typography** (`--` → –, `...` → …, straight quotes → curly), which is what
  Obsidian's reading view does by default.
- **`--flavor/--flavour`** and **`--vault`** on the CLI; `markdown_flavor`,
  `markdown_comments`, `markdown_embeds` and `vault_dir` in the settings (so `--set` reaches
  them too). `vault_dir` is where `[[Note]]` and `![[Note]]` are looked for besides the source
  file's own folder — the natural setting for a vault.
- The job reports the dialect and counts what it did: callouts (by kind), highlights, tags,
  wikilinks, embeds, comments removed, block refs, and a list of embed warnings.

### Fixed (all three found by the dialect probe, not by reading the code)
- **Embeds were resolved inside code fences.** A `![[x]]` inside a fenced block is text the
  reader is meant to see, and a substitution that walks the whole document rewrites it; the
  pass is now fence-aware. This is the one of the three that would have corrupted a document.
- **A title-less `> [!note]` swallowed its body into the title.** The marker and the body share
  the blockquote's first paragraph (a soft break is not a new element), so the paragraph has to
  be split by hand: title as its own block, the rest as the body.
- **The embed counter counted a found file whose section was missing** — a warning dressed up
  as a success.

### Known limits
- `$math$` and mermaid fences are **not typeset**: a browser print path cannot render them, so
  they stay code blocks.
- `%%` inside an *inline* code span is still treated as a comment: the source pass runs before
  the parser has told code from prose (a fenced block is handled).
- A callout title stops at inline markup (`[!note] **bold** title` keeps the words, not the
  bold), since the marker is split out of the paragraph textually.

## 1.8.0

Five finishing options from the layout/formatting round, each reaching the markup, the CSS
and the printed page.

### Added
- **Footnote shape and numbering** (`footnote_marker`, `footnote_numbers`) — a reference can
  read `[1]` (default) or a bare superscript `1`, and the notes can count `1 / a / i` in both
  the text and the list at the end. `footnote_separator` turns the short rule above the notes
  off. Per-*page* footnotes are still impossible in Chromium's print path — that is what the
  WeasyPrint renderer is for.
- **Table finishing** — `table_rules` states which lines a table draws
  (`style | none | rows | cols | all`; `style` keeps the stylesheet's own decision, and the
  engine emits nothing at all), `table_width_from_dashes` reads the **delimiter row's dash
  counts** as the column proportions (`|:--:|------|` → 25 % / 75 %, the only width hint plain
  Markdown offers), and a line reading `Table: …` directly above a table becomes its caption
  (`table_caption`: above, below via `caption-side`, or off).
- **Code finishing** — `code_line_numbers` numbers the lines, `code_highlight` marks lines in
  every block (`3,5-7`), and a fence written ```python title="listing 1" gets a caption under
  the block (`code_caption`). A fence's own `{3,5-7}` wins over the job-wide setting. Pygments
  only emits line numbers in its *block* flavour, so the wrapper `div` is stripped and the
  inner `pre` kept; the numbers inherit the code's colour.
- **List finishing** — `list_numbers` (`arabic | alpha | roman`), `list_item_gap_mm` for the
  space between two items of the same list, and `dl_style` for `Term/:` definition lists
  (`style | inline | none`).
- **Page-break keeps** (`keep_headings_with_next`, `keep_figures_together`,
  `keep_quotes_together`, `keep_lists_together`) — the base stylesheet's `break-after: avoid`
  on headings was a literal; it is now a setting, and figures, quotes and lists gained one.
  Lists default to *off*: a long list has to be allowed to break or it leaves a page half empty.
- **`--set KEY=VALUE`** — any of the ~120 settings from the command line, by the name the field
  table uses, coerced by the field's own declared kind: an enum is checked against its choices,
  numbers are parsed, an empty value clears a nullable numeric field ("let the stylesheet
  decide"). An unknown name suggests the near miss (`--set content.table_rule=cols` →
  *did you mean content.table_rules?*).
- **`mdprint settings`** — lists every setting with its kind and choices, filtered by
  `--tab`, `--kind` or `--grep`; `--keys` prints just the names, for scripting.
- **Named blocks** (`named_blocks`) — a paragraph can say what job it does: `:::note … :::`
  and the rest of a fixed vocabulary (`lead`, `aside`, `note`, `warning`, `tip`,
  `smallprint`), or a `{.lead}` line before it. The vocabulary is closed on purpose: a class
  is printed CSS, so an unknown name (`:::asides`) stays literal text where the author can see
  it rather than rendering an invented class. Every colour comes from a variable, so the
  blocks follow the selected style. Containers nest.

### Fixed
- The **test-run lock** now says who holds it (pid, how long) and breaks a lock whose process
  is gone instead of waiting out the full 900 s; it also reads a lock file written by an older
  version. A kept run that was killed used to leave the next run waiting with no explanation.
- `--mdp-item-gap` reached the stylesheet as a **tuple**: `css_len()` *parses* `(1.5, 'pt')`, it
  does not format one. Length fields must be written as `f"{value}mm"`, like every other
  length in `cssbuild`.
- Pygments' `linenos="inline"` is silently ignored under `nowrap=True`, so `code_line_numbers`
  printed nothing at first — the option now switches to the block flavour and keeps the `pre`.

## 1.7.0

### Added
- **Proof sheet** — the page a print shop asks for before a run, from the CLI (`--proof`) or the
  *Proof sheet* button in the GUI. It draws, on one sheet: **ink swatches** taken from the CSS
  variable table (ink, accent, muted, rule, head/code background, table line, link), a **100 mm
  ruler** you can measure the output against, the **trim** corner marks, the fonts that are
  *actually embedded* (read back out of the built PDF, not from the settings), and a digest of
  the job — logical pages, sheets, grid, page box, margins, binding margin, printer inset,
  marks/guides, columns, text settings, code settings. A test measures the drawn ruler line: it
  must be 100.0 mm ± 0.2, because a proof sheet whose ruler is wrong is worse than none.
- **`--proof` on the CLI** (writes `<name>_proof.pdf` beside the imposed PDF) and the same as a
  toolbar button, which works without building first.
- **A verso/recto spread in the live pane** (`Spread` tick). Page 1 of a book is a recto whose
  verso is blank, so the honest first spread is **2 | 3** — and that is the pair that shows whether
  a **binding margin** reads: the two inner margins meet at the spine. It is composed as a *PDF*
  page (2 × page + a 2 mm gutter, plus a hairline fold) so the existing preview pane shows it
  unchanged, and the tick is remembered in `gui.json`. A one-page document keeps its single page
  rather than showing an empty half.

### Fixed
- **`sheet.sheet_margin_mm` was read by nothing** — a declared field with no reader and no UI row.
  It now insets every placed page inside its cell (the edge a desktop printer cannot reach) and
  has a slider in the *Sheet* tab. Trim marks stay on the real cell corner, because they mark
  where to cut.
- **`SheetSpec.mode` deleted.** It was legacy, read by nothing, and a second place where the mode
  could be set and disagree with `Job.mode` — which is what fooled two of this session's
  measurements. Old job files still load (the loader filters unknown keys).
- **`slots=True` on `ContentSpec` and `SheetSpec`.** `sheet.per_sheet = 2` used to create a stray
  attribute and silently do nothing — as a test of mine did. Now it is an immediate
  `AttributeError`. `Job` deliberately keeps its `__dict__` (it carries `_preview_pages`).
- **`bleed_mm` was misnamed and invisible**: no UI row, no CLI flag, and it does not do what a
  printer means by bleed — it withdraws the type from the page edge. Exposed as *Edge safety (mm)*
  with that said plainly in its help text.
- **The log pane's ok/warn/err/dim tags measured 1.4–2.8:1 on the light log background** —
  effectively invisible in the light theme; so did the font picker's "missing" row (2.6:1) and the
  variables tree's "default" value (3.1:1). All are now 4.6–6.6:1 with matching dark-theme
  translations. Found by extending the readability audit from the style list to every ink literal
  in the GUI (source-level) plus the log tags at runtime in both themes.
- **`widows`/`orphans` were compared against a hard-coded 2** in `cssbuild`, so a job overrode
  every style that had chosen its own value — and changing the base default broke it silently.
  They are now nullable: `None` means "the stylesheet decides", and `00_base.css` says 3.
- **The sidebars asked for 320/290 px** from the layout before it became a weighted notebook; both
  now ask for a 240 px floor and let the weights divide the space.
- **`out/_gh_token.txt` removed** (0 bytes, and `out/` was already ignored — housekeeping rather
  than a leak).

### Tests
- A **run lock** (`tests/__init__.py`): two suites at once fight over the warm browser and the
  machine, which cost two 600 s timeouts and a start-path budget that missed by 2 ms. A second run
  now waits (or fails fast with `MDPRINT_TEST_LOCK_WAIT=0` and says so).
- The **startup budget scales with the machine**: `_machine_factor()` times the same calibration
  loop the 1.5 s was measured with, so a slow or busy box gets a proportional budget instead of a
  coin flip.
- `ProofSheetTest` (4) and `ReadabilityAuditTest` (3); the code-markup and widows assertions were
  updated for the new `mdp-hl` class and the nullable defaults.
- `SpreadViewTest` (4: the facing pair, the composed page's width and halves, the one-page
  document, the caption) and `LivePaneTest` cases that the spread tick asks for one page more,
  composes it, captions it and is remembered.
- The TUI was **started and driven headlessly** (`run_test` + a pilot: F6 plan, tab cycling) and
  its screenshot read back: it renders all 15 sections and the header.

### Notes
- Textual 8.2.8 has **no `Slider` widget**, so the TUI still shows slider fields as numeric boxes;
  a real slider there needs a custom widget (kept as a proposal).

### Re-audit (nine checks, one per bug class that actually bit this codebase)
`out/_shots/reaudit.py` checks: every `Field.key` resolves on the spec; every spec field is read
somewhere; every spec field is reachable from the option table; every field's `var=` is a real CSS
name; every `--mdp-*` declared in `00_base.css` is consumed; no literal mirrors a spec default;
no broad `except` swallows silently in a data path; labels are English; every slider's range
contains its default. **A, B, C, D, E, F, H, I came back clean**; G (38 broad swallows) is
classified by the enclosing function, with two real gaps fixed:

- **`content.text_direction` was declared and read by nothing — RTL is now implemented.** The
  document gets `dir="rtl"`, the engine's own alignment flips (`--mdp-text-align: right`, only
  when the alignment is not justified), and the base stylesheet's own sides became **logical**
  (`padding-inline-start`, `border-inline-start` — nine properties), so lists, quotes, rules and
  the TOC flip by themselves. Variable *names* were left alone: 16 style files reference
  `--mdp-*-border-left`. Measured: an Arabic paragraph renders at x = 16 pt with `ltr` and at
  x = 545–579 pt (the right edge of a 595 pt page) with `rtl`.
- **Selected text was white on `#9e9a91`** (2.81:1) in an entry: the ttk *element* value beats
  `style.configure`, so the app's accent never reached `TEntry`/`TCombobox`/`Treeview`. The pair
  now goes in a style **map** — 6.48:1 light, 8.66:1 dark. Found by the new readability test,
  which also had three bugs of its own (a regex that matched `foreground` inside `selectforeground`,
  a comparison against an unresolved named colour, and building the whole app — it now uses a bare
  window and runs in 0.4 s instead of hanging).
- Two settings had no row in the option table (*Scale type to the page*, *Text direction*), a label
  started with "…", and the CSS check was wrong about `--mdp-shade-2`/`--mdp-accent-2` (one is
  emitted inside a `var(...)` string, the other is consumed by style files).
- A preset that will not load is no longer silent: `presets.LAST_SKIPPED` records it and the GUI
  logs it. Likewise anything that fails while *restoring* the user's settings or style filter is
  recorded and logged once the log pane exists, instead of vanishing.
- `tests/speed.py` gained `slow()` (opt-in via `MDPRINT_SLOW_TESTS=1`) for the one test that must
  render a long document for real; its fast counterpart stubs the renderer and covers the wiring.

### Known open item
`tests/test_settings.py` has not been verified green as a whole module: `LivePaneTest` stalls in
`GuiTestCase.setUp` (no output before a 120 s timeout, even when driven directly), which is test
infrastructure — many Tk apps and browsers in one process — rather than a product defect. Its
classes pass individually (ReadabilityAuditTest 3/3 in 0.4 s, SpreadViewTest 4/4 in 7 s,
HighlightTest 7/7, PrintQualityTest 5/5, ContrastTest/ContractTest/GroupingTest OK).

## 1.6.0

### Added
- **Syntax colour in code blocks** (Pygments, `pygments>=2.16`). Fenced code is highlighted by
  its language — `python`, `json`, `sh`, `toml` … — and an unknown tag (```` ```my-language ````)
  stays plain rather than guessing a lexer. The colour is written **inline** (`noclasses=True`),
  so a highlighted block needs no token stylesheet: it survives `--no-base-css` and a style
  fragment that knows nothing about Pygments, and it prints in colour. Two settings in *Code*:
  **Syntax colour** (on by default) and **Colour palette** — `auto` follows the code block's own
  background, picking a light palette (tango) on light and a dark one (monokai) on a dark tint,
  so a dark style does not get light tokens on light paper. Verified on the PDF: a python fence
  comes out with 7 distinct text colours under `auto` (`def` in tango's #204a87) and 8 under
  `monokai` (#66d9ef). `--no-highlight` and `--highlight-theme NAME` on the CLI.
- **The look settings are grouped into tabs** — *Type* (Body text, Headings, Paragraphs),
  *Page* (Layout, Scaling), *Blocks* (Lists, Code, Tables, Quotes & figures), *Style*
  (Style, Colour), *Document* (Document, CSS) and *Variables* — instead of 15 sections stacked
  into a 3.8-metre scroll. A test fails if a section belongs to no tab or to two, so a new
  section cannot go missing from the interface.
- **Tabs build when they are opened.** The sidebar is 118 rows of widgets; building all of them
  at launch cost a third of the start path for tabs most sessions never open. A form reads the
  current job when it is built, so a lazily built tab is correct by construction.
  **Start path 1131 → 563 ms** (best of 4; 4 of the 5 format tabs unbuilt at launch).
- ***Live type (1:1)* moved on top of the imposition plan**, in the output column, as a 1:1
  square that **defaults to the *Real (4K 27″)* zoom** — the "would this read at the size it
  prints?" view. It is still togglable (the tick, or *View ▸ Live type pane*) and still renders
  only while it is shown, but it no longer takes a fifth column: the sheet you fold and the sheet
  at real size now sit together.
- **Print-quality settings from the 2025 print-CSS literature**:
  - **Binding margin (mm)** — extra inner margin for a bound book, emitted as `@page :left` and
    `@page :right`. The *outer* margin gives back exactly what the inner edge gains, so the type
    block keeps its width on both sides of the spread. Measured through mdprint in **both**
    renderers: with a 20 mm margin and 8 mm of binding, page 1's text starts at 9.8 mm and page
    2's at 2.1 mm.
  - **Line breaking** — `text-wrap: pretty` (Chromium 117+; lets the breaker avoid a one-word last
    line) or `balance` (even out headings), emitted as a property rule because it cannot live in
    `:root`. `auto` emits nothing.
  - **Widows and orphans now default to 3**, not 2, in both the spec and `00_base.css` — the first
    rule in every print-CSS guide ("avoid isolated lines at the top or bottom of a page").
- `mdprint/colour.py`: one implementation of "is this dark?" / WCAG contrast, shared by the
  highlighter, the GUI and the tests (`widgets.contrast_ratio` now delegates to it).

### Changed
- **The options sidebar is denser**: an 8 pt chrome font (`theme.FONT_SIZE`), a fixed 112 px label
  column so every setting lines up down the whole sidebar and across tabs, and slider rows that
  share the label's line again — the scale binds `<Configure>` and takes the width the row has,
  with a smaller box, a smaller ↺ and a bounded readout.
- **The style picker is one readable column.** The tree carried three fixed columns (305 px of
  columns in a 247 px tree, which hid "pt" and clipped the long ids behind a scrollbar); it is now
  a single stretching name column, with **each row's iid *being* the style id** — a selection is a
  style, not a tuple of hidden cells. The id, family, base size, reference and usage are in the
  note under the list, and the filter box explains itself on hover.
- `SheetSpec.mode` is marked **legacy**: `Job.mode` is what drives the build. Kept so old job files
  still round-trip.
- `requirements.txt`: WeasyPrint's line is uncommented (it is the verified backup renderer) and
  `pygments` declared.

### Fixed
- **A booklet with fewer than four pages per sheet (duplex) crashed** with
  `TypeError: cannot unpack non-iterable NoneType` from the grid solver. `split_grid` now raises a
  named error, and `spec.check` rejects the configuration up front with a readable message.
- The mirrored binding rules were emitted **identical to the base rule** — the clamp zeroed the
  difference. Found by the new test, not by reading the code.
- `widgets.contrast_ratio` and the highlighter each had their own luminance arithmetic.

### Verified
- **WeasyPrint 70.0 is installed and is a real backup**, not just an import: it renders the same
  imposed sheet as Chromium (identical page count, page size and word count for an 8-chapter
  booklet) and was the faster of the two on the small documents measured (2.4–2.6 s per build).

### Tests
- `tests/test_settings.py` gained `HighlightTest` (7: inline colour, an unknown language staying
  plain, highlighting off, the auto light/dark pick, sizing untouched, a missing Pygments degrading
  to plain text, the shared colour helper) and `PrintQualityTest` (5: the mirrored page rules and
  their clamp, the line-breaking switch, the new defaults, corner marks reaching the imposed sheet).
- The layout walk and the pane-structure assertions were updated for tabs and for the live pane's
  new home in the output column.

## 1.5.0

### Added
- **A live 1:1 pane on the left** (*Live type (1:1)*, the tick in its header, or
  *Theme ▸ Live type pane (left)*; remembered in `gui.json`). It shows the logical page
  while the centre pane keeps the imposed sheet, so the type you are setting never scrolls
  out of view. The tick pauses it *and* hides the pane; *Pop out* hands the same view to the
  detached window. It rides the auto-preview's debounce and renders **only while it is
  visible** — a second browser render per edit (≈+0.35 s), which is why it is switched
  separately — and its header says what it cost (`live · 320 ms · logical page 1`). It is
  **off by default**: five panes squeeze the options sidebar below what a slider row needs on
  a 1500 px window, and paying a render for a pane nobody is looking at is not a gift.
- **The options sidebar is much denser and the help moved to tooltips.** A field's hint was
  a permanent grey line under every row, which doubled the height of a 112-field sidebar
  (**5476 px → 3784 px** of scrolling): hints are now shown on hover, wrapped beside the
  control. The row is label + control + pin, nothing else.
- **The pin is a small mark, not a checkbox, and it is built only when it is needed.**
  It was a "pin" `Checkbutton` per row — as loud as the control it protects, 112 times over.
  It is now a quiet `▪` in the row's right corner that lights up amber when set (the row label
  still goes bold, the explanation is a tooltip). Only its *state* exists per row; the mark
  widget is built when the row is hovered or actually pinned, because 118 `tk.Label`s cost
  ~150 ms of the start path and almost every row is unpinned: **start 1314 → 1131 ms**, and
  nothing is built for the rows you never touch.
- **The value in force is visible without hovering.** A slider whose box is empty (meaning
  *the style decides*) shows the number actually in effect in small grey type beside its ↺
  button; the tooltip gives the sentence (`space before a heading → in force: 2.19mm`).
- **Padding and margins come as "all the same" or four values.** *Cell padding*,
  *Code padding* and *Quote padding* each got a uniform mm slider plus a `T,R,B,L` box, and
  *Block spacing* got a slider for the space around blocks. The four-value box wins when it
  is filled, accepts comma *or* space separated numbers, and hands anything that is not a
  bare number straight to CSS (`0.12mm 0.2mm`, `0.4em`, `inherit` — old jobs and presets keep
  working unchanged). Page margins already worked this way.

### Fixed
- **The list scale multiplier did nothing visible.** `list_scale` only stretched the indent
  and the 0.07 mm list gap while every other multiplier resized its text (measured on paper:
  heading 1.60×, quote 1.60×, table 1.60×, code 1.60× — list 1.00×). There is now a
  `--mdp-list-size` the list text follows (list 1.60×), declared in the base stylesheet *and*
  the generated engine block.
- **The hint dictionary leaked foreign keys into every form.** `set_effective` wrote the
  value-in-force note for *every* key in the map, so each section's form held hints for fields
  it does not own (the old code silently no-op'd on a missing label). A form now only touches
  its own fields.
- **The CSS sidebar had to ask for its width.** A `PanedWindow` sizes panes from what they
  request, so the new left pane squeezed the options sidebar and a slider row's buttons fell
  off the edge; the two sidebars now request their width (320 / 290 px).
- **The style catalogue and the style sample were literally unreadable on the light theme.**
  Canvas items keep the colours they are drawn with (the theme walk reaches widget options,
  not `create_text` fills), and those literals measured **1.0–1.4:1** against the light
  canvas — captions and the "rendering …" placeholder were invisible. Canvas text now picks
  its ink from the window theme (`widgets.CANVAS_INK` / `CANVAS_INK_DIM`, 7.8:1 and 4.9:1 on
  light, 11.5:1 and 5.8:1 on dark), the sample note prints dark on the paper it sits on, and
  both canvases register a `_mdp_redraw` so a theme switch repaints them. The dim hint colour
  went from 4.35:1 to 5.6:1, and the free pin mark (`#cfcfcf`, 1.4:1) is now a findable grey.
- **The style list's columns did not fit the column.** 118+86+34 px of columns in a 247 px
  tree used to sum to 305 px: the "pt" column was entirely off the edge and the long ids were
  clipped, with no horizontal scrollbar to reach them. The columns are slimmer now and the
  tree has a horizontal scrollbar; the preset and style description labels wrap to their
  actual width instead of a fixed 330/320 px (the right end of every wrapped line was cut).
- **`sheet.gutter_mm` and `--gutter-mm` did nothing.** The field, the CLI flag and every
  preset carried it; no geometry, imposition or CSS code read it (`sheet.gap_mm` is the space
  between pages). Removed, and `tests/test_settings.py::ContractTest` now pins its absence.
- **Two variables were used but declared nowhere** (`--mdp-column-width`,
  `--mdp-table-spacing`): no style could see them and the variable table never listed them.
  Both are declared in the base sheet now — together with a test that walks every
  `var(--mdp-…)` in the base sheet and the engine block and fails on anything that is neither
  declared nor emitted. `--mdp-quote-indent`, which was declared *and* scaled but read by
  nothing, is gone from the contract (the same test would have flagged it).
- The dead `Lock.TCheckbutton` style went with the old pin checkbox.

## 1.4.0

### Changed
- **The auto-preview is twice as quick to settle and typesets twice as much.** The delay
  after the last edit is now **500 ms** (was 1 200) and it typesets the first **9 000**
  characters (was 4 200), so the sheet looks as full as the printed page while the pane still
  feels live: measured with the warm browser and a cold cache, 9 000 costs nothing against
  4 200 (0.44 s vs 0.44 s minimum on the booklet path — the browser's fixed print cost
  dominates; 20 000 would cost ~0.2 s more).
- **`Sheet` is the preview's default source and its first entry**; *Reading pages* is only
  offered once a build has written the reader copy, and the radio snaps back to *Sheet* if it
  is not there. The pane's labels say *Sheet* rather than the file name only.

### Added
- **The option surface was re-cut around what you adjust, and the scaling values became
  sliders** (112 fields, 33 sliders). The *Format* side of the window is now **Style,
  Layout, Body text, Headings, Paragraphs, Lists, Code, Tables, Quotes & figures, Colour,
  Scaling, Document, CSS**: an element's multiplier and colour sit with that element
  (headings own the heading scale and heading colour) instead of in one flat *Scaling* list,
  and only sheet-wide things stay in *Scaling* and *Colour*. Four new sections and these new
  settings: *measure* (`--mdp-measure`), OpenType features (`--mdp-font-features`), heading
  font/weight/line-height/letter case/gap-below/colour, the marker glyph for bullet lists,
  code border mode, code wrap, cell padding, `table-layout`, *keep tables together*
  (`--mdp-table-break`) and *start chapters on a new page* (`content.chapter_breaks`, emitted
  as the column-spanning break element — a CSS `break-before: page` on `h1` is demoted to a
  *column* break inside `main`'s multicol context, so the variable approach silently did
  nothing), plus the four document inks as colour fields with a live swatch and a system
  colour picker.  The new fields feed the same generated `:root` block, so the CLI reaches
  every one of them with `--css-var` (`--css-var accent=1f3a5f`) and the GUI/TUI reach them
  as fields.
- **A slider is a range widget with a number box, and the box stays the source of truth.**
  Dragging writes the snapped number into the box (the step decides the decimals); typing a
  number moves the handle. An **empty box means "the style decides"** — the resting state —
  and a front end can park the handle at the value actually in force (read back from the
  composed variables through `fields.effective_values`), name it in the hint and offer it
  back through the **↺** button. A slider whose variable the base stylesheet does not read is
  now caught by a test, which is how `--mdp-tab-size` was found to be emitted but ignored.
- **The 1:1 type sample is a window of its own** (`Type sample…`, *Build ▸ Type sample*,
  Ctrl+Shift+T, Esc closes) and it is **live**: while it is open it re-renders whenever the
  look or the document changes, with the same coalescing as the auto-preview, and it carries
  the logical page geometry so the type-area guides work in it. As a pane source it used to
  *replace* the sheet you were looking at and never refreshed; the pane now has two sources
  and the sample has its own 3 000-character budget (it is one page of type).

### Fixed
- **A slider field used to write a raw string into the job.** Values reached the job through
  the text path, so `content.leading` could hold `"1.13"` and the next plan failed on
  `float("")` when the box was cleared; sliders now share the numeric path, an integral
  slider writes an `int`, and a field whose spec default is a real number (`columns`, `ref`
  columns, `widows`, `tab_size`) falls back to that default instead of `None`.
- **`--mdp-tab-size` was emitted but never read**: `pre.mdp-code` hard-coded `tab-size: 4`.
  The setting now reaches the code block in both the base stylesheet and the generated
  engine block.
- **"Start chapters on a new page" did nothing.** It was emitted as `--mdp-h1-break: page`
  and read by `h1 { break-before: … }` — but all content sits inside a multicol container
  (`main`), where Chromium demotes a page break to a *column* break, so a two-chapter
  document stayed one page (verified with a real build: 1 page before, 2 after). The setting
  now emits the column-spanning break element (`.mdp-break`, the mechanism the ```pagebreak
  fence and file combining already use) before every `h1` but the first, and the variable is
  gone.
- **The preview pane no longer holds the shown PDF open.** A kept-open handle locks the file
  on Windows (WinError 32): a rebuild overwriting it or a user deleting it would fail. Rasters
  and decoded images are cached instead, which is where the time actually goes.
- **A vanished or unreadable preview file degrades instead of raising.** `load_pdf` and the
  render path now report *preview unavailable: …* in the label — before, a deleted PDF raised
  straight out of the pump.
- Pending `after()` jobs (resize debounce, neighbour prefetch) are cancelled in
  `PdfPreview.destroy()`, so they cannot fire on a widget that is going away.

### Performance (preview pane)
- **The sidebar scroll region is updated once per idle cycle, not once per row.** Setting
  `scrollregion` from inside a `<Configure>` handler starts another geometry pass, so building
  the 112-row option table row by row paid that cascade 112 times: the start path measured
  1.99 s before and 1.57 s after (same box, same load; the whole row count is ~4 widgets ×
  ~4 ms plus the layout pass). Pinning a field also no longer repaints every label in the
  form when nothing is pinned.
- **The last six decoded page images stay in memory** (keyed by raster path + mtime, so a
  re-rendered page can never be served stale): zooming and paging back and forth no longer
  re-reads and re-decodes the PNG through Tk on every paint.
- **The neighbouring page is rastered in idle time**, so `▶` finds its image on disk.
- ***Fit* snaps the raster dpi to a 12-dpi grid** (rounding down, so a Fit still fits):
  dragging a sash reuses one raster instead of creating a new cache file per pixel of width.
  *Width* is deliberately **not** snapped — it promises to fill the pane exactly.
- The auto-preview is **skipped while the window is minimised** and catches up on restore
  (`<Map>`), instead of rendering a sheet nobody can see.

## 1.3.0

### Added
- **Imposition as SVG** (`mdprint plan --svg out.svg`, new `mdprint/svgexport.py`):
  the sheet map written as real vector geometry with a viewBox in millimetres, so it
  measures as it prints and can go straight to a plotter. Cells, page numbers, fold and
  cut strokes and the face captions; `--svg-type-area` adds the type area and column rules.
  Pure geometry — no renderer, no PDF library.
- **Booklet creep (shingling) compensation** (`sheet.creep_mm`, `--creep`): a folded
  signature pushes its inner leaves outward, so their content is now shifted toward the
  spine by an amount that grows with the leaf's depth. Left unset, a
  `sheet.paper_thickness_mm` / `--paper-thickness` derives it as `(leaves − 1) × thickness`.
- **Multi-signature booklets** (`sheet.signature_pages`, `--signature`): split a long
  document into signatures of N pages, each printed, folded and stapled on its own. Every
  signature numbers its own pages (signature 2 repeats signature 1's layout plus the
  offset), the creep depth restarts per signature, and the last one is padded with blanks
  rather than invented pages.
- **Spine estimate**: with a paper thickness, `plan` and the assembly instructions report
  the spine width of the signature and of the whole book.
- **`mdprint watch FILE.md`** — the edit loop: rebuilds whenever an input changes,
  survives a failing build, `--interval`, and `--iterations` to stop after N builds.
- **TOC page numbers** (`content.toc_page_numbers`, `--toc-pages`): the table of contents
  now prints the page each heading lands on. Costs two extra renders, because the pages are
  only known once the document has been typeset — see *Fixed* below for why.
- `build_parser()` is now separate from `main()`, so tests and scripts can get an argument
  namespace without running anything.

### Fixed
- **The TOC page column was a promise the code never kept** (its help text said "with page
  numbers where they can be resolved"). It is now real, and it needed care: a TOC lists
  every heading, so the *first* place a heading's text appears in the rendered PDF is the
  TOC itself — resolving pages from that document puts every entry on page 1. The build
  therefore renders once without the TOC to find the real pages, once with it to measure
  what it costs in pages, and once with the final numbers (fixed-width placeholders keep
  the TOC's height stable, so filling them in cannot shift the layout).
- **Dark theme: the sheet map kept its light palette.** Canvas *items* are not widget
  options, so the theme swap never reached them — dark grey captions and cut lines on a
  near-black canvas. `theme.apply` now asks any widget that defines `_mdp_redraw` to
  repaint, and `SheetMap` picks its palette from the live theme (paper stays light, the
  chrome follows the window).

## 1.2.0

### Fixed
- **The idle pre-warm never ran.** `_prewarm_thread` did `del render` and then called
  `render.render_html_to_pdf(...)`; the `NameError` was swallowed by the best-effort
  `except Exception: pass`, so "the first build is fast" was a no-op. Caught by the new
  ruff gate (`F821`). Verified: one warm render, `warmbrowser.stats()['starts'] == 1`.
- Removed a dead local and two ambiguous one-letter names (`l`) that the lint gate flags.

### Changed
- **One unit table** (`mdprint/units.py`, pinned by `tests/test_units.py`): the three
  near-identical length parsers (`paper.parse_mm`, `geometry._length_var`,
  `cssbuild.parse_len`) delegate to it. The disagreements that mattered — a bare number is
  millimetres in a style variable but points in CSS — are preserved and now stated once.
  `paper` re-exports `PT_PER_MM`/`parse_mm`, so existing imports keep working.
- `ruff check mdprint` runs clean; import order normalised, ~20 unused imports removed.

### Added
- **Reproducible output** (`MDPRINT_REPRODUCIBLE=1` or `SOURCE_DATE_EPOCH`): two builds of
  the same input become byte-identical. Timestamps are fixed and every trailer `/ID` is
  rewritten in place to a content-derived value (same length, so no xref offset shifts).
  Verified end to end — print and reading PDFs identical across runs, still valid with
  intact bookmarks and page text.

## 1.1.0

### Fixed
- **Cache keys were per-process.** Every cache stamp used `abs(hash(...))`, and Python
  salts `str`/`bytes` hashing per process — so style samples, previews and page counts
  were re-rendered on every start while the cache filled with duplicates. Keys are now
  a stable blake2b digest (`mdprint/keys.py`).
- **`mdit-py-plugins` missing from `requirements.txt`** while `mdrender` imports it
  unconditionally: a clean install could not render footnotes or definition lists.
- Opening a PDF / the manual preview no longer selects the reading copy
  (`_Leseseiten.pdf`) ahead of the imposed sheet.
- The GUI build worker runs on a copy of the job instead of the live object the UI keeps
  editing (the other workers already snapshotted).
- The rendered document language was hard-coded `de`, so English text was hyphenated with
  German rules. It now comes from the front matter (`lang:` / `sprache:`), the new
  `content.doc_lang` field, or the English default; `html_document()` defaults to `en`.
- German strings removed from the GUI, the CLI and `mdprint.cmd` (the interface is
  English; on-disk names like `_Leseseiten.pdf` stay as they are, they are data).
- `mdprint --help` no longer crashes on a `%` in a subcommand help string.

### Added
- **`sheet.cover_page` / `--cover-page`**: a blank first page, inserted after page
  numbering so the cover keeps no number and page 1 stays the first content page.
- **Print to a printer**: `mdprint print FILE.md [--printer NAME] [--copies N] [--show]`
  and the GUI's *Print…* (Ctrl+Shift+P, File menu, action bar). Sends the imposed PDF at
  100 % on the chosen paper — SumatraPDF when present (`-print-settings "1x,100%,paper=A4"`),
  otherwise the system print verb with an explicit note about what it cannot fix.
- **1:1 type sample preview**: *Type sample 1:1* on the preview bar renders the first
  3000 characters of the real document with the current CSS at 100 % (`SAMPLE_CHARS`).
- **Language field** (`content.doc_lang`, `--lang`) so hyphenation and metadata language
  can be set per job.
- GUI: every pane resizable (the window body is a horizontal sash), no outer margins, a
  compact option layout, left/right padding on the tables, wheel scrolling anywhere over
  a scroll pane, higher-contrast scrollbars, and a debounced style filter.
- `pyproject.toml` with a `mdprint` console script (installable with `pipx install .`),
  GitHub Actions CI (fast browser-free job on push, full Edge job nightly), `ruff` config.
- Regression tests: `tests/test_cache_keys.py` (cross-process key stability),
  `tests/test_packaging.py` (import every module, declared dependencies),
  `tests/test_lang.py`, `tests/test_cover.py`, `tests/test_printout.py`.

### Removed
- Options that were declared, exposed and serialised but never consumed anywhere:
  `SheetSpec.fold_marks_on_folded`, `ContentSpec.hanging_indent_mm`,
  `Job.heading_max_chars` (and its entries in the preset kind tables).
