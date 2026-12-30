# Print quality v9 selected features

## Slice 1 — True sidenote and margin-note engine (item 95)
- `mdprint/margin_notes.py`: deterministic placement (`plan_margin_notes`) with collision avoidance, baseline-grid snapping (`snap_to_baseline`), whole-note deferral to the next page, overlap conflict detection (`placement_conflicts`), height estimation, outer-margin eligibility (`can_use_outer_margin`), true outer-margin CSS (`margin_note_css`) and anchored sidenote markup (`annotate_sidenote_markup`).
- Integrated into `mdprint/mdrender.py` and `mdprint/typesetting.py`: sidenotes get anchor wrappers/numbered ids and switch to `.mdp-sidenotes-outer` absolute outer-margin placement on single-column pages with sufficient outer margin; echo/fallback float keeps page-break/orphan/widow rules from base CSS.
- Tests: `tests/test_print_quality_suite.py` (`MarginNotePlacementTest`).

## Slice 2 — Vivliostyle production hardening pack (item 97)
- `mdprint/vivliostyle_hardening.py`: checks for PDF/hTML bookmarks, nested block sizing, merged-cell validity, imposed-face page coverage/jumps, code-line clipping, true sidenote margin eligibility/markup consistency and baseline-grid verification; report summary/warning/format helpers.
- Builds using the Vivliostyle renderer run the audit after imposition and add warnings + `stats['vivliostyle_hardening']`.
- Tests: `tests/test_print_quality_suite.py` (`VivliostyleHardeningTest`).

## Slice 4 — Dense-table continuation planner (item 91)
- `mdprint/table_continuation.py`: parse pipe tables with captions and mixed-width bands; `plan_dense_tables` splits long tables into page-sized chunks with repeated headers, continuation markers and companion prose; `rewrite_dense_tables` emits valid Markdown chunks separated by prose; summary helper.
- Tests: `tests/test_print_quality_suite.py` (`DenseTableContinuationTest`).
