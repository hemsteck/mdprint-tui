# Goal: Follow the mdprint roadmap — next improvement round

This goal supersedes the completed GitHub-filter/workflow-polish round. It follows
`ROADMAP.md` and `MISSING-FEATURES.md`, prioritized by the user's answers to 20 questions
sent on Telegram.

## Mission

1. Collect answers to the 20 roadmap questions (sent to Telegram on 2026-12-24) and turn
   the chosen items into concrete, ordered subgoals.
2. Implement the highest-value selected roadmap slices, each as a coherent tested slice:
   code/UI/CLI as needed, docs/status updates, commit and push to `origin/main`.
3. Keep the established quality gates: core modules Qt-free, compatibility facades,
   preset/job/renderer compatibility, no credentials, full evidence-based verification.

## Telegram answers recorded (2026-12-24)

Second roadmap round — reply on Telegram (recorded in the next session round):

> `1A 2B 3C 4d 5c 6c 7d 8d 9d 10a`

Selected (new round):
- **1A** Wide-table/proof layout quality — big slice winner.
- **2B** Fill the avoidable space above wide tables and respect neighboring block
  breakpoints (measuring the real last fragment and bounded proof retry remain open).
- **3C** Cache hit/miss/age observability + clear action.
- **5C** Actual-size/duplex overlay + ruler calibration tools.
- **6C** More workspace-layout presets / panel toggles.
- **9D** Full syntax matrix + malformed-boundary fixtures.
- **10A** Delivery rhythm: one big slice, then review.

First round — 20-question reply:

> `1A 2A 3D 4D 5B 6D 7 skip 8D 9D 10C 11A 12A,C,D 13D 14D 15D 16D 17A 18B 19D 20B`

Selected:
- **1A** Print layout quality (wide tables/companions/block layout) — top priority.
- **2A** Wide tables: fill free columns/companions beside the last table fragment.
- **5B** Share one settled render across full reader proof, imposed preview, page count
  and 1:1 live view where inputs match.
- **11A** Preflight: add stock/marks/bleed/content rules to named profiles.
- **12A,C,D** Qt: narrow-window responsive layout, full keyboard focus-order walk + fixes,
  and more workspace layout features.
- **17A** Diagnostics: copyable redacted diagnostic report with preview of included content.
- **18B** GitHub import: download only selected previewed files.
- **20B** Delivery rhythm: two medium slices, with review between them.

Skipped: 3, 4, 6, 7, 8, 9, 10, 13, 14, 15, 16, 19.

Earlier Telegram check-in reply (also recorded):
> `1,3 and no newpage when combinined (give option(`

- GitHub preview/snippet before download (choice 1).
- Recent GitHub filters/jobs quick-switch (choice 3).
- Combined build option to let files flow without a page break (`combine_page_break`).

## Ordered subgoals

First round (mostly delivered as of the second round's start):

1. **GitHub import continuation** — preview/snippet before download, download only selected
   previewed files, recent GitHub filters/jobs quick-switch. ✅ Committed (`e8e9ed0`/`9b5675b`).
2. **Combined-file page-break option** — combined files can flow without a new page
   (`combine_page_break`); tests/CLI/docs. ✅ Committed (`9b5675b`).
3. **Print layout quality (1A/2A)** — measured wide-table continuation: use free columns
   and companion prose beside the last table fragment; verify with fixed fixtures.
   ✅ Companion-prose splitting committed (`8dfa5e0`); see the open second-round item below.
4. **Shared settled render (5B)** — reuse one settled render across reader proof, imposed
   preview, page count and 1:1 pane when inputs match; invalidation tests. ✅ Committed (`072e9a0`).
5. **Preflight profiles (11A)** — stock, marks, bleed and content rules in named profiles;
   shared CLI/Qt/HTTP policy. ✅ Committed (`c6ce836`).
6. **Qt accessibility/layout (12A,C,D)** — narrow-window layout, keyboard focus-order walk
   and fixes, extra workspace layout controls. ✅ Committed (`9a14d63` + workspace layouts).
7. **Redacted diagnostics report (17A)** — copyable report with preview and path/printer
   redaction. ✅ Committed (`1e513b7`).
8. **Delivery rhythm (20B)** — two medium slices with review between them; recorded.
9. **Final verification** — ruff, audit, clean full offscreen suite, portable one-folder and
   one-file rebuild, minimal-PATH GUI/renderer smoke tests, docs updated.

Second round — active:

10. **Big slice (1A/2B): wide-table space + neighbor breakpoints** — measure the real last
    fragment from mapped rendered rows, fill the avoidable gap above the first wide table,
    respect neighboring blocks' legal breakpoints (keep headings with their opening
    paragraphs, stop at chapter/explicit breaks), bounded proof retry. Verify with fixed
    fixtures (reading page count, rows retained, companion placement, reading order).
