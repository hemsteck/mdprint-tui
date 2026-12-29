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

- **Dense grid (2026-12-29):** left has full-height Documents | Imposition
  sidebars; right inner tabs Layout/Blocks/Document/Modules/Vivliostyle, right
  outer is full-height Style; Proof central with Styling workbench bottom-tabbed
  beside the persistent Style gallery; visible resizing handles, direct CSS live
  type sample, adaptive accordion-to-tab sidebar content, grouped toolbar
  command strip and 9 px / 12 px ultra-compact density.
- **Imposition** lives in its own left dock with one-click Booklet / N-up /
  Zine / Pocketfold cards; right settings split into **Layout / Style / Blocks /
  Document** tabs plus first-class **Modules** panel with 83 built-in presets;
  style gallery thumbnails + vibe/tag search, layout preset cards, before/after
  proof compare, drag-tab docking and shortcut cheat-sheet delivered. Details:
  [docs/UI-IMPROVEMENT-GOAL.md](docs/UI-IMPROVEMENT-GOAL.md).

## Queued product follow-ups

- **P1-1 dense tables continuation**: continuation-page companion prose,
  mixed-width bands, measured gap-fix before/after trials, measured budget
  ranking and rejected-placement trace.
- **Vivliostyle production hardening remainder**: bookmarks, nested sizing,
  merged cells, imposed-face jumps, code-line checks, true sidenote margins and
  baseline verification.
- Physical proof verification on target printers for final stock/fold choices.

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
