# Goal: Modular workbench UI, measured table sizing, Vivliostyle bottom panel and sheet identification

## Why

The Qt workbench has grown into one large options sidebar plus a single shared
bottom dock. Physical page setup, typography, table handling and Vivliostyle-only
flow controls sit in one long accordion; the bottom styling workbench also carries
the only home for styling workflows, while engine-specific controls and per-block
layout tools are buried among general settings. The current UI also uses a
comfortable-but-generous font/spacing scale and some styling that costs paint time.

At the same time, table handling still relies largely on browser `table-layout:auto`
or uniform fixed columns, and table-width/column-span options overlap. Printed
imposed sheets carry no identifying date/time footprint, so loose sheets cannot be
matched to a job or a print run after they leave the proof view.

This goal makes the UI more modular without breaking existing job/preset/CLI
formats, turns table auto sizing into a measured core feature, gives Vivliostyle a
dedicated flow panel in a split bottom bar, compacts the default density, and adds
a configurable sheet identification overlay that is on in verbose mode by default
for new jobs.

## User brief

- Make the UI more modular by splitting the options panel into a new sidebar
  intelligently.
- Improve auto-sized columns in tables.
- Refine the options for table handling and column spanning.
- Move all Vivliostyle options into a new bottom panel; split the bottom bar for
  that.
- Decrease the UI font size and make settings more compact; remove UI styling that
  is unnecessary or hinders performance.
- Add a date/time verbose output overlay to sheets so they can be identified.
- Along the way, make other improvements and fixes wherever they benefit the
  functionality and tools.

## Decisions (multiple-choice answers, 2026-12-29)

1. **Sidebar split** — split into two right sidebars:
   - **Layout**: Imposition + Output.
   - **Design**: Type + Page + Blocks + Style + Document.
2. **Auto-sized table columns** — measured content-proportional widths with
   per-column minimum/maximum bounds, balanced slack distribution and delimiter-row
   dash weights.
3. **Vivliostyle panel scope** — move only flow/engine-exclusive fields plus the
   Block Layout editor (renderer, wide-table flow, page floats, column rules,
   block layouts); table width/span options stay with the table controls with
   renderer notes.
4. **Sheet identification overlay** — configurable `off` / `compact` / `verbose`,
   default **verbose** for new jobs; stamped onto imposed sheets and mirrored in
   the sheet preview.
5. **Density** — default compact (~12 px base font, tighter rows/padding, smaller
   pins) plus an optional **comfortable** density setting.

## Subgoals

1. **Compact UI density and styling cleanup**
   - Add a persisted UI density preference: default **compact**, optional
     **comfortable**. Compact uses roughly a 12 px base font, tighter settings row
     spacing/padding and smaller pin buttons while keeping accessible names, focus
     outlines and usable hit targets.
   - Remove decorative or redundant Qt stylesheet/effects that do not carry state
     or hierarchy and that cause repeated re-polish/paint cost. Keep semantic
     palette roles, focus/disabled/error states and selection contrast.
   - Verify row heights/font metrics, keyboard focus order and accessibility
     checks; measure startup and settings build time before/after and capture a
     main-window screenshot.

2. **Split the options panel into two native right sidebars**
   - Drive sidebar pages from an explicit panel registry instead of one hard-coded
     `SIDEBAR_TABS` accordion.
   - Create **Layout** (Imposition + Output) and **Design** (Type + Page + Blocks +
     Style + Document) as independent dockable right-hand sidebars, with the
     output preset bar in Layout and the format preset bar in Design.
   - Keep search/focus routing across both panels (a focused field opens the
     owning sidebar/tab), independent View visibility toggles, compact/responsive
     rules, workspace layout capture/restore and crash autosave for both docks.
   - Keep the startup flash guard: never call `setVisible(True)`/`show()` on a
     parentless widget during construction.

