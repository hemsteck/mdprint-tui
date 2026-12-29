# mdprint

mdprint turns Markdown into print-ready PDFs: booklets and signatures, A4
multi-column documents, one-sheet zines and PocketMods, among other imposition
modes. It has a Qt desktop workbench and a full command-line interface.

## Quick start

Run from the repository root with the project virtual environment:

```bash
python -m mdprint gui examples/demo.md
python -m mdprint build examples/demo.md --renderer auto --columns 4
python -m mdprint samples validate
python -m mdprint samples build demo
python -m mdprint health
```

`python -m mdprint` without arguments opens the Qt workbench. `python -m mdprint
--help` lists every command. Source, style and job settings stay in JSON or CSS;
a build never rewrites the Markdown input.

## Main workflows

- **Build**: `mdprint build SOURCE...` writes print and reader PDFs into the
  output directory. `plan` shows the imposition without rendering; `watch`
  rebuilds on changes.
- **Check**: `check` writes a control sheet, `preflight` checks a finished PDF
  for embedded fonts and image resolution, `lint` flags reader-facing structure
  problems, `diff` compares two PDFs.
- **Print**: `print` builds and sends the imposed PDF to a printer at 100 %;
  `printlog` records runs.
- **Desktop**: the Qt workbench offers a preview, layout/design sidebars, style
  and CSS workbench, StyleBot, measured table controls, sheet identification,
  presets, history and live diagnostics. See [docs/STYLE-AND-CSS.md](docs/STYLE-AND-CSS.md).
- **Settings and presets**: `settings`, `explain`, `presets`, `preset-*`,
  `locks`, `templates`, `settings-export`/`settings-import`, `schema`.
- **Sources and styles**: `styles`, `fonts`, `gallery`, `swatch`, `css`.
- **Support and housekeeping**: `doctor`, `diagnostics`, `inventory`, `audit`,
  `cache`, `health`, `tidy`, `find`, `samples`, `github`, `serve`, `ai-style`.

## New renewal commands

- `mdprint health [--job FILE] [--json] [--strict]` — one report for renderer,
  fonts, settings store, audit, cache budget and styles.
- `mdprint find QUERY... [--kind KIND] [--limit N] [--json]` — search commands,
  settings, styles, presets and Markdown docs/examples.
- `mdprint tidy [--apply] [--json] [--root DIR] [--include-exports]` — review
  or remove known generated workspace clutter; dry-run by default, refuses
  protected/escaping paths.
- `mdprint samples list|validate|build [--json]` — inspect, check or build the
  six bundled examples.
- `mdprint docs [--check] [--json]` — regenerate `docs/MDPRINT-COMPLETE.md` from
  the curated docs or verify its TOC and staleness.

## Examples

The `examples/` folder is deliberately compact (six Markdown files, under
20 KB total):

- `examples/demo.md` — short feature tour
- `examples/demo_long.md` — long multi-column/table continuation
- `examples/dense-print-sample.md` — dense field guide with conversion table
- `examples/github-obsidian-markdown.md` — paired GitHub/Obsidian syntax
- `examples/oversize-blocks.md` — explicit span/code showcase
- `examples/markdown-fixture/companion.md` — transclusion companion

Use `mdprint samples validate` to check budgets and `mdprint samples build` to
build PDFs. Builds use the standard pipeline and honour the sample's job
overrides.

## Project map

- `mdprint/` — Qt-free core: spec/fields registry, styles/CSS, Markdown
  dialects, schema validation, layout/geometry/tables/flow, PDF pipeline,
  renderers (Chromium/Vivliostyle/WeasyPrint), imposition, preflight, CLI, AI
  helpers, and the new tidy/health/find/samples/docs modules.
- `mdprint/qt_gui/` — optional PySide6 desktop widgets and panels; never
  imported by core or CLI modules except the GUI launcher.
- `tests/` — offscreen unittest suite; `tools/` — maintenance/build helpers;
  `packaging/` — portable Windows packaging; `docs/` — project documentation.

## Documentation

Start with [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), then:

- [docs/SETTINGS.md](docs/SETTINGS.md) — generated setting reference
- [docs/SETTINGS-IO.md](docs/SETTINGS-IO.md) — job JSON, templates, presets
- [docs/STYLE-AND-CSS.md](docs/STYLE-AND-CSS.md) — styles, CSS doctor, StyleBot
- [docs/QUALITY.md](docs/QUALITY.md) — preflight, diagnostics, accessibility,
  typing and packaging
- [docs/folding.md](docs/folding.md) — fold maps and saddle-stitch signatures
- [docs/CODEBASE-RENEWAL-PLAN.md](docs/CODEBASE-RENEWAL-PLAN.md) — renewal
  slices, budgets and verification
- [docs/HISTORY.md](docs/HISTORY.md) — delivered programmes and decisions
- [docs/CODEBASE-AUDIT.md](docs/CODEBASE-AUDIT.md) — baseline file ledger and
  slice evidence
- [ROADMAP.md](ROADMAP.md) and [MISSING-FEATURES.md](MISSING-FEATURES.md) —
  current direction and open gaps
- [docs/MDPRINT-COMPLETE.md](docs/MDPRINT-COMPLETE.md) — generated combined
  reading order with clickable TOC

## Requirements

Python 3.11+ (project venv is pinned), PyMuPDF, markdown-it-py with plugins,
tinycss2, Pygments, latex2mathml; optional PySide6 for the desktop workbench and
optional WeasyPrint/Vivliostyle/Chromium renderers. See `pyproject.toml` and
`requirements.txt`. Portable packaging is built only when explicitly requested.
