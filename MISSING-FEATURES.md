# Missing features and open gaps

Known gaps and limits are tracked here; delivered work is recorded in
[ROADMAP.md](ROADMAP.md) and [CHANGELOG.md](CHANGELOG.md).

## Layout and tables

- Continuation-page companion prose across table page breaks, mixed-width
  bands, measured gap-fix trials and measured whitespace/awkward-break ranking
  (P1-1 dense tables continuation).
- Rejected-placement traces and planned-vs-rendered comparison in the layout
  inspector.
- Further table-column tuning cases beyond the current measured solver.

## Vivliostyle production hardening

- PDF bookmarks/outline polish, nested sizing, merged-cell handling, imposed-face
  jumps across spreads, code-line checks, true sidenote margins and baseline
  verification.

## Verification and platform limits

- Physical-printer verification (duplex registration, actual-size scaling,
  stock/fold checks, thin-rule visibility) is still a manual proof step.
- Optional renderer runtimes (Vivliostyle, WeasyPrint, Chromium) remain
  environment-dependent; missing runtimes are reported honestly rather than
  guessed.
- Portable `.exe` rebuilds are intentionally out of renewal scope until the
  user explicitly asks for them; existing `dist/` embeds older code.
- Test-suite consolidation and final measured acceptance report are in progress
  in the renewal programme (Slices 6–7).
