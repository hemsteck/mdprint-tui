# Changelog

Notable changes to mdprint. Full historical detail remains in git history; this
file keeps recent releases and the current renewal programme concise.

## Unreleased — codebase renewal (2026-12-29)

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
  consolidated to a lean set (README, CHANGELOG, ROADMAP, MISSING-FEATURES,
  architecture, settings I/O, style/CSS, quality, folding, audit, renewal plan,
  history, generated settings and combined reading order); new Qt-free
  `mdprint docs [--check] [--json]` replaces `tools/build_complete_docs.py`
  (kept as a thin wrapper); regenerated `docs/MDPRINT-COMPLETE.md` with unique
  anchors and validated clickable TOC; file/size budget enforced.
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

## Version history summary

- **1.33.x** — Qt workbench modularisation, StyleBot, sheet identification,
  audit/doc tooling, renewal programme (current).
- **1.3x** — style system 8, CSS doctor, dense table/layout work, Vivliostyle
  panel and production checks.
- Earlier 1.x releases delivered the Markdown→PDF core, imposition modes,
  multi-style/CSS system, Qt workbench, presets/locks/templates, diagnostics,
  preflight and portable packaging.
