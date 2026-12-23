# Modularisation and Extension Roadmap for mdprint-tui

**Date:** 2026-12-23  
**Scope:** all 115 Python modules in `mdprint/` (31,540 lines), Qt workbench, CLI/HTTP, styles, tests and portable packaging.  
**Method:** source/line-count review plus web and GitHub research (links in section 6).

## 1. Executive summary

mdprint-tui is a capable local-first publishing app: one settings/spec system serves Qt, CLI and HTTP; Markdown becomes HTML, PDF and imposed sheets via Chromium, Vivliostyle or WeasyPrint; 1,158 tests cover rendering, preflight, presets, AI styles and portable builds. The main risk is **concentration of responsibility**: several modules approach the 900-line ceiling, the Qt shell mixes orchestration with presentation, and policies (defaults vs overrides, renderer differences, cache identity, diagnostic wording) are spread out.

The recommendation is a staged **modular monolith**: keep one fast app and portable distribution, but give each capability a package, public API, typed contract and ownership rule. Twelve modules receive ten improvements and ten features each; section 4 explains cross-cutting restructures and why they lower regressions and unlock features.

## 2. Current architecture snapshot

| Cluster | Key modules (lines) | Pressure points |
|---|---|---|
| Core & settings | spec.py (617), fields.py (779), fields_access.py (164), preset_scope.py (129) | String keys, implicit defaults, mixed UI/model metadata |
| Geometry & imposition | geometry.py (390), impose.py (770), folds.py (379), marks.py (161) | Large planner, manual invariants, rendering coupled to plans |
| Markdown | mdrender.py (551), mdpasses.py (801), dialects.py (607), merge.py (221) | Regex-heavy passes, implicit ordering |
| Style & CSS | cssbuild.py (674), styles.py (275), css_keys.py (154), typography.py (89) | Stringly tokens, cascade policies spread across modules |
| Rendering | render.py (269), warmbrowser.py (547), vivliostyle.py (207), typesetting.py (180) | Uneven engine contracts, browser/process lifecycle |
| PDF & preflight | pdfops.py (738), preflight.py (527), check.py (496), overlay.py (337), printout.py (324) | Large utility module, repeated scans, inconsistent findings |
| Build & history | pipeline.py (852), cache.py (238), printlog.py (192), bundle.py (280) | Long stage function, presentation in core, implicit cache inputs |
| AI | ai_styles.py (637), ai_providers.py (160), qt_gui/ai_styles.py (389), qt_gui/ai_panel.py (441) | Schema validation, threading and provider coupling |
| Imports/fonts | github_import.py (502), fonts.py (337), fontinstall.py (255), bundle.py (280) | HTTP/file safety, transactional installs, provenance |
| Qt shell | window.py (648), proof_work.py (548), settings.py (729), file_tools.py (518), preview.py (405) | Mixin shell, widget rebuilds, modal coupling |
| Qt editors | css_workspace.py (611), quick_style.py (399), css_workbench.py (368), modules_panel.py (230) | Duplicate variable logic, heavy widgets, coarse undo |
| CLI/HTTP/health | cli_commands.py (765), cli.py (624), cli_integrations.py (298), serve.py (285), audit.py (315) | Dispatch duplication, text-first output, no API schema |

## 3. Module-by-module recommendations

Each module lists ten improvements and ten features.

## M01 — Core Model & Settings Registry

`spec.py`, `fields.py`, `fields_access.py`, `preset_scope.py`, `validation.py`, `overrides.py`, `session.py`.

### 10 further improvements

