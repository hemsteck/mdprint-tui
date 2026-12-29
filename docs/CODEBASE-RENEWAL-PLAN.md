# Plan — Codebase renewal: prune clutter, rewrite everything, add more features

Companion to [`docs/HERMES-GOAL-CODEBASE-RENEWAL.md`](HERMES-GOAL-CODEBASE-RENEWAL.md).
Baseline tag: `pre-renewal-2026-12-29` (created at start). Baseline: 458 tracked
files, 45,827 app Python lines, 136 test modules / 26,878 lines, 54 Markdown
files / 1.43 MB, 1,481 tests OK (16 skipped), `ruff`/`audit` clean, portable
build untouched.

## Operating rules

- **Ledger first:** every kept/merged/deleted/rewritten path goes into
  `docs/CODEBASE-AUDIT.md` (working document; can shrink to a summary appendix
  at the end) with evidence: `git grep` references, import graph, coverage run,
  CLI snapshot, or duplicate hashes. No deletion without a ledger row.
- **Protect:** `.venv/`, `dist/`, `D:/mdprint-vivliostyle`, git history, user
  jobs/presets/styles/fonts, portable tools. `dist/` stays stale until the user
  explicitly asks for a rebuild.
- **Behaviour rails:** record a CLI command/flag snapshot (`mdprint --help` and
  subcommand help), `mdprint settings --json` schema hash/count (289 tokens),
  public import facade list, sample build outputs, golden PDFs and full test
  baseline before any pruning. Diff after every slice.
- **Style:** rewrite in plain, short, workflow-first English; docs link instead
  of repeat; tests assert behaviour, not implementation trivia; no generated
  output tracked; no secrets.
- **Working style:** each slice is coherent, tested, committed and pushed. Keep
  existing goal/P1-1 docs queued; do not resume dense-tables work during
  renewal.

## Slice 0 — Safety tag, baseline, automated audit ledger

Work:
1. Create annotated tag `pre-renewal-2026-12-29`; record metrics (script in
   scratch, not committed unless useful): tracked paths, extensions, bytes,
   line counts, largest modules/docs/tests, ignored clutter sizes, test runtime
   and count, CLI help snapshot, settings token count, public imports.
2. Run dead-code/duplicate analysis: `ruff check` unused warnings, AST scan for
   unused top-level functions/classes/imports, `git grep` references, duplicate
   file hashes, oversized modules, obsolete `tools/` scripts, legacy
   compatibility shims, duplicate icons/assets, tracked generated files.
3. Create `docs/CODEBASE-AUDIT.md` with categories: `delete-generated-clutter`,
   `delete-dead-code`, `merge-duplicate`, `split-module`, `rewrite-docs`,
   `rewrite-samples`, `rewrite-tests`, `keep-protected`, `new-feature`.
4. Decide first prune batch and verify no baseline gate depends on it.

Acceptance: tag exists; ledger lists every baseline tracked file (or grouped
directory) with a disposition; baseline snapshot stored in plan/audit.

## Slice 1 — Dead-code/dependency prune and module diet (no behaviour change)

Work:
1. Remove dead modules/functions/classes/branches and unused exports found in
   Slice 0; keep import facades used by tests/CLI; update imports/tests.
2. Remove duplicate helpers/fixture builders/constants; consolidate shared
   utilities into cohesive modules; dedupe icon source if packaging can use one
   source (or keep one copy with documented build step).
3. Split the largest app modules over the renewal cap (target **≤ 600 lines**;
   audit ceiling tighten from 900 to 650/600 where practical) behind stable
   facades: start `github_import.py` 819, `ai_styles.py` 816,
   `cli_commands.py` 811, `preflight.py` 801, `fields.py` 786,
   `qt_gui/settings.py` 714. Avoid mechanical churn if a module is cohesive —
   split only where it improves ownership or hits the cap.
4. Remove unused optional dependencies/imports from `requirements.txt`/
   `pyproject.toml` only when import scan and tests confirm; keep runtime
   renderer deps.
5. Tighten `mdprint audit` thresholds deliberately (documented) and add a test
   for the new cap.

Acceptance: `ruff`/`audit` clean; CLI/settings snapshot identical; full
targeted suites green; app lines reduced; no user-facing change.

## Slice 2 — Workspace clutter sweep + `mdprint tidy`

Work:
1. Remove tracked generated assets (`out-booklet/sheet*.png` and any other
   generated binaries), with ledger proof; untrack them.
