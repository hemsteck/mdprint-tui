# Roadmap + M01 priority backlog

Working backlog for `docs/HERMES-GOAL-ROADMAP-M01.md`. It turns `ROADMAP.md`,
`MISSING-FEATURES.md` and `docs/MODULARISATION-REPORT-2026-12-23.md` into a ranked,
testable queue. Update this file when an item lands or moves.

> **Goal update (2026-12-24):** the active work queue is now the combined seven-idea
> style system + compatible system rewrite/modularisation programme in
> `docs/HERMES-GOAL-STYLE-SYSTEM-8.md` and `docs/STYLE-SYSTEM-8-PLAN.md` (role layer →
> variable doctor → Inspector 2.0 → varsets → block patterns → live external CSS →
> specimen gallery, paired with `JobDocument`/controllers/`TaskService` rails and
> core/Qt/CLI modularisation sweeps). Parametric style axes were dropped by user
> request. This backlog remains as the M01/roadmap baseline reference.
>
> **Active top-level goal (2026-12-29):** codebase renewal —
> `docs/HERMES-GOAL-CODEBASE-RENEWAL.md` + `docs/CODEBASE-RENEWAL-PLAN.md`
> (full codebase audit, clutter/dead-code prune, all samples/tests/roadmaps/docs
> rewritten, +5 CLI features, zero functionality loss). P1-1 dense tables is
> queued behind it.
>
> **Queued next goal (2026-12-29, P1-1):** dense tables + continued-table gap filling —
> `docs/HERMES-GOAL-DENSE-TABLES-CONTINUATION.md` + `docs/DENSE-TABLES-CONTINUATION-PLAN.md`
> (continuation companions, mixed-width bands, measured gap-fix before/after, measured
> budget ranking, rejected-placement trace). It owns the P1-1 partial-gap items of the
> Vivliostyle production hardening goal below.
>
> **Second active goal (2026-12-24):** Vivliostyle production hardening —
> `docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md` + `docs/VIVLIOSTYLE-PRODUCTION-PLAN.md`
> (native PDF bookmarks/outline, real last-fragment measurement + bounded retry,
> gap-fix before/after measurement, and the partial-gap closures).
>
> **Third goal (2026-12-29, delivered):** modular UI, measured tables, Vivliostyle
> bottom panel, sheet identification, skill cleanup, MD reading order and CSS/StyleBot —
> `docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md` + `docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md`
> (slices 1–5 and 7–9 delivered; slice 6 verification complete: 1481 tests OK,
> ruff/audit clean).

## Baseline recorded 2026-12-24 (HEAD `78a4f45`, before this goal's slices)

| Check | Result |
| --- | --- |
| `env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests` | exit 0 — All checks passed |
| `env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit` | exit 0 — clean; 0 modules over 900 lines; 17/17 first style faces installed |
| `env -u PYTHONPATH QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -m unittest discover -s tests -t .` | **1,208 tests OK, 14 skipped**, 249.987 s |

Largest Python modules at baseline: `pipeline.py` 852, `mdpasses.py` 801, `impose.py` 770,
`cli_commands.py` 765, `fields.py` 759, `pdfops.py` 738, `qt_gui/settings.py` 729,
`qt_gui/window.py` 648, `ai_styles.py` 637, `spec.py` 625, `cli.py` 624, `dialects.py` 607,
`presets.py` 579, `mdrender.py` 551, `qt_gui/proof_work.py` 548, `warmbrowser.py` 547,
`qt_gui/recipes.py` 530, `preflight.py` 527, `qt_gui/file_tools.py` 518,
`github_import.py` 502, `check.py` 496. Total ~32,989 lines in `mdprint/` at baseline.

## Priority matrix

Ranking: **P0** unlocks other work or removes the highest regression risk; **P1** is the
next visible product improvement; **P2** is release hardening; **P3** is optional research.
Effort: S/M/L/XL. "Owner" names the likely modules; splitting is expected.

