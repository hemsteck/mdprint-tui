# UI modularisation, measured tables, Vivliostyle panel and sheet IDs — ordered plan

Goal: `docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md`.

Status: active plan, recorded 2026-12-29 from the user's brief and the five
multiple-choice decisions. Delivery rhythm: one coherent slice, then test/verify
and report; keep job/preset/CLI formats and renderer behaviour compatible unless a
documented migration is required.
Progress: **slice 1 done** (2026-12-29) — compact UI density/style cleanup in
`qt_gui/density.py` + `qt_gui/theme.py`, persisted View → UI density, trimmed
stylesheet, lazy row error polish; `tests/test_ui_density.py` green.
**Slice 2 done** (2026-12-29) — `qt_gui/sidebar_panels.py` registry and two right
docks: Layout (Imposition + Output) and Design (Type + Page + Blocks + Style +
Document), synced search/Show-all, focus routing, preset-bar ownership, View
toggles, `design_visible` workspace/autosave, responsive four-dock sizing;
`tests/test_sidebar_panels.py` green.
**Slice 3 done** (2026-12-29) — `mdprint/table_columns.py` measured column solver
(bounds, balanced slack, dash weights, overflow), new min/max mm fields, measured
`auto` colgroups, refined table-width/float precedence, shared flow/measure use;
`tests/test_table_columns.py` with printed-PDF extent check green; `SETTINGS.md`
regenerated.
**Slice 4 done** (2026-12-29) — `qt_gui/vivliostyle_panel.py` bottom panel beside
the Styling workbench (split horizontally), engine-only fields moved from Design,
Block Layout / flow / support actions, table width/span controls with renderer
notes, `vivliostyle_visible` workspace/autosave and View toggle; all green and one
startup window.

Implementation order: **1 → 2 → 3 → 4 → 5**, with slice 6 continuous.

| # | Slice | Main outcome | Primary owners | Acceptance proof / tests |
|---|-------|--------------|----------------|--------------------------|
| 1 | UI density + style cleanup | Compact default density (~12 px base, tighter rows/padding, smaller pins), comfortable toggle, redundant heavy styling removed | `qt_gui/app.py`, new `qt_gui/theme.py` or density helper, `settings_widgets.py`, `style_dock.py`, `window_chrome.py`, `responsive_layout.py` | Row height/font metrics, focus order/accessibility tests, startup + settings build timing, screenshot check; no startup flash |
| 2 | Two right sidebars: Layout + Design | Data-driven sidebar registry; Layout (Imposition, Output) and Design (Type, Page, Blocks, Style, Document) as independent docks with preset bars, search/focus routing, view toggles, workspace persistence | new `qt_gui/sidebar_panels.py` (or `settings_sidebar.py`), `qt_gui/settings.py`, `window_chrome.py`, `workspace_layouts.py`, `responsive_layout.py` | Dock/visibility/compact/autosave tests, field search/focus routing, output vs format preset bar ownership, startup probe |
| 3 | Measured auto columns + table/span controls | Core column-width solver (min/max, balanced slack, dash weights, decimal alignment, overflow safety); refined table width/span controls and precedence; printed PDF spans verified | `mdprint/table_layout.py` or new `mdprint/table_columns.py`, `mdprint/mdpasses/tables.py`, `mdprint/flow.py`, `mdprint/measure.py`, `mdprint/fields.py`, `mdprint/validation.py`, `qt_gui/block_editor.py`, settings metadata | Unit width-solver tests with fonts/dash rows/min-max; PDF extents/rolls for auto/fixed/auto-span cases; CLI/Qt job parity; fixture for column spans 1/half/full; `docs/SETTINGS.md` |
| 4 | Vivliostyle bottom panel + split bottom bar | Flow/engine-exclusive fields + Block Layout tools in new bottom dock, sibling of Styling workbench; bottom area split horizontally; table width/span remain in table controls with renderer notes | new `qt_gui/vivliostyle_panel.py`, `style_dock.py`, `window_chrome.py`, `workspace_layouts.py`, `responsive_layout.py`, `qt_gui/capabilities.py`, `fields.py`/`setting_info.py` metadata | Engine-only field set test, moved fields absent from Design but found via search/focus, dock split/tabify/workspace/autosave tests, View toggles, accessibility; startup probe |
| 5 | Sheet identification overlay | `off` / `compact` / `verbose` sheet ID overlay, default verbose for new jobs; stamped on imposed PDF and shown in Sheet map preview | new `mdprint/sheet_identity.py` (Qt-free), `mdprint/overlay.py`, `mdprint/impose/rendering.py`, `mdprint/pdfops`, `spec.py`, `fields.py`, `qt_gui/preview.py`/`sheetmap`, CLI/validation/presets | PDF text extraction of date/time + sheet N/M + title; compact vs verbose vs off; preview parity; reproducible date; existing golden PDFs explicit `off` or updated intentionally; docs/SETTINGS.md |
| 6 | Verification and cross-surface parity | ruff/audit/full offscreen suite, docs, compatibility, startup probe, optional improvements/fixes discovered on the way | all touched modules, docs, tests | Commands in goal doc; commits pushed to `origin/main`; no portable rebuild unless asked |

