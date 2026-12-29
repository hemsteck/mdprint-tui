# Architecture

mdprint is a Python package with a Qt-free core (`mdprint/`) and an optional
PySide6 desktop layer (`mdprint/qt_gui/`). Core modules never import Qt; the CLI
launcher imports the Qt app lazily only for `gui`/`gui-qt`.

## Request flow

1. **Input**: Markdown sources plus a `Job` (from CLI flags, a job JSON, a preset
   or the Qt workbench).
2. **Resolution**: `spec`/`fields` define the 289-setting registry, defaults,
   validation and JSON schema; `presets` and `templates` overlay saved choices
   and locks; `styles` loads `catalog.json` and CSS modules.
3. **Typesetting**: `typesetting.Document` reads Markdown (`markdown_it` plus
   `markdown_it_py_plugins`, GitHub/Obsidian dialect switches in `dialects`,
   `dialects_obsidian`), renders HTML + print CSS (`cssbuild`, `cssdoctor`,
   `tokens`, `styles`, `fields`) and records stats/warnings.
4. **Layout**: `geometry` resolves stock, margins/trim, columns and fold maps;
   `impose`/`folds` plan sheets and signatures; `table_columns`, `mdpasses/
   tables`, `flow` and `qt_gui` preview helpers handle measured columns, spans
   and continuation flow.
5. **Renderer**: `pipeline` stages select Chromium, Vivliostyle or WeasyPrint
   (`render`, `vivliostyle`, `warmbrowser`), produce print and reader PDFs and
   optional check/control sheets.
6. **Output**: PDFs in `job.output_dir`; optional print dispatch (`printout`),
   `printlog`, `check`, `preflight`, `diff`, `lint`, `diagnostics`, `inventory`.

## Module map (core `mdprint/`)

- **Spec/settings**: `spec.py`, `fields.py` + `fields_table.py`, `validation.py`,
  `settings_schema.py`, `tokens.py`, `colour.py`, `units.py`, `paper.py`,
  `preset_scope.py`, `preset_scope` helpers, `settings_io.py`, `schema`.
- **Presets/templates**: `presets/` (catalog + `transfer.py`), `templates.py`.
- **Styles/CSS**: `styles/` (`catalog.json`, CSS modules, `CONTRACT.md`),
  `cssbuild/`, `css_doctor.py`, `cssdoctor/`, `stylebot.py`, `specimen.py`,
  `colour.py`, `ai_styles.py` + `ai_modules.py` + `ai_history.py`.
- **Markdown**: `dialects.py` + `dialects_obsidian.py`, `typesetting.py`,
  `markdown_extensions`, `figures`, `footnotes`, `tables` helpers.
- **Layout/print**: `geometry.py`, `impose.py`, `folds.py`, `flow.py`,
  `table_columns.py`, `mdpasses/`, `sheet_identity.py`, `signature` helpers,
  `planview.py`, `provenance.py`, `source_map.py`.
- **Render/pipeline**: `pipeline/` (`stages.py`, `report.py`), `render.py`,
  `vivliostyle.py`, `warmbrowser.py`, `weasyprint` fallback path, `cache.py`.
- **Checks/support**: `audit.py`, `preflight.py` + `preflight_pdf.py`,
  `check.py`, `diff`/`lint` helpers, `diagnostics.py`, `inventory.py`,
  `printout.py`, `printlog`, `github_import.py` + `github_filters.py`,
  `serve.py`, `fonts.py`, `styles`, `paths`.
- **CLI**: `cli.py` (launcher/main), `cli_parser.py` (build parser; 564 lines),
  `cli_extras.py` (tidy/health/find/samples parser registration),
  `cli_commands.py` + `cli_reports.py` + `cli_presets.py`,
  `cli_integrations.py`, `cli_support.py`, `cli_schema.py`.
- **Renewal commands**: `tidy.py`, `health.py`, `find.py`, `samples.py`,
  `docbuild.py` (`mdprint docs`).

## Desktop layer (`mdprint/qt_gui/`)

`app.py` hosts the main window; workbench panels live in `settings.py`,
`settings_presets_mixin.py`, `settings_widgets.py`, `css_workbench.py`,
`css_variables_view.py` + `css_variable_grid.py`, `style_dock.py`, `stylebot_panel.py`,
`preview.py`, `flow_preview.py`, `github_import.py` + `github_filter_mixin.py`,
`specimen_gallery.py`, `diagnostics` and accessibility helpers. Mixins keep
modules under the 600-line audit cap. Startup avoids parentless
`setVisible(True)`/`show()` calls so no flash window appears.

## Boundaries and invariants

- Core stays Qt-free; `mdprint audit` enforces the module line cap (600) and
  checks for dead/unread settings and style-table consistency.
- Job/preset/recipe JSON formats and public import facades are preserved;
  settings keys are stable (289 at renewal baseline, schema v3).
- No credentials are persisted; diagnostics redact paths/terms by default.
- For module history, delivered programmes and migration notes see
  [HISTORY.md](HISTORY.md) and [CODEBASE-AUDIT.md](CODEBASE-AUDIT.md).

## Settings and job I/O contracts

### Job JSON

A job is a versioned JSON document (`schema_version` 3) mirroring `Job` in
`mdprint/spec.py`: `inputs`, `mode`, `output_dir`, `renderer`, `style_id`,
`content` (`ContentSpec`), `sheet` (`SheetSpec`), `css` (`CssSpec`), `combine`,
`block_layouts` and related options. Load with `Job.load(path)` / `Job.from_json`;
save with `job.save(path)` / `job.to_json()`. `mdprint schema [--json]` prints
the generated job/settings JSON Schema; `mdprint settings --docs` regenerates
`docs/SETTINGS.md` from the field table.

Key contracts:

- All 289 setting keys remain stable; new keys have defaults and validation.
- Validation returns `ValidationIssue` objects with code/severity/key/message;
  errors block builds, warnings are reported.
- CLI flags map to the same `Job` fields as the desktop workbench; explicit
  CLI choices override job/preset values where documented.

### Settings store, presets, locks

- `mdprint/presets/__init__.py` manages built-in and user presets in a writable
  JSON store (`presets.store_path()`); `mdprint health` checks writability.
- `presets/transfer.py` handles export/import across preset/kind styles with
  stable aliases and `LAST_SKIPPED` reporting; `preset-import`/`preset-export`
  and `review_import`/`apply_import` are tested formats.
- `preset_scope.py` defines which preset/recipe fields own which settings
  (`STYLE_MODULES`, `CSS_PRESET_KEYS`, `owner`); locks protect chosen fields
  from preset overwrite.
- `templates.py` stores/saves/applies/merges job templates/variants.

### Import/export formats

- `mdprint settings-export` writes TOML, YAML or INI from a job;
  `settings-import` maps them back into job JSON (`settings_io.py`).
- `mdprint css`/`css doctor` diagnoses custom CSS; `stylebot.py` stores edits as
  marked blocks `/* mdprint-stylebot: selector */` in `css.extra_css` with
  grouped keys (Spacing, Border & background, Size, Typography).
- `mdprint github` filters/fetches Markdown repositories using `github_filters`
  contracts (include/exclude globs, size limits, sort modes, readme-only mode).
- AI style helpers are opt-in; configuration/API keys come from environment/
  config, never persisted in job or preset files.

### Versioning notes

- Schema/token version constants live in `spec.py` and `tokens.py`;
  `inventory` reports `schema_version`, `token_version`, `token_count` and
  `registry_hash` for reproducible support bundles.
- Documents/archives from older versions remain readable; any format migration
  must be covered by tests and recorded in [HISTORY.md](HISTORY.md).