1. Create one SettingRegistry owning labels, kinds, ranges, defaults, CSS vars, ownership and pins for Qt, CLI and docs.
2. Split fields.py by domain and generate css.var rows from css_keys; remove hand-duplicated metadata.
3. Replace dotted-string value access with typed accessors plus explicit virtual-key handlers and a compatibility façade.
4. Move default-value semantics into field metadata and one resolver; stop comparing ContentSpec() defaults in cssbuild.
5. Add schema versioning and a migration chain for saved jobs, presets and recipes with upcast fixtures.
6. Add Job.clone(), diff(), merge() and apply_patch() APIs instead of repeated from_dict(to_dict()) copies and ad hoc edits.
7. Return structured validation results with code, severity, key, hint and message; keep wording out of the model.
8. Centralise cross-field invariants (gaps versus spacing_preset, scale_all versus size) in one tested policy.
9. Add round-trip and JSON-Schema tests for every field; hash the registry into cache and build provenance.
10. Replace shared mutable default handling with immutable settings snapshots and explicit transaction boundaries.

### 10 new features

1. JSON Schema plus generated Python/TypeScript types for jobs and settings.
2. User-defined setting groups, favourites, hidden advanced fields and workspace profiles.
3. Job templates and variants with inheritance, merge and three-way diff.
4. Undo/redo command history for settings, CSS and modules.
5. Schema migrations on open with change report and automatic backup.
6. Import/export settings as TOML, YAML and INI alongside job JSON.
7. Constraint packs validating combinations such as A7 card or A4 broadsheet.
8. Per-setting provenance timeline from preset, module, AI, CLI or manual edits.
9. Multi-job workspace sessions with shared or isolated overrides.
10. `mdprint schema --json` and generated metadata for shells and editors.

## M02 — Geometry, Imposition & Print Production

`geometry.py`, `impose.py`, `folds.py`, `marks.py`, `paper.py`, `table_layout.py`, `spread.py`, `units.py`.

### 10 further improvements

1. Split impose.py into grid planning, pagination/signatures, cell transforms and verification modules.
2. Make Geometry and Plan immutable dataclasses with explicit invariants validated on construction.
3. Route all length conversions through units.py and lint against raw millimetre arithmetic.
4. Add property-based tests for page counts, padding, creep, bleed, rotation and fold symmetry.
5. Replace print-mode conditionals with a ModeStrategy registry exposing plan, validate and explain.
6. Separate imposition plan data from preview rendering and printer-specific marks for headless tests.
7. Turn marks, guides and registration marks into pure primitives shared by PDF and SVG backends.
8. Emit structured plan explanations (sheet map, rotation, blanks) for tooltips, CLI and bug reports.
9. Memoise geometry.resolve() and plan construction by resolved job hash; benchmark cached paths.
10. Use one authoritative validate_plan() in build, UI preflight and CLI check.

### 10 new features

1. Interactive sheet planner with drag-and-drop cells, custom grids and live blank counts.
2. Signature, gatefold, accordion, concertina, wrap-cover and poster tiling templates.
3. Vendor-specific bleed, marks and crop presets importable as JSON.
4. Paper caliper profiles with automatic creep and spine compensation.
5. Cost estimator for paper, ink coverage, sheets and printer waste.
6. Bindery handoff exports: signature map CSV/PDF, fold order and assembly notes.
7. Automatic orientation and grid optimiser for mixed document sets.
8. Label/card template designer with gutters, bleed and perforation hints.
9. Fold simulation and printable mini mock-up for checking reading order.
10. `mdprint plan --svg/--json` plan export for RIP and documentation workflows.

## M03 — Markdown Pipeline & Dialects

`mdrender.py`, `mdpasses.py`, `dialects.py`, `merge.py`, `emoji.py`, `mdreport.py`, `source_map.py`.

### 10 further improvements

1. Refactor Markdown handling into named ordered passes with documented preconditions and postconditions.
2. Share a typed document/token model between passes; replace regexes over finished HTML where tokens exist.
3. Move dialect flags into a registry (CommonMark, GFM, Obsidian, Pandoc-like) that is enableable and explainable.
4. Separate source-map spans from Markdown passes into a dedicated service with contract tests.
5. Split mdpasses.py into footnotes, captions/references, tables/tasks, media and bibliography modules.
6. Use markdown-it token rules or tree walkers where possible; isolate any regex fallback behind a strategy.
7. Add fuzz and malformed-input tests for fences, nested embeds, huge tables and unusual Unicode.
8. Centralise escaping and safe-raw-HTML policy; test script, file-URL and injection handling.
9. Cache parse/pass results by content, dialect and dependencies; invalidate on included-file changes.
10. Clarify ownership between merge.py, mdrender.py and mdpasses.py for combined-document behaviour.