## First slice — UI density and style cleanup

**Goal:** land the compact default density and remove styling overhead before the
new docks are built, so every later UI slice uses the same metrics.

**Scope**
- Add a persisted **UI density** preference (`compact` default, `comfortable`
  optional), exposed via View/menu or preferences; compact target is about a 12 px
  base UI font (from the current larger default), tighter row margins/spacing and
  smaller pin buttons while retaining accessible names, visible focus rings and
  keyboard operation.
- Move global density/style rules into one helper/module instead of scattering
  per-widget styles; remove decorative QSS/effects that are not needed for state,
  hierarchy, contrast or focus, and avoid repeated stylesheet polishes on hot
  refresh paths. Keep palette roles and semantic error/disabled/selection styles.
- Update fixed label widths, pin sizes, slider field widths, dock/default widths
  and compact/responsive constants to match the denser scale.
- Measure before/after: startup to single visible window, settings panel build
  time, and a screenshot/accessibility check.

**Acceptance proof**
- `ruff` clean and targeted Qt tests green, including existing
  `tests.test_qt_accessibility*`, `tests.test_workspace_*`,
  `tests.test_style_dock`, `tests.test_startup` and new density/geometry tests.
- A `test_ui_density.py` verifies compact is the default, comfortable restores the
  legacy scale, row height/spacing/pin size follow the density, and stylesheet
  strings/colors needed for focus/error/disabled states remain.
- Startup monitor shows exactly one `mdprint` window and settings construct within
  the recorded baseline budget while the UI remains usable at 760 px minimum width.

## Slice 2 design — Layout and Design right sidebars

- Replace the single accordion factory with a sidebar panel registry:
  - `layout`: tabs `Imposition`, `Output`; owns the output preset bar.
  - `design`: tabs `Type`, `Page`, `Blocks`, `Style`, `Document`; owns the format
    preset bar (and AI style entry).
- Build two independent `QDockWidget`s docked on the right side (side by side or
  tabbed as the user arranges); the existing `settings` object remains the single
  job-editing model (or a shared controller facade) so undo/redo, pins, validation,
  field refresh and style sync are not duplicated.
- Search should find settings across both panels and route to the owning panel/tab
  when a field is focused; a hidden panel must be shown when focusing a field.
- Persist dock geometry/visibility in workspace layouts and crash autosave; adapt
  responsive/compact widths for two narrow sidebars; update View menu with separate
  toggles; keep `settings_dock` compatibility aliases for existing tests/callers
  where practical.
- Guard against parentless `setVisible(True)`/`show()` during construction.

## Slice 3 design — table sizing and span controls

- Extract the width calculation into a Qt-free solver that, given measured cell
  content, current table font, cell padding and available width:
  1. computes each column's minimum width (longest unbreakable token / numeric
     token / type floor) and preferred width (natural content width with wrapping
     preference), plus optional dash-row weight hints;
  2. clamps columns to `[min, max]` using available width/block options;
  3. distributes remaining slack proportionally or balanced without violating
     minimums; and
  4. returns widths/colgroup percentages and a fit/overflow verdict that the flow
     planner and stored `mdp-table` blocks can use.
- Apply the solver when auto sizing is selected; keep `table_layout` modes
  (`style`, `fixed`, `auto`) job-compatible, define and document whether `auto`
  uses measured widths while `style` remains stylesheet-owned. Reuse `table_panels`
  and numeric alignment rather than duplicating width logic.
- Refine the table controls: group table width strategy (`auto` / `column` / `half`
  / `full`), auto-grade threshold/wide-span toggle, table wrap and per-table
  override controls; explain interactions and disable/hide dependent controls when
  a mode makes them irrelevant. Keep span/width options in table controls with a
  renderer note pointing to Vivliostyle where the flow planner is required.
