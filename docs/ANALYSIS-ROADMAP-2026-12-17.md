# Remote analysis and roadmap — fetched 2026-12-17

Historical notes for the fetched snapshot. See the [current roadmap](../ROADMAP.md) for active milestones.

> Active goal for the renderer outcomes below: [docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md](../docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md) + [ordered plan](../docs/VIVLIOSTYLE-PRODUCTION-PLAN.md).
>
> Active UI goal (2026-12-29, rewritten): [docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md](../docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md) + [ordered plan](../docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md) — slices 1–4 done (modular sidebars, compact density, measured table columns, Vivliostyle bottom panel); slice 5 sheet ID overlay implemented; criteria 7–9: skill cleanup, MD reading order/TOC, CSS grouping/expanded defaults + StyleBot block editor.

Local state when fetched: `master` at `05fb7b5` (our desktop fixes), `origin/main` at
`d1ba97d`, **3 commits ahead**. `git fetch --all --tags --prune` brought in:

- `7af5ec7` Add dense and Vivliostyle print workflows to Qt
- `a0a302b` Improve wide-table flow and add reusable print recipes
- `d1ba97d` Merge remote-tracking branch 'origin/main' (resolves `qt_gui/window.py`
  and `qt_gui/work.py`; keeps our canonical-path, QBuffer and label fixes)

The local commit `05fb7b5` is contained in `origin/main`; fast-forwarding `master`
to `origin/main` loses nothing.

---

## 1. What is new

### 1.1 Dense renderer — mdprint's own measured typesetter

New modules:

| Module | Lines | Role |
|---|---:|---|
| `mdprint/dense.py` | 331 | Paginates measured Markdown blocks into explicit PDF column regions using PyMuPDF `DocumentWriter` |
| `mdprint/dense_content.py` | 273 | Semantic block model, width measurements, table-width selection, code/word wrapping |

Capabilities:

- Tables get **1, 2, 3 or all columns** based on measured content.
- Consecutive paragraphs before an inline wide table are **balanced across the columns the
  table will occupy** when the first table segment fits on the current page.
- `content.wide_table_flow`: `compact` (use free columns beside the table) or
  `prose-below` (following text starts beneath the table). Works in Dense and Vivliostyle.
- Table headers repeat on continuations; long code wraps; local images and rectangular
  Markdown tables supported.
- New Qt jobs now default to Dense: `qt_gui/app.py::run` sets
  `job.renderer = "dense"`, `job.combine = True`, `job.sheet.reader_pdf = False`.
- CLI gains `--renderer dense`.

Limits to know:

- Dense uses its own compact typography. Most stylesheet-only controls (font stacks, raw
  CSS, syntax colours, colours) do **not** affect Dense input. `docs/QT-STYLE-CSS.md`
  records what applies vs what is CSS-path only.
- Known mismatches documented there: Dense applies `heading_gap_mm` *after* headings even
  though Qt labels it "Space above"; Dense places captions above even when "below" is
  selected; style choices can produce identical Dense input when geometry is fixed.
- Dense uses embedded PyMuPDF base fonts (`hebo`, `cour`) rather than the installed style
  fonts.

### 1.2 Vivliostyle renderer and flow planner

| Module | Lines | Role |
|---|---:|---|
| `mdprint/vivliostyle.py` | 177 | Discovery/bundled runtime (Node + `@vivliostyle/cli` 11.6.1 + Chromium), fingerprint cache, subprocess render with timeout/cancel, content/float-page checks |
| `mdprint/flow.py` | 187 | Pre-paginate measured column bands for Vivliostyle: spans, companion prose columns, short captioned-table floats, span markers |

Highlights:

- `<!-- mdprint:span = N -->` annotations select block spans; the **Set Markdown block
  span…** editor writes them atomically next to a table/code/image block.
- Following prose can occupy free columns beside an inline table; headings can stay with
  their opening block.
- Short captioned tables can float to the foot of the page or the following page; mdprint
  checks their position/content in the resulting PDF and falls back to inline layout.
- Offline packaging: `packaging/stage_vivliostyle.py` stages Node, CLI 11.6.1 and Chromium;
  `packaging/mdprint.spec` bundles `MDPRINT_VIVLIOSTYLE_BUNDLE`; docs updated in
  `docs/PORTABLE-EXE.md`.
- Renderer enum is now `dense | vivliostyle | auto | chromium | weasyprint`; new setting
  `content.table_page_floats` (default true).

### 1.3 Qt workbench additions

- **Style gallery / font browser** (`style_tools.py`): rendered style samples with active
  renderer; installed-font search; Style → Choose style / Choose font.
- **CSS workspace** (`css_workspace.py`, `css_inspection.py`, tinycss2): searchable effective
  values with sources, content/CSS override grids, inline CSS editor with syntax
  highlighting, page-geometry diagnostics, export assembled stylesheet.
- **Print recipes** (`recipes.py`): save/apply a named style preset + imposition preset +
  printer profile; honors pins and calibration; stored in QSettings.
- **Per-printer calibration** (`calibration.py`): named profiles keyed by printer hash,
  duplex test PDF, offsets on back faces in `.job` (`calibration_printer`,
  `calibration_x_mm`, `calibration_y_mm`); `impose.calibration_shift` applies them and
  blocks the exact-copy fast path when active.
- **Sheet budget comparison** (`budget.py`): tries nearby column counts/type/gap limits and
  reports pages/sheets/column widths; apply only after choosing.
- **Flow inspection** (`flow_preview.py`): column guides, extracted text-block outlines,
  numbered PDF text order and gap bands in the reading proof.
