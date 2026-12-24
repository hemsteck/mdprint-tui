# Goal: Vivliostyle production hardening and feature completion

This goal implements the Vivliostyle capabilities that mdprint does not (or only
partially) use, prioritised from code review, `MISSING-FEATURES.md`, `ROADMAP.md`
and the phase-4 doc (`docs/ANALYSIS-ROADMAP-2026-12-17.md`), plus the online
Vivliostyle Supported CSS Features reference. Each slice is a coherent, tested,
evidence-verified slice; the delivery rhythm is one big slice, then review.

## Why

Vivliostyle is mdprint's measured-layout renderer. Several capabilities Vivliostyle
supports out of the box are either unimplemented in the mdprint pipeline or reachable
only by workarounds, leaving value on the table and, in a few cases, silently wrong
output. Completing them removes custom Python re-implementations and closes verifiable
gaps.

## Not implemented (Vivliostyle) — target

1. **PDF outline/bookmarks + tagging** — Vivliostyle emits tagged headings but no
   bookmark outline. Prefer Vivliostyle's native CSS bookmarks (`bookmark-level`,
   `bookmark-label`, `bookmark-state`, v2.47) so `pdfops/heads.py` no longer rebuilds
   the outline in Python; or add outline/tagging to the Vue render pass. Phase-4 item.
2. **Reading the real last table fragment** from mapped rendered rows + a bounded proof
   retry — the planner estimates heights up front and never re-renders. Use
   `vivliostyle.inspect_content` / mapped rows to measure, then a capped retry that
   keeps the denser verified result.
3. **Automatic before/after area measurement after gap-fix rebuilds** — Gaps analysis
   measures empty bands now, but not the post-fix result. Measure the region on the
   rebuilt proof and report the saved area.

## Partially implemented — close the gaps

4. **Companion prose across continuation pages** (1.1) — currently one page only;
   extend free-column prose placement over continued pages.
5. **Automatic placement baseline** — Compact vs Prose-Below is today manually
   comparable; pick the better observed result automatically.
6. **Nested per-block sizing** (1.5) — only top-level blocks today; extend to nested.
7. **Merged table cells** (`rowspan`/`colspan`) — the panel splitter does not handle
   them.
8. **Mapped imposed faces** (2.1) — cell → imposed-page jump exists only for the
   reading proof.
9. **Code-line / whole-table loss and glyph-clipping checks** (2.2) — only table cells
   and text extents are checked today.
10. **True page-margin hanging for margin sidenotes** (1.10) — currently a negative
    margin float, no overlap/duplex measurement.
11. **Measured whitespace/awkward-break metrics for ranking** (1.8) + **measured
    baseline across adjacent columns** (1.11).
12. **Rejected-placement candidates + planned-vs-rendered comparison** in the layout
    trace (1.12).

## Renderer-dependent (valid only under Vivliostyle)

`wide_table_flow`, `table_page_floats`, `block_layouts` — already effective only with
the Vivliostyle renderer; WeasyPrint/Chromium do not receive them. No change; document
consistently.

## Constraints

- Follow `ROADMAP.md` / `MISSING-FEATURES.md` and the user's answers; do not silently
  replace existing features or formats.
- Core `mdprint/*.py` outside `qt_gui/` stays Qt-free and importable without PySide6.
- Never persist credentials; keep quality gates: `ruff check mdprint tests`,
  `mdprint audit`, full offscreen unittest suite, Vivliostyle fixture tests
  (`MDPRINT_RUN_VIVLIOSTYLE_TESTS=1` with the local bundle) where a renderer is taken.
- Prefer native Vivliostyle CSS/engine features over re-implementing them in Python
  (bookmarks, footnotes, cross-references, running elements, CMYK) where the engine
  supports them and mdprint's existing behaviour is preserved.

## Verification

Run from `mdprint-tui`: `ruff check mdprint tests`, `mdprint audit`, full offscreen
suite; run the Vivliostyle-gated fixtures with
`MDPRINT_RUN_VIVLIOSTYLE_TESTS=1 MDPRINT_VIVLIOSTYLE_BUNDLE=D:/mdprint-vivliostyle`.
For each slice: read the printed PDF (page count, text, outline, x-extents, mapped
rows), never the intent. Confirm outline entries / bookmarked headings, retained rows
and prose, predictable reading order, and fixed fixtures. Update
`ROADMAP.md`/`MISSING-FEATURES.md`/`docs/ANALYSIS-ROADMAP-2026-12-17.md`/`CHANGELOG.md`
and commit and push `master:main`.

## Delivery rhythm

One big slice, then review (user's choice 10A). Suggested slice order (each a
verifiable unit): bookmarks/outline → last-fragment measurement + bounded retry →
gap-fix before/after measurement → then the partial-gap closures in the order that
keeps the diff small and the renderer tests green.

## Status

- 2026-12-24: Goal created. Baseline review complete; the 13 listed gaps are the plan.
  No slice implemented yet. Associated plan: `docs/VIVLIOSTYLE-PRODUCTION-PLAN.md`.