### 10 new features

1. Frontmatter schemas for title page, authors, dates, keywords, TOC depth and templates.
2. Inline Markdown linting with quick fixes for common dialect problems.
3. CSL/BibTeX citations with offline style bundles and reference validation.
4. Extended math with MathML, numbering and cross-references as an isolated pass.
5. Diagram/media adapters for Mermaid, PlantUML, GeoJSON, STL and images with shared caching.
6. Transclusion dependency graph with cycle highlighting and stale-include warnings.
7. Per-language hyphenation and locale profiles from frontmatter or panel.
8. Reusable Markdown snippets/components for reports and handouts.
9. Automatic lists of figures, tables, equations and abbreviations.
10. Exports to HTML, EPUB, DOCX and accessible PDF from the same parsed document.

## M04 — Style Engine, CSS Tokens & Theme System

`cssbuild.py`, `styles.py`, `css_keys.py`, `typography.py`, `setting_info.py`, `colour.py`, `styles/*.css`.

### 10 further improvements

1. Adopt layered tokens (primitive → semantic → component) so styles and user overrides stop competing.
2. Generate labels, field rows, docs and CLI help from one token registry.
3. Use typed token values (length, colour, ratio, font stack) with validation and CSS serialisation.
4. Split cssbuild.py into geometry, type, spacing/rhythm, colour and raw-variable modules.
5. Make override_vars() pure and deterministic with injected resolvers; snapshot-test representative cases.
6. Add cascade-order tests covering base, style, generated overrides, typography, modules, files and inline CSS.
7. Track explicit-versus-default fields so spacing and scale knobs cannot silently no-op.
8. Validate user and module CSS with diagnostics for unknown variables, bad declarations and braces.
9. Use CSS cascade layers for generated versus user rules where renderers support them, with fallback.
10. Version the token vocabulary and ship tested migrations for renamed or split variables.

### 10 new features

1. Interactive style gallery with body, heading, table and code swatches before applying.
2. Full cascade inspector explaining why a CSS value resolves, with source and module trace.
3. Contrast, colour-blind and print-legibility checks for palettes.
4. Typographic scale builder with ratios, base sizes and one-click heading ladders.
5. Portable .mdstyle.json themes and a curated local library with licences.
6. Per-element overrides via selector picker with preview and safe comparison.
7. Automatic light/dark and screen/print token pairs from one palette.
8. Unit-aware token mapping editor with range checks and reset actions.
9. Style pinning plus provenance comparison against presets and AI candidates.
10. Export tokens as JSON/W3C design-token format.

## M05 — Rendering Adapters & Media Services

`render.py`, `warmbrowser.py`, `vivliostyle.py`, `typesetting.py`, `measure.py`, `flow.py`, `renderstats.py`, `pdfembed.py`.

### 10 further improvements

1. Define a RendererAdapter Protocol (version, capabilities, render, cancel, dispose) for every engine.
2. Move browser discovery, flags, profiles and warm lifecycle into adapters with injectable runners and clocks.
3. Use one process-lifecycle manager for Chromium, Node/Vivliostyle and temporary profiles.
4. Standardise RenderResult with engine, version, timings, bytes, warnings and output paths.
5. Add post-render checks for page boxes, fonts, links and tags, with renderer-specific expectations.
6. Convert Mermaid, GeoJSON, STL and PDF embeds into registered adapters with size/time/network limits.
7. Add cancellation and hard timeouts at every adapter boundary; test fallbacks with fake executables.
8. Record renderer version, flags, fonts and asset hashes in cache keys and manifests.
9. Inject fixture adapters for tests and keep only a small smoke suite against real engines.
10. Capture structured stderr summaries with secret redaction; stop mixing diagnostics into stdout.