| Rank | Slice | Source | Current gap | Acceptance check | Owner / tests | Effort |
| --- | --- | --- | --- | --- | --- | --- |
| P0-1 | M01 typed settings + Job API — **done**: typed `Settings` accessor + structured setting validation, Job clone/diff/merge/patch, `ValidationIssue` findings, schema version + migration report/backup | M01 improvements 3–8 | Landed | Unit tests for clone/diff/merge/patch round trips, virtual keys, validation codes/severities, migration fixture with report; existing job/preset JSON unchanged | `settings_access.py`, `fields_access.py`, `spec.py`, `validation.py`, `job_ops.py`, `job_migrations.py`; `test_fields.py`, `test_settings.py`, `test_job_api.py`, `test_settings_access.py` | M |
| P0-2 | M01 schema + configuration features — **done**: `mdprint schema --json`, TOML/YAML/INI export/import, registry hash in cache/provenance, constraint packs, templates/variants with inheritance/merge/three-way diff, provenance timeline, registry metadata | M01 features 1, 5, 6, 9, 10 | Landed; remaining option is Qt/CLI template browsing | CLI snapshot proves `schema --json`; import/export round-trip loses no registry field; template/variant merge + three-way diff tests; hash changes when registry changes; docs/CLI help generated | `settings_schema.py`, `settings_io.py`, `job_templates.py`, `cli_schema.py`, `provenance.py`, `keys.py`; `test_settings_schema.py`, `test_job_templates.py` | M |
| P0-3 | Qt M10/M11 workbench completion | M10/M11 report + extra criterion 5 | `window.py` orchestration, `ProofWorkMixin`, no `JobDocument`/`AppController`, no shared `TaskService`, preview state split, `QTableWidget` editors, direct dialogs | Offscreen tests construct controllers with fake services/dialogs; `window.py` is composition only; stale preview draft cannot win; module apply/undo is transactional; existing style/Qt tests stay green | `qt_gui/window.py`, `proof_work.py`, `settings.py`, `preview.py`, `work.py`, `css_workbench.py`, new controllers/services | L |
| P0-4 | Aggressive modularisation wave 1 | Report §4.1/4.10 + extra criterion 4 | `pipeline.py`, `fields.py`, `mdpasses.py`, `impose.py`, `pdfops.py`, `cli*.py` remain monoliths | Each split has a public facade and focused modules; architecture/import guards stay green; existing tests and CLI snapshots pass unchanged | `pipeline/`, `fields/`, `mdpasses/`, `impose/`, `pdfops/`, `cli*`; `test_architecture_layers.py`, new structure tests | L |
| P1-1 | Dense tables + continued-table gap filling | MISSING 1.1/1.4/1.7/1.8/1.9 | Qt compares Compact/Prose Below but automatic placement across continuations, measured gap-fix trials, and ranking metrics are partial | Fixture with spanning table + following prose keeps every row/text, uses adjacent space on continuation pages, predictable extraction order; before/after gap measurement and CLI/Qt parity | `flow.py`, `block_layout.py`, `gaps.py`, `gaptrials.py`, `budget.py`, `qt_gui/flow_preview.py`, `qt_gui/budget.py`; dense/table fixtures | L |
| P1-2 | Per-block sizing across all elements | MISSING 1.5/1.6/1.10/1.11/1.12; ROADMAP §2 | Top-level blocks only; nested/element-family controls, margin sidenotes, baseline/rhythm verification and rejected-candidate trace incomplete | Combined packet exercises each element family with default + override; constrained table widens/wraps before below type floor; save/reopen/CLI reproduce equivalent placement | `block_layout.py`, `typography.py`, `cssbuild/`, `flow.py`, `qt_gui/sizing.py`, `qt_gui/block_editor.py`; new sizing fixtures | L |
| P1-3 | Source inspection + preflight + proof links | MISSING 2.1/2.2/2.3/2.5/2.6/2.7/2.8/2.9; ROADMAP §1 | Source map only mapped Vivliostyle table cells; code-line preflight, source-to-proof links, any-PDF comparison, page matching, annotations, accessibility profile incomplete | Click continued table row/embedded callout finds origin, fragments and sheet face; code line missing/clipped reported with file:line; any-PDF pair comparison/export; accessibility profile documented per renderer | `source_map.py`, `table_preflight.py`, `table_layout.py`, `typesetting.py`, `pdfdiff.py`, `pdfops.py`, `preflight.py`, `qt_gui/flow_preview.py`, `qt_gui/comparison.py`, `qt_gui/history.py`; source-map fixtures | L |
| P1-4 | CSS cascade + proof editing diagnostics | MISSING 3.1/3.4/3.5/3.8/3.9; ROADMAP §3 | Cascade inspector limited to Chromium draft; paginated/external rules, ambiguous selectors, nested imports/engine selector diagnostics and measured capability matrix incomplete | Inspector traces computed + winning declaration/source line for paginated/external styles; invalid edit keeps previous proof; nested import diagnostics; capability matrix has measured fixtures; AI preset swatches render | `qt_gui/css_inspection.py`, `qt_gui/cascade.py`, `qt_gui/css_workspace.py`, `cssbuild/`, `typography.py`, `qt_gui/ai_panel.py`, `qt_gui/ai_styles.py`; CSS fixtures | L |
| P1-5 | Markdown profile matrix + publication content | MISSING 4.1–4.8/4.10; ROADMAP §4 | Per-feature policies, complete matrix fixtures, Mermaid offline bundling, MathML parity, frontmatter/linting, recto/cover/glossary/index assembly, vault/repo context incomplete | Fixture + expected output per matrix row incl. nesting/malformed/conflicting syntax; same packet Qt/CLI equivalent; unresolved embeds report source lines; offline Mermaid and MathML covered | `dialects.py`, `mdrender.py`, `mdpasses.py`, `mdreport.py`, `mermaid.py`, `merge.py`, `pdfembed.py`, `stl.py`, `geomap.py`; new dialect fixtures | XL |
| P2-1 | Speed, cache, watch, recovery, portability | MISSING 5.2–5.9, 7.1–7.10; ROADMAP §4–§6 | Shared typesetting across views, canonical cache identity/budget UI, dependency-aware watch, cancellation/batch resume, crash recovery, bundle recipe replay and redacted diagnostics incomplete | Fixed-fixture measurements; changing image/font invalidates proof; imposition-only edit reuses compatible pages; interrupted batch/unsaved job recovers; clean-profile bundle replay; diagnostics redaction test | `cache.py`, `pipeline.py`, `watch*`, `desktop_state.py`, `bundle.py`, `qt_gui/file_tools.py`, `qt_gui/work.py`, `serve.py`; `test_cache.py`, `test_bundle.py`, `test_watch.py`, new recovery tests | L |
| P2-2 | Imposition + print production | MISSING 6.1–6.10; ROADMAP §5; M02 | Named preflight profiles, colour/image diagnostics, device/feed capabilities, calibration profiles, selected-sheet reprint, manual duplex, accounting/cost, labels/gang runs, folding/handoff partial or proposed | Stable preflight codes/policies shared Qt/CLI/serve; control sheet totals hand-checked for simplex/duplex/signatures/labels; reprint/manual-duplex fixtures preserve faces, blanks and marks; physical checks marked separately | `preflight.py`, `check.py`, `printout.py`, `impose.py`, `folds.py`, `marks.py`, `overlay.py`, `qt_gui/print_dialog.py`, `qt_gui/calibration.py`; new print fixtures | L |
| P2-3 | Release verification and packaging | extra criterion 12 | Need fresh portable builds + four-renderer smoke after every release slice | `ruff` + `audit` + full offscreen suite green; one-folder + one-file rebuilt; copy outside repo passes GUI and auto/chromium/weasyprint/vivliostyle smoke under minimal PATH | `packaging/`, `tests/test_packaging.py`, `test_portable_runtime.py`, `docs/PORTABLE-EXE.md`, `CHANGELOG.md` | M |

