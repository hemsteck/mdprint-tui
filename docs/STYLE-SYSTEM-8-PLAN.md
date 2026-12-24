# Style-system programme: 7-idea plan with system rewrite and modularisation

Status: active plan (updated 2026-12-24; Idea 8 "parametric style axes" removed by user). Goal: `docs/HERMES-GOAL-STYLE-SYSTEM-8.md`.
Implementation order: **1 → 7 → 2 → 3 → 4 → 5 → 6**.
Progress: all seven style ideas implemented, foundation rails (`JobDocument`, controllers,
`TaskService`, notifications) landed, Sweep A complete (`pdfops`, `mdpasses`, `impose`,
`pipeline` split into facades) and Sweep B started (`InspectorController`,
`window.py` 455 lines via `window_chrome.py`). Latest verification: `ruff` clean,
`mdprint audit` exit 0, full offscreen suite **1,358 tests OK (14 skipped)**, portable
one-folder/one-file rebuilt and smoke-tested under minimal PATH (GUI alive;
auto/chromium/weasyprint/vivliostyle all exit 0). Remaining Sweep B: full proof/preview
controller delegation, presets package split and remaining editor splits.
Combined tracks: system rewrite from `docs/HERMES-GOAL-RESTRUCTURE-M04-M10-M11.md`
(JobDocument/AppController, controllers, TaskService, notifications, registry) and
modularisation from `docs/HERMES-GOAL-ROADMAP-M01.md` (split monoliths behind facades,
import-layering guards, docs ownership).

## System rewrite + modularisation scope

The seven style ideas are the product track; these system changes are folded into the
same slices wherever they touch the same code, rather than deferred to a later
rewrite:

- **Core document/state seam (Qt-free):** `mdprint/document.py` with `JobDocument`
  owning the job, provenance/origin trace, baseline/dirty state, undo snapshots and
  transactions, plus change hooks. `Job.clone/diff/merge/apply_patch` and existing
  `EditorSession` remain valid; settings/style/undo callers migrate behind the
  `EditorSession` facade so one history is authoritative.
- **Qt controllers/services:** `mdprint/qt_gui/controllers/` for `AppController`,
  `StyleController`, `PreviewController` and `InspectorController`; shared
  `TaskService` (cancellation tokens, progress, stale-result rejection) and
  notification centre for asynchronous work and errors. New surfaces (inspector,
  patterns, varsets, external-CSS watcher, specimen gallery) are controllers/
  docks subscribed to `JobDocument`, not new methods in `window.py`; existing
  `StyleDockMixin`/`ProofWorkMixin` become facades delegating to them. `window.py`
  shrinks toward the < 500-line target and stays below the 900-line audit ceiling.
- **Registry extraction:** metadata/role/group ownership moves behind
  `mdprint/style_registry/` (`tokens.py`, `fields.py` and `css_keys.py` keep public
  facades); `presets.py`/`preset_scope.py` become a `presets/` package facade. This
  avoids growing 600–800-line monoliths and lets Qt, CLI, docs and JSON Schema share
  one source.
- **Action registry + accessibility:** new shortcuts/menu actions register
  declaratively through the existing `shortcuts.py` action walker; the zero-finding
  accessibility invariant (`tests/test_qt_accessibility.py`) stays green for every
  new panel, with names/roles/focus checks.
- **Schema/provenance:** pattern ids/options and varset metadata follow the existing
  job schema/migration/import-export/provenance system; any job-JSON change bumps
  `JOB_SCHEMA_VERSION` with forward migration, backup/change report, JSON Schema
  (`mdprint schema --json`) and round-trip/migration tests.
- **Architecture guards:** extend `tests/test_architecture_layers.py` (plus targeted
  tests) so core never imports PySide6/qt_gui, new controller modules may import core
  only, facades re-export moved names, and new modules respect the size targets.
  Update `docs/ARCHITECTURE.md` ownership tables with every move.

## Modularisation map

Current sizes measured before slice 1; split only behind stable facades with tests,
and take the paired ones with their slice. Aim for focused modules (< 600 lines where
practical) without distorting design.