2. Remove ignored workspace clutter safely (root
   `MISSING-FEATURES_pages_09-swiss-minimal*.pdf`, `mdprint_proof.pdf`, `out/`,
   `out-booklet/`, `measurement_scratch/`, `.cache/` contents) after verifying
   each is regenerable or a duplicate of source Markdown; never touch protected
   paths. Keep deletion report with reclaimed bytes.
3. Implement `mdprint tidy` (`mdprint/tidy.py` + CLI wiring):
   - default dry-run: list recognised generated artefacts/dirs with sizes and
     reasons; `--apply` deletes only recognised generated files, returns
     reclaimed total; `--json` structured report; `--include-cache/--no-...`
     conservative flags; refuses protected paths; never touches source, jobs,
     presets, styles, fonts, `.venv`, `dist`.
   - integrate with existing `cache`/diagnostics conventions; tests use temp
     trees including protected paths and symlink/path-traversal refusal.
4. Add help/docs entry and CLI JSON tests; record before/after workspace size.

Acceptance: working tree contains no avoidable generated clutter; `tidy`
dry-run/apply tests prove safety; reclaimed bytes reported.

## Slice 3 — New feature commands: `mdprint health` + `mdprint find`

Work:
1. **`mdprint health`**: new `mdprint/health.py` + CLI command, text/`--json`.
   Summarise: environment (Python/version, `mdprint audit` state, style faces),
   renderer availability (`chromium`, `weasyprint`, `vivliostyle`),
   optional tools/fonts, cache/workspace size, latest job/proof state if a
   source/`--job` is given, and up to 3 clear next actions with stable codes.
   Reuse existing `diagnostics`/`inventory`/`doctor` helpers; avoid duplicate
   probes. Exit non-zero only on blocking health issues with `--strict`.
2. **`mdprint find`**: new `mdprint/find.py` + CLI command, text/`--json`,
   searchable index of settings (fields/keys/labels/help), styles/variables,
   presets, CLI commands and local docs (`docs/*.md` headings) with ranked
   substring/fuzzy matches and clickable/line references where available.
   No Qt dependency; works from installed package using bundled docs paths
   with graceful fallback when docs are absent.
3. Tests: CLI/JSON outputs, empty queries, no-match, protected paths, read-only
   operation, re-use of existing probes; help entries; architecture guard.
4. Docs: concise sections in README/command reference and CHANGELOG.

Acceptance: both commands work text/JSON, tests pass, no duplicated probe logic
(shared helper with doctor/inventory), existing CLI snapshot only gains
commands.

## Slice 4 — Rewrite all sample files + `mdprint samples`

Work:
1. Rewrite every file under `examples/` and `mdprint/styles/specimen.md` from
   scratch, lean and canonical:
   - `demo.md` — compact full-feature tour (headings, lists, table, code,
     quote, footnote, callout, image/diagram reference, named block).
   - `demo_booklet.md` — short booklet/imposition/fold sample.
   - `demo_long.md` — dense multi-column/long-table continuation sample.
   - `dense-print-sample.md` — dense table/span/companion showcase.
   - `github-obsidian-markdown.md` — Obsidian/GitHub dialect showcase, smaller.
   - `oversize-blocks.md` + JSON — span/override showcase with minimal rows.
   - `markdown-fixture/companion.md` + minimal SVG — transclusion example.
   - `mdprint/styles/specimen.md` — concise style-token specimen.
   Total ≤ 6 sample Markdown files and ≤ 20 KB; every sample declares what it
   demonstrates in a short header; no duplicated prose; no stale flags/names.
2. Verify each sample builds through real pipeline tests (renderer-gated where
   needed) and update fixtures/tests accordingly.
3. Implement **`mdprint samples`**: list samples (name, path, description,
   bytes), validate Markdown/references, build to a temp/output dir with
   `--build [NAME]`, `--json`, `--list`; reuse build helpers; graceful skip of
   unavailable renderer with report.
4. Tests for listing/JSON/validation/build (small fixture first, then samples
   with deterministic renderer where available); help/docs/CHANGELOG.

Acceptance: all sample files rewritten, ≤20 KB total, build/validate tests pass,
`mdprint samples --json` proves the rewritten set.

## Slice 5 — Rewrite all Markdown docs/roadmaps + `mdprint docs`

