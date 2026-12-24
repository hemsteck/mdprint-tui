# New goal: roadmap delivery, M01 core upgrade and aggressive modularisation

This goal supersedes `docs/HERMES-GOAL-RESTRUCTURE-M04-M10-M11.md`. It is deliberately broad:
the repository is allowed to change everywhere, the module line-count ceiling from the
previous goal is lifted, and large-scale rewrites/splits are encouraged when they make
the product better. The only fixed points are user-facing compatibility, test coverage,
Qt optionality/PyInstaller readiness, credential safety and real verification.

Sources of truth:
- `ROADMAP.md` and `MISSING-FEATURES.md`: product features, acceptance checks and delivery slices.
- `docs/MODULARISATION-REPORT-2026-12-23.md`: M01–M12 improvements, new features and source restructures.
- `docs/ARCHITECTURE.md`: current boundaries; keep it current as modules move.

## Mission

Move mdprint-tui from modularisation groundwork to the next usable release:
ship the high-value remaining roadmap features, implement the important M01 core-model
and settings improvements, and aggressively refactor/split the code so those features
land in clean, typed, testable modules instead of growing the existing monoliths.

## Priority order

1. **M01 foundation** — typed settings access, job document APIs, validation results,
   schema versioning/migrations, JSON Schema, import/export, templates/variants and
   provenance timeline.
2. **M10/M11 workbench completion** — JobDocument/AppController, controllers, TaskService,
   unified PreviewPane, injected dialogs, notification/action registries, model/view
   delegates, transactional modules and stale-preview protection.
3. **Roadmap layout and content loop** — dense tables/continued-table gap filling,
   per-block sizing across element families, source inspection/preflight links, Markdown
   profile matrix, GitHub/Obsidian/math/diagram/assembly features.
4. **Build, print and release quality** — shared typesetting/cache/cancellation/progress,
   batch resume, portable bundle replay, redacted diagnostics, named preflight policies,
   sheet accounting, reprint/manual duplex, renderer packaging, accessibility and licensing.
5. **Cross-cutting modularisation** — split `pipeline.py`, `fields.py`, `mdpasses.py`,
   `impose.py`, `pdfops.py`, `cli*.py`, `window.py`, `settings.py`, `proof_work.py` and
   other oversized modules into facades and focused packages; keep import-layering guards
   green and public APIs stable.

## Definition of done

- Every roadmap/M01 slice has working code, focused tests and fixtures, updated docs and
  a CHANGELOG entry; CLI, HTTP and Qt paths agree where the roadmap requires parity.
- `ruff check mdprint tests` exits 0, `mdprint audit` exits 0, and the full offscreen
  `unittest discover` suite is green with the new tests.
- Portable one-folder and one-file builds are rebuilt from current source and smoke-tested
  from a copy outside the repo: GUI plus `auto`, `chromium`, `weasyprint` and `vivliostyle`
  renderers under a minimal PATH.
- Each coherent slice is committed and pushed to `origin/main`; final handoff lists the
  completed acceptance checks with concrete command output/evidence.

## Non-negotiables (fewer constraints, not none)

- Preserve existing user-facing behaviour, job/preset/recipe formats and CLI/renderer
  output unless a roadmap item explicitly changes it with tests and docs.
- Keep Qt optional (core/CLI/HTTP import without PySide6) and PyInstaller-ready.
- Never persist credentials, API keys or tokens; retain redaction for diagnostics.
- All files in the repo may be edited, moved or split. No artificial line-count ceiling:
  prefer small focused modules, but do not distort design to hit a number.
- Prefer real fixes over compatibility shims; keep compatibility facades only where
  external/CLI/preset consumers need them.
- Update `CHANGELOG.md`, relevant docs and `ROADMAP.md`/`MISSING-FEATURES.md` status as
  items land; do not claim a roadmap item done without its acceptance test.

## Subgoals

1. **Baseline and priority matrix.** Read this file, `ROADMAP.md`, `MISSING-FEATURES.md`
   and the modularisation report; record baseline lint/audit/tests; build a ranked
   roadmap + M01 backlog with acceptance checks, owning modules and test plan; refresh
   `docs/ARCHITECTURE.md`.
2. **M01 core model and settings registry.** Finish typed setting access/virtual-key
   handlers, `Job.clone/diff/merge/apply_patch`, structured validation results
   (`code/severity/key/hint/message`), central cross-field invariants, schema versioning
   and migration chain with change report/backup; keep job/preset JSON compatible and add
   round-trip/migration tests.
