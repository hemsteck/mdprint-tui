# Architecture and module boundaries

This note records the working boundaries for the M04/M11/M10 restructure. It is a
reference for where a change belongs, not a target for a big-bang move: each phase
moves one seam behind a tested interface while the public CLI, Qt workbench and
preset/job formats stay compatible.

## Product surfaces

- **Qt desktop** — `mdprint gui` / `mdprint/qt_gui/` (the only interactive UI).
- **CLI** — `mdprint <command>` / `mdprint/cli.py` and `mdprint/cli_*.py`.
- **HTTP** — `mdprint serve` / `mdprint/serve.py`.
- **No TUI interface.** There is no terminal UI package or Textual dependency; the
  CLI is non-interactive command output and automation. `mdprint/tui` must not be
  recreated.

## Dependency direction

The dependency arrow is:

```
mdprint.qt_gui  →  build/work services  →  style engine, render/PDF, Markdown  →  core
```

Rules enforced by `tests/test_architecture_layers.py`:

1. Non-Qt modules (`mdprint/**` outside `mdprint/qt_gui/`) must never import
   `PySide6` or `mdprint.qt_gui`. CLI, HTTP, builders and the style engine stay
   importable on a machine with no desktop toolkit. The sole exception is the
   lazy `mdprint.qt_gui.app` import inside `cli.cmd_gui`; it must never be
   top-level.
2. The M04 style/core modules (`cssbuild`, `css_keys`, `styles`, `typography`,
   `setting_info`, `colour`, `fields`, `fields_access`, `spec`, `presets`) import
   without loading PySide6 and never import a UI package.
3. `mdprint/qt_gui/` may use core services, but must not import legacy `mdprint.gui`
   or a TUI package.
4. The package surface contains no `mdprint/tui` directory and no Textual runtime
   dependency.

Qt is an optional extra (`pyproject.toml` `[qt]`); packaging keeps Qt-only modules
excluded when PySide6 is absent, and PyInstaller must collect any new hidden modules.

## M04 — Style engine, CSS tokens and theme system

Active combined style-system, system-rewrite and modularisation programme:
`docs/HERMES-GOAL-STYLE-SYSTEM-8.md` and `docs/STYLE-SYSTEM-8-PLAN.md` (seven style
ideas paired with `JobDocument`/controllers/`TaskService` rails, a
`style_registry/`/`presets/` package extraction and core-pipeline/Qt/CLI
modularisation sweeps behind facades). New core modules from that plan stay Qt-free
and join this table as they land; moved modules keep re-export facades and ownership
rows are updated with each sweep.

Vivliostyle production hardening is a second active goal: `docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md`
and `docs/VIVLIOSTYLE-PRODUCTION-PLAN.md` — native CSS bookmarks/outline, real
last-fragment measurement with a bounded proof retry, gap-fix before/after measurement,
and the partial-gap closures (companion prose across pages, nested block sizing, merged
cells, imposed-face jumps, loss/glyph checks, margin sidenotes, ranking/baseline
metrics, layout-trace candidates), all behind the existing `flow`/`measure`/`vivliostyle`
renderer seam.

A third active goal is [docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md](HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md)
with ordered plan [docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md](UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md):
compact UI density/style cleanup, Layout + Design right sidebars, measured table
column sizing and refined width/span controls, a Vivliostyle flow panel in a
split bottom bar, and an off/compact/verbose sheet identification overlay (verbose
default) stamped on imposed sheets. All slices delivered: slices 1–5 in the
workbench/engine, criteria 7–9 (mdprint skill cleanup, combined MD reading order
with TOC, CSS grouping/expanded defaults + StyleBot block editor), and slice 6
verification (1481 tests in four green batches, ruff/audit clean). New UI modules
stay in `qt_gui/`; the table column solver, sheet-identity formatter and StyleBot
core stay Qt-free.

