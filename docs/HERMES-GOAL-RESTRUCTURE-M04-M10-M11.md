# Hermes Agent Goal — Restructure M04, M11 and M10

**Source:** `docs/MODULARISATION-REPORT-2026-12-23.md` (M04 Style Engine & CSS Tokens, M11 Qt Style Editors/CSS Workbench & Modules, M10 Qt Workbench Shell & Previews).  
**Repository:** `C:/Users/Administrator/Documents/mdprint-tui`  
**Mode:** standing implementation goal; work in coherent verified slices, commit and push when green.

## Goal

Restructure and modularise mdprint-tui's styling and Qt workbench architecture so that **M04 (Style Engine & CSS Tokens)**, **M11 (Qt Style Editors, CSS Workbench & Modules)** and **M10 (Qt Workbench Shell & Previews)** have clear package boundaries, single-source metadata, typed contracts, testable seams and small modules, while preserving every existing user-facing behaviour, preset/job format, CLI command and portable build.

The primary targets are M04, M11 and M10. Supporting changes in the core settings/spec layer or pipeline are allowed only where needed to establish the token registry, explicit-versus-default provenance, diagnostics or UI state models; do not drift into unrelated M03/M05/M06 rewrites.

## Baseline constraints

- Current audit budget is **0 hard failures**; every module must stay below the 900-line ceiling and new modules should aim for **under 600 lines**.
- Do not regress the full suite: currently **1,158 tests pass, 14 skipped**; ruff is clean.
- Preserve existing job/preset/bundle formats and on-disk paths unless a tested migration is supplied. Keep re-export shims for moved public names for at least one release.
- Keep all setting reads/writes on the shared accessors (`fields.get_value`/`set_value` or the new registry equivalent) and keep virtual keys working.
- Keep Qt optional and PyInstaller-ready: no new mandatory runtime dependency; hidden imports/data must still be collected.
- English-only user-facing strings. Offscreen Qt tests use `QT_QPA_PLATFORM=offscreen`. Never write API keys to logs, presets, jobs or history.
- Preserve the portable package (`dist/mdprint-portable/`) and single-file build; smoke-test the GUI and builds after integration.
- Update `CHANGELOG.md`, relevant docs/architecture notes and tests with each completed slice.

## Workstream A — M04 Style Engine, CSS Tokens & Theme System

Files: `cssbuild.py` (674), `styles.py` (275), `css_keys.py` (154), `typography.py` (89), `setting_info.py` (107), `colour.py` (63), `styles/*.css`.

Required outcomes:

1. **One token/setting registry:** a registry owns key, label, kind, range, default, CSS variable(s), unit, ownership, documentation and validation. Field rows, CLI help, docs and JSON export derive from it; remove hand-duplicated token metadata between `css_keys.py` and `fields.py`.
2. **Typed token values and explicit-vs-default provenance:** represent lengths, colours, ratios and font stacks explicitly; track whether a gap/scale value came from a default, a preset, or an explicit user setting so spacing/scale knobs cannot silently no-op. Keep existing presets/JSON compatible.
3. **Split `cssbuild.py` into a package:** e.g. `mdprint/cssbuild/` (or sibling modules) by concern — geometry/layout variables, typography, rhythm/spacing, colour/ink, raw/module/user CSS, diagnostics. `cssbuild.py` or a façade keeps the existing public functions.
4. **Cascade correctness tests:** explicit coverage for base CSS → style CSS → generated overrides → typography rules → module CSS → CSS file → inline CSS; tests must cover every documented token category.
5. **CSS diagnostics:** validate user/module CSS for malformed declarations, unbalanced braces and unknown variables with structured findings reused by Qt and CLI.
6. **Token versioning/migrations:** version the vocabulary and add tested mapping for renamed/split variables.
7. **Cascade-layer experiment:** use `@layer` where supported with a safe fallback, or document why not; never change rendered output unintentionally.

## Workstream B — M11 Qt Style Editors, CSS Workbench & Modules

Files: `quick_style.py` (399), `css_workbench.py` (368), `css_workspace.py` (611), `css_editor.py` (128), `css_inspection.py` (295), `variables_panel.py` (146), `modules_panel.py` (230), `style_modules.py` (143), `style_dock.py` (179), `cascade.py` (144), `sizing.py` (79), `block_editor.py` (178), `span_editor.py` (84), `budget.py` (199), `calibration.py` (112).

Required outcomes:

1. **Reusable CSS components:** decompose `CssWorkspace` into independently hostable components — effective-variable table, inline CSS editor, sizing, module CSS and assembled stylesheet — usable in both the bottom dock and dialog without duplicated logic.
2. **Shared `EditorSession`:** one session model for Quick style, CSS workbench and Modules holding snapshot, saved baseline, undo/redo commands, dirty state and transaction boundaries. Saved-value tooltips become deterministic and testable.
3. **One variable metadata path:** labels, values, source attribution and override status come from the same token registry/inspection service in `variables_panel`, `css_workbench`, `css_inspection` and `CssWorkspace`.
4. **Colour and unit parsing:** route all colour parsing/formatting through `colour.py` (hex, rgb(), hsl(), named) and use precise unit-aware parsing/validation with inline commit/rollback feedback.
5. **Model/view/delegates:** convert large table/list widgets to `QAbstractItemModel` + delegates where practical (colour swatch, slider, source badge, validation indicator); split quick-style controls into model/view/controller units.
6. **Preview scheduling:** debounce style edits by dependency hash and cancel superseded draft builds; prove with tests that stale drafts cannot overwrite newer ones.
7. **Transactional module stack:** enable/reorder/edit/remove/baseline reset are undoable transactions with explicit import/export and conflict handling.
8. **Saved-value semantics documented and tested:** capture on load/preset apply, mark dirty fields, reset per field/group; right-click revert and tooltip display remain intact.