Work:
1. Rewrite every hand-written Markdown doc into a lean doc set:
   - `README.md` ≤ 15 KB: what, quickstart (CLI/Qt), core concepts, sample,
     feature map, docs links, troubleshooting.
   - `ROADMAP.md` ≤ 10 KB: current goal, delivered summary, queued items,
     non-goals, decision log; absorb `MISSING-FEATURES.md` priorities then
     delete/merge that file (ledger).
   - `CHANGELOG.md` ≤ 30 KB: concise reverse-chronological release/feature
     notes; older detailed history lives in git (link to history doc if needed).
   - `docs/ARCHITECTURE.md` — module ownership, core/Qt boundary, data flow;
     merge `INVENTORY.md`, `SETTINGS-IO.md`, relevant `MODULARISATION-REPORT`
     content; demote generated file lists to `mdprint inventory`.
   - `docs/STYLE.md` — merge `QT-STYLE-CSS.md`, `CSS-DOCTOR.md`,
     `STYLE-SYSTEM-8-PLAN.md` relevant content, style contract + specimen guide.
   - `docs/REFERENCE.md` — merge `ACCESSIBILITY.md`, `DIAGNOSTICS.md`,
     `PREFLIGHT-PROFILES.md`, `MYPY.md`, `folding.md` (or split only if a doc
     earns its own file).
   - `docs/PORTABLE-EXE.md` — shorten to current build/run notes without
     rebuilding.
   - `docs/HISTORY.md` — one compact archive of delivered goal/plan history
     (UI modular workbench, style system 8, Vivliostyle hardening, roadmap
     milestones, old modularisation report, analysis); delete the individual
     historical files after preserving key decisions.
   - Active goals: keep `HERMES-GOAL-CODEBASE-RENEWAL.md` + this plan and the
     queued P1-1 goal/plan; all other old goal docs fold into `HISTORY.md`.
   - `docs/SETTINGS.md` stays generated via `mdprint settings --docs`; update
     generation header/links.
   - `mdprint/styles/CONTRACT.md` rewrite concise; `specimen.md` per Slice 4.
2. Target doc files ≤ 28 total Markdown (including examples/fixtures/goldens and
   combined reading order), total bytes ≤ 400 KB; all links resolve.
3. Implement **`mdprint docs`**: replaces `tools/build_complete_docs.py`
   (`tools/` pruned or kept only for build tooling); options `--check`
   (TOC/anchor validation), `--html [OUT]`, `--open`, `--list`, `--json`;
   generate `docs/MDPRINT-COMPLETE.md` and optional rendered HTML from the new
   doc manifest; remove obsolete generator script.
4. Tests: doc manifest completeness, every selected source embedded once,
   TOC anchors/links resolve, `--check` fails on broken links, HTML output;
   fixture temp doc tree tests; no dependency on repo working directory beyond
   resolved package/doc roots.

Acceptance: all hand-written docs rewritten; old historical goal files pruned
with ledger; links/TOC resolve; `mdprint docs --check` passes; total doc bytes
≤ target; `docs/MDPRINT-COMPLETE.md` rebuilt (not stale).

## Slice 6 — Rewrite all test files + shared test kit

Work:
1. Build `tests/_support.py` (or small `tests/helpers/` package) with shared
   factories/temp-dir/renderer-gating/Qt staging utilities; delete duplicated
   ad-hoc helpers across 136 modules.
2. Rewrite **every** test module into behaviour-focused suites:
   - map each old file → new file(s)/test names in the rewrite ledger; merge
     duplicated coverage; parameterise families (settings/flags/formats/styles);
   - remove tautological implementation tests only where covered by stronger
     behaviour tests; keep parity/golden/PDF/renderer/CLI-schema tests and all
     acceptance criteria from goals;
   - keep the new feature tests (`tidy`, `health`, `find`, `samples`, `docs`);
   - preserve the baseline 1,481 test behaviours at least one-for-one via
     grouped assertions/subTests; document any deliberately dropped duplicate.
3. Target ≤ 70 test modules and ≤ 18,000 lines; measure runtime and aim ≤ 300 s
   with existing renderer gating (do not drop real coverage to fake speed).
4. Verify no missing test discoveries (`discover -s tests` count matches
   ledger), no cross-test order dependence (run shuffled or module-order check),
   ruff/audit clean.

Acceptance: every baseline test module accounted for; rewritten suite green,
smaller/faster, shared helpers, new commands covered; ledger mapping complete.

## Slice 7 — Final prune pass, metrics, verification, commit/push

Work:
1. Second-pass audit: unused dependencies/exports/imports, dead flags, duplicate
   CSS/tokens, empty dirs, leftover scripts; delete with evidence; update ledger.
2. Update docs: plan status table, goal evidence, audit summary appendix,
   ARCHITECTURE module map, CHANGELOG, ROADMAP delivered list.