| Target | Current | Where paired | Facade / split |
| --- | --- | --- | --- |
| `fields.py` + `tokens.py` | 763 + 354 | Idea 1 role layer, Idea 3 varsets, Idea 4 patterns | `mdprint/style_registry/` (`tokens`, `fields`, `roles`, `groups`); existing modules re-export |
| `presets.py` + `preset_scope.py` | 595 + 153 | Idea 3 varsets | `mdprint/presets/` package (`decode`, `scope`, `store`, `compat`); `presets.py`/`preset_scope.py` facades |
| `css_components.py`, `css_workbench.py`, `css_workspace.py`, `css_inspection.py` | 338, 493, 452, 393 | Ideas 1, 2, 3, 5, 6 | split variables views / workbench shells; move pure selector/cascade/source-map logic to core modules |
| `modules_panel.py` | 230 | Idea 4 patterns | extract generic `qt_gui/stack_editor.py`; new `patterns_panel.py` |
| `cli_commands.py` + `cli.py` | 774 + 644 | Idea 7 doctor, Idea 6 gallery | new `cli_style.py`/`cli_gallery.py`; split command dispatch by domain behind `cli.py` facade if it keeps growing |
| `settings.py` + `window.py` + `proof_work.py` + `preview.py` | 651 + 650 + 548 + 588 | Foundation rails; Ideas 2, 5, 6 | `JobDocument` + controllers/services; settings history delegates; window composition only (< 500 target) |
| `quick_style.py` | 421 | Idea 6 specimen gallery | optional `style_gallery.py` extraction |
| `pipeline.py` | 852 | Modularisation sweep A | `mdprint/pipeline/` package (`stages`, `cache`, `report`) + re-export facade |
| `mdpasses.py` | 811 | Modularisation sweep A | `mdprint/mdpasses/` package by pass family + facade |
| `impose.py` | 770 | Modularisation sweep A | `mdprint/impose/` package (grid, signatures, transforms, verify) + facade |
| `pdfops.py` | 738 | Modularisation sweep A | `mdprint/pdfops/` package (inspect, raster, compare, optimise) + facade |

**Lesson carried from the earlier `fields/` package attempt:** verify package-relative
imports and add an import-cycle/smoke test before moving definitions; use absolute
imports inside the new package and keep the old module as a thin re-export facade so
existing tests and PyInstaller hidden imports keep working.

## Current baseline before slice 1

Existing styling surface: 16 curated styles + `00_base.css`; 284 registered tokens,
138 variable-owning tokens (148 variable links); Qt styling dock (Quick style, CSS
workbench, Modules, AI styles), 7-tab settings sidebar over 15 field sections, CSS
workspace, proof inspection/explain/compare loop. `preset_scope.PRESET_KINDS`
already includes first-class `css` presets (`CSS_PRESET_KEYS`) from the previous
release slice; Idea 3 extends that kind with variable-group scoping.

Baseline checks to refresh before slice 1 and after every slice:

```bash
env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests
env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit
env -u PYTHONPATH QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -m unittest discover -s tests -t . -q
```

## At a glance

