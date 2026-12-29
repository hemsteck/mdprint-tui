# UI modularisation, measured tables, Vivliostyle panel, sheet IDs and StyleBot — ordered plan

Goal: `docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md`.

Status: active plan, rewritten 2026-12-29 after adding three user criteria (skills
cleanup, mdprint reading order with TOC, CSS grouping/expanded defaults/StyleBot
block editing) and auditing every subgoal. Delivery rhythm: one coherent slice,
tests/verification, docs update, commit and push to `origin/main`.

## Current state

- **Done and pushed:** slice 1 (`be956b7`), slice 2 (`36b5a3a`), slice 3
  (`fc3fc48`), slice 4 (`c191292`).
- **Slice 5 (sheet identification overlay): implemented in the working tree,
  uncommitted.** `mdprint/sheet_identity.py`, `sheet.sheet_identify` (default
  `verbose`, token count 289), PDF stamp in render + copy paths, SVG sheet-map
  preview parity, validation, golden PDFs explicit `off`, control-sheet checks
  explicit `off`, `docs/SETTINGS.md` regenerated. `tests.test_check` +
  `tests.test_sheet_identity` = **42 tests OK**. Full-suite batch 1 had exposed
  three check failures caused by the default stamp; fix applied and re-verified.
- **Slice 6 (verification): in progress.** Full suite must be run in alphabetical
  module batches (133 modules; one process exceeds the shell timeout). Batch 1
  (modules 1–33) ran 425 tests; only the three check failures were found, now
  fixed. Batches 2–4 and the final commit/push remain.
- **Criteria 7–9:** scope questions answered 2026-12-29; no implementation yet:
  skills cleanup covers `mdprint-print-pipeline` + `chatmd`,
  `dense-markdown-print`, `pdf`, `printable-form-generation`; reading order is a
  combined `docs/MDPRINT-COMPLETE.md` of hand-written project/root docs with TOC;
  StyleBot lives in the CSS workbench/Live type preview with hover/click picking,
  and every sidebar settings section + CSS workbench group starts expanded.

## Slices

| # | Slice / criterion | Outcome | Owners | Acceptance proof | Status |
|---|---|---|---|---|---|
| 1 | UI density + style cleanup | Compact default (~12 px base, tighter rows/padding, 18 px pins), comfortable option, redundant heavy styling removed | `qt_gui/density.py`, `theme.py`, `settings_widgets.py`, `style_dock.py`, `window_chrome.py` | Row/font metrics, density tests, startup + screenshot, no flash | **done** `be956b7` |
| 2 | Layout + Design right sidebars | Registry-driven right docks Layout (Imposition, Output) and Design (Type, Page, Blocks, Style, Document); preset bars, shared search/focus routing, View toggles, workspace/autosave | `qt_gui/sidebar_panels.py`, `settings.py`, `window_chrome.py`, `workspace_layouts.py`, `responsive_layout.py` | `test_sidebar_panels.py`, workspace tests, probe | **done** `36b5a3a` |
| 3 | Measured auto columns + table/span controls | Qt-free column solver (min/max, balanced slack, dash weights, overflow), min/max fields, measured `auto` colgroups, explicit float/table-width precedence, shared by measure/flow | `table_columns.py`, `mdpasses/tables.py`, `flow.py`, `measure.py`, `spec.py`, `fields.py`, `setting_info.py` | Solver unit tests, markup precedence, printed PDF extent test | **done** `fc3fc48` |
| 4 | Vivliostyle bottom panel + split bottom bar | Engine-only rows + Block Layout/flow/support buttons in bottom dock beside Styling workbench; table width/span remain in Tables with renderer notes; `vivliostyle_visible` persisted | `qt_gui/vivliostyle_panel.py`, `sidebar_panels.py`, `settings.py`, `window.py`, `workspace_layouts.py`, `setting_info.py` | Panel/action tests, routing, split/toggle/autosave, probe + screenshot | **done** `c191292` |
| 5 | Sheet identification overlay | `sheet.sheet_identify` `off/compact/verbose` default `verbose`; date/time + title + sheet N/M + pages + mode/style/renderer/duplex; bottom safe-margin placement; PDF + SVG preview; reproducible date; goldens explicit `off` | `sheet_identity.py`, `impose/rendering.py`, `pipeline/stages.py`, `svgexport.py`, `spec.py`, `fields.py`, `validation.py`, `check.py`, tests | `test_sheet_identity.py` (12 tests), `test_check` + targeted suites; PDF text extraction; preview parity | **implemented, uncommitted** |
| 6 | Verification and cross-surface parity | ruff, audit, all 133 test modules in batches, startup probe, screenshot, docs/SETTINGS regen, commit/push each slice; no portable rebuild | all touched modules/tests/docs | commands and measured totals in goal doc | **in progress** (slice 5 commit + full batches) |
| 7 | Skills review/cleanup/optimisation | Audit and rewrite/simplify/optimise `mdprint-print-pipeline`, `chatmd`, `dense-markdown-print`, `pdf`, `printable-form-generation`; fix stale guidance, add current workflows/commands, prune overlap | those five skills | `skill_view` review notes, `skill_manage` patches, validation; no stale flash/table/overlay guidance | **pending — scope confirmed** |
| 8 | mdprint reading order with TOC | Create combined `docs/MDPRINT-COMPLETE.md` embedding hand-written project/root docs in intelligent order under detailed clickable TOC; exclude archives/third-party/generated fixtures; open it | new combined doc, links | Document opens/renders; every selected file embedded once in order; TOC links match sections | **pending — scope confirmed** |
| 9 | CSS options, expanded groups, StyleBot block editor | Improve CSS options/grouping; every sidebar settings section and every CSS workbench group expanded by default; CSS workbench/Live type hover-click block picker with StyleBot padding/margin/border/background/type/width controls writing overrides/CSS extras + reset/undo | `qt_gui/css_workbench.py`, `style_dock.py`, preview picking, `cssbuild`, `fields.py`, `spec.py`, tests | Expanded-default tests, block picker select/apply/reset/undo tests, live/preview check; existing job/CSS formats preserved | **pending — scope confirmed** |

