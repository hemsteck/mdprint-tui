# Goal: mdprint style-system programme (8 ideas) with system rewrite and modularisation

This goal merges the eight style-system ideas with the still-relevant parts of the
system rewrite (`docs/HERMES-GOAL-RESTRUCTURE-M04-M10-M11.md`) and the M01/roadmap
modularisation work (`docs/HERMES-GOAL-ROADMAP-M01.md`), wherever they serve the same
code paths. It supersedes the style-only goal for the active work queue.

## Mission

Turn mdprint's styling surface into a daily-use system by delivering the eight
style-system ideas in the suggested order, while landing the compatible system
rewrite and modularisation at the same time:

1. **Role layer** — semantic groups and roles over the 138 variable-owning tokens;
   grouped `:root` emission; read-only Role view first; metadata moves behind a
   `mdprint/style_registry/` package with `tokens.py`/`fields.py` facades.
2. **Variable doctor** — Qt-free `mdprint/css_doctor.py` (rules/fixes split into
   `mdprint/cssdoctor/`) with stable codes and dry-run serialisable fixes; CLI style
   commands in `cli_style.py`; read-only Qt Diagnostics tab first.
3. **Inspector 2.0** — proof selection opens an Inspector dock with Element, Tokens
   and Rules cards; `data-mdp-role` selectors survive edits; pure selector/cascade
   helpers move out of `qt_gui/css_inspection.py` into a core module; edits routed
   through the new controllers/JobDocument.
4. **Variable groups with per-group presets (varsets)** — five variable groups that
   save/apply only their own keys through the CSS preset kind, with change preview
   and one-step undo; presets split into `presets/` package behind the existing
   facade.
5. **Block-pattern library** — data-driven pattern catalogue with typed options,
   ordered stack, preview cards and PDF proof tests; first three patterns; shared
   stack-editor control extracted from `modules_panel.py`; job schema v3 migration
   for pattern ids/options.
6. **Live external CSS + source-mapped diagnostics** — watch `css.extra_css_file`,
   debounce reload, show source line/column in diagnostics, open file and optional
   draft refresh; core source-map module; watcher/preview driven by TaskService and
   PreviewController; inline editor split out of `css_components.py`.
7. **Specimen gallery** — canonical specimen fixture plus group mini cards rendered
   live and cached; core specimen definitions; gallery rendering via PreviewController
   / TaskService with stale-render cancellation; new `specimen_gallery.py`.
8. **Parametric style axes** — register, density and accent axes derived from each
   style's own variables at lower priority than explicit job settings; `cssbuild/axes.py`
   and a dedicated Qt `style_axes.py`; cache keys include axes.

System rewrite and modularisation are not a separate big-bang after the features:
they are paired with every slice and completed in two focused sweeps (core pipeline
monoliths and Qt shell/CLI monoliths) behind facades with import-layering guards.

## Suggested order

1 Role layer → 7 Variable doctor → 2 Inspector 2.0 → 3 Varsets → 4 Block patterns
→ 5 Live external CSS → 6 Specimen gallery → 8 Parametric style axes. Foundation
rails (`JobDocument`, controllers, `TaskService`, notification centre, action
registry) and modularisation happen alongside these slices; the core-pipeline and
Qt/CLI split sweeps follow or run in parallel once their facades are covered by tests.

## Outcome

All eight ideas are working, documented and tested; the style workbench speaks one
vocabulary (roles/groups), offers grouped varsets and patterns, a diagnostics doctor
with safe fixes, a live external stylesheet loop, an honest specimen gallery and
low-risk style axes. In the same slices: `JobDocument`/`AppController` plus style,
preview and task controllers own the new state, new modules stay small and Qt-free
where they belong, `window.py` shrinks toward < 500 lines, legacy monoliths
(`pipeline.py`, `mdpasses.py`, `impose.py`, `pdfops.py`, `fields.py`, `presets.py`,
`cli*.py`, `window.py`, `settings.py`, `proof_work.py` and other oversized modules)
are split behind stable facades, and import-layering guards + ARCHITECTURE ownership
tables stay current. No existing user-facing behaviour, job/preset/recipe formats,
CLI or renderer output is broken without tests/docs explicitly covering the change.

## Verification

From the mdprint-tui repo: `ruff check mdprint tests`, `mdprint audit`, and the full
offscreen `unittest discover` suite all green; rebuild the one-folder and one-file
portable packages and smoke-test the GUI plus `auto`, `chromium`, `weasyprint` and
`vivliostyle` builds from a copy outside the repo under minimal PATH; update
`ROADMAP.md`, `MISSING-FEATURES.md`, `docs/QT-STYLE-CSS.md`, `docs/SETTINGS.md`,
`docs/ARCHITECTURE.md`, `CHANGELOG.md` and the plan with concrete command evidence.
Architecture verification includes import-layering tests, no PySide6 in core modules,
`mdprint audit` clean and module-size targets documented in the plan.

## Constraints and boundaries

- Follow `docs/STYLE-SYSTEM-8-PLAN.md`; keep core (`mdprint/*.py` outside
  `mdprint/qt_gui/`) Qt-free and importable without PySide6; Qt wiring goes through
  controllers/services and `StyleDockMixin` / `ProofWorkMixin` facades so `window.py`
  stays under the audit ceiling and shrinks toward 500 lines. New modules aim under
  600 lines; no artificial ceiling distortion, but do not grow monoliths.
- One token registry owns options and metadata; grow `docs/SETTINGS.md` via
  `mdprint settings --docs`, update token-count and JSON Schema tests when the
  surface grows, and migrate job schema versions with backups/change reports.
- Read defaults with `provenance.is_default`, write with `fields.set_value`, push
  history through `JobDocument` before `job_changed`, restore via
  `EditorSession.restore_requested`; new panels/controllers use the shared
  TaskService with cancellation and notification centre, not ad hoc workers/strings.
- Pattern and axis CSS obey `docs/QT-STYLE-CSS.md` / `CONTRACT.md` (no `@page`, no
  `@import`, no remote fonts, tunables as `--mdp-*`); update contract docs per slice.
- Proof is truth: tests inspect printed PDFs (pages, edges, text), not CSS strings.
- Preserve job/preset/recipe formats, CLI/Qt/HTTP behaviour and renderer output unless
  an idea explicitly changes it with tests/docs; keep compatibility facades for moved
  public names; never persist credentials; commit and push each coherent slice to
  `origin/main`.
- Stop and ask only if blocked by an unavailable external dependency/credential, a
  physical-printer-only check that cannot be simulated, or a product decision
  needing approval.