| Order | Idea | Primary surface | Core files | First slice | Acceptance proof |
| --- | --- | --- | --- | --- | --- |
| 1 | Role layer over variables | Effective variables, `:root` emission | `tokens.py`, `fields.py`, `cssbuild/overrides.py`, `qt_gui/css_components.py` | Role/group metadata for 138 variable-owning tokens; read-only Role view; grouped emission; docs regen | 0-uncovered-variables invariant; `docs/SETTINGS.md` additive Group column; audit clean |
| 2 | Variable doctor | Diagnostics tab, CLI | `css_doctor.py` (new), `cssbuild/diagnostics.py`, `colour.py`, `units.py`, `qt_gui/css_diagnostics.py` (new) | Core module + CLI JSON + read-only tab | Each fixture triggers exactly its stable code; dry-run fixes digest-compared; ruff/audit clean |
| 3 | Inspector 2.0 | Proof selection → right dock | `block_layout.py`, `mdrender.py`, `source_map.py`, `qt_gui/flow_preview.py`, `css_inspection.py`, `cascade.py` | Read-only dock for text/table cells; `data-mdp-role` selectors | Continued table row resolves role + block key; dock override sets and undoes; no modal for common case |
| 4 | Varsets (variable group presets) | CSS workbench / Effective variables | `preset_scope.py`, `presets.py`, `qt_gui/css_workbench.py`, `qt_gui/style_dock.py` | Five groups + save/apply with preview + undo | `all_presets("css")` stays disjoint from format; group preset touches no other variable; one undo restores |
| 5 | Block-pattern library | New Patterns tab | `styles/patterns/`, `cssbuild/patterns.py`, `cssbuild/assembly.py`, `qt_gui/modules_panel.py` or `patterns_panel.py` | 3 patterns with one option each + preview cards + PDF tests | Enabling changes only target roles; disabling restores style; printed PDF proves decoration |
| 6 | Live external CSS + source map | CSS workspace / external editor | `qt_gui/css_components.py`, `css_inspection.py`, `cssbuild/diagnostics.py` | Watch file, debounce reload, open file, line diagnostics | Two saves fire two reloads; syntax error lands on correct line; missing file gives plain message |
| 7 | Specimen gallery | Style gallery | preview worker, `comparison.py`, `catalog.json`, `styles/specimen.md` | Active style card + Tables/Code mini cards | First paint uses cache; table-padding change dirties only Tables card |

## Cross-cutting guardrails

- **Module size**: new panels live in their own files; wiring goes through
  `StyleDockMixin` / `ProofWorkMixin`; keep `window.py` under the 900-line audit
  ceiling; `mdprint audit` stays clean.
- **Qt-free core**: roles, groups, pattern resolution and the doctor are core
  modules; `tests/test_architecture_layers.py` must keep passing with no PySide6
  import in core. New Qt work uses controllers/services under
  `mdprint/qt_gui/controllers/` and `TaskService`; facades keep legacy imports alive.
- **No new monoliths**: pair every slice with the modularisation map above; extract
  touched logic to focused modules, keep public re-export facades, and shrink
  `window.py` toward < 500 lines while staying under the audit ceiling. Keep the
  existing 900-line audit gate and aim under 600 lines for new modules.
- **One registry**: every new option is a field row or registry entry;
  `mdprint settings --docs` regenerates `docs/SETTINGS.md`; update the token-count
  test and JSON Schema when the surface grows.
- **Provenance and undo**: read defaults with `provenance.is_default`, write via
  `fields.set_value`, push history through `JobDocument` (with `EditorSession`
  facade) before `job_changed`, restore via `EditorSession.restore_requested`.
- **Contract first**: pattern/axis CSS obeys `mdprint/styles/CONTRACT.md` (no
  `@page`, no `@import`, no remote fonts, tunables as `--mdp-*`); update
  `docs/QT-STYLE-CSS.md` and `CONTRACT.md` per slice.
- **Proof is truth**: tests read printed PDFs (page count, edges, extracted text),
  not only CSS strings.
- **Compatibility**: job/preset/recipe formats, CLI/Qt output and renderer output
  stay compatible unless the slice explicitly changes them with tests/docs.

## Foundation rails — system rewrite (S0, alongside Slice 1)

**Status:** core rails implemented (see CHANGELOG): `document.py` `JobDocument`,
`qt_gui/controllers/` starters, `TaskService` and `NotificationCentre`; SettingsPanel
captures state through `JobDocument` behind its compatible history API. Remaining
migration (EditorSession/StyleDock history delegation and full controller extraction)
continues with Sweep B.

Deliver in small test-green commits before or alongside Slice 1, without blocking the
role layer:

1. **`mdprint/document.py` — `JobDocument` (Qt-free).** Owns job + provenance/origin
   trace, baseline/dirty state, undo/redo snapshots (64-entry cap preserved),
   transaction boundaries and listener hooks; wraps `Job.clone/diff/merge/apply_patch`.
   `qt_gui/editor_session.py` (`EditorSession`) and `SettingsPanel`/`StyleDockMixin`
   history migrate to it behind compatible APIs; one history for settings/CSS/modules.
