# Plan — Dense tables + continued-table gap filling (P1-1)

Companion to [`docs/HERMES-GOAL-DENSE-TABLES-CONTINUATION.md`](HERMES-GOAL-DENSE-TABLES-CONTINUATION.md).
Baseline: `master` after UI goal (`4b21183`, docs `b223419`), **1,481 tests OK**
across 133 modules; no portable rebuild.

## Current code map

| Area | File(s) | What exists | Gap this plan closes |
| --- | --- | --- | --- |
| Placement | `mdprint/flow.py` (`adjacent_flow`, `measure_table_tails`, `plan_markup`) | Last-fragment measured height, paragraph split, keeps, hard breaks, grid bands | Per-fragment companions on continuation pages; rejected placement trace |
| Pipeline retry | `mdprint/pipeline/stages.py` (`flow_retry`) | Bounded tail retry; keeps verified proof | Feed per-fragment measurement; expose trial metrics |
| Gap analysis | `mdprint/gaps.py` (`analyze_pdf`, `empty_bands`) | Ranks empty bands by mm², classifies causes | Region compare/before-after metric helpers |
| Fix candidates | `mdprint/gaptrials.py` (`candidate_fixes`, `GapFix`) | Settings candidates, no-op filtering | Trial result/report model, measured apply outcome |
| Qt Gaps | `mdprint/qt_gui/flow_preview.py` (`_populate_gaps`, `_apply_gap_fix`) | Ranked list, buttons, details | Before/after banner, undo/compare, async trial |
| Budget | `mdprint/qt_gui/budget.py` (`trial_score`, `rank_trials`) | Sheets/type/gap/warnings ranking presets | Measured whitespace + awkward-break terms and proof-backed metrics |
| Trace | `flow.py`, `pipeline/stages.py`, stats/CLI JSON | `stats.block_layouts`, `flow_retry` | Rejected placements + predicted vs actual |
| Fixtures/tests | `tests/test_flow_continuation.py`, `test_flow_retry.py`, `test_gaps.py`, `test_gaptrials.py`, `test_budget.py` | Unit + optional Vivliostyle tests | Mandatory synthetic PDF tests + optional real build evidence |

## Slice 1 — Continuation fragment model + measured per-fragment companions

**Goal:** measure every rendered fragment of a multi-page wide table and use
that measured capacity for companion prose, not only the final fragment.

Work:
1. Add `flow.measure_table_fragments(hits) -> dict[int, list[dict]]` (one entry
   per rendered page: `page`, `rows`, `top`, `bottom`, `height`,
   `last_row_page`, `first_row_page`), keeping `measure_table_tails()` as a
   compatibility wrapper returning the last fragment per table.
2. Extend `plan_markup` / `adjacent_flow` with an optional per-table fragment
   capacity list (`job._flow_measured_fragments`) and emit eligible companion
   prose symbolically as per-fragment bands when the engine can place them.
   Investigate/implement the safe Vivliostyle mechanism first (preferred:
   repeated table fragments segmented by measured row/page anchors; fallback:
   split continuation table source into repeated-header continuation blocks so
   each block forms a grid band with its own companion). Never duplicate rows or
   prose; record chosen strategy in trace.
3. Enforce eligibility: only subsequent prose; no crossing `mdp-break`, chapter
   dividers, `<hr>`, keeps; keep heading with lead; split only plain
   paragraphs with all words preserved; consume from `children` only when the
   placed fragment is on a real continuation/table page; cap total companion
   columns to free tracks.
4. Extend stats (`stats["flow_continuation"]` or existing `flow_retry`) with
   per-table `fragments`, `companions`, `deferred`, and `rejected` reasons
   (hard break, heading keep, insufficient height, non-plain block, explicit
   keep, no room).
5. Tests: synthetic `measure_table_fragments` cases; companion planning for 2+
   pages; hard-break/keep regressions; optional Vivliostyle build asserting
   prose beside each continuation fragment and every row/note exactly once in
   PDF extraction order.

Acceptance: new unit tests green; existing `test_flow_continuation`/`test_flow_retry`
still green; a real multi-page fixture shows free continuation columns used
without content loss or reading-order inversion.

## Slice 2 — Mixed-width bands and rejected placements

**Goal:** close MISSING 1.7/1.12 for 2-/3-column bands inside 4-column pages and
make the layout decision explainable.

Work:
1. Verify/complete band planning for 2- and 3-column tables, code, figures and
   side text in 4-column pages; ensure a wide block followed by normal prose
   resumes flow with no forced blank gap or reversed extraction order.
2. In `flow.plan_markup`, record rejected candidates and reasons for each
   sized block (`why not companion`, `why not wider span`, `why not float`,
   `span candidates considered`), plus predicted width/height and placement.
3. Expose accepted/rejected trace in `stats.block_layouts` and CLI `--json`
   without breaking existing keys; Qt Flow/Budget can show the reason summary.
4. Tests: mixed-width band fixture (2-col + prose, 3-col + side text, code
   fixed width, figure); extraction-order assertions; trace keys and reasons.

Acceptance: mixed-width fixture renders with every block once, sensible
reading order, no empty band where prose is eligible; trace explains at least
one rejected candidate per case.

## Slice 3 — Measured gap-fix trials (before/after)

**Goal:** every candidate gap fix can report measured evidence for the affected
region, not just "job rebuilt".

Work:
1. Add pure helpers in `mdprint/gaps.py`:
   - `region_area(findings, page, column, y0, y1)` or `overlap_area(...)`;
   - `compare_regions(before, after, *, page, column, near)` returning
     `{before_mm2, after_mm2, delta_mm2, delta_pct, page_delta, same_region}`;
   - `gap_summary(findings)` totals.