3. **M01 configuration features.** JSON Schema plus `mdprint schema --json`, settings
   import/export (TOML/YAML/INI), registry hash in cache/provenance, constraint packs,
   job templates/variants with merge/three-way diff, per-setting provenance timeline and
   `mdprint` metadata for shells/editors; tests and docs for each.
4. **Aggressive modularisation.** Split remaining monoliths (`pipeline.py`, `fields.py`,
   `mdpasses.py`, `impose.py`, `pdfops.py`, `cli*.py`, `window.py`, `settings.py`,
   `proof_work.py` and others) behind public facades and focused packages; add/maintain
   import-layering guards; keep all tests/CLI/Qt behaviour green; document new ownership.
5. **M10/M11 Qt workbench completion.** Implement `JobDocument`/`AppController` plus
   document/build/preview/style controllers, shared `TaskService` with cancellation and
   progress, unified `PreviewPane` navigation/PDF lifecycle, injected dialogs with
   offscreen workflow tests, notification centre, action registry, persistence,
   accessibility checks, model/view/delegate style tables, dependency-hash debounced
   previews with a stale-draft test, and a transactional/undoable module stack.
6. **Roadmap: dense layout and tables.** Deliver high-value layout items: continued-table
   gap filling across continuation pages, table panels/decimal alignment/continuation
   policy hardening, per-block sizing for nested/all element families, wider code and
   ASCII art, mixed widths on a page, adjustable budget ranking, automatic/measured gap
   fix trials, margin notes, baseline/column rhythm and layout explanation/fallback trace;
   add fixtures and CLI/Qt parity checks.
7. **Roadmap: source inspection, proofs and correctness.** Extend block/fragment source
   maps through note expansion and imposed faces, source-aware content preflight for code
   and additional renderers/CLI, proof-to-source and source-to-proof links, block-level
   alternatives, any-PDF comparison modes/export, page matching after insertions,
   actual-size/duplex proof tools, proof history/annotations and an accessibility
   validation profile with documented renderer results.
8. **Roadmap: CSS, diagnostics and typography.** Finish the full cascade inspector for
   paginated/external rules, CSS editing from proof (including ambiguous/structural
   selections), nested import and engine-specific selector diagnostics, a measured
   renderer capability matrix, AI preset rendered swatch previews, and verified
   typography variation/hyphenation behaviour across renderers.
9. **Roadmap: Markdown profiles and publication content.** Build and verify the
   CommonMark/GFM/GitHub/Obsidian support matrix with fixtures and per-feature policies,
   GitHub rich blocks/emoji/references, Obsidian transclusion/aliases/PDF embeds/static
   media, offline Mermaid bundling/resource policy, MathML parity, frontmatter schemas
   and linting, document assembly (recto starts, cover stock, TOC/bookmarks, glossary/
   index), repository/vault context and CLI/Qt equivalent output.
10. **Roadmap: speed, reliability, portability and release.** Share settled typesetting
    across reader/imposed/count/1:1 views, bound/explain/clear caches, add dependency-aware
    watch and optional rebuild-on-save, cancellation/progress for long comparisons and
    batches, batch review/resume and unsaved-job recovery, portable recipe/asset bundle
    replay with missing-asset/font reports, redacted shareable diagnostics, renderer
    packaging/discovery, keyboard/accessibility workflows and a licensing/component
    inventory; measure on fixed fixtures.
11. **Roadmap: imposition and print production.** Implement named preflight profiles with
    stable rules and warn/block policies shared by Qt/CLI/serve, image/colour diagnostics,
    device/feed capability map, calibration by stock/orientation/flip, selected-sheet
    reprint, guided manual duplex, sheet accounting and cost, data-driven labels/gang
    runs, folding/book assembly extensions and print-shop handoff; add fixtures and
    clearly separate simulated dispatch from physical-printer checks.
12. **Verification, packaging and delivery.** Run `ruff check mdprint tests`,
    `mdprint audit`, full offscreen unittest discovery, rebuild one-folder and one-file
    packages, copy outside the repo and smoke-test GUI plus auto/chromium/weasyprint/
    vivliostyle under minimal PATH; update README/ROADMAP/MISSING-FEATURES/CHANGELOG and
    architecture docs; commit and push each coherent slice to `origin/main` and report
    definition-of-done evidence.
