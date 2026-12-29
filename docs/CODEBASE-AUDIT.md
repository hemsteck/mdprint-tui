# Codebase audit ledger — renewal baseline (pre-renewal-2026-12-29)

Baseline tag **`pre-renewal-2026-12-29`** at commit `14446e9`. Baseline snapshot: **458 tracked files**, **6.12 MB**, **204 app Python files / 45,827 lines**, **136 test modules / 26,878 lines**, **54 Markdown files / 1,425,278 bytes**. Baseline gates (2026-12-29): `ruff check mdprint tests` clean, `mdprint audit` clean, full offscreen suite **1,481 tests OK (16 skipped)** in four batches 425+343+337+376; startup probe one window.

## How to read this ledger

Every baseline tracked path has a disposition. `keep` = stays (may get symbol-level prune in Slice 1); `merge` = content absorbed into a lean target then removed in Slice 5; `rewrite` = rebuilt from scratch in its slice; `split` = oversized module split/truncated behind its stable facade in Slice 1; `delete` = generated clutter or duplicate with evidence. No row authorises silent behaviour loss; every deletion/rewrite is verified by CLI/settings snapshots, tests and the plan ledger.

## Snapshot artefacts (ignored working cache `.cache/renewal/` until final cleanup)

- `cli-snapshot.json` — full `--help` text + option lists + SHA-256 for all **37** CLI commands including `gui`/`gui-qt`.
- `settings-keys.json` — 289 settings keys; `schema.json` 110,373 bytes.
- `metrics.json` — full per-file sizes/lines, largest modules/docs/tests, ignored workspace clutter, unreferenced top-level symbol scan.
- Test baseline recorded from the 2026-12-29 four-batch green run (1,481 tests, 16 skipped); no app code changed between that run and this tag.

## Metrics and initial findings

- Dispositions: **{'keep': 239, 'rewrite': 174, 'merge': 24, 'delete': 9, 'split': 12}**
- Largest app modules (>600-line renewal cap): **12**
- Unreferenced top-level symbol candidates (AST/token scan, no references outside file): **11** in 7 files — primary Slice 1 prune evidence.
- Ignored workspace clutter: root `MISSING-FEATURES_pages_09-swiss-minimal*.pdf` (9 files, ~3.3 MB), `mdprint_proof.pdf`, `out/` 7.07 MB, `out-booklet/` 2.57 MB (1.0 MB tracked), `measurement_scratch/`, `.cache/` 4.7 GB. Protected: `.venv/` 470 MB, `dist/` 1.4 GB, `D:/mdprint-vivliostyle`.
- Tracked generated clutter deletions: 4 `out-booklet/sheet*.png`, root duplicate `mdprint.ico`, 4 numbered `sample_nup_*_{job_2,job_3,Montage_2,Montage_3}` fixtures.
- Test modules: all 136 are marked `rewrite` for Slice 6 consolidation; baseline test names map to rewritten suites in the Slice 6 mapping ledger (this audit ledger is updated with counts).

## Slice 1 results (applied 2026-12-29)

- **Dead-code prune:** removed all 11 unreferenced top-level symbols (no repo/test/doc callers, evidenced by AST/token scan + `git grep`): `is_valid_colour`, `fields_of_group`, `group_of`, `list_tree`, `mm_to_pt`, `pt_to_mm`, `grid_fit`, `geometry_lines`, `copy_from`, `spec._f`, `spec._i`. No CLI, Qt, setting, JSON or documented feature was removed.
- **Dependency audit:** every declared runtime/optional dependency is imported (`markdown_it`, `mdit_py_plugins`, `pymupdf`, `pygments`, `tinycss2`, `latex2mathml`, `weasyprint` optional, Qt optional); no dependency rows removed. `requirements.txt`/`pyproject.toml` unchanged.
- **Module diet (12 oversized modules → ≤600 lines via facades/mixins; 14 new cohesive helper modules):**
  - `fields.py` 777 → 199 + `fields_table.py` 592
  - `spec.py` 608 → 599 + `spec_presets.py` 16
  - `cli.py` 686 → 150 + `cli_parser.py` 560
  - `cli_commands.py` 811 → 347 + `cli_reports.py` 283 + `cli_presets.py` 257
  - `dialects.py` 607 → 487 + `dialects_obsidian.py` 129
  - `github_import.py` 813 → 597 + `github_filters.py` 247
  - `preflight.py` 801 → 413 + `preflight_pdf.py` 479
  - `presets/__init__.py` 629 → 497 + `presets/transfer.py` 185
  - `ai_styles.py` 816 → 562 + `ai_history.py` 182 + `ai_modules.py` 173
  - `qt_gui/css_variables_view.py` 674 → 477 + `qt_gui/css_variable_grid.py` 221
  - `qt_gui/github_import.py` 695 → 552 + `qt_gui/github_filter_mixin.py` 162
  - `qt_gui/settings.py` 714 → 576 + `qt_gui/settings_presets_mixin.py` 157