| Module | Current ownership |
| --- | --- |
| `tokens.py` | Canonical token registry (`Field`/`TokenRegistry`): key, label, kind, choices, range, CSS variable names, unit, spec default, docs and `validate()`. CSS-variable ownership data lives here; `css_keys.py` is a compatibility re-export. Semantic `style_group`/`style_role`/`role_aliases` properties come from `style_registry/` without changing keys or variable ownership. |
| `style_registry/` package | Qt-free semantic role layer: `groups.py` defines the eight style groups (`page`, `ink`, `type`, `rhythm`, `headings`, `lists`, `tables`, `code`); `roles.py` owns the 138 variable-owning roles and their variable aliases. Consumed by tokens, docs, JSON Schema, grouped `:root` emission and the Qt Role view. |
| `qt_gui/css_variables_view.py` | `VariableGrid` and `EffectiveVariablesView` extracted from `css_components.py` (re-exported there): Source/Group/Role modes, collapsible group headers and typed role controls. |
| `stylebot.py` + `qt_gui/stylebot_panel.py` | Qt-free StyleBot core (`GROUPS`, value validation, marked extra-CSS block upsert/read/remove, PDF block extraction, viewport↔page transform) and Qt `StyleBotPanel` / `PdfBlockPicker`: group filter + group column in the CSS workbench, hover/click block picking in Live type, selector resolution and undoable CSS edits. |
| `css_doctor.py` + `cssdoctor/` package | Qt-free style doctor: `report.py` (`Finding`/`Report`), `rules.py` (stable `var.*`, `declaration.*`, `duplicate.*`, `contrast.low`, `unit.missing`, `selector.empty` checks), `fixes.py` (serialisable `set`/`remove` actions, proof-digest dry-run safety); `css_doctor.py` is the stable facade. CLI commands live in `cli_style.py` (`mdprint css doctor`); Qt view in `qt_gui/css_diagnostics.py` (workspace Diagnostics tab). |
| `proof_inspection.py` | Qt-free Inspector helpers: `data-mdp-role` mapping/annotation (`role_for_tag`, `role_for_node`, `annotate_roles`), PDF element role/details (`element_role`, `element_details`) and effective token rows for the Dock. `block_layout.py` and `mdrender.py` emit `data-mdp-role`; `proof_selector` prefers role + block key. |
| `cssbuild/patterns.py` + `styles/patterns/` | Data-driven block-pattern library (`patterns.json`, three CSS fragments): manifest/CSS validation (scoped `main.mdp-pattern-<id>`, print units, no geometry/at-rules), typed options `--mdp-pat-<id>-<option>`, ordered `Patterns` fragment after style CSS before generated overrides; `mdrender` adds enabled pattern classes to `<main>`. Qt: `qt_gui/stack_editor.py`, `qt_gui/patterns_panel.py`. Job schema v3 adds `content.patterns` with v2→v3 migration/backup/report. |
| `pipeline/` package | `pipeline.py` (852 lines) split into `common.py`, `models.py` (`BuildResult`), `stages.py` (`build_file`/`build_job` and warnings/preflight), `cache.py` (cache dir, preview/page-count helpers, trimming) and `report.py` (assets, output paths, TOC helpers, doctor) behind `__init__.py` facade preserving all public and compatibility names. |
| `impose/` package | `impose.py` (770 lines) split into `common.py`, `models.py` (`Plan`/`SheetPlan`), `planning.py` (pages/nup/labels/booklet/fold plans), `rendering.py` (placement, guides, bleed, sheet output) and `verification.py` (rotations, outlines, plan text, assembly instructions) behind `__init__.py` facade re-exporting the public and helper API. |
| `mdpasses/` package | `mdpasses.py` (811 lines) split into `common.py` (imports/vocabulary), `blocks.py` (tasks, bibliography, named blocks, references, sidenotes), `tables.py` (tables, captions, figures, headings, footnote labels) and `quotes.py` (smart quotes) behind `__init__.py` facade re-exporting the full pass API and shared constants. |
| `pdfops/` package | `pdfops.py` (738 lines) split into `common.py`, `inspect.py` (reproducibility, normalisation, inspection), `labels.py` (page labels/frontmatter), `heads.py` (running heads, numbers, metadata, outlines) and `guides.py` (guides/cut marks) behind `__init__.py` facade re-exporting all 32 names. |
| `specimen.py` + `styles/specimen.md` + `qt_gui/specimen_gallery.py` | Canonical specimen fixture split into eight groups (Typography, Paragraphs, Lists, Tables, Code, Quotes & figures, Colour, Page); per-group cache keys depend on style text and only that group's settings; `SpecimenGallery` mini cards + active preview, TaskService cancellation and PreviewController stale-render rejection; CLI `mdprint gallery --specimen --json` (`cli_gallery.py`). |
| `qt_gui/style_tools.py` | Style Gallery now has **Styles** and **Specimens** tabs; the Specimens tab binds the chosen style to `SpecimenGallery` and paints cached group cards. |
| `css_sourcemap.py` + `qt_gui/external_css.py` | Source map for assembled CSS (`SourceMap.from_parts`, `locate`, `layers`, optional `/* source: file:line */` comments, external status/read and parse errors) shared by `css_inspection` and diagnostics; live `ExternalCssWatcher` (QFileSystemWatcher + 250 ms debounce + TaskService stale rejection + notifications) and `ExternalCssBar` status/options widget. |
| `presets/` package | `presets.py` is now a package facade preserving the complete public/monkeypatch surface; `text.py` holds label formatting helpers. |
| `document.py` | Qt-free `JobDocument` foundation rail: working job + saved baseline, dirty state, 64-entry undo/redo snapshots, transactions, listeners, `set_value`/`apply_patch`/`replace`/`adopt`, clone/diff/merge wrappers. `SettingsPanel` routes capture, signatures and undo/redo through it behind its compatible history API. |
| `qt_gui/window_chrome.py` | Composition helpers extracted from `window.py`: `_layout`, `_menu`, shortcut/accessibility dialogs, sheet/reading navigation, table source opening and find-in-PDF, bound onto `MainWindow`; `window.py` reduced from 650 to **455 lines** (<500 target). |
| `qt_gui/controllers/` + `tasks.py` + `notifications.py` | `AppController`, `StyleController`, `PreviewController`, `InspectorController`; shared `TaskService` (cancellation, progress, bounded workers, stale-result rejection) and `NotificationCentre` (severity/source/actions/history). `InspectorController` owns element selection, selector copy, Explain/Edit sizing requests, override set/remove via StyleController+JobDocument with single-undo transactions and PreviewController scheduling. |
| `preset_scope.py` | Ownership/serialization/composition; five `VARIABLE_GROUPS` + `group_keys()` for sparse CSS group presets merged per variable with explicit/pinned precedence (`_compose_variables`). |
| `qt_gui/inspector_dock.py` | Inspector 2.0 right-hand dock: Element / Tokens in effect / Rules cards, typed token override rows, Copy selector, Edit sizing and Explain CSS signals; hosted by `FlowPreview` (Inspect element) with lazy draft resolution in `proof_work.py`. |
| `provenance.py` | Runtime origin map (`default` / `preset` / `explicit`) for settings, excluded from job JSON. `fields.set_value` records explicit writes, `preset_scope.compose` records preset changes and `cssbuild` uses default provenance for rhythm knobs. |
| `cssbuild/` package | Public façade `__init__.py` re-exports the old API. Split by concern: `values.py` (formatting/units/box values), `fonts.py` (`@font-face`), `rules.py` (@page/behaviour/engine block), `overrides.py` (`:root` map from the job), `assembly.py` (ordered stylesheet fragments/effective vars), `diagnostics.py` (structured findings for user/module CSS, shared by CLI/Qt). |
| `token_migrations.py` | Versioned token-vocabulary migrations (`TOKEN_VERSION` in `tokens.py`): legacy variable renames and split variables migrate on job load and CSS-build raw-variable reads; canonical values are never overwritten. |
| `css_keys.py` | Thin compatibility facade re-exporting `CSS_FIELD_VARS`/`CSS_VARIABLE_FIELDS` from `tokens.py`. |
| `styles.py` (275) | Style catalogue, style file lookup and style metadata. |
| `typography.py` (89) | Typographic defaults and heading ladder helpers. |
| `setting_info.py` (107) | Human labels/explanations for settings shown by CLI and Qt. Derive from the registry rather than duplicating metadata. |
| `colour.py` (182) | Colour parsing/formatting and WCAG luminance/contrast; single route for hex/rgb()/hsl()/named colours used by the M11 editors and inline validation. |
| `fields.py` / `fields_access.py` | Field metadata, validation and shared value accessors; keep virtual keys working and track explicit-vs-default provenance here or in the registry layer. |
| `settings_schema.py` / `settings_io.py` / `job_templates.py` / `cli_templates.py` | M01 configuration layer: generated job JSON Schema (`mdprint schema --json`), registry hash/metadata, constraint packs, TOML/YAML/INI settings import/export, inheritable job templates/variants with merge and three-way diff, and the `mdprint templates …` CLI. Documented in `docs/SETTINGS-IO.md`. |
| `settings_access.py` / `job_ops.py` / `job_migrations.py` | M01 document APIs: typed `Settings` accessor and structured setting validation; `Job` clone/diff/merge/apply_patch (`JobDiff`, `Change`, `MergeConflict`) and versioned JSON schema migrations with report/backup. `validation.py` owns structured `ValidationIssue` codes used by `Job.validate()`. |

