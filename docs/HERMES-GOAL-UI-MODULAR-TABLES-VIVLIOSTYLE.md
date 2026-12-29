# Goal: Modular workbench UI, measured tables, Vivliostyle panel, sheet IDs and StyleBot

## Why

The Qt workbench grew out of one large options sidebar plus a single shared bottom
dock: physical page setup, typography, tables and engine-specific flow controls
all lived in one long accordion, while the Styling workbench had no peer for the
Vivliostyle engine and per-block layout tools. The old comfortable UI scale also
cost vertical room and paint time, table auto-sizing was mostly left to the
browser, and loose imposed sheets carried no identifying date/time footprint.

This goal makes the UI modular without breaking job/preset/CLI formats, turns table
auto sizing into a measured core feature, gives Vivliostyle its own bottom panel
next to the Styling workbench, compacts default density, adds a verbose sheet ID
overlay by default, and extends the styling workflow with expanded CSS groups and
StyleBot-like interactive block styling. It also keeps the mdprint documentation
and agent skills current and easy to enter.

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
- **Added 2026-12-29:** review/clean/simplify/optimise all mdprint-related skills
  and skills used while building it.
- **Added 2026-12-29:** open mdprint with all related Markdown files in an
  intelligent order with a table of contents.
- **Added 2026-12-29:** improve CSS options and grouping, show every group expanded
  by default, and allow interactive block styling of padding, margin, borders,
  background, typography and width (StyleBot-like).

## Decisions (answered multiple-choice, 2026-12-29)

1. **Sidebar split** — two right sidebars: **Layout** (Imposition + Output) and
   **Design** (Type + Page + Blocks + Style + Document).
2. **Auto-sized table columns** — measured content-proportional widths with
   per-column minimum/maximum bounds, balanced slack distribution and delimiter-row
   dash weights.
3. **Vivliostyle panel scope** — only flow/engine-exclusive fields plus Block
   Layout tools (renderer, wide-table flow, page floats, column rules, block
   layouts); table width/span controls stay in Tables with renderer notes.
4. **Sheet identification overlay** — `off` / `compact` / `verbose`, default
   **verbose** for new jobs; stamped onto imposed sheets and mirrored in the sheet
   preview.
5. **Density** — default compact (~12 px base, tighter rows/padding, smaller pins)
   plus optional **comfortable** density.

## Answers to the added-criteria questions (2026-12-29)

1. **Skills cleanup scope (criterion 7):** `mdprint-print-pipeline` plus the
   related mdprint skills **`chatmd`**, **`dense-markdown-print`**, **`pdf`** and
   **`printable-form-generation`**. Do not rewrite unrelated workflow skills.
2. **Reading-order deliverable (criterion 8):** one combined
   **`docs/MDPRINT-COMPLETE.md`** that embeds all selected Markdown files in
   intelligent reading order under a detailed clickable TOC, then open it.
3. **Markdown file set (criterion 8):** hand-written project docs and root docs
   (README, CHANGELOG, ROADMAP, `docs/*.md`, guides), excluding archives,
   third-party and generated test fixtures.
4. **StyleBot surface (criterion 9):** extend the **CSS workbench / Live type
   preview** with a hover/click block picker and StyleBot controls (padding,
   margin, border, background, typography, width) that write block overrides/CSS
   extras while preserving job/CSS formats.
5. **Expanded-by-default scope (criterion 9):** **every settings section in all
   sidebars and every CSS workbench group** starts expanded by default.

## Subgoals

1. **Compact UI density and styling cleanup** — default compact density, persisted
   comfortable alternative, trimmed heavy stylesheet/effects, accessible focus and
   startup-flash guard. **Status: done (slice 1, `be956b7`).**
2. **Split the options panel into two right sidebars** — registry-driven Layout and
   Design docks, preset-bar ownership, search/focus routing, View toggles,
   responsive sizing, workspace/autosave persistence. **Status: done (slice 2,
   `36b5a3a`).**