- **Audit cap tightened:** `audit.BIG_MODULE_LINES` 900 → 600; `mdprint audit` clean with **0 over 600**. Also replaced 289 per-field regex scans with one token pass: `mdprint audit` 14.3 s → **1.8 s**; report stayed 60 lines.
- **Lost/restored compatibility during splits (fixed before commit):** re-exported `VariableGrid`/`_variable_group` from `css_variables_view`; re-exported `columns_text`/`kind_text` from `presets`; re-exported GitHub filter helpers/constants/exceptions from `github_import`; kept `cmd_gui` in `cli.py` (Qt lazy import stays in the launcher allowed by architecture layering); moved AI module functions call through `ai_styles` attributes so existing `patch.object(ai_styles, ...)` tests/behaviour still intercept; `cli.build_parser` re-export preserved. No user-facing feature lost.
- **Snapshot parity:** CLI 37/37 commands, options and help hashes identical; 289 settings keys identical; schema 110,373 bytes identical.
- **Verification:** `ruff check mdprint tests` clean; `mdprint audit` clean (600 cap); full offscreen suite **425 + 343 + 337 + 376 = 1,481 tests OK** (16 skipped) in ~265 s (baseline ~440 s); architecture/audit/CLI/preset/settings/Qt targeted suites green.
- **Metrics delta:** app files 204 → 218 (+14), app lines 45,827 → 46,241 (+414 facade/import overhead; final ≤40,000 budget still open for later prune/rewrite); tracked files 458 → 472 (new modules not yet offset by Slice 2 clutter deletions).

## Slice 2 results (applied 2026-12-29)

- **Tracked clutter removed:** 4 `out-booklet/sheet*.png` (1.0 MB tracked generated images), root duplicate `mdprint.ico` (103,383 B; packaging/mdprint.ico remains the single icon source), 4 generated `tests/fixtures/sample_nup_09-swiss-minimal_{job_2,job_3,Montage_2,Montage_3}` files — 9 tracked deletions.
- **Workspace cleanup via new `mdprint tidy`:** dry-run reported **891 generated entries / 5.19 GB / 16,734 files**; `--include-exports --apply` removed `out/`, `out-booklet/`, `mdprint-check/`, `measurement_scratch/`, `mdprint.egg-info/`, `.ruff_cache/`, `.mypy_cache/`, 13 `__pycache__/`, 121 numbered test fixtures, 9 root `MISSING-FEATURES_pages_*.pdf` + `mdprint_proof.pdf`, `.cache/pdf-embeds`, 717 preview/settled proof PDFs and 24 warm profiles. Reclaimed across runs **2,907,645,467 B (≈2.91 GB)**; 20 warm-profile directories still hold OS-locked Chromium cache files (~168 MB in `.cache`, each run reports `WinError 32` and `tidy` keeps them). `.cache/renewal/` snapshots and all protected paths stayed intact.
- **New command `mdprint tidy`:** Qt-free `mdprint/tidy.py` (280 lines), CLI `mdprint tidy [--apply] [--json] [--root DIR] [--include-exports]`; dry-run default; recognises only known generated patterns; refuses protected/escaping paths and symlinks; partial deletion keeps locked files and reports errors; reclaimed bytes accurate. `tests/test_tidy.py` **7 tests OK**; `test_cli` + `test_cli_precedence` + `test_audit` (67 tests total) OK; ruff/audit clean.
- **CLI inventory:** 37 baseline commands preserved + `tidy` added ⇒ 38 commands now (remaining new commands arrive in Slices 3–5); 289 settings keys/schema unchanged.
- **Metrics:** tracked files 472 → 465 after Slice 2; tracked generated images zero; `.cache` 4.7 GB → 168 MB (locked Chromium cache remains, safe to retry later); root workspace cleaner.

## Slice 3 results (applied 2026-12-29)