### 10 new features

1. Typst, Paged.js, Prince and LaTeX adapters through the same plugin contract.
2. Offline renderer pack manager with version pinning and integrity checks.
3. Benchmark-based automatic renderer selection by fidelity, speed and features.
4. PDF/A, PDF/UA and tagged-PDF profiles with conformance reports and remediation hints.
5. Font subsetting and embedding audits per renderer with repair suggestions.
6. Live-preview channel reusing a warm target for CSS-only edits.
7. Sandboxed third-party renderer SDK with crash isolation.
8. Remote render farm queue over portable job bundles.
9. Asset resolvers for Obsidian links, mirrors and custom URI schemes.
10. Visual renderer diff mode flagging layout drift before export.

## M06 — PDF Inspection, Preflight & Proofing

`pdfops.py`, `preflight.py`, `check.py`, `proof.py`, `gaps.py`, `gaptrials.py`, `table_preflight.py`, `overlay.py`, `pdfdiff.py`, `printout.py`.

### 10 further improvements

1. Split pdfops.py into text, geometry, links/annotations, overlays/stamps and document-cache modules.
2. Replace scattered checks with a preflight rule registry declaring code, severity, scope and check().
3. Cache page rects, words, text, fonts and links in one immutable PdfInspection model.
4. Use one serializable Finding schema across CLI JSON, Qt panel, reports and mdprint check.
5. Move table captions, footnote stamping and overlays into an ordered post-processing pipeline.
6. Use synthetic PDFs and fabricated inspections for rule tests; reserve rendering for smoke tests.
7. Put tolerances and profiles (printer, screen, archive) in configuration instead of hard-coded checks.
8. Make proof/report generation pure over inspection data and separate wording from findings.
9. Validate crop/bleed boxes, marks, labels, bookmarks and TOC in one consistency pass.
10. Add timing budgets for inspection stages and detect repeated page scans.

### 10 new features

1. PDF/UA accessibility audit for tags, reading order, alt text and structure.
2. Font embedding and licence report with per-page usage and fixes.
3. Visual build/page diff with change masks and overlay export.
4. Booklet checklist with one-click fixes for gaps and collisions.
5. Ink coverage and heavy-ink-area estimation per sheet.
6. Vendor preflight profile import/export and PDF/X-oriented checks.
7. Annotation and form preservation policy for proofs versus finals.
8. Bookmark, page-label and TOC consistency checker with fixes.
9. HTML, CSV and SARIF inspection exports for print shops and CI.
10. Batch preflight over folders and libraries with a dashboard.

## M07 — Build Orchestration, Cache, History & Provenance

`pipeline.py`, `pipeline_jobs.py`, `cache.py`, `keys.py`, `printlog.py`, `bundle.py`, `desktop_state.py`.

### 10 further improvements

1. Replace long build_file() with a BuildContext and explicit parse/typeset/render/inspect/impose/export stages.
2. Build cache keys centrally from content, settings, renderer, fonts, assets and pass versions.
3. Remove presentation strings from the pipeline; emit structured progress and diagnostics for callers.
4. Use atomic temp-and-rename writes, clean partial outputs and test crash recovery.
5. Separate naming, suffix and output-directory policy from build execution; snapshot-test it.
6. Persist manifests with input hashes, settings digest, renderer/font inventory and software version.
7. Prefer typed failure results over broad exception swallowing; attach stable codes and hints.
8. Extend content-addressed caching to HTML, proofs, previews and font downloads with eviction policy.
9. Add a fake renderer/filesystem/clock harness for fast deterministic orchestration tests.
10. Make cancellation cooperative across all stages and test it at stage boundaries.

### 10 new features

