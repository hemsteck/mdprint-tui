# Goal: mdprint style-system programme (8 ideas, suggested order)

This goal supersedes the previous roadmap/M01 goal for the active work queue.
Existing M01/roadmap work stays in the tree and remains valid; new work follows
`docs/STYLE-SYSTEM-8-PLAN.md` and the eight ideas below.

## Mission

Turn mdprint's styling surface into a daily-use system by delivering the eight
style-system ideas in the suggested order, each as a complete slice with core logic,
Qt/CLI exposure where relevant, proof-based tests, docs and CHANGELOG:

1. **Role layer** — semantic groups and roles over the 138 variable-owning tokens;
   grouped `:root` emission; read-only role view in Effective variables first.
2. **Variable doctor** — Qt-free `css_doctor` with stable rule codes and dry-run
   serialisable fixes; CLI JSON and a read-only Diagnostics tab first.
3. **Inspector 2.0** — proof selection opens an Inspector dock with Element,
   Tokens and Rules cards; `data-mdp-role` selectors survive edits; read-only text
   and table cells first.
4. **Variable groups with per-group presets (varsets)** — five variable groups that
   save/apply only their own keys through the CSS preset kind, with change preview
   and one-step undo.
5. **Block-pattern library** — data-driven pattern catalogue with typed options,
   ordered stack, preview cards and PDF proof tests; first three patterns.
6. **Live external CSS + source-mapped diagnostics** — watch `css.extra_css_file`,
   debounce reload, show source line/column in diagnostics, open file and optional
   draft refresh.
7. **Specimen gallery** — canonical specimen fixture plus group mini cards rendered
   live and cached; active style + Tables/Code cards first.
8. **Parametric style axes** — register, density and accent axes derived from each
   style's own variables at lower priority than explicit job settings; density and
   accent preview first.

## Suggested order

1 Role layer → 7 Variable doctor → 2 Inspector 2.0 → 3 Varsets → 4 Block
patterns → 5 Live external CSS → 6 Specimen gallery → 8 Parametric style axes.
(Subgoal numbers follow implementation order; idea numbers from the brief are kept
in each subgoal.)

## Outcome

All eight ideas are working, documented and tested; the style workbench speaks one
vocabulary (roles/groups), offers grouped varsets and patterns, a diagnostics doctor
with safe fixes, a live external stylesheet loop, an honest specimen gallery and
low-risk style axes. No existing user-facing behaviour, job/preset/recipe formats,
CLI or renderer output is broken without tests/docs explicitly covering the change.

## Verification

From the mdprint-tui repo: `ruff check mdprint tests`, `mdprint audit`, and the full
offscreen `unittest discover` suite all green; rebuild the one-folder and one-file
portable packages and smoke-test the GUI plus `auto`, `chromium`, `weasyprint` and
`vivliostyle` builds from a copy outside the repo under minimal PATH; update
`ROADMAP.md`, `MISSING-FEATURES.md`, `docs/QT-STYLE-CSS.md`, `docs/SETTINGS.md`,
`docs/ARCHITECTURE.md`, `CHANGELOG.md` and the plan with concrete command evidence.

## Constraints and boundaries

- Follow `docs/STYLE-SYSTEM-8-PLAN.md`; keep core (`mdprint/*.py` outside
  `mdprint/qt_gui/`) Qt-free and importable without PySide6; Qt wiring goes through
  `StyleDockMixin` / `ProofWorkMixin` so `window.py` stays under the audit ceiling.
- One token registry owns options and metadata; grow `docs/SETTINGS.md` via
  `mdprint settings --docs` and update the token-count test when the surface grows.
- Read defaults with `provenance.is_default`, write with `fields.set_value`, push
  history before `job_changed`, restore via `EditorSession.restore_requested`.
- Pattern and axis CSS obey `docs/QT-STYLE-CSS.md` / `CONTRACT.md` (no `@page`, no
  `@import`, no remote fonts, tunables as `--mdp-*`); update contract docs per slice.
- Proof is truth: tests inspect printed PDFs (pages, edges, text), not CSS strings.
- Preserve job/preset/recipe formats, CLI/Qt behaviour and renderer output unless an
  idea explicitly changes it with tests/docs; never persist credentials; commit and
  push each coherent slice to `origin/main`.
- Stop and ask only if blocked by an unavailable external dependency/credential, a
  physical-printer-only check that cannot be simulated, or a product decision
  needing approval.