- Verify with printed PDFs: content columns fit the cell/page box, nested numbers
  stay aligned, dash weighting observed, spanning tables use the requested columns,
  and existing fixtures keep rows/text.

## Slice 4 design — Vivliostyle bottom panel and split bottom bar

- Define one canonical engine-only set (metadata in `fields`/`setting_info` or a
  small `ENGINE_ONLY_KEYS` table) including:
  - `renderer`;
  - `content.wide_table_flow`;
  - `content.table_page_floats`;
  - `content.column_rule`;
  - block-layout overrides (`job.block_layouts`) and their editor/compare actions,
    plus the flow/support entry points (`Compare wide-table flow…`, `Inspect text
    flow…`, `Renderer support and PDF fonts…`).
- Table width/span fields (`content.table_span`, `span_wide_tables`,
  `span_min_table_cols`, `table_wrap`) remain in table controls, with renderer
  notes and links to the Vivliostyle panel where needed.
- New `VivliostylePanel(QDockWidget)` lives in its own module, wired by a mixin so
  `window.py` stays small. It hosts the moved field rows (using the same
  `SettingRow`/validation/pin/undo plumbing) plus buttons for Block Layout review,
  flow comparison/inspection and capability documentation.
- Bottom bar split: `StyleWorkbench` and `VivliostylePanel` are sibling
  `QDockWidget`s in the bottom area; use `splitDockWidget(style_dock,
  vivliostyle_dock, Qt.Horizontal)` (first run/default), allow tabify/float/drag,
  persist both in workspace layouts/autosave, add both to View toggles and
  responsive heights. Fields moved out of the Design sidebar must still be found
  by search and opened/focused in this panel.

## Slice 5 design — sheet identification overlay

- Add a job/spec field (proposed `sheet.sheet_identify`, enum `off|compact|verbose`,
  default `verbose` for new jobs) with registry/field/validation/CLI support. It
  belongs to the output/imposition preset scope; old jobs loading without the key
  receive the documented default through normal field defaults.
- Add a Qt-free `sheet_identity` helper that formats lines such as:
  - compact: `2026-12-29 14:05 · sheet 2/8 · pages 3–4`
  - verbose: date/time, job title or first input name, sheet N of M, logical pages
    on the sheet, mode, style, renderer, duplex/face information.
- Reserve a clear area (top or bottom sheet margin; respect trim/bleed/crop marks
  and printer non-printable inset) and draw with readable font/colour; compare
  with existing overlay guides and `overlay.draw_sheet_cells`. Preview the same
  text in the Sheet map / sheet preview so screen and PDF agree.
- Stamp the overlay into imposed PDF output in the imposition/PDF stage, before or
  alongside existing marks; keep it selectable text so test extraction can verify
  it. Honour fixed-date/reproducible mode (use the same fixed timestamp source,
  never a new uncontrolled time in reproducible builds).
- Tests: verbose stamp contains date/time, sheet N/M, title/pages; compact has the
  short form; off produces no stamp; repeated build with fixed date is stable;
  page content is not obscured (placement inside sheet margin); update fixtures
  and `docs/SETTINGS.md`.

## Modularisation and file-size map

- New focused modules preferred: `qt_gui/theme.py` or density helper,
  `qt_gui/sidebar_panels.py`/`settings_sidebar.py`, `qt_gui/vivliostyle_panel.py`,
  `mdprint/table_columns.py` (or a tightly scoped extension of `table_layout.py`),
  `mdprint/sheet_identity.py`.
- `window.py` stays composition-only; new dock wiring goes into mixins or
  `window_chrome.py` helpers keeping files under the 900-line audit ceiling.
- Keep core width/sheet-id modules Qt-free and importable without PySide6.
- Do not remove legacy setting keys without a versioned migration; add new fields
  through `fields.py`/spec + registry and update token-count assertions and
  generated settings docs together.

## Continuous guardrails

- Verify printed PDFs for every renderer/layout claim; never judge only by markup.
- Preserve current job/preset/recipe/CLI formats; additive fields/defaults and
  migrations only.
- Default new jobs to verbose sheet ID and compact UI density per user decisions;
  existing golden tests may pass explicit `off`/comfortable where they pin old
  output.
- No portable package rebuild unless the user explicitly asks; record that stale
  `dist/` builds do not include these changes until then.
- Every slice: tests, docs/status updates, `ruff check mdprint tests`,
  `mdprint audit`, targeted/full offscreen suite, startup flash probe, commit and
  push to `origin/main`.