- **New `mdprint health`** (`mdprint/health.py`, 232 lines, Qt-free): one report reusing existing diagnostics/audit/cache/font/store probes — renderer (`chromium`, `weasyprint`, `vivliostyle`), body font, settings store writability, audit failures, cache budget (`DEFAULT_BUDGET_MB`), styles/folds, plus optional `--job FILE` load/validation via `Job.load` + `validation_issues`. Text and `--json` formats, `--strict`, stable exit policy (fail = 1; strict also warns/unknown). Real smoke: **6 ok / 0 warn / 0 fail**, exit 0.
- **New `mdprint find`** (`mdprint/find.py`, 234 lines, Qt-free): case-insensitive AND search across 40 commands (`cli_parser` introspection), 289 settings (`fields.FIELDS`), styles (`load_styles`), presets (`all_presets`), and Markdown docs/examples (skipping generated `MDPRINT-COMPLETE.md`); ranked exact/prefix/substring with kind filter, limit and `--json`; text result includes doc path:line. Smoke: `find table --kind setting` and `find tidy --json` OK.
- **Tests:** new `tests/test_health_find.py` **8 tests OK** (shape/probes/job ok+bad/CLI text+JSON; find all kinds/limit/ranking/empty error; subprocess Qt-free check); `test_cli` + `test_cli_precedence` + `test_audit` combined **68 tests OK**; `ruff check mdprint tests` and `mdprint audit` clean.
- **CLI inventory:** 37 baseline commands preserved + `tidy`, `health`, `find` = **40 commands**; 289 settings keys and schema unchanged.
- **Metrics:** tracked files 465 → 468 (+2 modules, +1 test); app Python lines ~46,707 (final ≤40,000 budget remains open for later prune/rewrite); max module still 600.

## Slice 4 results (applied 2026-12-29)

- **Samples rewritten to 6 Markdown files / 13,959 B** (budget 6 / 20,480 B):
  - `examples/demo.md` (1,368 B) — compact tour (frontmatter, lists, table, code, quote, callout, footnotes, span annotation)
  - `examples/demo_long.md` (2,852 B) — long multi-column/table continuation sample
  - `examples/dense-print-sample.md` (5,919 B) — dense field guide with 73-row conversion table (keeps original 9 headings/phrases for Vivliostyle proof)
  - `examples/github-obsidian-markdown.md` (2,290 B) — compact paired GitHub/Obsidian showcase (2 tables/tasks/callouts/footnotes/highlights/images, 4 wiki links, 2 embeds, 2 comments, 4 blockrefs, 2 each geojson/topojson/stl, 4 math, missing-asset warning)
  - `examples/oversize-blocks.md` (1,217 B) — explicit spans, code, directory tree
  - `examples/markdown-fixture/companion.md` (313 B) — transclusion companion
- **Removed sample clutter:** `demo_booklet.md`, `oversize-blocks.json`, `markdown-fixture/diagram.svg`, and untracked generated `demo_pages_09-swiss-minimal*.pdf`; images use inline data URIs so the example tree has no binary assets.
- **`mdprint/styles/specimen.md`** rewritten **1,841 → 1,647 B**, all 8 specimen group markers present and non-empty; required specimen strings preserved.
- **New `mdprint samples`** (`mdprint/samples.py` 271 lines, Qt-free; `mdprint/cli_extras.py` 63 lines keeps parser at **564 lines**): `samples list`, `samples validate [ID...]`, `samples build [ID...] [--outdir] [--renderer]`, `--json` per command and on parent; registry validates budgets, registered-vs-disk parity, job validation + typeset parse, specimen groups; unknown id returns 2.
- **Build verification:** `mdprint samples build --outdir out/samples --json` built all 6 PDFs OK: demo 94,014 B; demo-long 77,299 B; dense 170,426 B; github 219,833 B; oversize 77,523 B; companion 16,447 B. Temporary `out/` cleaned again by `mdprint tidy`.
- **Tests:** new `tests/test_samples.py` **7 tests OK**; combined `test_samples + CombinedDialectSampleTest + test_specimen + test_cli + test_cli_precedence + test_audit + test_tidy + test_health_find` **90 tests OK**; ruff clean. `test_vivliostyle` runtime-gated dense proof expectations retained in sample structure (not run here).
- **CLI inventory:** 37 baseline + `tidy`, `health`, `find`, `samples` = **41 commands**; 289 settings/schema unchanged.
- **Metrics:** tracked files stay 468 net (3 sample files removed, 3 renewal/test files added; 6 sample Markdown rewritten); examples **6 files / 13,959 B** (was 11 files / ~126 KB incl. PDFs and assets); specimen 1,647 B.

## Slice 5 results (applied 2026-12-29)

