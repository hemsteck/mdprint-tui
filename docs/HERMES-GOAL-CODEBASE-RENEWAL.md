# Goal — Codebase renewal: prune clutter, rewrite everything, add more features

**Status:** active goal, created 2026-12-29 by user instruction.
**Plan:** [`docs/CODEBASE-RENEWAL-PLAN.md`](CODEBASE-RENEWAL-PLAN.md).
**Relationship to other goals:** this is now the active top-level goal. The
P1-1 dense-tables goal and the remaining Vivliostyle production-hardening items
are queued until the renewal is complete, then resume against the cleaner tree.

## Outcome

A full, evidence-backed renewal of `mdprint-tui`: inspect every tracked file,
delete everything genuinely unnecessary, rewrite **all** sample files, test
files, roadmaps and Markdown documentation from scratch into lean, accurate,
non-overlapping artefacts, and ship **more user-facing features than before**
while losing **zero functionality**.

The defining rule: **prune aggressively, but never at the expense of behaviour.**
Every deletion must have a ledger entry proving it is generated clutter, dead
code, a duplicate, or a superseded document; every existing user-visible
capability must remain reachable through CLI, Qt, Python API or a documented
migration, and the rewritten test suite must prove it.

## Baseline snapshot (2026-12-29, before renewal)

| Area | Baseline |
| --- | --- |
| Tracked files | **458** (6.12 MB): 204 app `.py`, 136 test `.py`, 54 `.md`, 22 `.css`, 9 examples, 7 tools, 5 packaging |
| App Python | **45,827 lines**; largest modules: `github_import.py` 819, `ai_styles.py` 816, `cli_commands.py` 811, `preflight.py` 801, `fields.py` 786, `qt_gui/settings.py` 714 |
| Tests | **136 modules, 26,878 lines**, 34 MB on disk; baseline **1,481 tests OK** (16 skipped) in four batches (~7.5 min) |
| Markdown | **54 files, 1.43 MB** (734 KB hand-written + 691 KB generated `docs/MDPRINT-COMPLETE.md`); `CHANGELOG.md` 195 KB, `README.md` 55 KB, `MISSING-FEATURES.md` 42 KB, `ROADMAP.md` 36 KB, 31 docs |
| Examples/styles | 7 example `.md` (~55 KB) + JSON/SVG; `mdprint/styles/CONTRACT.md` + `specimen.md` |
| Tracked clutter | `out-booklet/sheet*.png` **1.0 MB tracked generated images**; duplicate icon copies (`mdprint.ico`, `packaging/mdprint.ico` 0.2 MB); 4 numbered generated `sample_nup_*` fixtures |
| Untracked/ignored clutter | 9 root `MISSING-FEATURES_pages_09-swiss-minimal*.pdf` (~3.3 MB), `mdprint_proof.pdf`, `out/` 6.8 MB, `out-booklet/` 2.6 MB, `measurement_scratch/`, `.cache/` |
| Protected (never delete) | `.venv/` 470 MB, `dist/` 1.4 GB, `D:/mdprint-vivliostyle`, user jobs/presets/styles/fonts, git history |
| Quality gates | `ruff check mdprint tests`, `mdprint audit`, full offscreen suite, `mdprint settings --docs`, startup probe, screenshot |

## Non-negotiable preservation contract

1. **No feature loss.** Every existing CLI command/flag (`--help` list of 37
   commands), Qt screen/dock/dialog, settings key (current token count 289),
   preset/job/recipe JSON format, renderer path and import facade stays
   functional unless a tested migration replaces it. Record every removed
   symbol with its replacement in the audit ledger.
2. **No silent test loss.** Every one of the 1,481 baseline tests is mapped in
   the rewrite ledger to a rewritten test, a parameterised case, or an explicit
   duplicate/dead assertion with rationale; final suite must be green and cover
   the same acceptance criteria.
3. **No destructive sweep without an undo trail.** Tag the baseline commit,
   keep git history, use a keep/merge/delete ledger, and only remove generated
   clutter or dead code after automated evidence (references, imports, coverage,
   git grep, CLI snapshot).
4. **Protected paths stay.** Never delete `.venv/`, `dist/`,
   `D:/mdprint-vivliostyle`, user documents/jobs/presets/fonts, or the
   repository history. Portable packages are **not** rebuilt unless explicitly
   requested.
5. **Core stays Qt-free**, modules stay cohesive and under the audit ceiling
   (tighten the target for renewal, see plan), no credentials persisted, no
   parentless `setVisible(True)`/`show()` startup flash.

## Quantitative targets (measured, not vibes)

