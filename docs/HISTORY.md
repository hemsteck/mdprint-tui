# History of delivered programmes

This archive replaces the separate historical goal, plan and analysis files so
the active documentation stays lean. Git history retains the originals.

## Renewal programme (current, 2026-12-29)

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
- Slices 6–7 — test consolidation/mapping and final measured acceptance are
  tracked in [CODEBASE-RENEWAL-PLAN.md](CODEBASE-RENEWAL-PLAN.md).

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