2. **Qt controllers/services.** Add `mdprint/qt_gui/controllers/` with `AppController`
   (document list, build/preview coordination) and `StyleController`/`PreviewController`
   (style edits, draft scheduling, proof refresh); add shared `TaskService` in
   `mdprint/qt_gui/tasks.py` (cancellation tokens, progress, bounded dispatch, stale
   result rejection) and a small `mdprint/qt_gui/notifications.py` centre
   (severity/source/actions) replacing status-string overloading for new workflows.
   `StyleDockMixin`/`ProofWorkMixin` delegate; new panels subscribe to `JobDocument`.
3. **Action registry + accessibility.** Route new actions/shortcuts through the
   `shortcuts.py` walker; add accessible names/roles for every new control; keep the
   main-window zero-finding accessibility invariant.
4. **Architecture guards.** Extend `tests/test_architecture_layers.py` for new core
   packages and controller import direction; add facade/import-smoke tests for any
   package split; record ownership rows in `docs/ARCHITECTURE.md`.

**Acceptance.** Existing settings/style undo, preview and build tests pass unchanged
(or with tests proving the new seam); one `JobDocument` history restores settings +
CSS edits; `TaskService` has cancellation/stale tests; `window.py` does not grow and
starts shrinking; `ruff`, `mdprint audit` and targeted Qt tests green.

## Slice 1 — Role layer (`1`)

**Status:** implemented (see CHANGELOG); core metadata in `style_registry/`, grouped
`:root` emission, Source/Group/Role views and `docs/SETTINGS.md` Group column.

**Idea.** Second semantic index over tokens: every token gets a group (`ink`, `type`,
`rhythm`, `headings`, `tables`, `code`, `lists & quotes`, `page & columns`) and a
human role name ("body text colour", "heading rule", "table head fill"). Roles map
to one or more `--mdp-*` variables; no job-JSON change.

**Changes.**
- `tokens.py`: add `group` and role/alias metadata (or a compact `TOKEN_ROLES` table
  keyed by `--mdp-*`/token key if it keeps `Field` small). Keep every existing
  `--mdp-*` canonical.
- `fields.py` / `fields_access.py`: expose group/role lookup helpers; keep
  `VARIABLE_FIELDS` reverse map intact; add coverage assertion that every
  variable-owning token has a group/role.
- `cssbuild/overrides.py`: emit `:root` declarations in group order with one comment
  per group so the assembled stylesheet reads/diffs cleanly.
- `qt_gui/css_components.py` / `css_workbench.py`: "Group by Source | Group | Role"
  in `EffectiveVariablesView`; role rows show editable control, effective value,
  winning layer and "also sets" variable chips; groups are collapsible headers, never
  hide settings. Add same optional grouping to `VariableGrid` (Content variables,
  Overrides).
- Regenerate `docs/SETTINGS.md` with a Group column from the registry generator.

**System rewrite / modularisation pairing.** Create `mdprint/style_registry/`
(`roles.py`, `groups.py`, metadata/table extraction) and turn `tokens.py`,
`fields.py` and `css_keys.py` into facades over it; add import-cycle/facade tests
first, use absolute imports inside the package and keep legacy names re-exported.
Move role/group widget code into `qt_gui/css_variables_view.py` (or a focused
submodule) if `css_components.py` grows; docs/JSON Schema generators read the same
registry. Undo/history goes through `JobDocument`/`EditorSession`.

**Tests.** Update `tests/test_token_registry.py`, `tests/test_settings_schema.py`
(token count stays 284 for this slice), CSS assembly tests for grouped `:root`
comments; invariant: no variable-owning token lacks group/role. Qt component test
for Role view grouping and "also sets" chips.

**Risks/mitigations.** Metadata drift → derive docs and UI from registry; role
aliases must not rename variables → assert generated CSS still contains all 148
variable links unchanged.

## Slice 2 — Variable doctor (`7`)

**Status:** implemented (see CHANGELOG and `docs/CSS-DOCTOR.md`); core in
`cssdoctor/` + `css_doctor.py`, CLI `mdprint css doctor`, Qt Diagnostics tab.

**Idea.** A Diagnostics tab answering "what is silently wrong with this style?" with
stable codes, layer/line locations and safe one-click fixes.

