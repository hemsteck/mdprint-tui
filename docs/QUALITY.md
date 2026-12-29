# Quality, diagnostics and packaging

## Preflight and control checks

- `mdprint preflight PDF` inspects fonts, embedding, glyph coverage, image DPI
  and page geometry; hard defects exit 1. Profiles and thresholds live in
  `mdprint/preflight.py` and `preflight_pdf.py`; findings are `ProfileFinding`/
  `ProfileResult` and render into `Report`/text summaries.
- `mdprint check` builds a control sheet with a type-area overlay, runs the
  imposition check and writes a report; `mdprint lint` flags reader-facing
  structure findings; `mdprint diff` compares PDFs.
- `mdprint health [--job FILE] [--json] [--strict]` combines renderer, body-font,
  settings-store, audit, cache-budget and style checks in one report; `--job`
  loads and validates the job. `mdprint diagnostics` emits a redacted support
  report (no secrets/absolute home paths); `mdprint inventory` lists components,
  versions, licences and renderer availability.

## CSS doctor and audit

- `mdprint audit` measures the project itself: module line cap (600), silent
  `except` sites, big modules, unread settings and style/field consistency.
  It is clean at the 600-line cap; the scan runs one token pass per source.
- `mdprint css doctor` reports style/CSS findings with stable codes and safe
  dry-run fixes; see [STYLE-AND-CSS.md](STYLE-AND-CSS.md).

## Typing and tests

- Type-checking policy is documented in `docs/MYPY` history and enforced where
  configured; additions keep annotations and avoid new `# type: ignore`
  exceptions without reason.
- Tests run offscreen (`QT_QPA_PLATFORM=offscreen`) with the project venv;
  `MDPRINT_NO_TEST_LOCK=1` bypasses the test lock for parallel batches. The
  renewal programme consolidates 136 baseline modules into behaviour suites
  while mapping every baseline test and covering tidy/health/find/samples/docs.

## Accessibility

Qt controls carry accessible names/descriptions and keyboard focus; shortcut
disclosure and compact density are checked in the Qt accessible suite. Core
CLI output plain text + optional `--json` for machine reading; no color-only
status signalling (text uses `ok`/`warn`/`FAIL`).

## Packaging (portable)

`packaging/` defines the Windows portable build (`PyInstaller` spec, icon from
`packaging/mdprint.ico`, launcher targets `.venv\Scripts\pythonw.exe -m mdprint
gui` for desktop shortcuts). Never rebuild portable packages unless explicitly
requested; `D:/mdprint-vivliostyle` and `dist/` must be preserved. Startup
guard: never call `setVisible(True)`/`show()` on parentless widgets during
construction—this caused the historical startup-flash bug.

## Housekeeping

`mdprint cache` inspects/prunes runtime caches; `mdprint tidy` reviews/removes
known generated workspace artefacts (dry-run by default, protected-path and
symlink refusal, partial-locked-file reporting). `mdprint docs --check` verifies
the docs reading order, TOC anchors and Markdown budget.
For options, see [CODEBASE-RENEWAL-PLAN.md](CODEBASE-RENEWAL-PLAN.md).