1. Searchable build history with setting diffs, proof reopening and rebuild.
2. Verified cross-machine rebuild from manifests with font/asset mismatch reports.
3. Watch mode with include graph, debounce and desktop notifications.
4. Parallel build queue with priorities, pause/resume and per-job logs.
5. Incremental rebuilds for changed includes, assets or CSS modules.
6. Shared remote cache using content hashes and access controls.
7. Regression dashboard for pages, sheets, timings and warnings over time.
8. Dry-run estimate of pages, sheets, fonts and preflight risks before rendering.
9. Distribution archive with inputs, assets, fonts, styles and licences.
10. Recovery of interrupted builds and rollback to prior outputs.

## M08 — AI Styling Assistant & Providers

`ai_styles.py`, `ai_providers.py`, `qt_gui/ai_styles.py`, `qt_gui/ai_panel.py`, `qt_gui/ai_history.py`.

### 10 further improvements

1. Define a provider Protocol and separate transport; inject opener and share retry/timeout logic everywhere.
2. Validate model JSON against the generated settings schema; reject unknown keys, bad types and forbidden fields.
3. Move prompts, catalogue snapshots and examples into versioned assets with snapshot and eval tests.
4. Track tokens, latency and cost per request with limits and cancellation.
5. Store history atomically, versioned and size-capped; redact keys and personal paths from logs and errors.
6. Never persist keys by default; add optional OS credential storage and precedence tests.
7. Move candidate generation into an async AIProposalService shared by dialog and bottom panel.
8. Add a deterministic fake provider and recorded fixtures so tests never hit the network.
9. Make font install a separate injectable service with allowlists, checksums and rollback.
10. Restrict AI writes to style keys and show an explicit diff before apply or save.

### 10 new features

1. Natural-language refinement scoped to one module or selected settings.
2. “Explain this style” from the current job and provenance.
3. Prompt persona library with shareable team prompt packs.
4. Local provider detection (Ollama, LM Studio) with hardware hints.
5. Batch candidates with A/B/C proof comparison and scoring.
6. AI layout-tuning suggestions generated from preflight and gap findings.
7. Brand-kit import for palettes, fonts and logo rules with token preview.
8. Prompt evaluation scoreboard over a fixed style-brief suite.
9. Offline/privacy lock blocking external calls unless explicitly enabled.
10. Candidate diff and one-click rollback to a previous proposal.

## M09 — Imports, Fonts & Bundle Exchange

`github_import.py`, `fonts.py`, `fontinstall.py`, `bundle.py`, `swatch.py`, `svgexport.py`, `paths.py`, `emoji.py`.

### 10 further improvements

1. Split github_import.py into reference parser, HTTP client, cache/provenance, Markdown combiner and asset downloader.
2. Wrap HTTP in a client with retry, rate-limit handling, configurable base URL, redaction and injectable transport.
3. Verify cached downloads with hashes and atomic metadata; test offline reuse, corruption and refresh.
4. Enforce path-traversal, symlink, archive-bomb and size/rate limits in imports and bundles.
5. Centralise asset collision naming and URL-to-local-path mapping across importers and embeds.
6. Use font provider adapters (GDI, fontconfig, folder) with injectable fixtures.
7. Make font acquisition transactional: download, verify, store, activate, register, rollback.
8. Version bundles with a compatibility matrix and actionable errors for unknown versions.
9. Replace scattered environment reads in paths.py with a validated configuration service.
10. Add cancellation, progress and download budgets to importers and installers.

### 10 new features

1. GitHub branch/tag/commit picker with diff preview before import.
2. GitLab, Forgejo/Gitea, Bitbucket and Read the Docs source adapters.
3. Scheduled mirror sync with offline snapshots and refresh policies.
4. Font browser with specimens, weights, variable axes, licences and fallback chains.
5. Portable font pack export/import with licence metadata.
6. Batch missing-font detection with consented one-click install.
7. Bundle dependency graph and selective extraction.
8. Signed bundles with import integrity and trust reports.
9. Obsidian vault importer with wikilink and attachment remapping.
10. Conflict review UI showing overwrites, renames and provenance.

## M10 — Qt Workbench Shell & Previews

