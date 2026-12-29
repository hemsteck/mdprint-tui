# Roadmap

This roadmap points at what is delivered, what the current renewal programme is
finishing, and what remains queued. Historical programmes live in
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
- Renewal slices 0–4: audit ledger and snapshots; dead-code prune and 600-line
  module cap; `mdprint tidy`; `mdprint health` and `mdprint find`; rewritten
  samples and `mdprint samples`; docs rewrite and `mdprint docs` (Slice 5).

## Current renewal slices

- **Slice 6** — consolidate the test suite from 136 modules to ≤70 behaviour
  suites / ≤18,000 lines, with a mapping ledger for all 1,481 baseline tests and
  coverage for the five new commands.
- **Slice 7** — final prune pass, docs/metrics refresh, full verification
  (ruff, audit, batches, docs check, samples, CLI/schema parity, startup probe
  and screenshot), and measured before/after report.

## Queued product follow-ups

- **P1-1 dense tables continuation**: continuation-page companion prose,
  mixed-width bands, measured gap-fix before/after trials, measured budget
  ranking and rejected-placement trace.
- **Vivliostyle production hardening remainder**: bookmarks, nested sizing,
  merged cells, imposed-face jumps, code-line checks, true sidenote margins and
  baseline verification.
- Physical proof verification on target printers for final stock/fold choices.

## Constraints for new work

- No functionality loss: preserve CLI commands/flags, Qt surfaces, setting
  keys, job/preset/recipe JSON formats and public import facades.
- Core stays Qt-free; modules stay under the 600-line audit cap; no credentials
  persisted; never create parentless `setVisible(True)` startup flashes.
- Never delete `.venv`, `dist/`, `D:/mdprint-vivliostyle`, user jobs/presets/
  styles/fonts or git history; build portable packages only when explicitly asked.
- Verify each change with `ruff`, `mdprint audit`, offscreen tests, and docs /
  samples checks where relevant.