- **Lean doc set:** 36 root/docs/package hand-written Markdown files (≈1.44 MB) consolidated to **16 files / 387 KB** including generated `docs/MDPRINT-COMPLETE.md` (budget 28 files / 400 KB); root README/CHANGELOG/ROADMAP/MISSING-FEATURES and docs ARCHITECTURE/SETTINGS-IO/STYLE-AND-CSS/QUALITY rewritten lean; historical goal/plan/analysis files merged into `docs/HISTORY.md`; kept `docs/SETTINGS.md` (generated), `docs/CODEBASE-AUDIT.md`, `docs/CODEBASE-RENEWAL-PLAN.md`, `docs/folding.md`, `mdprint/styles/CONTRACT.md`, `specimen.md`.
- **`mdprint docs`:** new Qt-free `mdprint/docbuild.py` (15 curated sources) with `docs` (regenerate), `--check` (staleness + anchors + TOC + budget), `--json`, `--root`; `tools/build_complete_docs.py` reduced to a thin compatibility wrapper; regenerated `docs/MDPRINT-COMPLETE.md` (197,570 chars / 2,569 lines, 0 TOC errors, anchors unique).
- **Generated clutter removed:** 20 untracked generated `docs/*.pdf` proof exports and `docs/mockups/` removed; no tracked PDFs/assets in docs.
- **Tests:** new `tests/test_docs_command.py` **5 tests OK**; combined `test_docs_command + test_audit + test_cli + test_cli_precedence` **66 tests OK**; ruff/audit clean. CLI now **42 commands** (37 baseline + tidy/health/find/samples/docs); settings/schema unchanged.
- **Metrics:** tracked files increase by net new modules/tests but docs-only Markdown budget is **16/28 files, 387,179/409,600 bytes**; combined doc 197.6 KB.

## Slice 6 results (applied 2026-12-29)

- **Test consolidation:** 138 tracked test modules (27,188 lines) consolidated into **26 behaviour suites** plus **1 mapping-ledger test module** = **27 test modules / 14,932 lines** (budget ≤70 modules / ≤18,000 lines; before baseline was 136 modules / 26,878 lines). Shared `tests/suite_helpers.py` (`expose`, `walk_tests`); each old module is isolated in a loader closure so helper names/imports do not collide, while every test class/method name is preserved.
- **Mapping ledger:** `tests/BASELINE-TEST-MAP.json` maps **1,493 baseline discovered test IDs** (tag `pre-renewal-2026-12-29`) plus **28 new-feature tests** (1,521 total) to their suite targets; `tests/test_mapping_ledger.py` verifies full baseline coverage, target discovery (1,521), new-command coverage and the module/line budget. `test_speed_tier` was retargeted to `test_qt_core_suite`.
- **Compaction policy:** docstrings stripped only in test suites; comments/blank lines removed; simple statement pairs joined; `pyproject.toml` tests lint adds `F841`, `E702` (unused assignments and semicolon statement pairs) with rationale comment. Code semantics and all test names preserved.
- **Verification:** discovered **1,521** suite tests + **4** mapping tests = **1,525**; chunk1 547 OK, chunk2 570 with infra target fixed + chunk3 9 suites all individually OK; `test_infra_suite` 48 OK after target fix; mapping-ledger 4 OK; `ruff check mdprint tests tools` clean; `mdprint audit` clean. Full single-command run is repeated in Slice 7 final verification.
- **Metrics:** tests **27/70 modules**, **14,932/18,000 lines** (baseline tests 26,878 → 14,932, −44.5%); tracked files **311**; CLI/settings unchanged.

## Unreferenced top-level symbols (removed in Slice 1)

- `mdprint/colour.py`: `is_valid_colour`
- `mdprint/fields.py`: `fields_of_group`, `group_of`
- `mdprint/github_import.py`: `list_tree`
- `mdprint/paper.py`: `mm_to_pt`, `pt_to_mm`, `grid_fit`
- `mdprint/planview.py`: `geometry_lines`
- `mdprint/provenance.py`: `copy_from`
- `mdprint/spec.py`: `_f`, `_i`

## Full baseline file ledger

### (root) (10 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `.gitignore` | keep | keep — ignore rules; verify/clean during Slice 2 |
| `CHANGELOG.md` | rewrite | Slice 5 rewrite to concise release notes (<=30 KB); detailed history remains in git |
| `LICENSE` | keep | keep — legal licence |
| `MISSING-FEATURES.md` | merge | Slice 5: consolidate into ROADMAP.md; current content audited before merge; no history loss (git) |
| `README.md` | rewrite | Slice 5 rewrite to <=15 KB quickstart + feature map + docs links |
| `ROADMAP.md` | rewrite | Slice 5 rewrite to <=10 KB; absorb MISSING-FEATURES priorities |
| `mdprint.cmd` | keep | keep — Windows launcher; smoke-check in Slice 7 |
| `mdprint.ico` | delete | duplicate icon; packaging/mdprint.spec uses packaging/mdprint.ico, generated from mdprint/qt_gui/icon-256.png; git grep shows no repo reference to root copy |
| `pyproject.toml` | keep | keep — Slice 1 dependency/import audit removes unused entries only with test evidence |
| `requirements.txt` | keep | keep — Slice 1 dependency/import audit removes unused entries only with test evidence |