`window.py`, `proof_work.py`, `file_tools.py`, `settings.py`, `preview.py`, `work.py`, `comparison.py`, `flow_preview.py`, `recipes.py`.

### 10 further improvements

1. Add AppController/JobDocument for job state, undo, dirty state and active source; views subscribe to signals.
2. Replace growing mixins with small controllers for documents, builds, previews and style dock.
3. Use QAbstractItemModel plus delegates for settings, variables, presets and candidates instead of widget rebuilds.
4. Route long-running work through one TaskService with cancellation, progress channels and bounded threading.
5. Unify sheet, reader, proof pair and live views behind one PreviewPane navigation/search abstraction.
6. Persist dock layout, splitter sizes, panels and window state per workspace with restore tests.
7. Declare actions, shortcuts and menus in a registry; test enablement and conflicts.
8. Add accessibility roles, names, focus order and keyboard smoke tests for every panel.
9. Inject dialog and controller interfaces instead of modal exec() coupling for testable workflows.
10. Use a notification centre with severity, source and actions instead of one overloaded status label.

### 10 new features

1. Tabbed multi-document workspaces with session restore.
2. Layout preset thumbnails with budget comparison and quick previews.
3. Ctrl+K command palette over actions, presets and recent jobs.
4. Customisable docks, compact mode and role-based workspaces.
5. Build queue/timeline panel with progress, warnings and history.
6. Reader mode with thumbnails, search, annotations and sheet links.
7. Import/export workspace layouts and shareable UI profiles.
8. Drag-and-drop composition of Markdown, styles, modules and recipes.
9. Guided onboarding, contextual tips and quick-start sample documents.
10. Native light/dark and high-contrast theme integration.

## M11 — Qt Style Editors, CSS Workbench & Modules

`quick_style.py`, `css_workbench.py`, `css_workspace.py`, `css_editor.py`, `css_inspection.py`, `variables_panel.py`, `modules_panel.py`, `style_modules.py`, `cascade.py`, `budget.py`.

### 10 further improvements

1. Decompose CssWorkspace into reusable variable, inline CSS, sizing, module and stylesheet components.
2. Share EditorSession across Quick style, CSS and Modules for snapshots, baseline, undo and dirty state.
3. Debounce previews by dependency hash and cancel superseded draft builds.
4. Use delegates for colour swatches, sliders, source badges and validation indicators.
5. Unify variable metadata, labels and source attribution across every CSS widget.
6. Route colour parsing and formatting through colour.py for hex, rgb(), hsl() and names.
7. Add inline validation with commit/rollback and precise unit parsing.
8. Make module-stack edits transactional and undoable, with baseline reset and import/export.
9. Split quick-style widgets into model, view and controller classes with unit tests.
10. Document saved-value semantics: capture on load/preset apply, mark dirty fields, reset per field or group.

### 10 new features

1. Click-to-select proof inspection that opens matching tokens and CSS rules.
2. Palette builder with tints, shades and print-safe contrast suggestions.
3. Font pairing explorer with scale and leading suggestions.
4. Style-module library with dependency checks and export manifests.
5. Style timeline with visual diff and restore.
6. Diff view between current job, preset and AI candidates with source badges.
7. Keyboard-first quick-edit palette for variables and style controls.
8. Reusable CSS/module snippet library with variables and docs.
9. Multi-sheet preview of one style across paper sizes and columns.
10. Anchored review comments on style settings.

## M12 — CLI, HTTP API, Packaging & Project Health

`cli.py`, `cli_commands.py`, `cli_integrations.py`, `cli_support.py`, `serve.py`, `audit.py`, `lint.py`, `packaging/*`, `paths.py`.

### 10 further improvements