## Slice 5 design — sheet identification overlay

- Field: `sheet.sheet_identify` (`off|compact|verbose`), default `verbose` for new
  jobs; belongs to Sheet/imposition scope; normal field defaults cover old jobs.
- `mdprint/sheet_identity.py` is Qt-free: `build_stamp` honours
  `MDPRINT_REPRODUCIBLE`/`SOURCE_DATE_EPOCH`, formats compact
  `YYYY-MM-DD HH:MM · sheet N/M · pages 1–2` and verbose two-line date/title plus
  sheet/face/pages/mode/style/renderer/duplex, and lays lines out in sheet mm from
  the bottom safe area (`sheet_margin_mm` respected).
- PDF: stamped as selectable text in `impose.render_plan` before grow/calibration
  transforms, and in the 1-up copy path via `stamp_document` before outline
  metadata. SVG sheet-map preview draws the same `layout()` lines as
  `text.mdp-sheet-id`; off returns no lines and no stamp.
- Golden PDF tests pin `sheet_identify="off"`; `check.run` forces `off` on its
  internal control sheet so cell verification sees page content only.
- Remaining for slice 5: commit after slice-6 verification; update CHANGELOG/plan/
  docs; report commit SHA.

## Slice 6 design — verification and parity

- `ruff check mdprint tests` and `mdprint audit` clean.
- Run all 133 test modules in alphabetical batches (e.g. 1–33, 34–66, 67–95,
  96–133) with `QT_QPA_PLATFORM=offscreen MDPRINT_NO_TEST_LOCK=1`; record each
  batch's `Ran … tests` / `OK` result. Do not claim full-suite green from a
  single timed-out process.
- Targeted printed-PDF checks for table extents, sheet IDs, filenames/images.
- Startup probe: exactly one visible `mdprint` window; screenshot check for UI
  slices; no portable rebuild (`dist/` stale).

## Slice 7 worklist — skills (scope confirmed)

1. Load and read `mdprint-print-pipeline` end to end; check every command/path
   against the repo (`.venv`, tests, audit, launcher).
2. Remove stale/incorrect guidance (for example the old startup-flash cause,
   obsolete module names/fields) and add current workflows: compact /
   Layout+Design / Vivliostyle panels, table column fields, `sheet_identify`,
   verification batch procedure, portable-build guard.
3. Review `chatmd`, `dense-markdown-print`, `pdf` and
   `printable-form-generation`; consolidate overlapping mdprint guidance, keep
   class-level workflow-first wording, add references only when topic-sized.
   Do not rewrite `hermes-agent`, `computer-use` or `skill-maintenance` in this
   goal.
4. Validate with `skill_view`; report files changed and why.

## Slice 8 worklist — mdprint reading order (scope confirmed)

1. Inventory hand-written project and root Markdown files (README, CHANGELOG,
   ROADMAP, MISSING-FEATURES, ARCHITECTURE, SETTINGS, style/CSS/UI/accessibility/
   preflight/diagnostics/portable guides, plans/goals, package notes); exclude
   archives, third-party and generated test fixtures.
2. Order for a new reader: orientation → installation/quick start → architecture →
   settings/CSS/style system → UI/Qt → Vivliostyle/rendering → tables/layout/
   imposition → proofing/preflight/diagnostics → workflow/tooling → portable
   packaging → roadmaps/goals/changelog. Include a short summary and link for each.
3. Generate one combined `docs/MDPRINT-COMPLETE.md`: detailed clickable TOC at the
   top, then each source document embedded under its own heading (with source path
   and original headings preserved); verify every TOC link anchor and that every
   selected file appears once in order; open the finished document for the user.

## Slice 9 worklist — CSS options + StyleBot (scope confirmed)

1. Audit current CSS workbench/Live type/style sidebar: group options coherently
   (spacing, typography, colour, borders, backgrounds, dimensions, layout, effects);
   label units and defaults clearly; remove duplicate controls.
2. Expanded-by-default: start **every settings section in all sidebars** and
   **every CSS workbench group** expanded; persist user collapse state only when
   explicitly toggled (keep accessible names and density metrics).
3. Block editor: extend the **CSS workbench / Live type preview** with a block
   picker (hover outline + click select, showing selector/tag context); StyleBot
   controls for padding (4 sides), margin (4 sides), border (width/style/colour),
   background, width/max-width and typography; live preview, reset per property,
   undo/redo, validation, accessible names.
4. Persistence: write through existing job constructs where possible
   (`job.block_layouts` for supported per-block options; generated selectors in
   `css.module_css`/`css.extra_css` for arbitrary style overrides), never mutate
   formats incompatibly; tests for apply/reset/undo and round-trip job JSON.
5. Verify in Qt offscreen tests + screenshot/visual check; run ruff/audit/targeted
   tests; update docs/SETTINGS + CSS-style docs; commit/push.

## Guardrails

- Verify printed PDFs for renderer claims; never judge only by markup.
- Preserve job/preset/recipe/CLI formats; additive fields/defaults and tested
  migrations only.
- Default new jobs to verbose sheet ID and compact UI density; goldens/control
  sheets explicitly `off` where they pin old content.
- No portable rebuild unless explicitly asked; `dist/` stays stale until then.
- Every slice: tests, docs/status, ruff, audit, targeted or batched full suite,
  startup probe when UI changes, commit and push to `origin/main`.