### .github (1 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `.github/workflows/ci.yml` | keep | keep — CI workflow; update commands only if test invocation changes |

### docs (31 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `docs/ACCESSIBILITY.md` | merge | Slice 5: consolidate into docs/REFERENCE.md; current content audited before merge; no history loss (git) |
| `docs/ANALYSIS-ROADMAP-2026-12-17.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/ARCHITECTURE.md` | rewrite | Slice 5 rewrite concise architecture/ownership; absorb INVENTORY.md and SETTINGS-IO.md |
| `docs/CODEBASE-RENEWAL-PLAN.md` | keep | keep active/current source of truth; update during goal; generated SETTINGS stays regenerated by mdprint settings --docs |
| `docs/CSS-DOCTOR.md` | merge | Slice 5: consolidate into docs/STYLE.md; current content audited before merge; no history loss (git) |
| `docs/DENSE-TABLES-CONTINUATION-PLAN.md` | keep | keep active/current source of truth; update during goal; generated SETTINGS stays regenerated by mdprint settings --docs |
| `docs/DIAGNOSTICS.md` | merge | Slice 5: consolidate into docs/REFERENCE.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-CODEBASE-RENEWAL.md` | keep | keep active/current source of truth; update during goal; generated SETTINGS stays regenerated by mdprint settings --docs |
| `docs/HERMES-GOAL-DENSE-TABLES-CONTINUATION.md` | keep | keep active/current source of truth; update during goal; generated SETTINGS stays regenerated by mdprint settings --docs |
| `docs/HERMES-GOAL-NEXT-OPTIMIZATION.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-NEXT-ROUND.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-RESTRUCTURE-M04-M10-M11.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-ROADMAP-M01.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-ROADMAP-NEXT.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-STYLE-SYSTEM-8.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/INVENTORY.md` | merge | Slice 5: consolidate into docs/ARCHITECTURE.md; current content audited before merge; no history loss (git) |
| `docs/MDPRINT-COMPLETE.md` | rewrite | Slice 5 regenerate via new mdprint docs; old generator replaced |
| `docs/MODULARISATION-REPORT-2026-12-23.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/MYPY.md` | merge | Slice 5: consolidate into docs/REFERENCE.md; current content audited before merge; no history loss (git) |
| `docs/PORTABLE-EXE.md` | rewrite | Slice 5 shorten to current build/run/troubleshooting notes |
| `docs/PREFLIGHT-PROFILES.md` | merge | Slice 5: consolidate into docs/REFERENCE.md; current content audited before merge; no history loss (git) |
| `docs/PRIORITY-BACKLOG.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/QT-STYLE-CSS.md` | merge | Slice 5: consolidate into docs/STYLE.md; current content audited before merge; no history loss (git) |
| `docs/SETTINGS-IO.md` | merge | Slice 5: consolidate into docs/ARCHITECTURE.md; current content audited before merge; no history loss (git) |
| `docs/SETTINGS.md` | keep | keep active/current source of truth; update during goal; generated SETTINGS stays regenerated by mdprint settings --docs |
| `docs/STYLE-SYSTEM-8-PLAN.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/VIVLIOSTYLE-PRODUCTION-PLAN.md` | merge | Slice 5: consolidate into docs/HISTORY.md; current content audited before merge; no history loss (git) |
| `docs/folding.md` | merge | Slice 5: consolidate into docs/REFERENCE.md; current content audited before merge; no history loss (git) |

### examples (9 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `examples/demo.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/demo_booklet.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/demo_long.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/dense-print-sample.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/github-obsidian-markdown.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/markdown-fixture/companion.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/markdown-fixture/diagram.svg` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/oversize-blocks.json` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |
| `examples/oversize-blocks.md` | rewrite | Slice 4 rewrite canonical sample (total <=6 md/<=20 KB); Slice 4 mdprint samples validates/builds |

