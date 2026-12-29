# Goal — UI improvement: left imposition, split panels, creative workbench

## Objective

Improve the mdprint desktop UI: move Imposition to the left, split and
rearrange the remaining settings panels, split Style and Layout settings into
new dedicated panels, and add creative, productive features selected from the
Telegram survey.

## Survey answers (Telegram, recorded 2026-12-29)

- `1d` — Left bay: **separate second left dock** (Documents stays; new
  Imposition dock beside it).
- `2a` — Right side split into **4 panels**: **Layout / Style / Blocks /
  Document**.
- `3b` — Imposition extras: **one-click mode cards** (Booklet / N-up / Zine /
  Pocketfold).
- `4b` — Center/preview: **before/after compare**.
- `5a` — Panel ergonomics: **drag tabs between docks**.
- `6ac` — Style panel: **style gallery with thumbnails** + **style tags/vibe
  search**.
- `7b` — Layout panel: **layout preset cards with previews**.
- `8d` — Workbench extras: **shortcut cheat-sheet**.
- Extra: **add much more module presets** and **integrate Modules as a panel**.

## Chosen panel map (to implement)

- **Left:** Documents dock + separate **Imposition** left dock: Sheet tab and
  one-click mode cards (Booklet / N-up / Zine / Pocketfold).
- **Right, four panels:** **Layout** (Output + Page: Layout/Scaling),
  **Style** (Type + Style: Style/Colour), **Blocks** (Lists, Code, Tables,
  Quotes & figures), **Document** (Document, CSS); plus first-class
  **Modules** panel.
- **Bottom:** Styling workbench (Quick style, CSS workbench, AI styles) and
  Vivliostyle dock; Console hidden by default.
- Existing search, pins, preset bars, undo history, workspace layouts and
  focus routing stay intact.

## Subgoals

1. **Slice 0 — scope:** record Telegram answers, finalize panel map and feature
   list in this file; update goal subgoals. (this record)
2. **Slice 1 — left Imposition:** move Imposition (Sheet) to a separate
   left-side dock; add one-click mode cards; preserve focus routing, View menu,
   workspace layouts, shortcuts, accessibility and Qt tests.
3. **Slice 2 — four-panel split:** split remaining settings into Layout, Style,
   Blocks and Document panels; keep pins/search/undo/preset bars; allow dragging
   tabs between docks; migrate saved workspace layouts.
4. **Slice 3 — Modules panel + presets:** expand built-in module presets
   substantially across all five scopes (target 65+) and integrate Modules as a
   first-class panel with tests/docs.
5. **Slice 4 — creative features:** Style gallery with thumbnails + style
   tags/vibe search; Layout preset cards with previews; before/after proof
   compare; shortcut cheat-sheet improvements.
6. **Slice 5 — verify & ship:** ruff, audit, offscreen Qt suites, startup probe
   exactly one window, screenshots, docs check; commit and push each slice.

## Delivery log

- **Slice 1 (done):** Imposition moved into its own **left dock** below
  Documents; one-click **Booklet / N-up / Zine / Pocketfold** mode cards added
  with explicit-sheet preservation; View menu toggle, focus routing, workspace
  layout/autosave keys (`imposition_visible`, default true for old layouts),
  accessibility names and Qt tests updated. Verified: ruff, audit, Qt access /
  workspace / core / style-UI suites, startup probe 3/3 green.

- **Slice 2 (done):** right settings split into four dock panels — **Layout**
  (Output, Page), **Style** (Type, Style), **Blocks**, **Document** — tabbed in
  the right dock area with native movable/tabbed docks for drag-tab docking;
  format preset bar lives on Style, output preset bar on Imposition; search,
  pins, undo, focus routing and View-menu toggles preserved. Workspace layouts
  migrate legacy `design_visible` → `style_visible` and store blocks/document
  visibility (old layouts default visible). Verified: ruff, audit, Qt access /
  workspace / startup suites (42 tests) green.

- **Slice 3 (done):** built-in modular preset catalogue expanded from 35 to
  **83** entries across all five scopes (tables 18, code 16, blocks 18, type 17,
  page 14), validated against field scopes/choices/ranges; **Modules** is now a
  first-class right-hand dock tabbed with Layout/Style/Blocks/Document, with
  View-menu toggle and `modules_visible` workspace persistence (old layouts
  default visible). Verified: ruff, audit, module-preset tests 4/4, style-UI 51
  tests, workspace 16 tests, sidebar window test green.