## M01 recommended sequence (first code slice)

1. **Job API + schema version (P0-1):**
   - Add `Job.clone()`, `diff()`, `merge(base=...)`, `apply_patch(patch)` in a new
     `mdprint/job_ops.py` (or a `spec` package once split) with immutable-copy semantics,
     recursive dataclass diff, list/map merge policy and conflict reporting.
   - Add `Job.validate_findings()` (structured `Finding`/validation result with
     `code`, `severity`, `key`, `hint`, `message`) while keeping `validate()` returning the
     same warning strings for callers.
   - Add `JOB_SCHEMA_VERSION` + migration registry (chain v1 → current) applied in
     `Job.from_dict` with a change report stored on the runtime object, plus backup hook
     for file-based opens; token migrations remain a sub-step.
   - Tests: `test_job_api.py` (clone/diff/merge/patch, round trip, unknown keys), structured
     validation codes/severities, migration fixture + report, no job/preset JSON drift.
2. **Registry/docs/schema (P0-2):** generate JSON Schema from `tokens.REGISTRY`, add
   `mdprint schema --json`, lazily optional TOML/YAML/INI import/export, registry hash in
   provenance/cache metadata, constraint packs, templates/variants and timeline; test CLI
   and lossless round trips.
3. **Modularisation wave 1 (P0-4):** start with `fields.py` → `fields/` package and
   `pipeline.py` → `pipeline/` package, keeping import facades and updating the architecture
   guard; then `mdpasses`, `impose`, `pdfops`, `cli`.

## Notes on existing features (do not rebuild)

Keep these verified existing pieces as-is unless a slice touches them: table panels, decimal
alignment, continuation captions/headers, budget ranking presets, ranked gap-fix buttons
without after-measurement, inline margin footnotes, baseline-grid switches, layout trace,
block-layout alternative proofs, scoped module CSS, setting provenance history, AI style
presets with three candidates/providers/history, PDF-page embeds, STL/GeoJSON static media,
chapter dividers/bibliography/section refs, rebuild bundle manifest/opening, preview cache
reuse, and proof history/printlog.