**Changes.**
- New core `mdprint/css_doctor.py` (Qt-free): `Finding(code, severity, layer, line,
  message, fix)` where `fix` is serialisable (set `css.var.X`, remove override X,
  set `content.Y`, replace colour with passing value, etc.).
- First checks: `var.unknown`, `var.unused`, `declaration.shadowed`,
  `duplicate.variable`, `contrast.low` (ink/paper, muted/paper, accent/paper via
  `colour.contrast_ratio`), `unit.missing`, `selector.empty`.
- CLI `mdprint css doctor [--json]` (command group wired in `cli.py`/new module).
- New Qt `qt_gui/css_diagnostics.py` thin panel: severity/group filters (hide
  findings, never settings), Re-check, Apply fix routed through workbench/undo/locks.
- Dry-run fixes compare proof/job digest before offering; no-ops are filtered.

**System rewrite / modularisation pairing.** New core package `mdprint/cssdoctor/`
(`rules.py`, `fixes.py`, `report.py`) with `mdprint/css_doctor.py` as the public
facade; CLI commands live in new `mdprint/cli_style.py` (not `cli_commands.py`); Qt
tab `qt_gui/css_diagnostics.py` is a thin view over the core doctor, applying fixes
through `StyleController`/`JobDocument` undo + locks. Long re-checks may use the
shared `TaskService` with stale-result rejection; error/fix feedback uses the
notification centre. Add architecture guard for core `cssdoctor`.

**Tests.** Fixture per finding code (exactly that code triggers); contrast fixture
using `colour.py`; unit fixture using `units.py`; CLI JSON round-trip; Qt read-only
tab test; fix application goes through `EditorSession` undo and respects locks;
ruff/audit clean.

## Slice 3 — Inspector 2.0 (`2`)

**Status:** implemented (see CHANGELOG); `data-mdp-role` emission, role-preferring
`proof_selector`, core `proof_inspection.py`, `InspectorDock` hosted in FlowPreview
with lazy selector/rules resolution and undoable override path.

**Idea.** Clicking printed content opens a right-hand Inspector dock with three
stacked cards: Element (role, block key, page, measured box, PDF font/size/colour),
Tokens in effect (roles, effective values, layer), Rules (matched declarations +
renderer cascade ranking). Token rows have override fields; rule rows offer Edit
sizing and Explain CSS.

**Changes.**
- Emit `data-mdp-role` on renderer blocks beside `data-mdp-block` in
  `block_layout.py` and `mdrender.py` (paragraphs, headings, lists, quotes,
  callouts, code, tables, figures); renderer-only attributes never reach the proof.
- `proof_selector()` prefers role + block key, then block key, then current
  fallback.
- Qt: selection opens dock (modal replaced for common case); arrow-key browsing
  continues; edit writes via `fields.set_value`, pushes an undo snapshot on the
  shared `EditorSession`, refreshes proof; Edit sizing preselects matching
  `SizingEditor.ELEMENTS`; Copy selector copies stable role selector.
- Reuse `flow_preview.PageElement`, `matched_declarations`, `variable_trace`,
  `cascade.inspect_print`, `QuickStylePanel` factories.

**System rewrite / modularisation pairing.** Extract pure selector/cascade/variable
helpers from `qt_gui/css_inspection.py` into core `mdprint/proof_inspection.py`
(Qt-free, with `qt_gui/css_inspection.py` re-exporting); add
`qt_gui/inspector_dock.py` and `qt_gui/controllers/inspector.py` so proof selection,
override edits and sizing/explain actions are controller-driven. Edits go through
`StyleController` → `JobDocument` (single undo); rule/cascade queries run through
`TaskService` when async with cancellation, and `PreviewController` schedules the
refresh. `proof_work.py`/`flow_preview.py` shrink to selection/overlay façades; keep
`window.py` free of new handlers.

**Tests.** Continued table row resolves to block key + role; role selector survives
source edits; dock override sets + undoes (one undo); `data-mdp-role` absent from
printed PDF text/attributes; Qt offscreen test with mocked proof; existing
flow_preview/inspect tests updated.

## Slice 4 — Variable groups with per-group presets (`3`)

