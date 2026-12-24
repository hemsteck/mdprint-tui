# Vivliostyle production programme — ordered plan

Goal: `docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md`. Delivery rhythm is one big slice,
then review (user's choice 10A). Each slice is a coherent, tested, PDF-verified unit.

Implementation order (keeps diffs small and renderer tests green):

1. **Native PDF bookmarks/outline + tagging** — replace the Python outline rebuild in
   `pdfops/heads.py` / `pipeline/stages.py` with Vivliostyle's CSS bookmarks
   (`bookmark-level`/`bookmark-label`/`bookmark-state`, v2.47+) emitted from headings,
   verified against the imposed logical PDF. Acceptance: every `h1..h6` becomes a
   PDF bookmark entry with correct page target and level; tags retained; the outline
   matcher in `pdfops/heads.py` still passes; `tests/test_*heads*` and a Vivliostyle
   fixture with N headings → N outline entries.
2. **Real last-fragment measurement + bounded proof retry** — measure the true last
   table fragment from mapped rendered rows (`vivliostyle.inspect_content`/table row
   markers) and run a capped retry that keeps the denser verified result. Acceptance:
   a continuation fixture keeps every row and companion prose once, with a documented
   retry bound and no unbounded loop.
3. **Gap-fix before/after measurement** — after a `gaptrials` rebuild, measure the
   region on the new proof and report the saved mm². Acceptance: a gap finding is
   fixed and the before/after area reported.
4. **Companion prose across continuation pages** (1.1) — extend `flow.adjacent_flow`
   free-column prose across continued wide-table pages.
5. **Automatic placement baseline** — compare Compact vs Prose-Below proofs and adopt
   the better observed result automatically.
6. **Nested per-block sizing** (1.5) — apply span/size/overflow controls to nested
   elements, preserving identity.
7. **Merged table cells** — extend the panel splitter to `rowspan`/`colspan`.
8. **Mapped imposed faces** (2.1) — cell → imposed-page source jump.
9. **Code-line / whole-table loss and glyph-clipping checks** (2.2).
10. **True page-margin sidenotes** (1.10) — page-margin hanging with overlap/duplex
    measurement.
11. **Whitespace/awkward-break ranking metrics** (1.8) + **measured baseline across
    adjacent columns** (1.11).
12. **Rejected-placement candidates + planned-vs-rendered comparison** (1.12).

## First slice — bookmarks/outline

- **Goal**: emit Vivliostyle-native CSS bookmarks from headings so the produced PDF
  carries a correct outline without the Python rebuild.
- **Acceptance proof**: build a multi-heading fixture with `renderer="vivliostyle"`,
  open the PDF, assert one outline entry per `h1..h6` with correct page and level;
  the `pdfops/heads` outline round-trip still works; a `bookmark-state` entry is
  honoured.
- **Tests**: `tests/test_outline.py` (unit) + extend `tests/test_flow_continuation.py`
  or a new `tests/test_vivliostyle_outline.py` (renderer-gated, `MDPRINT_RUN_VIVLIOSTYLE_TESTS=1`).
- **Guardrails**: default-off unless it preserves existing metadata/order; no new
  CSS beyond the base stylesheet; core Qt-free.
- **Files**: `mdprint/cssbuild/rules.py` or `mdprint/render.py` (emit bookmarks),
  `mdprint/pdfops/heads.py` (consume/adopt), `mdprint/pipeline/stages.py`.

## Index / links

- `docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md` — goal, gaps, constraints, verification.
- `ROADMAP.md` — active-goal line and Phase 4 items.
- `MISSING-FEATURES.md` — rows 1.1, 1.5, 1.8, 1.10, 1.11, 1.12, 2.1, 2.2; new row for
  bookmarks/CMYK under renderer packaging.
- `docs/ANALYSIS-ROADMAP-2026-12-17.md` — Phase 4 production hardening.
- `docs/PRIORITY-BACKLOG.md`, `docs/ARCHITECTURE.md`, `CHANGELOG.md` — status/ownership.

## Verification command (Vivliostyle-gated slices)

```bash
cd /c/Users/Administrator/Documents/mdprint-tui
env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests
env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit
env -u PYTHONPATH QT_QPA_PLATFORM=offscreen MDPRINT_RUN_VIVLIOSTYLE_TESTS=1 \
    MDPRINT_VIVLIOSTYLE_BUNDLE=D:/mdprint-vivliostyle \
    ./.venv/Scripts/python.exe -m unittest tests.test_vivliostyle_outline tests.test_outline
```