1. Split cli.py into parser builder, command registry and output formatter with registered metadata.
2. Move business logic into a service layer shared by CLI, Qt and HTTP; callers only format results.
3. Define typed CommandResult objects with exit codes, structured warnings and JSON schemas.
4. Separate argument-to-job mapping in cli_support.py from rendering and environment lookup.
5. Version the HTTP API (/v1), validate requests and publish OpenAPI documentation.
6. Make packaging manifest-driven with runtime packs, renderer packs, hashes and licence inventory.
7. Turn audit checks into pluggable rules with JSON/SARIF output and configurable budgets.
8. Add import-layering architecture checks to audit and CI.
9. Centralise all MDPRINT_* variables in a documented, validated registry with precedence tests.
10. Split tests by domain with shared fixtures, fake services, CI shards and flaky-test tracking.

### 10 new features

1. Shell completions for PowerShell, bash and zsh plus man pages.
2. REST/WebSocket job queue in mdprint serve with cancel, progress and artifacts.
3. Watch daemon with incremental builds and desktop notifications.
4. Portable build manager for component downloads, pinning and updates.
5. Redacted support bundle with logs, config, probes and failed job.
6. Plugin subcommands for importers, renderers, rules and style packs.
7. SBOM and third-party licence report generation.
8. Release channels with rollback and side-by-side portable installs.
9. GitHub Action/bot building previews on pull requests.
10. SARIF/HTML audit scorecards and quality trend reports.

## 4. Cross-cutting source restructures that would help, and why

**4.1 Package boundaries.** Move toward `mdprint/core/`, `markdown/`, `styles/`, `render/`, `pdf/`, `build/`, `adapters/` and `ui/`, each with a public façade and enforced directions: `ui → build → {render, pdf, styles, markdown} → core`; adapters depend on core protocols and never import UI. Enforce with import-linter or an audit rule. Why: changes stay local, cycles cannot return, and dependencies are visible without reading 115 files.

**4.2 Schema/settings registry.** One SettingRegistry owns type, range, default, CSS variables, ownership, labels, help, docs and serialisation; field rows, CLI help, validation and JSON Schema generate from it. Track explicit-versus-default state in resolved settings rather than comparing to `ContentSpec()` inside CSS generation. Why: defaults and explicit values must stay distinguishable; one registry removes that defect class and duplicate metadata.

**4.3 Typed, pure stage contracts.** Define records/protocols for document, render request/result, inspection, build plan/result and finding. Stages accept a context and return results plus diagnostics; no stage prints, mutates globals or formats UI text. Why: front ends and plugins reuse one pipeline; fake engines/clocks/PDFs become easy; cancellation/progress gain one contract.

**4.4 Registries over conditionals.** Register Markdown passes, dialect features, renderers, media adapters, preflight rules, mode planners, importers, AI providers and style modules. Built-ins use the same path as plugins; later discovery via `importlib.metadata` entry points and PyInstaller hidden-import manifests. Why: new features stop editing central dispatch code; registries also drive menus, doctor and docs.

**4.5 Qt document model and controllers.** Introduce `JobDocument`/`EditorSession` with undo commands, baseline/saved state and dirty tracking. Views become QAbstractItemModel consumers with delegates; MainWindow stays a composition root while workflows move to controllers/services with injected dialogs and one task service. Why: mixins and QTableWidget rebuilds hinder tests and churn previews; model/view plus commands enables history, workspaces and accessibility.

**4.6 Canonical cache identity.** Compute one digest over resolved settings, input/include hashes, assets, token version, renderer version, fonts and pass versions; store it in manifests and logs. Make cache entries content-addressed, verifiable and evictable. Why: cache invalidation is high-risk in a renderer-heavy app; explicit identity prevents stale proofs and makes builds portable.

**4.7 Unified diagnostics.** Use one Finding schema (code, severity, category, message, hint, page/bbox, source) for validation, preflight, renderer warnings, audit and UI. Prefer result objects over swallowed exceptions; best-effort failures still log a code. Why: actionable messages; tests assert stable codes; JSON, Qt and reports stay consistent.

**4.8 Safety and portability contracts.** Add one URL/asset policy (schemes, caps, timeouts, redirects, traversal, symlink/archive limits), one `MDPRINT_*` environment registry, and transactional installs (download → verify → store → activate → register). Separate runtime packs and manifests so portable builds can verify components. Why: imports, AI, fonts and bundles are attack surfaces; central policies are testable.