**Status:** implemented (see CHANGELOG); core `VARIABLE_GROUPS`/`group_keys` +
sparse CSS project/save/apply, CSS workbench Group presets row and Effective
variables group chips.

**Idea.** Saveable partial looks scoped to one variable group ("Tables: airy",
"Ink: warm paper") that compose with active style/modules/explicit values.

**Changes.**
- `preset_scope.py`: add `VARIABLE_GROUPS` (five groups: Ink & paper, Type, Rhythm,
  Tables, Code; use role groups from Slice 1), `group_keys(group)` mirroring
  `module_keys()`; extend `project(job, kind="css", module=…, group=…)` for sparse
  group maps; keep explicit `kind == "css"` branches in `project()` and
  `presets._decode()` (initialise dict first) so group presets never flip to `both`.
- Apply merges per key: explicit job values and pinned keys (`locks=`) win.
- UI: group chips in EffectiveVariablesView (apply/save/revert opening existing
  preset picker) and "Group presets" combobox beside CSS preset picker in
  `CssWorkbenchPanel`; changed-rows preview table (Setting/Current/Preset/Source).
- Saving through `presets.save_preset(..., kind="css")`; export/import/recipes need
  no new format.

**System rewrite / modularisation pairing.** Convert `presets.py` +
`preset_scope.py` into a `mdprint/presets/` package (`decode.py`, `scope.py`,
`store.py`, `compat.py`) with thin top-level facades preserving every public import;
add group-scope tests before moving. New `qt_gui/css_preset_bar.py` (group chips /
picker / changed-rows preview) is shared by Effective variables and CSS workbench;
apply/undo flows through `StyleController` → `JobDocument` transaction (one undo for
all keys) and locks; no per-panel history logic.

**Tests.** `all_presets("css")` disjoint from format; Table preset changes no
non-table variable; pinned/explicit values win; one undo restores every key;
round-trip export/import of group preset; Qt panel test.

## Slice 5 — Block-pattern library (`4`)

**Status:** implemented (see CHANGELOG): `styles/patterns/` manifest + three patterns
(tinted callout, ruled pull quote, stat strip), Qt-free `cssbuild/patterns.py`,
`content.patterns` schema v3 migration/backup/report, renderer `mdp-pattern-*` classes,
`stack_editor.py`/`patterns_panel.py`, and `tests/test_patterns.py` including PDF
raster proof and disable-restores-style. Wiring the panel into the main dock continues
with Sweep B.

**Idea.** Middle tier between curated styles and raw CSS: combinable, documented
patterns with HTML signatures, CSS fragments, typed options and live previews.

**Changes.**
- New `mdprint/styles/patterns/` with `<id>.css` + `patterns.json` (id, name,
  family, targets = role names, declares `--mdp-pat-*` variables with type/default,
  sample markdown, requires).
- New core `mdprint/cssbuild/patterns.py`: resolves job content pattern ids + option
  values into one ordered fragment; validates pattern files at load; pattern rules
  use only class/role selectors and `--mdp-pat-*`, never geometry.
- `cssbuild/assembly.py`: insert pattern CSS after style CSS and before generated
  `:root`; update `CONTRACT.md`.
- Job stores ids (plus option values) not CSS text; update `spec.py`/fields/token
  registry and token-count test if a registry field is added; docs regenerated.
- UI: Patterns tab (or page in Modules dialog): cards with name/family/targets/
  options, enable box, up/down, variant combo, typed option rows using
  QuickStylePanel factories, View sample preview; reuse ModulesPanel mechanics.

**System rewrite / modularisation pairing.** Extract the generic ordered-stack widget
from `modules_panel.py` into `qt_gui/stack_editor.py` (shared by modules and
patterns); new `qt_gui/patterns_panel.py` is view-only and talks to
`StyleController` → `JobDocument` transactions for enable/reorder/option edits.
Patterns in job JSON get a schema bump (`JOB_SCHEMA_VERSION` 3) with forward migration,
backup/change report, JSON Schema export and round-trip tests; pattern options register
through `style_registry`/fields and `mdprint settings --docs`. `cssbuild/patterns.py`
stays Qt-free with validation/fixtures in core tests; no new code in `window.py`.