**Known M04 seams:** `cssbuild` currently combines generation with default
comparison; `setting_info` and `css_keys` carry metadata that should come from one
registry. The style engine is already Qt-free (guard covers it).

## M11 — Qt style editors, CSS workbench and modules

| Module | Ownership and signals |
| --- | --- |
| `editor_session.py` | Shared M11 `EditorSession`: saved baseline/current snapshots, dirty state, atomic undo/redo transactions and deterministic `format_saved_tooltip`; bound to Quick style, CSS workbench and Modules by `StyleWorkbench`. Undo/redo restore requests route back through `StyleDockMixin` to the job. |
| `style_dock.py` (179) | `StyleWorkbench` tab host; `StyleDockMixin` wires fields/CSS/modules/AI. Signals: `field_changed(str,str)`, `inline_changed(str)`, `module_job(object,object)`, `ai_job(object)`, `preset_saved(str)`, `open_workspace`, `edit_module(str)`, `message(str)`, `restore_requested(str,object)`. |
| `quick_style.py` (399) | `ColorControl`, `SliderControl`, `QuickStylePanel` (seven colour swatches, size/line-height/scale controls). Signals: `changed(str,str)`, `message(str)`, `field_changed(str,str)`. Target: model/view/controller split and shared `EditorSession`. |
| `preview.py` | `PdfPane` (single PDF viewer with page/zoom/search/sidebar), `PreviewPane` (QTabWidget-compatible facade with one shared toolbar for navigation/zoom/find/actions and active-pane tracking), `ProofPair`, `SheetMap`/`SheetDiagram`. |
| `settings.py` | Settings sidebar: accordion tabs from `settings_widgets.py`, preset pickers/bars, inline validation, pins, per-field provenance tooltips, and undo/redo history (`undo`/`redo`/`history_changed`). |
| `css_workbench.py` | Bottom CSS workbench: variables table/editor, inline CSS shortcut, CSS preset picker (apply/save) routed through `StyleDockMixin`. |
| `job_templates.py` | Named templates with inheritable variants, merge/three-way diff; see `cli_templates.py`. |
| `diagnostics.py` / `cli_diagnostics.py` | Redacted shareable report builder/formatter and `mdprint diagnostics` command (versions, renderer availability, optional job findings, audit failures; paths/terms redacted). Documented in `docs/DIAGNOSTICS.md`. |
| `inventory.py` / `cli_inventory.py` | Offline licensing/component inventory (`mdprint inventory`): mdprint metadata, Python runtime, tracked Python distributions with versions/licences, renderer availability; documented in `docs/INVENTORY.md`. |
| `shortcuts.py` / `accessibility.py` | Keyboard shortcut discovery (`action_entries`, `shortcut_conflicts`, `ShortcutDialog`) and accessibility audit (`accessibility_findings`, `AccessibilityDialog`); wired to **View → Keyboard shortcuts…** and **View → Accessibility check…**. Documented in `docs/ACCESSIBILITY.md`. |
| `css_workspace.py` (452, 611) | `CssWorkspace` dialog composed from reusable components (`css_components.py`): sizing/modules/assembled CSS tabs and comparison. Signal: `compare_requested(object)`. |
| `css_components.py` (338, new) | Reusable M11 components usable in dock and dialog: `VariableGrid`, `InlineHighlighter`, `InlineCssEditor`, `ModuleCssEditor`, `EffectiveVariablesView`. |
| `css_editor.py` (128) | `Numbers`, `CodeEditor`, `EditorTools` — numeric/CSS editing helpers. |
| `css_inspection.py` (393) | Effective-variable inspection (`inspect_variables`/`VariableInfo`), matched declarations, source attribution and shared registry-backed value validation (`validate_variable_value`, `normalise_variable_value`). Single metadata lookup service for all CSS widgets. |
| `modules_panel.py` (230) | Ordered enableable module stack; signals `stack_applied(object,object)`, `edit_requested(str)`, `message(str)`. Target: transactional stack. |
| `style_modules.py` (143) | `StyleModules` stack state/UI; signals `compare_requested`, `selection_changed`. |
| `cascade.py`, `sizing.py`, `budget.py`, `calibration.py` | Inspection/sizing/sheet-budget helpers used by the editors and shell. |
| `block_editor.py`, `span_editor.py` | Inline block/span override editors. |