11. **Cache observability (3C)** — hit/miss/age panel/CLI with a clear action.
12. **Actual-size/duplex overlay + ruler calibration (5C)** — proof tools.
13. **Workspace-layout presets/panel toggles (6C)** — Qt.
14. **Syntax matrix + malformed fixtures (9D)** — Markdown/renderer matrix.
15. **Delivery rhythm (10A)** — one big slice, then review.

## Candidate roadmap themes (questions map to these)

- **Print/PDF pipeline**: continued wide tables, block layout controls, table companion
  flow, selected-sheet reprint, manual duplex, sheet accounting/cost.
- **Proof and comparison**: annotations at block level, any-PDF comparison, page matching,
  actual-size/duplex overlay, proof history/recovery, accessibility validation.
- **Performance and reliability**: cancellation/progress, batch review and resume, cache
  observability/clear, dependency watch/Qt rebuild-on-save, crash recovery.
- **Portable jobs and distribution**: bundle manifest/recipe references, bundle opening
  and review, printer/preset portability, clean-profile replay, diagnostics packaging.
- **Markdown and publication**: MathML fidelity, offline Mermaid, transclusions, rich
  media (STL/GeoJSON/PDF embeds), complete syntax matrix, manuscript import adapters.
- **Qt workflow/accessibility**: workspace layouts (done), narrow-window layout, contrast
  modes, focus order, shortcut discovery, proof tools.
- **Import/workflow polish**: GitHub previews/snippets, batch actions, recent-job/filter
  switching, faster search/import ergonomics.

## Constraints

- Follow `ROADMAP.md`/`MISSING-FEATURES.md` and the user's answers; do not silently replace
  existing features or formats.
- Core `mdprint/*.py` outside `qt_gui/` stays Qt-free and importable without PySide6.
- Never persist credentials; Telegram `/mute` suppresses updates, but terse relevant
  questions are still allowed; normal check-ins only ask concise questions.

## Verification

Run from `mdprint-tui`: `ruff check mdprint tests`, `mdprint audit`, full offscreen unittest
suite; rebuild one-folder and one-file packages; smoke GUI + auto/chromium/weasyprint/
vivliostyle under minimal `PATH`; update README/ROADMAP/MISSING-FEATURES/CHANGELOG/
ARCHITECTURE/docs and show concrete command output.

## Status

- 2026-12-24: New goal created; 20 roadmap questions sent to Telegram; answers recorded and
  mapped to ordered subgoals above. Local commit `9b5675b` implements the first two
  subgoals (GitHub preview/select/recent filters, combine page-break option) and is pending
  review/push.
- 2026-12-24: First-round subgoals 3–8 delivered in commits `8dfa5e0`→`a0f5ed5`
  (wide-table companion prose, settled render, preflight profiles, Qt accessibility/layout,
  diagnostics dialog). Second roadmap round recorded above; big-slice work (10) started:
  hard-break interrupt in `adjacent_flow` (`_hard_break`: pagebreak fence, chapter divider,
  `<hr>`) with unit + Vivliostyle tests; docs updated. Cache observability (11), overlay (12),
  workspace presets (13) and syntax matrix (14) remain as the next slices.
