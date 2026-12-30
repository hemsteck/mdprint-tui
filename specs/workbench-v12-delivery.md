# Workbench v12 & roadmap closeout

- **45 — Custom metric dashboard widgets**: existing full implementation verified (`metric_dashboard.py`): six live cards, sparklines, drag/move arrangement, click-to-panel jump and persisted order; covered by access and v12 tests.
- **42 — Multi-window satellite panels** (`qt_gui/satellite.py`, `WorkbenchV10Mixin`): tear off any dock via `tear_off_dock`/context menu/active-panel action, tear off proof preserving its layout slot, live shared widget, per-monitor/workspace saved geometry and screen, snap-back single/all, satellites menu actions.
- **136 — Batch sheet-nesting optimizer** (`mdprint/nesting.py`, `qt_gui/nesting_panel.py`): combines short jobs/pages onto shared sheets with bleed, gutter, margins, duplex sides, rotation, shelf packing; before/after sheets, waste area/percent, yield/cost report and Batch nesting UI dock.
- **P1-1 live-PDF remainder** (`mdprint/live_pdf_trials.py`): measures rendered PDF table columns/gaps with PyMuPDF table detection, evaluates gap-fix candidates (tighten gutters, widen to measure, equalize, cap wide column), ranks budget and records rejected traces.
- **Broader tables corpus** (`table_trials.broader_corpus`): eight extra edge-case corpora (single column, escaped pipes, ragged rows, long headers, dense numerics, empty cells, mixed scripts, tight floors).
- **Vivliostyle regression corpus** (`mdprint/vivliostyle_corpus.py`): live pipeline and raw HTML corpus validation with honest skip when runtime missing.
- **Physical proof handoff**: kit generated to `out/proof-kit/` (calibration sheet, checklist, printer-profile JSON); physical confirmation remains manual.