3. **Measured auto-sized table columns and refined table/span controls** —
   Qt-free solver with min/max bounds, balanced slack, dash weights, decimal and
   overflow safety, measured `auto` colgroups, explicit width/float precedence,
   printed-PDF verification. **Status: done (slice 3, `fc3fc48`).**
4. **New Vivliostyle bottom panel and split bottom bar** — engine-only rows and
   Block Layout / flow / renderer actions in a bottom dock split horizontally
   beside Styling workbench; table width/span controls remain in Tables with
   renderer notes; workspace/autosave and View toggle include
   `vivliostyle_visible`. **Status: done (slice 4, `c191292`).**
5. **Sheet identification overlay (`off` / `compact` / `verbose`, default verbose)**
   — field/validation/CLI/registry, Qt-free `mdprint/sheet_identity.py`, selectable
   PDF stamp in both render and 1-up copy paths, matching SVG sheet-map preview,
   reproducible timestamps, golden tests explicitly `off`, control-sheet check
   explicitly `off`, regenerated `docs/SETTINGS.md`.
   **Status: done (slice 5, `2566aa2`; tests `test_sheet_identity` + `test_check`
   42 OK; full-suite batches green).**
6. **Verification, parity and compatibility** — new tests per slice, token counts
   and docs regenerated, ruff/audit, full offscreen suite in manageable batches,
   startup window probe, desktop screenshot check, commit/push each slice; no
   portable rebuild.
   **Status: done (slice 6).** `ruff check mdprint tests` clean; `mdprint audit`
   clean; full offscreen suite in four alphabetical batches: 425 + 343 + 337 + 376
   = **1481 tests OK** (16 skipped); startup probe exactly one `mdprint` window;
   screenshots checked; slices 1–5, 8, 9 pushed.
7. **Skills cleanup and optimisation (criterion 7)** — audit
   `mdprint-print-pipeline` plus related mdprint skills (`chatmd`,
   `dense-markdown-print`, `pdf`, `printable-form-generation`), remove
   stale/wrong guidance (for example the old startup flash cause), encode current
   UI/table/overlay workflows and verification commands, remove overlap and
   redundancy, keep procedures workflow-first and class-level.
   **Status: done (2026-12-29):** backups under
   `HERMES_HOME/backups/skill-*-20261229-050200`; updated `mdprint-print-pipeline`
   (SKILL.md rails/docs table + qt-workbench, qt-workspace, tables-and-layout,
   finishing-options, styling-workbench references), `chatmd`, `pdf` +
   `references/markdown-print.md`, `dense-markdown-print` (removed duplicated
   intro, added mdprint handoff), `printable-form-generation`; `check_skill.py`
   and `check_drift.py` validated the mdprint package.
8. **mdprint reading order with TOC (criterion 8)** — create one combined
   `docs/MDPRINT-COMPLETE.md` embedding hand-written project and root Markdown
   docs (excluding archives, third-party and generated test fixtures) in an
   intelligent reading order under a detailed clickable TOC, then open it.
   **Status: done (slice 8):** `tools/build_complete_docs.py` generates
   `docs/MDPRINT-COMPLETE.md` (32 documents, 8,915 lines, 282 unique anchors,
   nested clickable section-level TOC); links added from README and the mdprint
   skill; file opened with the desktop default handler.
9. **CSS options grouping + expanded defaults + StyleBot-like block editor
   (criterion 9)** — improve CSS option grouping; start every settings section in
   all sidebars and every CSS workbench group expanded by default; extend the CSS
   workbench / Live type preview with a hover/click block picker and StyleBot
   controls for padding, margin, border, background, typography and width,
   writing block overrides/CSS extras with reset/undo and compatible job/CSS
   formats. **Status: done (slice 9, `4b21183`):** `mdprint/stylebot.py`,
   `qt_gui/stylebot_panel.py`, CSS workbench Group column/filter + StyleBot tab,
   Live type `PdfBlockPicker`, undoable apply/reset in `StyleDockMixin`;
   `tests/test_stylebot.py` (12 tests) and related suites 78 OK; full suite
   1481 OK; ruff/audit clean.

