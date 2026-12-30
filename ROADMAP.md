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
v12 metrics/satellites/batch nesting/live-PDF trials/Vivliostyle corpus; v13 renderer matrix, preflight rules, plugins, AI routing, edition studio; v14 paper/project planners and website/README combined importer. Details: `specs/platform-v13-delivery.md`. Details: `specs/roadmap-v11-delivery.md`, `specs/workbench-v12-delivery.md`.

## Queued product follow-ups

- Physical proof verification on target printers remains a manual step; calibration kit is generated under `out/proof-kit/`.

## Open gaps and limits

- All code-actionable roadmap items are delivered (v8–v12): layout/tables, live-PDF gap trials, planning comparison, Vivliostyle hardening/corpus and provenance.
- Manual/platform limits: physical duplex/scale/stock confirmation; optional renderer runtimes are environment-dependent and reported honestly; portable `.exe` rebuilds remain gated on an explicit request (`dist/` older code).

## Constraints for new work

- No functionality loss: preserve CLI commands/flags, Qt surfaces, setting
  keys, job/preset/recipe JSON formats and public import facades.
- Core stays Qt-free; modules stay under the 600-line audit cap; no credentials
  persisted; never create parentless `setVisible(True)` startup flashes.
- Never delete `.venv`, `dist/`, `D:/mdprint-vivliostyle`, user jobs/presets/
  styles/fonts or git history; build portable packages only when explicitly asked.
- Verify each change with `ruff`, `mdprint audit`, offscreen tests, and docs /
  samples checks where relevant.
