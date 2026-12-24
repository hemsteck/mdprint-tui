# Style-system programme: 8-idea implementation plan

Status: active plan (updated 2026-12-24). Goal: `docs/HERMES-GOAL-STYLE-SYSTEM-8.md`.
Implementation order: **1 → 7 → 2 → 3 → 4 → 5 → 6 → 8**.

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
| 8 | Parametric style axes | Style tab | `cssbuild/axes.py` (new), `catalog.json`, `qt_gui/quick_style.py` | Density + accent preview | Variant matches hand-tuned equivalent; explicit body size beats density; audit clean |

## Cross-cutting guardrails

- **Module size**: new panels live in their own files; wiring goes through
  `StyleDockMixin` / `ProofWorkMixin`; keep `window.py` under the 900-line audit
  ceiling; `mdprint audit` stays clean.
- **Qt-free core**: roles, groups, pattern resolution, axes and the doctor are core
  modules; `tests/test_architecture_layers.py` must keep passing with no PySide6
  import in core.
- **One registry**: every new option is a field row or registry entry;
  `mdprint settings --docs` regenerates `docs/SETTINGS.md`; update the token-count
  test when the surface grows.
- **Provenance and undo**: read defaults with `provenance.is_default`, write via
  `fields.set_value`, push history before `job_changed`, restore via
  `EditorSession.restore_requested`.
- **Contract first**: pattern/axis CSS obeys `mdprint/styles/CONTRACT.md` (no
  `@page`, no `@import`, no remote fonts, tunables as `--mdp-*`); update
  `docs/QT-STYLE-CSS.md` and `CONTRACT.md` per slice.
- **Proof is truth**: tests read printed PDFs (page count, edges, extracted text),
  not only CSS strings.
- **Compatibility**: job/preset/recipe formats, CLI/Qt output and renderer output
  stay compatible unless the slice explicitly changes them with tests/docs.

## Slice 1 — Role layer (`1`)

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

**Tests.** Update `tests/test_token_registry.py`, `tests/test_settings_schema.py`
(token count stays 284 for this slice), CSS assembly tests for grouped `:root`
comments; invariant: no variable-owning token lacks group/role. Qt component test
for Role view grouping and "also sets" chips.

**Risks/mitigations.** Metadata drift → derive docs and UI from registry; role
aliases must not rename variables → assert generated CSS still contains all 148
variable links unchanged.

## Slice 2 — Variable doctor (`7`)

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

**Tests.** Fixture per finding code (exactly that code triggers); contrast fixture
using `colour.py`; unit fixture using `units.py`; CLI JSON round-trip; Qt read-only
tab test; fix application goes through `EditorSession` undo and respects locks;
ruff/audit clean.

## Slice 3 — Inspector 2.0 (`2`)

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

**Tests.** Continued table row resolves to block key + role; role selector survives
source edits; dock override sets + undoes (one undo); `data-mdp-role` absent from
printed PDF text/attributes; Qt offscreen test with mocked proof; existing
flow_preview/inspect tests updated.

## Slice 4 — Variable groups with per-group presets (`3`)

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

**Tests.** `all_presets("css")` disjoint from format; Table preset changes no
non-table variable; pinned/explicit values win; one undo restores every key;
round-trip export/import of group preset; Qt panel test.

## Slice 5 — Block-pattern library (`4`)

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

**Tests.** First three patterns (tinted callout, ruled pull quote, stat strip) each
with one option; preview cards; printed-PDF tests verify decoration in target roles
and no effect elsewhere; disabling restores style exactly; pattern validation rejects
bad selectors/geometry; docs/CONTRACT updated.

## Slice 6 — Live external CSS + source-mapped diagnostics (`5`)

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

**Tests.** Two saves → two reloads; syntax error maps to correct extern file line;
missing file message; source-map unit tests across base/style/inline/external
layers; Qt offscreen debounce test with QFileSystemWatcher mocked/temp file.

## Slice 7 — Specimen gallery (`6`)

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

**Tests.** Active style card + Tables/Code mini cards; first paint uses cache;
changing table padding dirties only the Tables card; fixture parses through real
pipeline; no new files in old styles list test expectations.

## Slice 8 — Parametric style axes (`8`)

**Idea.** Curated 16 styles become families with coarse axes: register
(serif/sans/mono/condensed), density (tight → airy, 5 steps), accent
(none/one/duo). Axes derive overrides from the style's own variables, never replace
curated entries.

**Changes.**
- New `cssbuild/axes.py`: `axis_overrides(job, style)` returns sparse variable map
  from style base variables at lower priority than explicit job fields (use
  `provenance.is_default`); register changes font stacks/heading transform only;
  density reuses spacing multiplier (`values.py`); accent maps
  `--mdp-accent`/`--mdp-accent-2` onto palette or neutralises them.
- `catalog.json` gains optional axis defaults.
- UI under style picker in Style tab: 4-way register segment, density slider, accent
  swatches via `quick_style.ColorControl`; derived name label ("09-swiss-minimal ·
  airy · duo accent"); "Save as style preset" creates normal format preset or CSS
  preset for variables; secondary "Recent variants" row, not curated list.

**Tests.** Density + accent preview first; derived variant equals hand-tuned
equivalent for tested style; explicit body size beats density axis; register changes
only intended variables; cache keys include axis values; `mdprint audit` clean.

## Delivery checklist per slice

1. Read existing modules/tests and note baseline.
2. Implement core first (Qt-free), then CLI/HTTP where relevant, then Qt via mixins.
3. Add/extend tests with real fixtures/PDF proof where the idea touches print.
4. Regenerate `docs/SETTINGS.md` if registry surface changes; update
   `CONTRACT.md`/`QT-STYLE-CSS.md` for CSS/pattern/axis contract changes.
5. Update `docs/ARCHITECTURE.md`, `CHANGELOG.md`, `ROADMAP.md`/`MISSING-FEATURES.md`
   status and this plan's checkboxes.
6. Run targeted tests, then `ruff`, `mdprint audit`, full offscreen suite; commit and
   push coherent slice to `origin/main`.
7. After all eight slices: rebuild one-folder + one-file packages and run the
   external-copy GUI + four-renderer smoke tests under minimal PATH.