**Known M11 seams:** variable metadata now flows through `css_inspection` →
`tokens` registry, and the CSS workspace is composed from reusable components;
remaining seams are model/view/delegate tables, dependency-hash preview cancellation
and a transactional module stack.

## M10 — Qt workbench shell and previews

| Module | Ownership and signals |
| --- | --- |
| `window.py` (648) | `MainWindow` composition and remaining document/build/preview orchestration. Target: under 500 lines, state moved to `JobDocument`/`AppController`. |
| `proof_work.py` (548) | `ProofWorkMixin`: proof/density/budget/gap build workflows, worker coordination. Target: split into small controllers behind a `TaskService`. |
| `workspace_layouts.py` (Qt) | Named workspace layouts (QSettings, core JSON encoding), `quick_restore`, digit/Ctrl+Shift quick keys, and crash-safe `save_autosave`/`restore_autosave` of arrangement, proof tab and open documents. |
| `settings.py` / `settings_widgets.py` | `SettingRow` (aligned label/control/pin grid, compact pin), `CollapsibleSection` and `SettingsAccordion` live in `settings_widgets.py`; `SettingsPanel` composes them into the accordion sidebar, field filtering, pins, explanations, preset apply. Signals: `changed(str,object)`, `pin_changed(str,bool)`, `explain_requested(str)`, `inherit_requested(str)`, `reset_requested(str)`, `job_changed`, `title(str)`, `catalog_changed`, `ai_style_requested`, `preset_applied`. |
| `preview.py` (405) | `PdfPane`, `ProofPair`, `SheetDiagram`, `SheetMap`. Signals: `reader_requested(int)`, `sheet_requested(int)`, `assembly_requested`. Target: one navigation/zoom/PDF lifecycle abstraction. |
| `work.py` (273) | `Request`, `ProofVersion`, `ProofVersions`, `ProofCache`, `Worker`. Signals: `finished(str,object,object,str)`, `progress(str)`, `build_progress(object,int,int,str,str)`. Candidate base for `TaskService`. |
| `file_tools.py` (518) | `FileActionsMixin`: open/save/import/export/report flows and dialogs. |
| `comparison.py` (381), `flow_preview.py` (416), `recipes.py` (530) | Proof comparison/review, flow preview, recipe dialogs. `FlowPreview.element_selected(str)`; recipe signals `compare_requested`, `selection_changed`. |
| `github_import.py` | GitHub repo parsing, tree/fetch, `GitHubFilter`/`filter_paths` (include glob/text, subdir/recursive, Markdown/text toggle, default+editable excludes, size, sort, counts), filter-aware cache metadata/digests; Qt dialog previews live filtered files, select-all, persisted last filter/presets; CLI `mdprint github` filter flags/JSON. |
| `watch.py` | Qt-free dependency discovery/snapshot/change explanations for CLI dependency-aware `mdprint watch` (chapters, local assets/embeds, recursive CSS imports, style/font/vault folders, job file, missing files, output ignoring, settle window) and Qt proof freshness stamps. |
| `style_tools.py` (167), `github_import.py` (241), `history.py`, `print_dialog.py`, `preflight_panel.py` | Catalogue/font browser (`preview_requested(object)`), GitHub import, history, print confirmation and preflight panel (with profile picker re-rendering findings). Preflight policies live in `preflight.py` and are shared with CLI/HTTP; documented in `docs/PREFLIGHT-PROFILES.md`. |