## Constraints

- Preserve existing user-facing behaviour, job/preset/recipe formats, CLI and
  renderer output unless a documented, tested change is required.
- Keep core modules Qt-free; new Qt modules cohesive and under the 900-line audit
  ceiling, with facades re-exporting moved names where callers patch them.
- No credentials persisted; no physical-printer-only claims.
- Defaults follow the answered choices: Layout/Design sidebars, measured columns,
  flow-only Vivliostyle panel, verbose sheet overlay, compact UI density.
- Never call `setVisible(True)`/`show()` on a parentless widget during construction
  (startup flash guard).
- Do **not** rebuild portable packages (`dist/`, `packaging/build.sh`) unless the
  user explicitly asks; stale `dist/` builds do not include these changes.
- StyleBot edits must preserve existing job and CSS file formats; add settings or
  stored overrides only with tested defaults/migrations.

## Verification

From `C:/Users/Administrator/Documents/mdprint-tui`:

- `env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests`
- `env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit`
- `env -u PYTHONPATH QT_QPA_PLATFORM=offscreen MDPRINT_NO_TEST_LOCK=1 ./.venv/Scripts/python.exe -m unittest tests.<modules> -q`
  (the full suite is 133 modules / 1000+ tests and exceeds one shell call timeout;
  run it in alphabetical batches and confirm every batch exits 0, then record the
  batch totals).
- Targeted tests for UI density/sidebar docks/workspace/accessibility, table solver
  and printed PDF extents, Vivliostyle panel routing, sheet identity PDF/preview,
  CSS grouping and StyleBot editing.
- External startup probe: exactly one visible `mdprint` window; screenshot check
  after UI changes; no portable rebuild.
- For criteria 7–9: skill validation (`skill_view` + `skill_manage`), reading-order
  doc/TOC rendered/linked, expanded-default and block-edit tests.

## Progress snapshot (2026-12-29, after rewrite)

| Slice / criterion | Status | Evidence |
|---|---|---|
| 1 UI density + style cleanup | done, pushed `be956b7` | `tests/test_ui_density.py`; startup one window; screenshot |
| 2 Layout / Design sidebars | done, pushed `36b5a3a` | `tests/test_sidebar_panels.py`; workspace/autosave tests |
| 3 Measured auto columns + span controls | done, pushed `fc3fc48` | `tests/test_table_columns.py` + printed PDF extent |
| 4 Vivliostyle bottom panel + split bar | done, pushed `c191292` | `tests/test_vivliostyle_panel.py`; sidebar/workspace suites |
| 5 Sheet identification overlay | done, pushed `2566aa2` | `sheet_identity.py`; 42 targeted tests; full suite green; golden/control-sheet explicit `off`; SETTINGS regenerated |
| 6 Full verification / parity | done | ruff + audit clean; 1481 tests OK in 4 batches (16 skipped); one-window startup probe; screenshots checked |
| 7 Skills cleanup | done (scope confirmed) | `mdprint-print-pipeline`, `chatmd`, `dense-markdown-print`, `pdf`, `printable-form-generation`; backups; `check_skill.py` OK |
| 8 MD reading order + TOC | done | `docs/MDPRINT-COMPLETE.md` (32 docs, nested TOC, 282 anchors); generator + README link; opened |
| 9 CSS grouping + expanded defaults + StyleBot | done, pushed `4b21183` | `stylebot.py` + `stylebot_panel.py`; 12 tests; 78 related OK; Group filter + picker + undo; full suite green |

## Delivery rhythm

One coherent slice at a time with tests, docs, a status update, and a commit/push
to `origin/main`; report measured results and remaining subgoals. The ordered plan
lives in `docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md`.