**4.9 Architecture-aware tests.** Keep fast unit tests for model/rules, contract tests for adapters, a small real-renderer smoke suite and golden tests pinned to explicit baselines. Add property-based tests for units/geometry/parsers, inject fake clocks/renderers/transports, and enforce import direction and module budgets in audit. Why: the suite mixes fast logic with expensive browser work; seams reduce flakiness and make refactors safe.

**4.10 Staged migration.** Phase 1: registry/token metadata, diagnostics, cache keys and import contracts. Phase 2: split impose, mdpasses, pdfops, cssbuild and ai_styles behind re-export shims; convert Qt settings/variables to models and delegates. Phase 3: plugin APIs, HTTP /v1, undo/history, runtime packs and optional plugins. Why: incremental seams preserve data, presets and builds; a rewrite would endanger print correctness.

## 5. Sequencing and success metrics

1. **Weeks 1–2:** SettingRegistry prototype, Diagnostic schema, Job diff/patch, cache keys, import-linter contracts.
2. **Weeks 3–5:** split `impose/`, `pdf/`, `markdown/`, `cssbuild/`; renderer Protocol; preflight registry; transactional imports/fonts.
3. **Weeks 6–8:** JobDocument/undo, TaskService, settings/variable models, EditorSession, proof controllers.
4. **Weeks 9–12:** build history/queue, CSS inspector, PDF/UA and font reports, plugin manifest and JSON schemas.

**Metrics:** no module above 600 lines (ceiling 900); zero import violations; unit suite under 60 s, full suite under 3 min excluding engine smoke; under 2% flake; cache correctness mutation-tested; stable failure codes; portable builds verify hashes and pass all-renderer smoke tests.

## 6. Research notes and plain source links

- Modular monolith: https://breadcrumbscollector.tech/modular-monolith-in-python/ ; https://github.com/import-linter/import-linter ; https://handsonarchitects.com/blog/2026/protecting-architecture-with-automated-tests-in-python/
- Qt: https://doc.qt.io/qt-6/modelview.html ; https://doc.qt.io/qt-6/threads-technologies.html ; https://realpython.com/python-pyqt-qthread/ ; https://www.pythonguis.com/faq/multi-threading-dos-and-donts/ ; https://github.com/tom-a-horrocks/qt-python-mvc
- Plugins: https://packaging.python.org/en/latest/guides/creating-and-discovering-plugins/ ; https://github.com/pytest-dev/pluggy ; https://github.com/mkdocs/mkdocs/blob/master/docs/dev-guide/plugins.md ; https://github.com/mkdocs/mkdocs/discussions/4006
- Markdown architecture: https://markdown-it-py.readthedocs.io/en/latest/architecture.html
- Design tokens: https://www.martinfowler.com/articles/design-token-based-ui-architecture.html ; https://feature-sliced.design/blog/frontend-theming-patterns ; https://github.com/style-dictionary/style-dictionary
- Config/schema: https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/ ; https://docs.python.org/3/library/importlib.metadata.html
- Rendering/accessibility: https://pyinstaller.org/en/latest/usage.html ; https://github.com/orgs/pyinstaller/discussions/7222 ; https://www.w3.org/TR/css-fonts-4/ ; https://pdfa.org/resource/tagged-pdf-q-a/
- Golden tests: https://github.com/syrupy-project/syrupy ; https://dev.to/hackrs_6393/refactor-a-repo-you-dont-understand-golden-files-first-one-change-second-52l7

## 7. Module index

M01 Core & Settings · M02 Geometry & Imposition · M03 Markdown & Dialects · M04 Style & Tokens · M05 Rendering Adapters · M06 PDF/Preflight/Proofing · M07 Build/Cache/History · M08 AI Assistant · M09 Imports/Fonts/Bundles · M10 Qt Shell & Previews · M11 Qt Editors/CSS/Modules · M12 CLI/HTTP/Packaging/Audit.