- **Slice 4 (done):** creative workbench features delivered — **Style gallery**
  thumbnails (icon-grid swatch previews) + **vibe filter/tag search** and a
  Style-panel gallery button; **Layout preset cards** (8 painted previews) in
  the Layout panel; **Before / after** proof-compare preview tab + toolbar
  action wired to previous/current builds; **keyboard cheat-sheet** upgraded
  with menu filter, action/shortcut counts and copy-to-clipboard. Verified:
  ruff, audit, style-UI 51 tests, gallery/accessibility/sidebar/preview tests
  green.

- **Slice 5 (done):** verification and visual proof — responsive width tuning
  (single right dock stack; narrow mode collapses documents + imposition),
  legacy saved dock layouts and legacy prefs panels skip `restoreState` and
  migrate to `layout_version 2`, Modules dock no longer stretches the right
  stack; verified ruff clean, audit clean, docs check OK, Qt core 53 tests OK,
  access/workspace/startup/style-UI 93 tests OK, styles/style-UI 95 tests OK,
  module presets 4/4 OK; fresh app screenshot confirms Imposition left dock,
  Layout/Style/Blocks/Document/Modules right tabs, layout cards, styling
  workbench and Vivliostyle dock.

## Follow-up — dense grid, live type and adaptive grouping

- **Grid:** proof preview is the central pane; left has full-height **Documents
  | Imposition** sidebars; right inner is one tab group (**Layout | Blocks |
  Document | Modules | Vivliostyle**), right outer is a full-height **Style**
  sidebar; bottom workflow strip tabs **Styling workbench · Style gallery ·
  Modules · Console** with workbench doc summary/build status; gallery has
  thumbnails, vibe/tag search and Apply; grip-dot separators come from styled
  `QMainWindow::separator`/`QSplitter::handle` rules.
- **Proof tabs:** primary Sheet PDF / Reading PDF / Sheet map / Preflight; Live
  type, Before / after and Live square sit under the compact **Inspect** menu.
- **Chrome:** slim dock title bars, icon-only float/close, workbench drag grip;
  Vivliostyle auto-shows for its renderer.
- **Context tabs:** right inner always shows Layout / Blocks / Document; Modules
  and Vivliostyle hide behind **More** until used by the job or revealed; View
  actions and auto-show stay in sync.
- **Handles, lock, tabs:** grip dots; double-click equalizes, Shift-click
  collapses/restores a sidebar, drag shows a px tooltip; View → Lock layout
  persists; Show all panels shows each dock once; tab pins/order persist;
  slider edits commit after 400 ms.
- **Outer split:** full-height Style sidebar stacks **Typography** (Type, body,
  headings, paragraphs, colour) above **Style** (catalogue, gallery, CSS).
- **Dragging & bars:** every dock is movable/floatable/closable everywhere;
  workbench has Quick edits / CSS / Gallery / Modules strip and movable tabs;
  top toolbar groups File / Build / View / Style / Density plus Presets.
- **Workspaces:** default Standard (all information), Proof and Print check;
  legacy layouts migrate; save/restore/manage stays in View.
- **Options:** all 289 fields expose in panels, including Sheet identification
  and Preview page count.
- **Live square:** direct-CSS 168 px square sample re-coloured from `--mdp-*`
  variables without layout processing.
- **Live type:** small fixed-sample `LiveTypePane` re-renders directly from
  style variables and content fields on job changes — no layout/pagination
  pass; block picking continues on the Reading PDF.
- **Grouping:** sidebars never become tabs. Multi-section sidebar content uses
  `SectionTabsHost`: accordion section groups become a tab group when width
  <1050 px or dock height <540 px and restore accordions when wide; search
  hides empty tabs.
- **Density & migration:** ultra-compact 9 px / 12 px, label 96 px, pin 12 px,
  slider 48 px, style dock 105 px; comfortable 12 px / 18 px. Prefs
  `layout_version < 5` and workspace `layout_version < 4` skip `restoreState`
  and land on the grid; new saves write 5/4.
- Verified: ruff, audit, core 53 OK, access 23 + style-UI 51 OK, workspace 16
  OK, styles/startup 47 OK; fresh screenshot confirms grid, gallery dock,
  adaptive tabs, resizing handles and command strip.

## Verification and constraints

- Preserve all existing Qt surfaces, settings keys, job/preset/schema formats,
  CLI commands and public import facades; core stays Qt-free; modules ≤600 lines.
- No parentless `setVisible(True)`/`show()` startup flashes; no credentials
  persisted; never delete `.venv`, `dist/`, `D:/mdprint-vivliostyle`, user
  jobs/presets/styles/fonts or git history; no portable rebuild unless asked.
- Gate: `ruff check mdprint tests`, `mdprint audit`, offscreen Qt suites
  including workspace/accessibility/startup, startup probe plus screenshot for
  visual changes, `mdprint docs --check`; commit and push each coherent slice.