3. Run full verification:
   - `ruff check mdprint tests`, `mdprint audit` (new cap);
   - full offscreen suite in batches, record count/skips/time;
   - `mdprint docs --check`, `mdprint samples --build` (or validation), new
     command smoke in text/JSON, CLI snapshot diff, settings token/schema
     comparison;
   - startup probe exactly one window + screenshot if Qt touched;
   - before/after metrics table (files, app lines, test lines/modules, doc
     bytes/files, tracked clutter, runtime, feature command count).
4. Git status clean, all slices pushed `master:main`; do not rebuild portable.

Acceptance: goals/metrics met, all gates green, pushed, final report with
measured before/after evidence.

## Feature and preserve checklist

- [ ] `mdprint health` (text/JSON, shared probes, next actions)
- [ ] `mdprint samples` (list/validate/build/JSON)
- [ ] `mdprint find` (settings/styles/presets/commands/docs, JSON)
- [ ] `mdprint tidy` (dry-run default, safe apply, protected paths)
- [ ] `mdprint docs` (build/check/html/open/list/JSON; replaces tools builder)
- [ ] All 37 pre-existing CLI commands/options preserved (snapshot diff)
- [ ] 289 settings tokens/preset/job JSON compatibility preserved
- [ ] `.venv`, `dist`, `D:/mdprint-vivliostyle`, user data untouched
- [ ] Portable build not attempted

## Status tracker

| Slice | Status | Evidence |
| --- | --- | --- |
| 0 Safety tag + audit ledger | **done** | tag `pre-renewal-2026-12-29`; `.cache/renewal/{metrics,cli-snapshot,settings-keys,schema}.json`; `docs/CODEBASE-AUDIT.md` covers all 458 baseline files (239 keep, 174 rewrite, 24 merge, 9 delete, 12 split); 11 unreferenced top-level symbol candidates; 37 CLI commands/289 settings snapshotted |
| 1 Dead-code/dependency prune + module diet | **done** | removed 11 unreferenced symbols; 12 modules split into 14 helper modules, max app module 600; audit cap 600 clean; audit 14.3→1.8s; CLI 37/289/schema identical; full suite 1,481 OK (16 skipped), ~265s |
| 2 Clutter sweep + `mdprint tidy` | **done** | 9 tracked clutter deletions incl. out-booklet PNGs/fixtures/duplicate icon; `.cache` 4.7GB→168MB; 2.91GB reclaimed; `mdprint tidy` dry-run/apply/JSON/protected refusal/partial-locked; 7 tidy tests + 67 CLI/audit OK; ruff/audit clean |
| 3 `mdprint health` + `mdprint find` | **done** | Qt-free `health.py` 232 + `find.py` 234; health 6 checks text/JSON/--strict/--job; find 5 kinds text/JSON/kind/limit; 8 tests + 68 CLI/audit OK; ruff/audit clean; 40 commands |
| 4 Samples rewrite + `mdprint samples` | **done** | 6 rewritten Markdown / 13,959 B; specimen 1,647 B; removed booklet/JSON/SVG/PDF clutter; `samples list/validate/build` + JSON; all 6 PDFs build OK; 7 tests + 90 combined OK; ruff/audit clean; 41 commands |
| 5 Docs/roadmaps rewrite + `mdprint docs` | **done** | lean doc set 16 files / 387 KB (budget 28/400KB); README/CHANGELOG/ROADMAP/MISSING/ARCH/STYLE/QUALITY/HISTORY rewritten; `docbuild.py` + `mdprint docs [--check] [--json]`; MDPRINT-COMPLETE 197,570 chars, 0 TOC errors; 5 tests + 66 combined OK; 42 commands |
| 6 Full test rewrite/consolidation | **done** | 138 modules/27,188 lines → 26 suites + mapping module = 27 modules/14,932 lines; 1,493 baseline + 28 new tests mapped in JSON ledger; 1,525 discovered tests; helper closures + suite_helpers.py; targeted/chunk runs green; ruff/audit clean |
| 7 Final prune + verification + metrics | **done** | app AST-unparsed 47,572→~39,050 lines (224 files, max 588≤600); facade probes restored; warmbrowser timeout/lifecycle fix; audit report 49 lines; ruff/audit/docs/samples/CLI/settings OK; 1,525 tests across batches OK; 340 tracked files, 27 test modules/14,932 lines, 6 examples/13,959 B, 16 docs ≤400KB, 42 CLI commands, 0 open deletions |
