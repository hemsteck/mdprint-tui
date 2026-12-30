# Roadmap

This roadmap points at what is delivered, what the renewal programme completed,
and what remains queued. Historical programmes and release notes live in
[docs/HISTORY.md](docs/HISTORY.md).

## Delivered

- Markdown → print/reader PDF core with A4 columns, booklets, zines, PocketMod
  and fold maps; Chromium, Vivliostyle and WeasyPrint engines.
- 289-setting registry with defaults/validation, style catalogue, CSS modules,
  theme variables, presets, locks, templates and JSON schema.
- Qt desktop workbench: preview, layout/design sidebars, measured table
  columns, style/CSS workbench, StyleBot, sheet identification overlay,
  compact density, presets/history, diagnostics and accessibility names.
- PDF tools: control sheets, preflight profiles, PDF diff, lint, print dispatch
  and print log; GitHub/import, AI style helpers, local serve, portable package.
- Renewal slices 0–7 (2026-12-29): audit ledger and snapshots; dead-code prune
  and 600-line module cap; `mdprint tidy`; `mdprint health` and `mdprint find`;
  rewritten samples and `mdprint samples`; docs rewrite and `mdprint docs`;
  test consolidation and mapping ledger; final AST compaction, verification and
  measured report. Evidence: [docs/CODEBASE-AUDIT.md](docs/CODEBASE-AUDIT.md).

## UI improvement (delivered 2026-12-29)

Regrouped Layout/Style/Blocks/Document docks, imposition cards, 83-module gallery,
proof tabs, pin/order/resize controls, density modes and workspace variants.
Details: `docs/UI-IMPROVEMENT-GOAL.md`.

## Delivery 2026-12-30

v8 GitHub/merge/module/AI; v9 margin notes/Vivliostyle audit/dense tables; v10 inspector/loupe/
storyboard/table UI/inbox/worksheets; v11 table trials/compare/proof kit/runtimes.
Details: `specs/roadmap-v11-delivery.md`.

## Queued product follow-ups

- **P1-1 dense tables — core delivered v9/v11:** continuation prose/bands,
  gap-fix trials, budget ranking and rejected traces (`table_continuation.py`,
  `table_trials.py`). Remaining: live-PDF gap trials and broader corpora.
- **Vivliostyle hardening — audit pack delivered v9:** checks in
  `vivliostyle_hardening.py`. Remaining: live-runtime validation and regression corpora.
- Physical proof verification on target printers for final stock/fold choices
  (calibration kit/run sheet delivered v11; physical confirmation remains manual).

## Open gaps and limits

### Layout and tables

- Continuation-page companion prose across table page breaks, mixed-width
  bands, measured gap-fix trials and measured whitespace/awkward-break ranking
  (P1-1 dense tables continuation).
- Rejected-placement traces and planned-vs-rendered comparison in the layout
  inspector.
- Further table-column tuning cases beyond the current measured solver.

### Vivliostyle production hardening

- PDF bookmarks/outline polish, nested sizing, merged-cell handling, imposed-face
  jumps across spreads, code-line checks, true sidenote margins and baseline
  verification.

### Verification and platform limits

- Physical-printer verification (duplex registration, actual-size scaling,
  stock/fold checks, thin-rule visibility) is still a manual proof step.
- Optional renderer runtimes (Vivliostyle, WeasyPrint, Chromium) remain
  environment-dependent; missing runtimes are reported honestly rather than
  guessed.
- Portable `.exe` rebuilds are intentionally out of scope until explicitly
  requested; existing `dist/` embeds older code.

## Constraints for new work

- No functionality loss: preserve CLI commands/flags, Qt surfaces, setting
  keys, job/preset/recipe JSON formats and public import facades.
- Core stays Qt-free; modules stay under the 600-line audit cap; no credentials
  persisted; never create parentless `setVisible(True)` startup flashes.
- Never delete `.venv`, `dist/`, `D:/mdprint-vivliostyle`, user jobs/presets/
  styles/fonts or git history; build portable packages only when explicitly asked.
- Verify each change with `ruff`, `mdprint audit`, offscreen tests, and docs /
  samples checks where relevant.