- **Menus added**: Build → Compare column counts, Compare layouts for a sheet budget;
  File → Printer calibration, Print recipes; Style → CSS workspace, Choose style, Choose
  font, Set Markdown block span, Export portable style; View → Inspect text flow.
- Packaging adds `tinycss2>=1.4,<2` to the `qt` extra.

### 1.4 Merge conflict resolution

`d1ba97d` merged our `05fb7b5` fixes into the new tree, resolving `window.py` and
`work.py`. Our canonical path handling, PDF QBuffer loading and escaped `&&` labels remain
in `origin/main`.

---

## 2. Verification on the fetched tree

Temporary worktree at `origin/main`:

- `tests.test_qt_gui tests.test_dense tests.test_vivliostyle` → **30 tests, 1 failure,
  5 skipped** (Vivliostyle runtime not installed locally, so renderer tests skip).
- Failure: `test_print_recipe_reopens_with_updated_presets_and_printer_profile`
  expected `str(self.source)` (8.3 short path) after applying a recipe; the window now
  canonicalises to the long path (`C:\Users\Administrator\...`). Product behaviour is the
  intended one from `05fb7b5`; the new test expectation needs `canonical(self.source)`.

---

## 3. Risks / inconsistencies to address first

1. **Renderer default mismatch** — Qt new jobs use `dense`, but `Job.renderer` default is
   still `"auto"`; CLI default and job JSON created outside `qt_gui.app.run` use Chromium/
   WeasyPrint. Document or align.
2. **Stale test expectation** after merge (above) — one failing test on Windows short temp
   paths.
3. **Dense ignores much of the style system** — UI exposes 129 style settings while Dense
   only reads geometry/type size/spacing/columns; users switching style may see no change.
   Roadmap item: per-renderer capability labels/disabled states.
4. **Vivliostyle is untested locally** — runtime missing; packaging is defined for Windows CI
   only. Need clean-machine offline smoke and Linux verification; license notices for Node,
   Chromium and Vivliostyle.
5. **Vivliostyle PDF has tagged headings but no bookmark outline** (per roadmap note); PDF
   outline currently comes from mdprint's own stage.
6. **Dense font fidelity** — uses base fonts; style font selection is ignored. Needs either
   font file loading into Dense or clear warning.
7. **Dense heading-gap/caption-position mismatches** documented in `QT-STYLE-CSS.md` need
   either fixing or renaming controls.

---

## 4. Roadmap (prioritized)

### Phase 0 — Sync and stabilize (now)
1. Fast-forward local `master` to `origin/main` (`d1ba97d`); working tree already contains
   `05fb7b5`.
2. Fix the recipe test to compare canonical paths; run the full Qt/desktop suite plus
   `test_dense`/`test_vivliostyle`.
3. Install/verify `tinycss2` in the venv (`pip install -e ".[qt]"`), run Qt app smoke.
4. Resolve the renderer default question (Qt dense vs Job `auto`) and record it in docs.

### Phase 1 — Layout and proof correctness (highest product value)
1. Finish fluid placement:
   - fill the avoidable gap above the first wide table in the bundled sample;
   - split preceding/following prose at table continuations;
   - per-block width controls (auto / 1 / 2 / 3 columns) for tables, trees, code, figures;
   - handle rows taller than one page and `<details>` captions/contents;
   - preserve reading order and verify every source row appears.
2. Make Dense style-aware: resolve fonts/sizes/spacing/margins before measuring; align
   heading-gap and caption-position semantics with the field labels; surface renderer
   capability per field in Qt (applies / partial / CSS-only / not supported).
3. Prove parity with the release check: 21 headings, 87 rows, 18 trees, zero overflow;
   compare 7–11 page target and report readability trade-off.
4. Add PDF outline/tagging for Vivliostyle output and verify cell-level placement after
   imposition.

### Phase 2 — Desktop control parity with Tkinter baseline (`f213595`)
1. Complete the 160-key parity matrix: each registered control must change the proof;
   restore unit-aware sliders, per-field reset, colour swatches, variables inspector
   (Name/Setting/Value/From sortable), preset update/rename/delete/import/export,
   release-all-pins.
2. Restore control sheet and plan SVG export; open finished PDF from workbench.
3. Complete style gallery/font picker samples at real point size with embedded-face
   reporting; verify style export/import in a clean workspace.
4. Batch controls: per-document progress, cancel between files, retain completed outputs,
   retry failed inputs, planned output paths/collisions, rebuild-on-save option.
5. Physical printer proof: printable area check, blank backs vs sheets/copies, duplex
   offsets calibration tested on a real printer, selected-sheet test print.

### Phase 3 — Review, repeat jobs, distribution
1. Proof comparison: independent file selection, linked position, first-changed-page jump,
   text/image diff; compare column counts or renderers before applying.
2. Job recovery/history and recent jobs; build/print history from printlog.
3. Rebuild bundle export/import review; verify rebuild from another folder.
4. Viewing aids: grayscale, facing-page/front-back proof, fold steps, shortcut reference,
   named layouts; restore cache management and diagnostic report.
5. Optional Prince adapter only after planner block widths/reading order stabilize.
6. Packaged Qt verification on Windows + Linux with real draft/build smoke; measure time to
   first proof and peak memory on a 200-page fixture.

### Phase 4 — Vivliostyle production hardening
1. Stage/install the offline runtime on clean Windows and Linux machines; verify offline
   install, rendering, version reporting and licenses.
2. Probe failures must show actionable diagnostics and allow an explicit renderer choice.
3. Run the parity suite on both renderers and in the packaged app; then decide when
   Vivliostyle becomes the recommended default.