**Tests.** First three patterns (tinted callout, ruled pull quote, stat strip) each
with one option; preview cards; printed-PDF tests verify decoration in target roles
and no effect elsewhere; disabling restores style exactly; pattern validation rejects
bad selectors/geometry; docs/CONTRACT updated.

## Slice 6 — Live external CSS + source-mapped diagnostics (`5`)

**Status:** core and Qt watching implemented (see CHANGELOG):
`css_sourcemap.py`, `css_inspection` source map/badge helpers,
`qt_gui/external_css.py` (`ExternalCssWatcher` + `ExternalCssBar`), verified by
`tests/test_css_sourcemap.py`. Wiring the status bar into the CSS workspace dialog and
external-file line badges into the Effective variables rows continues with Sweep B.

**Idea.** Point `css.extra_css_file` at a file edited in an IDE; mdprint watches it,
reloads on save, runs diagnostics and maps assembled lines to the source file.

**Changes.**
- `css_inspection.py`: `SourceMap` from `stylesheet_parts()` (`{layer: (label,
  start_line, end_line)}`) shared by `_find_matches()` and diagnostics.
- `cssbuild/diagnostics.py` / `stylesheet_findings`: errors carry file, line,
  column; optional `/* source: file:line */` comments in exported assembled lines.
- Qt `InlineCssEditor` (css_components.py): status strip (path basename, mtime,
  bytes, watching); "Auto-reload on save" + "Rebuild draft preview on reload"
  checkboxes; 250 ms debounce; Open file via `QDesktopServices`; diagnostic rows
  clickable to copy `path:line:col`; Effective variables shows
  "External file · line N" badge consistent with `variable_trace`.
- Missing file shows plain message, never traceback; push history before emitting
  changes.

**System rewrite / modularisation pairing.** New core `mdprint/css_sourcemap.py`
(shared by `css_inspection` and `cssbuild.diagnostics`, Qt-free); split Inline CSS UI
out of `css_components.py` into `qt_gui/inline_css_editor.py` if the component grows.
File watching/debounce lives in `qt_gui/external_css.py` / `StyleController` using
`TaskService` cancellation (stale re-reads rejected) and `PreviewController` for
optional draft rebuild; missing-file/parse errors surface via the notification centre.
CLI diagnostics reuse the core source map; no ad hoc `QTimer` logic inside window mixins.

**Tests.** Two saves → two reloads; syntax error maps to correct extern file line;
missing file message; source-map unit tests across base/style/inline/external
layers; Qt offscreen debounce test with QFileSystemWatcher mocked/temp file.

## Slice 7 — Specimen gallery (`6`)

**Status:** core, CLI and Qt gallery implemented (see CHANGELOG):
`specimen.py`, `styles/specimen.md`, `qt_gui/specimen_gallery.py` cached active/mini
cards with TaskService/PreviewController stale rejection, and
`mdprint gallery --specimen --json`; tests in `tests/test_specimen.py`. Wiring the
Specimens tab into the style-gallery dialog continues with Sweep B.

**Idea.** Replace style thumbnails with a specimen sheet exercising every element
family, using current job variables, plus group mini specimens.

**Changes.**
- Add `mdprint/styles/specimen.md` canonical fixture (h1–h4, paragraph, lists/tasks,
  quote/callout, 3-col table, code, figure, footnote, contents).
- Style gallery tabs: Styles (today), Specimens, Modules. Specimens: one large active
  card + mini cards Typography, Paragraphs, Lists, Quotes & figures, Tables, Code,
  Colour, Page; badges when current job overrides belong to a group (role map).
- Group slices from heading sections; reuse preview worker; cache by
  `(style_id, job digest, group)`. No stylesheet change.
- Optional CLI `mdprint gallery --specimen --json` returns ids, faces, densities.

**System rewrite / modularisation pairing.** New core `mdprint/specimen.py` (fixture
slices, cache-key composition, serde, Qt-free); new `qt_gui/specimen_gallery.py` view
(extract style-gallery code out of `quick_style.py`/`preview.py` into
`qt_gui/style_gallery.py` if needed); render requests run through shared `TaskService`
with cancellation/stale-result rejection and `PreviewController` PDF lifecycle, so
changing style/variables cannot let an old specimen overwrite a newer one. CLI uses
new `cli_gallery.py`. Cache key includes style id, job digest, group and axis values.
`window.py` only wires the tab/controller; no panel-local threading.

