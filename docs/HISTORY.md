# History of delivered programmes

This archive replaces the separate historical goal, plan, changelog and analysis
files so the active documentation stays lean. Git history retains the originals.
The former `CHANGELOG.md` release notes are merged into the changelog section
below.

## Renewal programme (complete, 2026-12-29)

- **Slice 0** — baseline tag `pre-renewal-2026-12-29`; metrics/CLI/settings/
  schema snapshots; full baseline ledger in [CODEBASE-AUDIT.md](CODEBASE-AUDIT.md).
- **Slice 1** — removed 11 unreferenced helpers; split 12 modules over the line
  cap into 14 cohesive helpers behind facades/mixins; audit cap 600; audit scan
  14.3 s → 1.8 s; snapshots unchanged; 1,481 tests green.
- **Slice 2** — clutter sweep and `mdprint tidy`; removed tracked out-booklet
  PNGs, duplicate root icon and generated fixtures; reclaimed ~2.91 GB;
  protected-path/partial-lock safety.
- **Slice 3** — `mdprint health` and `mdprint find` (Qt-free, text/JSON).
- **Slice 4** — samples rewritten to 6 Markdown files / 13,959 B; specimen
  1,647 B; `mdprint samples list/validate/build`; all 6 builds verified.
- **Slice 5** — docs consolidation and `mdprint docs`; generated complete
  reading order with validated anchors.
- **Slice 6** — 138 test modules consolidated into 26 behaviour suites plus a
  mapping-ledger test (27 modules / 14,932 lines); all baseline tests mapped.
- **Slice 7** — final compaction to 39,035 app lines (224 modules, max 588),
  warm-browser timeout hardening, full verification and measured report; see
  [CODEBASE-AUDIT.md](CODEBASE-AUDIT.md) and
  [CODEBASE-RENEWAL-PLAN.md](CODEBASE-RENEWAL-PLAN.md).

## Qt workbench renovation (delivered, slices 1–9)

Compact workbench density; Layout/Design sidebars; measured table columns;
flow-only Vivliostyle panel; verbose sheet-identification overlay and PDF/preview
stamps; modular tabs; StyleBot grouped CSS block editor; generated complete-docs
reading order; aligned docs/skills. Evidence in git and audit ledger.

## Style system 8 (delivered)

Style roles/doctor rules with checked dry-run fixes, Inspector, varsets,
patterns and CSS workbench improvements; specimen gallery and style tokens.

## Vivliostyle production hardening (delivered)

Print/reader proof workflows, booklet/two-page checks, float placement and
source tracking, table continuation/retry checks; remaining P1-1 dense-table
continuation work is queued in [ROADMAP.md](../ROADMAP.md).

## Earlier milestones

- **M04/M10/M11** — modularisation of monolithic modules into packages behind
  stable facades; strict core/Qt boundary; portable Windows packaging and the
  startup-flash guard (`setVisible(True)` only on attached widgets).
- **M01 and roadmap-next** — initial roadmap milestones covering core
  Markdown→PDF pipeline, styles/CSS, presets/locks/templates, diagnostics,
  preflight, print dispatch/log and web serving.
- **Optimisation/next-round analysis** — measured baselines for speed, cache
  policy, preview warm profiles and layout budgeting; folded into current code.

## Decisions retained

- Core modules stay Qt-free; public import facades preserved across splits.
- Never delete `.venv`, `dist/`, `D:/mdprint-vivliostyle`, user jobs/presets/
  styles/fonts or git history; portable rebuilds only on explicit request.
- No credentials persisted; diagnostics redact by default; parents attached
  before showing widgets.
- Verify with `ruff`, `mdprint audit`, offscreen tests, docs check, sample builds,
  CLI/settings parity and measured reports.

## Changelog and release notes

### Unreleased — codebase renewal (2026-12-29)

