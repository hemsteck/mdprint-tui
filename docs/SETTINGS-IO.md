# Settings and I/O contracts

## Job JSON

A job is a versioned JSON document (`schema_version` 3) mirroring `Job` in
`mdprint/spec.py`: `inputs`, `mode`, `output_dir`, `renderer`, `style_id`,
`content` (`ContentSpec`), `sheet` (`SheetSpec`), `css` (`CssSpec`), `combine`,
`block_layouts` and related options. Load with `Job.load(path)` / `Job.from_json`;
save with `job.save(path)` / `job.to_json()`. `mdprint schema [--json]`
prints the generated job/settings JSON Schema; `mdprint settings --docs`
regenerates `docs/SETTINGS.md` from the field table.

Key contracts:

- All 289 setting keys remain stable; new keys have defaults and validation.
- Validation returns `ValidationIssue` objects with code/severity/key/message;
  errors block builds, warnings are reported.
- CLI flags map to the same `Job` fields as the desktop workbench; explicit
  CLI choices override job/preset values where documented.

## Settings store, presets, locks

- `mdprint/presets/__init__.py` manages built-in and user presets in a writable
  JSON store (`presets.store_path()`); `mdprint health` checks writability.
- `presets/transfer.py` handles export/import across preset/kind styles with
  stable aliases and `LAST_SKIPPED` reporting; `preset-import`/`preset-export`
  and `review_import`/`apply_import` are tested formats.
- `preset_scope.py` defines which preset/recipe fields own which settings
  (`STYLE_MODULES`, `CSS_PRESET_KEYS`, `owner`); locks protect chosen fields
  from preset overwrite.
- `templates.py` stores/saves/applies/merges job templates/variants.

## Import/export formats

- `mdprint settings-export` writes TOML, YAML or INI from a job;
  `settings-import` maps them back into job JSON (`settings_io.py`).
- `mdprint css`/`css doctor` diagnoses custom CSS; `stylebot.py` stores edits as
  marked blocks `/* mdprint-stylebot: selector */` in `css.extra_css` with
  grouped keys (Spacing, Border & background, Size, Typography).
- `mdprint github` filters/fetches Markdown repositories using `github_filters`
  contracts (include/exclude globs, size limits, sort modes, readme-only mode).
- AI style helpers are opt-in; configuration/API keys come from environment/
  config, never persisted in job or preset files.

## Versioning notes

- Schema/token version constants live in `spec.py` and `tokens.py`;
  `inventory` reports `schema_version`, `token_version`, `token_count` and
  `registry_hash` for reproducible support bundles.
- Documents/archives from older versions remain readable; any format migration
  must be covered by tests and recorded in [HISTORY.md](HISTORY.md).