**Known M10 seams:** `MainWindow` and `ProofWorkMixin` both own build orchestration;
`work.Worker`, proof/density/gap tasks and AI/import work use separate worker/signal
patterns; preview state is spread across `PdfPane`, `ProofPair`, `SheetDiagram`,
`SheetMap` and `FlowPreview`; dialogs are invoked directly through `QFileDialog`/`QInputDialog`/
`QMessageBox`.

## Phase-0 baseline (2026-12-24, before the restructure)

- `ruff check mdprint tests` — exit 0 (clean).
- `mdprint audit` — exit 0 (17/17 first style faces installed; no hard failures).
- Full offscreen `unittest discover` — **1,158 tests OK, 14 skipped** (240.038 s)
  before this slice; five architecture-guard tests were added in phase 0.
- Largest M04/M10/M11 modules at baseline: `settings.py` 729, `cssbuild.py` 674,
  `window.py` 648, `css_workspace.py` 611, `proof_work.py` 548, `recipes.py` 530,
  `file_tools.py` 518 — all under the 900-line audit ceiling but above the 600-line
  target for new modules.

## Goal-2 baseline (2026-12-24, HEAD `78a4f45`, roadmap/M01 goal start)

- `ruff check mdprint tests` — exit 0 (All checks passed).
- `mdprint audit` — exit 0 (clean; 0 modules over 900 lines; 17/17 first style faces).
- Full offscreen `unittest discover` — **1,208 tests OK, 14 skipped** (249.987 s).
- The old 900/600-line ceilings are lifted for this goal; modules may be split/rewritten
  across the whole repository while keeping public facades and behaviour. Still prefer
  focused modules over monoliths.