3. **Measured auto-sized table columns and refined table/span controls**
   - Replace browser-only auto sizing with a core table column solver that
     measures content in the resolved font: per-column minimum and preferred
     widths, upper/lower bounds, balanced distribution of remaining slack, and
     optional weights from the Markdown delimiter dash row. Respect numeric /
     decimal alignment, long unbreakable tokens and the available column width or
     chosen span; never overflow silently.
   - Emit explicit column widths (colgroup) where the renderer needs them and
     keep CSS `table-layout` behaviour compatible with existing `style` / `fixed`
     / `auto` job values (extend semantics without breaking saved formats).
   - Refine table handling/column-span controls: consolidate the relationship
     between table width strategy (`auto` / `column` / `half` / `full`), wide-table
     auto grading and the span threshold; show dependent controls only when they
     apply; make precedence with floated tables and per-table overrides explicit
     and tested; keep these options in the table controls with inline renderer
     notes rather than moving them to the Vivliostyle panel.
   - Prove results on the printed PDF: column extents inside the page/column box,
     table rows retained, decimal columns aligned, and span 1/2/full cases.

4. **New Vivliostyle bottom panel and split bottom bar**
   - Add a dedicated **Vivliostyle** bottom `QDockWidget` for engine/flow-exclusive
     controls: renderer selection, wide-table flow (`compact` / `prose-below`),
     page floats, column rules, engine support/status and the Block Layout editor
     entry points (block layouts, wide-table flow comparison and flow inspection).
   - Split the bottom dock area horizontally: existing **Styling workbench** dock
     and new **Vivliostyle** dock are independent siblings (dock, float, tabify),
     both captured by workspace layouts/autosave and View visibility toggles.
   - Remove moved fields from the Design sidebar, but keep them discoverable via
     search/focus, which opens and focuses the Vivliostyle panel. Keep table
     width/span controls in table controls with renderer notes.

5. **Sheet identification overlay (`off` / `compact` / `verbose`, default verbose)**
   - Add a job/preset/CLI setting for sheet identification with `off`, `compact`
     and `verbose` modes, default **verbose** for new jobs.
   - Verbose output identifies each imposed sheet with date and time plus job/sheet
     context (title or source name, sheet N of M, logical pages on this sheet,
     mode/style/renderer as useful), placed in a reserved sheet margin/corner so it
     does not cover content; compact uses a short line.
   - Draw the same overlay in the sheet preview/map and stamp it into the imposed
     PDF; honour reproducibility when a fixed date is required.
   - Verify by extracting text from the printed imposed PDF and by checking the
     sheet preview; ensure off restores clean sheets and existing golden PDFs use
     explicit off where they assert exact content.

6. **Verification, parity and compatibility**
   - Add/update tests for every slice, regenerate `docs/SETTINGS.md` when fields or
     defaults change, and update README/ROADMAP/MISSING-FEATURES/CHANGELOG/
     ARCHITECTURE/analysis docs.
   - Keep Qt/CLI/serve/job/preset parity, job/preset JSON compatibility (new
     fields additive or migrated), core modules Qt-free, every module below the
     900-line audit ceiling, and existing renderers/styles intact.
   - External startup probe: exactly one `mdprint` visible window after launch.
   - Run `ruff check mdprint tests`, `mdprint audit`, full offscreen unittest suite;
     run targeted printed-PDF/Vivliostyle tests where a renderer is involved.
   - Do **not** rebuild the portable packages unless the user explicitly asks;
     record that they remain stale until then.

## Constraints

- Preserve existing user-facing behaviour, job/preset/recipe formats, CLI and
  renderer output unless a documented, tested change is required.
- Keep core modules Qt-free; new Qt modules stay cohesive and under the audit
  ceiling, with facades re-exporting moved names where callers patch them.
- No credentials persisted; no physical-printer-only claims.
- Default behaviour follows the answers above: Layout/Design sidebar split,
  measured table columns, flow-only Vivliostyle panel, verbose sheet overlay by
  default, compact UI density by default.