## Workstream C — M10 Qt Workbench Shell & Previews

Files: `window.py` (648), `proof_work.py` (548), `file_tools.py` (518), `settings.py` (729), `preview.py` (405), `work.py` (273), `comparison.py` (381), `flow_preview.py` (416), `recipes.py` (530), `style_tools.py` (167), `github_import.py` (241), `history.py`, `print_dialog.py`, `preflight_panel.py`.

Required outcomes:

1. **`AppController`/`JobDocument`:** central document state (job, active source, undo stack, dirty/baseline state) with signals. Views subscribe; MainWindow remains a composition root, not the state owner.
2. **Split mixins into collaborators:** small controllers/services for DocumentList, Build, Preview and StyleDock workflows; no new business orchestration in `window.py` or `proof_work.py`.
3. **Model/view for large panels:** settings and preset/variable lists use models/delegates rather than per-row QWidget rebuilds; avoid blocking full UI refresh on every edit.
4. **One `TaskService`:** cancellation tokens, progress channels, bounded threading and error propagation shared by build, proof, density, budget, AI and import tasks (no ad hoc workers/signals per feature).
5. **Unified `PreviewPane`:** sheet, reader, proof pair and live preview share navigation/search/zoom state and PDF document lifecycle; remove duplicated viewer coordination.
6. **Injected dialogs/controllers:** replace modal `exec()` coupling in workflows with testable interfaces where practical; add offscreen tests for save/open/job/preset/export flows without real dialogs.
7. **Notification centre + action registry:** structured notifications (severity/source/actions) instead of status-string overloading; declarative actions/shortcuts/menus with enablement tests.
8. **Persistence/accessibility:** persist dock/splitter/workspace state with reset tests; add accessibility names/roles/focus order and a keyboard-only smoke test.
9. **Keep `window.py` < 500 lines** and no new module above 600 lines after the split.

## Delivery phases

**Phase 0 — Baseline guard:** record audit/ruff/test baselines; add import-layering/architecture tests if feasible; map current signal/ownership edges in M04/M10/M11.

**Phase 1 — M04 foundation:** token registry + typed values + explicit/default provenance + split `cssbuild` + cascade tests + CSS diagnostics. Keep all existing rendering outputs stable (golden/PDF tests green; update only intentional golden changes with justification).

**Phase 2 — M11 editors:** `EditorSession`, shared variable metadata, colour/unit validation, CSS component decomposition, delegates, preview debounce/cancel, transactional module stack, saved-value tests.

**Phase 3 — M10 shell:** `JobDocument`/`AppController`, split controllers, `TaskService`, `PreviewPane`, dialog injection, notification centre/actions, persistence/accessibility; keep `window.py` shrinking.

**Phase 4 — integration and hardening:** docs (`docs/ARCHITECTURE.md` or equivalent), CHANGELOG, portable PyInstaller rebuild, copied-folder smoke test (GUI dock + all renderers), final audit/ruff/full suite.

## Definition of done

- M04 token registry is the single metadata source for styles/fields/CLI/docs; `cssbuild` goals are split and cascade/explicit-default tests exist.
- M11 has `EditorSession`, reusable CSS editor components, unified variable metadata, validated colour/unit editing, debounced/cancelled previews, transactional module stack and delegated tables.
- M10 has `JobDocument`/`AppController`, small controllers, `TaskService`, unified preview, injected dialogs, notifications/actions, persistence and accessibility checks; `window.py` under 500 lines.
- `mdprint audit` exits 0 with no hard failures; `ruff check mdprint tests` clean; full suite passes with new tests.
- Portable folder and single-file exe rebuild; copied-outside-repo smoke test passes including GUI launch and `auto`/`chromium`/`weasyprint`/`vivliostyle` builds.
- Changes committed and pushed to `origin/main` with concise changelog entries.

## Verification commands

```bash
cd /c/Users/Administrator/Documents/mdprint-tui
env -u PYTHONPATH ./.venv/Scripts/python.exe -m ruff check mdprint tests
env -u PYTHONPATH ./.venv/Scripts/python.exe -m mdprint audit
env -u PYTHONPATH QT_QPA_PLATFORM=offscreen ./.venv/Scripts/python.exe -m unittest discover -s tests -t .
```

Portable rebuild/smoke (when integration reaches Phase 4):

```bash
env -u PYTHONPATH MDPRINT_ONEFILE=0 MDPRINT_VIVLIOSTYLE_BUNDLE="D:/mdprint-vivliostyle" \
  ./.venv/Scripts/python.exe -m PyInstaller --noconfirm --distpath dist --workpath F:/mdprint-build packaging/mdprint.spec
env -u PYTHONPATH MDPRINT_ONEFILE=1 ./.venv/Scripts/python.exe -m PyInstaller --noconfirm --distpath dist --workpath F:/mdprint-build packaging/mdprint.spec
```

Test the copied `dist/mdprint-portable/` from a scratch folder with GTK/Edge paths minimized, checking `doctor`, all four renderer builds, and the Qt styling workbench via `/computer-use`.

## Loop rules

Take the next concrete step toward the goal each turn. Prefer one coherent slice per commit with tests, docs and verification. If blocked or a user decision is required, state it clearly and stop; otherwise continue until the definition of done is met. Do not claim completion while any listed acceptance criterion is unverified.