2. Add a trial-result model in `mdprint/gaptrials.py`:
   `GapTrial(fix, finding, before, after, sheets_before, sheets_after,
   verified, status, message)`; helper `evaluate_trial(...)` uses two proofs'
   gap snapshots and content/sheet stats. No renderer dependency in core.
3. Qt `FlowPreviewDock._apply_gap_fix` / `ProofWorkMixin` apply handler:
   keep a lightweight snapshot of the current finding/region; apply fix;
   rebuild proof; compute after-gaps for the affected page/column; show a
   before/after banner (`840 → 210 mm² · −75% · sheets 4 → 3 · verified`).
   Keep undo available (existing SettingsPanel undo) and leave the original
   job/PDF intact if the trial fails or is worse; offer "Keep original".
   If rebuild is synchronous, use existing proof worker/thread pattern; never
   freeze the UI.
4. CLI/JSON parity if a gap/trial command exists or add `mdprint gaps`/
   event JSON fields for the trial report; otherwise keep helper API tested
   and expose via Qt status + `stats`.
5. Tests: `test_gaps.py` region compare math; `test_gaptrials.py` evaluation;
   `test_flow_preview.py` simulated before/after (apply → banner → undo/keep);
   optional build fixture asserting measured area decreases or result is
   reported honestly.

Acceptance: choosing a candidate in Qt Gaps mode produces a measured
before/after line for the affected page/column and never leaves a worse
unrecoverable job; pure helpers tested.

## Slice 4 — Measured budget ranking metrics

**Goal:** include actual rendered whitespace and awkward breaks in candidate
layout scoring.

Work:
1. Extend proof/trial data with measured metrics from the reading PDF:
   - `gap_area_mm2` total/ratio of empty column area (using `gaps.analyze_pdf`);
   - `short_continuations` count;
   - `awkward_breaks` count (e.g. keep-gap at top of column, oversized-block
     band left at page bottom);
   - optional normalized per-page values; keep fields optional so old trial
     objects/tests still work.
2. Extend `qt_gui/budget.py`:
   - compute metrics in `compare()` when a reading PDF exists;
   - add `whitespace` and `breaks` penalty terms to `trial_score`, scaled
     relative to area / page count, with all `RANKING_PRESETS` gaining
     weights; keep old fields/API compatible and document formula in docstring;
   - display measured metrics in `Trial.__str__` and the comparison table.
3. Tests: `test_budget.py` score changes when gap area/short continuations
   differ; ranking presets can produce distinct winners; ties still break by
   sheets/columns/body; old trials without metrics score as before.

Acceptance: measured metrics feed ranking without regressing existing
preset tests; a constructed pair with equal sheets ranks the cleaner proof
higher under Balanced/Density while Readability can still prefer larger type
within budget.

## Slice 5 — Docs, parity, verification, rollout

Work:
1. Update `docs/ARCHITECTURE.md` (module map), `CHANGELOG.md`, this plan's
   status table, goal status/evidence, `ROADMAP.md`/`MISSING-FEATURES.md`
   entries (1.1/1.7/1.8/1.9/1.12 states).
2. Ensure `mdprint settings --docs` only if fields changed (likely none).
3. Run `ruff check mdprint tests`, `mdprint audit`, focused suites and full
   offscreen suite in four batches; startup probe + screenshot if Qt surfaces
   changed; optional Vivliostyle fixture tests with runtime.
4. Commit and push each coherent slice to `origin/main`; keep portable builds
   untouched.

## Verification commands

```bash
cd C:/Users/Administrator/Documents/mdprint-tui
env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests
env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit
env -u PYTHONPATH QT_QPA_PLATFORM=offscreen MDPRINT_NO_TEST_LOCK=1 \
  MDPRINT_TEST_TIMEOUT=180 ./.venv/Scripts/python.exe -m unittest \
  tests.test_flow_continuation tests.test_flow_retry tests.test_gaps \
  tests.test_gaptrials tests.test_budget tests.test_flow_preview -q
# optional real renderer proof:
MDPRINT_RUN_VIVLIOSTYLE_TESTS=1 ... tests.test_flow_continuation tests.test_flow_retry
```

## Risks and decisions

- **Engine placement risk (highest):** if Vivliostyle cannot place separate
  companion regions beside different fragments of one table without splitting
  the table, the fallback is measured continuation segments (split source rows
  into repeated-header continuation blocks with marker anchors). Decide in
  Slice 1 with a probe build; record the decision in this plan and trace.
- **Reading-order risk:** moving prose into companion cells can reorder PDF
  extraction. Every slice has an extraction-order test; stop and choose fewer
  companions over violating source order.
- **Performance:** measuring/rebuilding on every gap trial can be expensive;
  reuse compatible proof cache (`settled_render` / proof signatures), run in
  existing worker, keep last good proof.
- **API compatibility:** keep `measure_table_tails`, `GapFinding`, `GapFix`,
  `Budget`, `Trial` existing fields/signatures working; add optional fields
  with defaults.
- **Scope:** no portable rebuild; no new mockup-board features in this goal.

## Status tracker

| Slice | Status | Evidence |
| --- | --- | --- |
| 1 Continuation fragments + companions | pending | — |
| 2 Mixed-width bands + rejected trace | pending | — |
| 3 Measured gap-fix trials | pending | — |
| 4 Measured budget metrics | pending | — |
| 5 Docs + verification | pending | — |
