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

- 2026-12-24: New goal created; 20 roadmap questions prepared for Telegram; awaiting answers.