| Metric | Baseline | Target |
| --- | --- | --- |
| Tracked files | 458 | **≤ 360** (−≥21%) |
| App Python lines | 45,827 | **≤ 40,000** (−≥13%); largest module ≤ 600 lines |
| Test modules | 136 | **≤ 70** consolidated behaviour suites |
| Test Python lines | 26,878 | **≤ 18,000** (−≥33%); full suite no slower, target ≤ 300 s |
| Markdown files | 54 | **≤ 28** (including rewritten fixtures/goldens; old goal/plan history → one `docs/HISTORY.md`) |
| Markdown bytes | 1.43 MB | **≤ 400 KB** total (−≥72%); `README.md` ≤ 15 KB, `ROADMAP.md` ≤ 10 KB, `CHANGELOG.md` ≤ 30 KB |
| Examples | 7 `.md` (~55 KB) | **≤ 6 `.md`, ≤ 20 KB**, all rebuilt by `mdprint samples --build` |
| Tracked generated assets | `out-booklet/` 1.0 MB + duplicate icon | **0 generated images tracked**; single icon source |
| New user-facing features | — | **+5 net-new CLI commands**, fully tested/documented, with all 37 existing commands preserved |

If a target conflicts with zero functionality loss, preservation wins and the
deviation is recorded in the plan with measured evidence.

## Scope of “everything” to rewrite

- **From-scratch rewrites:** all sample files (`examples/**` and
  `mdprint/styles/specimen.md`), all test modules (`tests/*.py` and their
  fixtures/golden Markdown), all roadmaps/planning docs (`ROADMAP.md`,
  `MISSING-FEATURES.md`, `docs/PRIORITY-BACKLOG.md`, historical goal/plan docs)
  and every hand-written Markdown doc under the repo (README, CHANGELOG,
  architecture, style/CSS docs, reference docs, style contract).
- **Generated docs:** regenerate `docs/SETTINGS.md` with `mdprint settings
  --docs`; replace `tools/build_complete_docs.py` with built-in `mdprint docs`;
  regenerate `docs/MDPRINT-COMPLETE.md`.
- **Code:** every module reviewed for dead/duplicate code, unused exports,
  obsolete shims, redundant helpers, duplicated fixture/builders, oversized
  modules split behind stable facades.
- **Workspace:** remove tracked/untracked generated clutter that is not a
  protected asset.

## New features to deliver (net feature gain: +5 commands, zero removals)

1. **`mdprint health`** — one unified environment/job/renderer/cache status
   command (`--json`), merging what users currently have to gather from
   `doctor`, `inventory`, `cache` and `diagnostics`, with clear next actions.
2. **`mdprint samples`** — list, validate and build the rewritten sample library
   (`--list`, `--build`, `--json`), optionally opening/returning output paths;
   guarantees samples never rot.
3. **`mdprint find`** — search settings, styles, presets and local docs from the
   terminal (`--json`), with exact key/field suggestions and no GUI dependency.
4. **`mdprint tidy`** — safe workspace clutter review/cleanup (`--dry-run`
   default, `--apply`), removing known generated artefacts only (proofs,
   exports, caches) and reporting reclaimed bytes; never touches jobs, presets,
   styles, fonts, `.venv`, `dist` or source.
5. **`mdprint docs`** — build/open the combined Markdown reading order with
   clickable TOC (replaces `tools/build_complete_docs.py`), with `--html`,
   `--open`, `--list` and `--json` options; single source for the reading order.

Each command gets concise help text, CLI tests, schema/JSON tests, docs entries
and parity with any existing relevant surfaces. Additional small improvements
discovered during the audit are welcome if they do not expand scope beyond the
plan; the measured final feature inventory must show **more** reachable
features than baseline.

## Completion criteria

- Audit ledger exists for all 458 baseline tracked files (keep/merge/delete/
  rewrite/split, rationale, evidence) and every test module maps to rewritten tests.
- All target metrics met (or deviation explicitly justified with measured
  evidence); no recovered clutter left untracked/tracked without approval.
- Rewritten docs are accurate, shorter, non-overlapping and generated docs are
  reproducible; `docs/MDPRINT-COMPLETE.md` is rebuilt from the new source list
  with all TOC links resolving.
- All samples build cleanly; all test suites pass; new commands work in CLI and
  JSON; existing CLI command list and settings keys preserved with no
  undocumented breakage.
- `ruff check mdprint tests` clean, `mdprint audit` clean (with tightened module
  cap), full offscreen suite green in batches, startup probe one window,
  screenshot check, and final before/after metrics report.
- Every slice committed and pushed to `origin/main`; portable build untouched.

## Stop when blocked

A destructive decision that would remove user-visible behaviour without a
replacement, a physical-printer-only check, an unavailable renderer runtime, or
a genuine product decision that changes the contract above. Never guess on
deletions; record the open decision in the plan ledger and ask.