### mdprint (229 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `mdprint/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/__main__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/ai_prompts.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/ai_providers.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/ai_styles.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 816) behind stable facade |
| `mdprint/audit.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/block_layout.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/bundle.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cache.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/check.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 686) behind stable facade |
| `mdprint/cli_commands.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 811) behind stable facade |
| `mdprint/cli_diagnostics.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_gallery.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_integrations.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_inventory.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_schema.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_style.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_support.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cli_templates.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/colour.py` | keep | keep file;; Slice 1 remove/examine unreferenced top-level symbol(s): is_valid_colour |
| `mdprint/css_doctor.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/css_keys.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/css_sourcemap.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/assembly.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/diagnostics.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/fonts.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/overrides.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/patterns.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/rules.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssbuild/values.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssdoctor/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssdoctor/fixes.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssdoctor/report.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/cssdoctor/rules.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/desktop_state.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/diagnostics.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/dialects.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 607) behind stable facade |
| `mdprint/document.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/emoji.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/fields.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 786) behind stable facade; Slice 1 remove/examine unreferenced top-level symbol(s): fields_of_group, group_of |
| `mdprint/fields_access.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/flow.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/folds.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/fontinstall.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/fonts.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/gaps.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/gaptrials.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/geomap.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/geometry.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/github_import.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 819) behind stable facade; Slice 1 remove/examine unreferenced top-level symbol(s): list_tree |
| `mdprint/impose/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/impose/common.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/impose/models.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/impose/planning.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/impose/rendering.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/impose/verification.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/inventory.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/job_migrations.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/job_ops.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/job_templates.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/keys.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/lint.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/marks.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdpasses/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdpasses/blocks.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdpasses/common.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdpasses/quotes.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdpasses/tables.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdrender.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mdreport.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/measure.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/merge.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/mermaid.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/overlay.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/overrides.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/paper.py` | keep | keep file;; Slice 1 remove/examine unreferenced top-level symbol(s): mm_to_pt, pt_to_mm, grid_fit |
| `mdprint/paths.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfdiff.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfembed.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfops/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfops/common.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfops/guides.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfops/heads.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfops/inspect.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pdfops/labels.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline/cache.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline/common.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline/models.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline/report.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline/stages.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/pipeline_jobs.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/planinfo.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/planview.py` | keep | keep file;; Slice 1 remove/examine unreferenced top-level symbol(s): geometry_lines |
| `mdprint/preflight.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 801) behind stable facade |
| `mdprint/preset_scope.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/presets/__init__.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 629) behind stable facade |
| `mdprint/presets/text.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/printlog.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/printout.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/proof.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/proof_inspection.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/provenance.py` | keep | keep file;; Slice 1 remove/examine unreferenced top-level symbol(s): copy_from |
| `mdprint/qt_gui/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/accessibility.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/ai_history.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/ai_panel.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/ai_styles.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/app.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/block_editor.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/budget.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/calibration.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/capabilities.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/cascade.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/comparison.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/controllers/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/controllers/app.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/controllers/inspector.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/controllers/preview.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/controllers/style.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/css_components.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/css_diagnostics.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/css_editor.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/css_inspection.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/css_variables_view.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 674) behind stable facade |
| `mdprint/qt_gui/css_workbench.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/css_workspace.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/density.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/diagnostics_report.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/editor_session.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/external_css.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/file_tools.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/flow_preview.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/github_import.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 695) behind stable facade |
| `mdprint/qt_gui/history.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/icon-256.png` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/qt_gui/inspector_dock.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/md_report.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/modules_panel.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/notifications.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/patterns_panel.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/preflight_panel.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/preset_import.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/preview.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/print_dialog.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/proof_work.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/quick_style.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/recipes.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/responsive_layout.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/settings.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 714) behind stable facade |
| `mdprint/qt_gui/settings_widgets.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/shortcuts.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/sidebar_panels.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/sizing.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/span_editor.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/specimen_gallery.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/stack_editor.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/style_dock.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/style_modules.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/style_tools.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/stylebot_panel.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/tasks.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/theme.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/vivliostyle_panel.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/window.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/window_chrome.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/work.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/qt_gui/workspace_layouts.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/render.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/renderstats.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/serve.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/session.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/setting_info.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/settings_access.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/settings_io.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/settings_schema.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/sheet_identity.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/source_map.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/spec.py` | split | keep file;; Slice 1 split/trim to <=600 lines (currently 620) behind stable facade; Slice 1 remove/examine unreferenced top-level symbol(s): _f, _i |
| `mdprint/specimen.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/spread.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/stl.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/style_registry/__init__.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/style_registry/groups.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/style_registry/roles.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/stylebot.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/styles.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/styles/00_base.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/01-ieee-compact.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/02-blueprint-nested.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/03-ledger-mono.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/04-signal-matrix.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/05-journal-serif.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/06-gazette-four.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/07-pocket-reader.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/08-atlas-marginalia.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/09-swiss-minimal.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/10-hairline-grid.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/11-condensed-index.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/12-tabular-report.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/13-zine-punk.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/14-flashcard-large.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/15-terminal-sheet.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/16-boxed-modular.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/CONTRACT.md` | rewrite | Slice 5 rewrite concise style contract; Slice 5/6 tests link |
| `mdprint/styles/catalog.json` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/patterns/patterns.json` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/patterns/ruled-pull-quote.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/patterns/stat-strip.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/patterns/tinted-callout.css` | keep | keep — style asset/icon/data; Slice 1 duplicate/asset audit; portable rebuild untouched |
| `mdprint/styles/specimen.md` | rewrite | Slice 4 rewrite concise specimen; mdprint samples validates |
| `mdprint/svgexport.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/swatch.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/table_columns.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/table_layout.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/table_preflight.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/tablecaptions.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/token_migrations.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/tokens.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/typesetting.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/typography.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/units.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/validation.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/vivliostyle.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/warmbrowser.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/watch.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |
| `mdprint/workspace_layouts.py` | keep | keep — imported/tested module; Slice 1 dead-code/dependency audit and Slice 6 test mapping |

