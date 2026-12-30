# Roadmap completion v11

Delivered work for the remaining open roadmap items:

- **P1-1 dense-table remainder** (`mdprint/table_trials.py`): measured gap-fix before/after trials against the real column solver, budget score ranking, rejected-placement traces with deficits, and six additional tuning cases (wide numeric decimals, long unbreakable tokens, many narrow fields, mixed CJK widths, empty-cell balancing, tight column floors).
- **Planned-vs-rendered layout comparison** (`mdprint/layout_compare.py` + `LayoutInspectorOverlay.set_comparison`/`WorkbenchV10Mixin.show_layout_comparison`): matches planned/rendered boxes by id, classifies pass/moved/resized/both/missing/extra with mm deltas and tolerance diagnostics, paints mismatch boxes/labels on the live layout inspector and reports a summary.
- **Vivliostyle production hardening**: `vivliostyle_hardening.py` audit pack integrated into Vivliostyle builds (bookmarks, nested sizing, merged cells, imposed faces, code lines, sidenote margins, baseline) plus runtime availability check (`proof_kit.runtime_report`).
- **Physical proof calibration kit** (`mdprint/proof_kit.py`): printable calibration Markdown (duplex registration, 100 mm ruler, thin-rule visibility, gray ramp, fold/trim marks), run-sheet checklist and printer-profile JSON template. Physical confirmation remains a manual handoff.
- **Runtime-dependent reporting**: honest Chromium/Vivliostyle/WeasyPrint detection using bundled browser lookup, PATH binaries and Python modules.
- **Roadmap/docs**: this record plus `ROADMAP.md` delivered/manual-limits update.

Tests: `tests/test_roadmap_v11.py`; tables/printer/runtime suites where available.
