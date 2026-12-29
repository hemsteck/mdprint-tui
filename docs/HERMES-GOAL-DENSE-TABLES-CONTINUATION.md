# Goal — Dense tables + continued-table gap filling (P1-1)

**Status:** queued behind the codebase renewal goal (created 2026-12-29 from the
roadmap choice **1**; resumes after `HERMES-GOAL-CODEBASE-RENEWAL` completes)
(`docs/PRIORITY-BACKLOG.md` P1-1; `MISSING-FEATURES.md` 1.1, 1.7, 1.8, 1.9).
**Plan:** [`docs/DENSE-TABLES-CONTINUATION-PLAN.md`](DENSE-TABLES-CONTINUATION-PLAN.md).

**Scope note:** this P1-1 goal is the focused continuation of
`docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md` and owns its partial-gap items
3 (gap-fix before/after), 4 (companion prose across continuation pages),
11 (measured whitespace/awkward-break ranking metrics) and 12 (rejected
placements + planned-vs-rendered trace), plus MISSING 1.7 mixed-width bands.
Remaining production-hardening items (bookmarks, nested sizing, merged cells,
imposed-face jumps, code-line checks, true sidenote margins, baseline
verification) stay in that goal.

## Outcome

Make dense multi-column layouts actually use the paper around continued tables,
and make every gap-fix recommendation evidence-based instead of aspirational:

1. **Continuation companions** — fill spare columns beside **every** fragment of a
   wide table that continues across columns/pages, drawing only from subsequent
   eligible prose in source order and stopping at explicit breaks, chapter
   boundaries, keeps, and tables/code/figure blocks that must not be split.
2. **Mixed-width bands** — allow calibrated 2- and 3-column bands inside
   4-column pages for tables, code, figures, and side text with predictable
   reading order and no forced blank gaps.
3. **Measured gap-fix trials** — when a ranked gap fix is applied, rebuild (or
   reuse a compatible proof) and report the **before/after measured gap area**
   for the affected page/column, sheet count, and content verification; offer
   undo/compare instead of assuming a fix helped.
4. **Measured budget ranking** — add measured whitespace and awkward-break
   metrics from the rendered pages to candidate-layout ranking, with tests
   proving the ranking presets can pick different winners when those metrics
   matter.
5. **Traceable decisions** — expose accepted and rejected placements,
   predicted versus actual geometry, and why a companion was or was not placed
   in Qt Gaps/Flow proof and JSON stats.

The final result must preserve source order and content exactly once, keep
existing job/preset/recipe/CLI/renderer JSON formats unless a documented tested
migration is required, and keep Qt out of core modules.

## Why this is next

The UI/table work delivered measured column widths, refined spans, a Vivliostyle
flow panel, and ranked gap findings with one-click candidates. The remaining
P1-1 gaps are the last step between "suggests a fix" and "proves the proof got
better":

- `flow.adjacent_flow` fills spare tracks beside a wide table, but only the last
  measured fragment is driven by `measure_table_tails`; earlier continuation
  pages still leave free columns empty.
- `gaps.analyze_pdf` ranks empty bands and `gaptrials.candidate_fixes` names
  settings, but the Qt button applies and rebuilds without a measured
  before/after delta for the affected region.
- `qt_gui/budget.py::trial_score` uses sheets, type size, paragraph gap,
  warnings and content findings; it has no measured gap/awkward-break score.
- Mixed 2-/3-column bands in 4-column pages are only partially supported and
  have no rejected-candidate trace.

## Baseline already in place (do not rebuild)

- Measured wide-table last-fragment height (`flow.measure_table_tails`) and a
  bounded proof retry that keeps the verified result (`stats["flow_retry"]`,
  `tests/test_flow_retry.py`).
- Companion prose placement for the last fragment with measured paragraph
  splitting, heading+lead keeps, and hard-break guards
  (`tests/test_flow_continuation.py`).
- Ranked whitespace analysis (`mdprint/gaps.py`), candidate fix generation
  (`mdprint/gaptrials.py`), Flow preview **Gaps** mode and candidate buttons
  (`tests/test_gaps.py`, `tests/test_gaptrials.py`).
- Budget comparison ranking presets and candidate builds (`qt_gui/budget.py`).
- Table panels, decimal alignment, continuation headers/captions, inline
  footnotes, baseline-grid switches, layout trace, block-layout alternatives.

## Completion contract

- **Outcome:** all slices in the plan delivered in order, each with focused
  tests, docs updates, commit and push to `origin/main`.
- **Verification:** `ruff check mdprint tests`; `mdprint audit`; relevant suites
  (`test_flow_continuation`, `test_flow_retry`, `test_gaps`, `test_gaptrials`,
  `test_budget`, `test_flow_preview`, `test_qt_gui`) plus full offscreen suite
  in batches; PDF-level assertions from real builds; Qt Gaps preview
  before/after and undo; screenshot check; startup probe if UI changes.
- **Tests to add:**
  - multi-page/multi-column table fixture where prose appears beside each
    continuation fragment in source order exactly once;
  - hard break / chapter / keep boundaries still stop companions;
  - mixed-width band layout with no blank gap or reversed reading order;
  - measured gap-fix before/after report (area, page, column, sheets, undo);
  - budget ranking differing winners under measured whitespace metrics;
  - layout trace records rejected companions and predicted/actual metrics.
- **Constraints:** core modules stay Qt-free; modules stay under the 900-line
  audit ceiling via facades/cohesive modules; no credentials persisted; never
  call `setVisible(True)`/`show()` on parentless widgets during construction;
  never rebuild portable packages unless explicitly asked.
- **Stop when blocked:** a physical-printer-only check, unavailable renderer
  runtime (Vivliostyle/Chromium), or a genuine product decision needing user
  approval. Do not claim a slice when its PDF proof or full-suite evidence is
  missing.

## Acceptance examples

- A wide table spans 3 columns on pages 2–4 in a 4-column document. Prose after
  the table fills the free 4th column on each continuation page where eligible
  text exists, no paragraph is duplicated or skipped, and reading order in PDF
  extraction stays table row → companion prose → next body block on each page.
- Gap finding on page 3, column 4 (area 840 mm²) with *Stop balancing columns*
  applied: rebuilt proof reports the same region at ≤ 240 mm² (or explicitly
  reports unchanged/worse and leaves the original job intact/undoable).
- Two budget candidates with identical sheet count rank differently when one
  leaves 300 mm² more dead space and two short continuations; *Readability
  first* still prefers the larger type when it fits.
- A 4-column page containing a 2-column table band followed by normal prose has
  no forced blank gap and extraction order is table → prose.

## Out of scope for this goal

- Portable/one-file rebuilds (standing instruction: only on explicit request).
- New visual designer screens from the mockup board (separate future goal).
- Changing the new sheet overlay default, compact density, sidebar panels or
  StyleBot behaviour except where a slice needs a targeted fix.