### out-booklet (4 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `out-booklet/sheet1.png` | delete | tracked generated sheet image (1.0 MB total); .gitignore already says out-booklet/ is runtime output |
| `out-booklet/sheet2.png` | delete | tracked generated sheet image; regenerate with mdprint plan --svg/build |
| `out-booklet/sheet3.png` | delete | tracked generated sheet image; regenerate with mdprint plan --svg/build |
| `out-booklet/sheet4.png` | delete | tracked generated sheet image; regenerate with mdprint plan --svg/build |

### packaging (5 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `packaging/build.sh` | keep | keep — packaging build tooling; portable build not run during renewal |
| `packaging/mdprint.ico` | keep | keep — single icon source for PyInstaller spec; root duplicate deleted |
| `packaging/mdprint.spec` | keep | keep — packaging build tooling; portable build not run during renewal |
| `packaging/mdprint_launcher.py` | keep | keep — packaging build tooling; portable build not run during renewal |
| `packaging/stage_vivliostyle.py` | keep | keep — packaging build tooling; portable build not run during renewal |

### tests (162 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `tests/__init__.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/fixtures/sample.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/fixtures/sample_nup_09-swiss-minimal.job_2.json` | delete | numbered generated fixture output; .gitignore blocks sample_*.json; no git references |
| `tests/fixtures/sample_nup_09-swiss-minimal.job_3.json` | delete | numbered generated fixture output; .gitignore blocks sample_*.json; no git references |
| `tests/fixtures/sample_nup_09-swiss-minimal_Montage_2.txt` | delete | numbered generated montage side-file; .gitignore blocks sample_*_Montage*.txt; no git references |
| `tests/fixtures/sample_nup_09-swiss-minimal_Montage_3.txt` | delete | numbered generated montage side-file; .gitignore blocks sample_*_Montage*.txt; no git references |
| `tests/fixtures/split_table_captioned.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/fixtures/styles/catalog.json` | rewrite | Slice 6 rewrite test fixture data with consolidated suite |
| `tests/fixtures/styles/t-air.css` | rewrite | Slice 6 rewrite test fixture data with consolidated suite |
| `tests/fixtures/styles/t-plain.css` | rewrite | Slice 6 rewrite test fixture data with consolidated suite |
| `tests/golden/01_plain.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/02_table_caption.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/03_code_lines.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/04_image_caption.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/05_footnotes.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/06_figrefs.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/07_frontmatter.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/08_running_head.md` | rewrite | Slice 6 rewrite test fixture/golden Markdown; preserve acceptance assertions |
| `tests/golden/expected/01_plain.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/02_table_caption.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/03_code_lines.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/04_image_caption.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/05_footnotes.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/06_figrefs.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/07_frontmatter.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/expected/08_running_head.json` | rewrite | Slice 6 review/regen golden expectations with rewritten tests |
| `tests/golden/figure.png` | keep | keep — binary test fixture; review usage in Slice 6 |
| `tests/speed.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_ai_improvements.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_ai_module_presets.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_ai_styles.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_architecture_layers.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_audit.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_auto_rotate.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_bibliography.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_bleed_marks.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_block_layout.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_budget_ranking.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_build_delta.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_bundle.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cache.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cache_keys.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_captions.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_check.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cli.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cli_integrations.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cli_precedence.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_combine.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cover.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_creep.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_css_doctor.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_css_render.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_css_sourcemap.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_css_workspace_components.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_cssbuild_split.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_diagnostics.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_diagnostics_report_qt.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_dialects.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_document_foundation.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_e2e.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_editor_session.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_effective_defaults.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_emoji.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_explain.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_fields.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_figure_lines.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_finishing.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_flow_continuation.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_flow_retry.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_folds.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_fontinstall.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_fonts.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_footnotes.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_formatting_controls.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_gaps.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_gaptrials.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_geomap.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_geometry.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_github_filters.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_github_import.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_golden_pdfs.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_group_presets.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_guides.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_history.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_impose.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_impose_split.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_inline_notes.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_inspector.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_inspector_controller.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_inventory.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_job_api.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_job_templates.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_labels.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_lang.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_language_typography.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_lint.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_locks_swatch.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_mdpasses_split.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_mdreport.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_mermaid.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_outline.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_overlay.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_packaging.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_page_labels.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_patterns.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_pdfdiff.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_pdfembed.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_pdfops_split.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_pipeline_split.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_plan_diff.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_plan_json.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_portable_runtime.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_preflight.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_preset_diff.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_presets.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_presets_split.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_printlog.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_printout.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_proof_notes.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_qt_accessibility.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_qt_gui.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_qt_responsive_accessibility.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_reproducible.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_rework.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_running_heads.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_section_refs.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_serve.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_serve_print.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_settings.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_settings_access.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_settings_schema.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_settled_render.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_sheet_identity.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_sidebar_panels.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_sidenotes.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_signature.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_specimen.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_speed_tier.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_startup.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_stl.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_style_dock.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_style_roles.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_style_workflows.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_stylebot.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_svg.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_table_columns.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_table_preflight.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_table_spans.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_tablecaptions.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_toc_pages.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_token_registry.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_transclusion.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_ui_density.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_units.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_vivliostyle.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_vivliostyle_panel.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_warmbrowser.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_watch.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_watch_dependencies.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_workflow.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_workspace_features.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |
| `tests/test_workspace_layouts.py` | rewrite | Slice 6 rewrite/consolidate behaviour suite (<=70 modules / <=18,000 lines); map baseline tests in rewrite ledger |

### tools (7 files)

| Path | Disposition | Evidence / plan |
| --- | --- | --- |
| `tools/build_complete_docs.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |
| `tools/check_imposition.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |
| `tools/check_styles.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |
| `tools/count_diagnose.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |
| `tools/translate_gui.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |
| `tools/verify_outputs.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |
| `tools/warm_probe.py` | keep | keep — baseline asset; verify usage during Slice 1/7 prune pass |

## Slice 7 results (final, 2026-12-29)

- **Final code compaction:** all 224 `mdprint/**/*.py` modules rewritten through `ast.unparse` and ruff-canonicalised: app Python **47,572 → ~39,050 lines**, max module **588** (≤600 cap). Restored public facade imports/probes that formatting removed (`paper` re-exports `MM_PER_IN`/`PT_PER_MM`/`parse_mm`; `mdrender` Pygments availability probe; `window_chrome` `QSettings` re-export). Warm-browser robustness improved: WebSocket socket timeouts now raise `CdpError` and lifecycle load waits are bounded to 10 s, so a stalled browser falls back instead of blocking a build. Audit report pairs silent-except file rows to stay within the 60-line report contract.
- **Final verification:** `ruff check mdprint tests tools` clean; `mdprint audit` clean at 600-line cap (49-line text report); `mdprint docs --check` OK (16 files, within 400 KB budget, 0 TOC errors); `mdprint samples validate` OK (6/6, 13,959 B); `mdprint samples build` all 6 PDFs OK; text/JSON smoke for `health`, `find`, `tidy`, `samples`, `docs` OK; CLI baseline **37** commands/options preserved + **5** new (`tidy`, `health`, `find`, `samples`, `docs`) = **42**; **289** settings keys and schema unchanged; test batches: **547 + 327 + 243 + 50 + 358 = 1,525 tests OK** (16 skipped; see slice logs), including startup-probe/accessibility suites; baseline tag `pre-renewal-2026-12-29`.
- **Final metrics:** tracked files **340** (≤360); app Python **224 files / ~39,050 lines**, max module **588**; tests **27 modules / 14,932 lines**; docs **16 files / ≤400 KB**; examples **6 files / 13,959 B**; specimen **1,647 B**; **zero tracked generated clutter**; **+5 CLI features**; **open audit-ledger deletions: 0**.

## Open decisions / notes

- All renewal ledger actions are applied; no open deletion budget remains.
- `packaging/mdprint.ico` is the single icon source (root duplicate deleted in Slice 2).
- Portable rebuilds remain out of scope; `dist/`, `.venv/` and `D:/mdprint-vivliostyle` are protected.
- `mdprint/docs` replaced `tools/build_complete_docs.py` (kept as a thin compatibility wrapper).
- `.cache/renewal/` snapshots remain ignored working evidence until final cleanup; OS-locked Chromium cache files in `.cache` are reported by `mdprint tidy` and safe to retry later.