- Other improvements/fixes are allowed whenever they make these features,
  diagnostics, tests or tools more reliable (for example startup-flash guards,
  workspace persistence for new docks, accessibility and performance cleanup).

## Verification

From `C:/Users/Administrator/Documents/mdprint-tui`:

- `env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests`
- `env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit`
- `env -u PYTHONPATH QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -m unittest discover -s tests -t .` (split into alphabetical batches if the shell timeout is near)
- Target tests for UI density/sidebar docks/workspace layouts/accessibility, table
  width solver and printed span PDFs, Vivliostyle panel routing and sheet overlay
  text extraction.
- Startup flash probe (all visible windows/processes, not just `mdprint` title) and
  a desktop screenshot check after the UI slices.

## Delivery rhythm

Implement one coherent slice at a time with tests, docs and a commit/push to
`origin/main`; report measured results and which subgoals remain. The ordered plan
lives in `docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md`.

## Progress

- **Slice 1 — UI density and style cleanup (done 2026-12-29):** `qt_gui/density.py` +
  `qt_gui/theme.py` add compact default (12 px base, 18 px pins, 132 px labels,
  26 px rows, 18 px heading) and persisted comfortable density (13 px, 22 px pins,
  150 px labels, 30 px rows) selectable in **View → UI density**; `SettingRow` /
  `SettingsPanel` / `StyleWorkbench` refresh metrics live. Removed broad global
  button padding and hover styling; `set_error` skips unchanged re-polish. Tests
  `tests/test_ui_density.py`; related Qt suites green; startup probe one window.
  Commit follows the slice verification.
- **Slice 2 — Layout + Design right sidebars (done 2026-12-29):** `qt_gui/sidebar_panels.py`
  adds the panel registry (`SIDEBAR_PANELS`, `tab_spec`, `SettingsSidebar`,
  `SidebarTabsProxy`); `SettingsPanel` owns shared state while rendering Layout
  (Imposition, Output + output preset) and Design (Type, Page, Blocks, Style,
  Document + format preset) sidebars. Both sidebars sync search/Show-all, focus
  routing opens/raises the owner dock; View toggles Layout/Design; workspace layouts
  and autosave carry `design_visible`; responsive widths cover four docks; proof
  focus hides both. Tests `tests/test_sidebar_panels.py`; related Qt suites 106
  tests OK; startup one window; screenshot checked.
- **Slice 3 — measured auto table columns + refined table/span controls (done
  2026-12-29):** `mdprint/table_columns.py` solver (content-proportional widths,
  per-column min/preferred bounds, balanced slack, delimiter dash weights, overflow
  safety); `content.table_column_min_mm` / `content.table_column_max_mm` fields
  (token count 288); auto sizing emits measured colgroups; flow/measure share the
  solver; float wrap > explicit table width > auto grading/span floor precedence
  enforced and documented. Chromium printed-PDF column-extent test passes;
  `tests/test_table_columns.py` + related suites 256 tests OK; SETTINGS.md
  regenerated.
- **Slice 4 — bottom Vivliostyle panel + split bottom bar (done 2026-12-29):**
  `qt_gui/vivliostyle_panel.py` (`VivliostylePanel`, `VivliostyleDockMixin`);
  engine-only rows (`renderer`, `content.wide_table_flow`,
  `content.table_page_floats`, `content.column_rule`) moved out of Design/Layout
  into the bottom panel beside the Styling workbench, with Block Layout / table
  flow / text flow / renderer support actions; table width/span controls stay in
  Tables with renderer notes; `vivliostyle_visible` persisted in workspace layouts
  and autosave; View toggle. Tests `tests/test_vivliostyle_panel.py`,
  `tests/test_sidebar_panels.py` and related Qt/workspace suites green; startup
  probe one `mdprint` window; bottom split screenshot checked.