- Ranked roadmap + M01 queue with acceptance checks and owners: `docs/PRIORITY-BACKLOG.md`.
- Largest modules at this baseline: `pipeline.py` 852, `mdpasses.py` 801, `impose.py` 770,
  `cli_commands.py` 765, `fields.py` 759, `pdfops.py` 738, `qt_gui/settings.py` 729,
  `qt_gui/window.py` 648, `ai_styles.py` 637, `spec.py` 625, `cli.py` 624, `dialects.py`
  607, `presets.py` 579, `mdrender.py` 551, `qt_gui/proof_work.py` 548, `warmbrowser.py` 547.

### Goal-2 workstreams

| Workstream | Primary modules | Backlog rank |
| --- | --- | --- |
| M01 typed settings, Job API, schema/migrations, config features | `tokens.py`, `fields_access.py`, `spec.py`, `validation.py`, new `job_ops.py`/`schema*.py`, `cli_commands.py` | P0-1, P0-2 |
| Aggressive modularisation wave 1 | `pipeline.py`, `fields.py`, `mdpasses.py`, `impose.py`, `pdfops.py`, `cli*.py` → packages with facades | P0-4 |
| Qt M10/M11 completion | `qt_gui/window.py`, `proof_work.py`, `settings.py`, `preview.py`, `work.py`, new controllers/services | P0-3 |
| Dense layout, source maps, CSS, Markdown | `flow.py`, `block_layout.py`, `source_map.py`, `qt_gui/css_inspection.py`, `dialects.py`, `mdpasses.py` | P1-1…P1-5 |
| Build/portability and print production | `cache.py`, `pipeline.py`, `bundle.py`, `preflight.py`, `printout.py`, `impose.py` | P2-1, P2-2 |

## Refactor checkpoints

- Phase 1: M04 registry + split `cssbuild` + cascade/diagnostic tests.
- Phase 2: M11 `EditorSession`, reusable CSS components, unified metadata, debounced
  preview cancellation and transactional modules.
- Phase 3: M10 `JobDocument`/`AppController`, `TaskService`, unified `PreviewPane`,
  injected dialogs, notifications/actions, persistence/accessibility.
- Phase 4 (roadmap/M01 goal): M01 Job API + schema/registry features, monolith splits,
  roadmap layout/proof/CSS/Markdown/print/release slices, fresh portable verification.
- Every phase keeps the dependency guard green, runs the full suite/audit/ruff and
  preserves portable packaging.