**Tests.** Active style card + Tables/Code mini cards; first paint uses cache;
changing table padding dirties only the Tables card; fixture parses through real
pipeline; no new files in old styles list test expectations.

## Modularisation sweeps (paired with the style slices)

**Sweep A — core pipeline monoliths (after Slice 2 or in parallel when facades are
tested).** Split, behind re-export facades and with import-layering/smoke tests:

- `pipeline.py` (852) → `mdprint/pipeline/` package: `stages.py` orchestration,
  `cache.py` cache identity/provenance hashing, `report.py` result models; keep
  `mdprint.pipeline` public functions/classes re-exported.
- `mdpasses.py` (811) → `mdprint/mdpasses/` package by pass family (footnotes,
  captions/references, tables/tasks, media/embeds) with the same ordered pass API.
- `impose.py` (770) → `mdprint/impose/` package: grid planning, signatures/pagination,
  cell transforms, verification; plan dataclasses stay stable.
- `pdfops.py` (738) → `mdprint/pdfops/` package: inspect/extract, raster/compare,
  merge/optimise; existing CLI/Qt imports keep working through the facade.
- `fields.py`/`tokens.py` and `presets.py`/`preset_scope.py` splits are taken with
  Slices 1/3 as above; `cli_commands.py`/`cli.py` get style/gallery command modules
  and a domain split only where it removes duplication.
- Acceptance: every facade re-exports its previous public API (tested via
  `dir`/import smoke), `ruff`/`mdprint audit`/full offscreen suite green, module sizes
  recorded in `docs/ARCHITECTURE.md`, no new cycles or Qt imports in core.

**Sweep B — Qt shell and editors (after foundation rails + Slice 2, continuing to
Slice 6).** Move orchestration out of mixins into controllers/services; keep
`window.py` composition-only and shrinking toward < 500 lines:

- `qt_gui/settings.py` (651) → settings history/bindings/dialog helpers (history
  delegates to `JobDocument`); `qt_gui/window.py` (650) wires controllers, menus and
  docks only; `qt_gui/proof_work.py` (548) and `preview.py` (588) delegate selection/
  PDF lifecycle to `PreviewController`/`InspectorController`; `quick_style.py` (421),
  `css_workbench.py` (493), `css_workspace.py` (452), `css_components.py` split along
  view/controller seams touched by Ideas 1–8.
- Replace ad-hoc workers/timers in touched paths with `TaskService`; route errors
  through notifications; keep offscreen workflow tests and accessibility zero-findings.
- Acceptance: no new module > 600 lines where practical, `window.py` < 500 target or
  documented progress toward it, all existing Qt tests + new offscreen tests green,
  `mdprint audit` clean, `docs/ARCHITECTURE.md` ownership table updated.

## Delivery checklist per slice

1. Read existing modules/tests and note baseline; check the modularisation map and
   current file sizes so the slice does not grow a monolith.
2. Implement core first (Qt-free, behind facade if moving code), then CLI/HTTP where
   relevant, then Qt via controllers/services and mixin facades; add architecture-guard
   and accessibility coverage.
3. Add/extend tests with real fixtures/PDF proof where the idea touches print; prove
   stale-result/cancellation and undo behaviour for async/controller work.
4. Regenerate `docs/SETTINGS.md` if registry surface changes; update JSON Schema and
   migrations for job-JSON changes; update `CONTRACT.md`/`QT-STYLE-CSS.md` for CSS
   contract changes.
5. Update `docs/ARCHITECTURE.md` (ownership/size table), `CHANGELOG.md`,
   `ROADMAP.md`/`MISSING-FEATURES.md` status and this plan's checkboxes.
6. Run targeted tests, then `ruff`, `mdprint audit`, full offscreen suite; commit and
   push coherent slice to `origin/main`.
7. After all seven slices + sweeps: rebuild one-folder + one-file packages and run the
   external-copy GUI + four-renderer smoke tests under minimal PATH.