- **Slice 7 — final prune, verification and report**: all 224 app modules
  AST-compacted (47,572 → ~39,050 lines, max module 588); restored facade
  imports and Pygments probe; bounded warm-browser socket/lifecycle waits;
  compact audit report (49 lines); full verification across ruff, audit, docs
  check, sample validation/build, CLI/settings/schema parity, startup suite and
  batched test suite (1,525 tests across batches, 16 skipped); final budgets:
  340 tracked files, 27 test modules / 14,932 lines, 16 docs ≤400 KB, 6 examples
  / 13,959 B, 42 CLI commands (37 baseline + 5 new), zero tracked clutter.
- **Slice 6 — test consolidation**: 138 modules (27,188 lines) consolidated
  into 26 behaviour suites + one mapping-ledger test (27 modules / 14,932
  lines); `tests/BASELINE-TEST-MAP.json` maps all 1,493 baseline discovered
  tests plus 28 new-feature tests; shared `tests/suite_helpers.py`; compact
  suite style (`F401`, `F841`, `E702` ignored under `tests/*`).
- **Slice 5 — docs rewrite + `mdprint docs`**: hand-written documentation
  consolidated to a lean set (README, ROADMAP, architecture, settings, style/CSS,
  quality, folding, audit, renewal plan, history, generated settings and
  combined reading order); new Qt-free `mdprint docs [--check] [--json]`
  replaces `tools/build_complete_docs.py` (kept as a thin wrapper); regenerated
  `docs/MDPRINT-COMPLETE.md` with unique anchors and validated clickable TOC;
  file/size budget enforced.
- **Slice 4 — samples rewrite + `mdprint samples`**: six canonical Markdown
  samples (13,959 B; budget 6 files / 20 KB); specimen 1,647 B with all 8
  groups; removed old booklet sample, JSON job, SVG asset and generated PDFs;
  `samples list|validate|build` with `--json`; all 6 builds verified.
- **Slice 3 — `mdprint health` + `mdprint find`**: Qt-free unified health report
  (renderer/fonts/settings store/audit/cache/styles + optional `--job`) and
  search across commands, settings, styles, presets and docs; text/JSON.
- **Slice 2 — `mdprint tidy` + clutter sweep**: dry-run/apply/JSON workspace
  cleaner for known generated artefacts with protected-path refusal; removed
  tracked out-booklet PNGs, duplicate root icon and numbered fixtures; reclaimed
  ~2.91 GB while preserving `.cache/renewal` evidence.
- **Slice 1 — dead-code prune + module diet**: removed 11 unreferenced helpers;
  split 12 modules over 600 lines into 14 cohesive helpers behind facades/mixins;
  audit cap 900 → 600 lines; audit scan 14.3 s → 1.8 s; CLI/settings/schema
  snapshots unchanged; 1,481 tests green.
- **Slice 0 — baseline**: tag `pre-renewal-2026-12-29`; metrics, CLI, settings
  and schema snapshots; full audit ledger (`docs/CODEBASE-AUDIT.md`).

### Earlier delivered highlights

- **Qt workbench renovation (goal slices 1–9)**: compact density, layout/design
  sidebars, measured table columns, Vivliostyle flow-only panel, verbose sheet
  identification overlay, modular tabs, StyleBot grouped CSS editor, generated
  complete-docs reading order, and doc/skill alignment.
- **Vivliostyle production hardening**: print/reader proofs, booklet/two-page
  checks, float placement, table source tracking and retry/verification flows.
- **Style system 8**: style roles, CSS doctor rules/fixes, Inspector, varsets,
  patterns and CSS workbench improvements.
- **Modularisation milestones M04/M10/M11**: core modules split into focused
  packages behind stable facades; Qt boundary enforced; portable packaging and
  startup-flash guard delivered.

### Version history summary

- **1.33.x** — Qt workbench modularisation, StyleBot, sheet identification,
  audit/doc tooling, renewal programme.
- **1.3x** — style system 8, CSS doctor, dense table/layout work, Vivliostyle
  panel and production checks.
- Earlier 1.x releases delivered the Markdown→PDF core, imposition modes,
  multi-style/CSS system, Qt workbench, presets/locks/templates, diagnostics,
  preflight and portable packaging.
