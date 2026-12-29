# Style, CSS and the workbench

## Style system

A style is a directory/CSS module described by `mdprint/styles/catalog.json`
and loaded by `styles.load_styles()`. Each `Style` carries `id`, `name`,
`family`, `description`, `tags`, `density`, `default_columns`, `ref` paper,
`variables` and CSS `text`. `mdprint/styles/CONTRACT.md` documents the token and
module contract; `mdprint styles` lists the catalogue, `mdprint fonts` searches
installed faces, `mdprint gallery`/`swatch` render specimen samples.

The 289-field registry (`fields.py` + `fields_table.py`) is the single source of
setting labels, kinds, choices, help, sections and defaults; many fields map to
CSS variables (`FIELD_VARS`, `VARIABLE_FIELDS`, `label_for_var`). `tokens.py`
owns canonical tokens and `TOKEN_VERSION`.

## Specimen and gallery

The built-in modular preset catalogue (`mdprint/module_presets.py`, 83 entries
across tables, code, blocks, typography and reading layout) powers the
first-class **Modules** right-hand panel: add module presets, reorder the
stack, preview live changes and apply only each module's scope. `mdprint/styles/specimen.md` is the compact specimen fixture. Eight groups are
sliced by the `<!-- specimen:key -->` markers: typography, paragraphs, lists,
tables, code, quotes, colour and page (`specimen.py`). `mdprint gallery
--specimen --json` exposes groups/cache keys; the Qt gallery renders cached cards.

## CSS workbench and StyleBot

- The CSS workbench tabulates variables/settings with Value, Source and Group
  columns, plus search and group filter; the variables inspector edits live
  values and is undo-recorded.
- `mdprint/stylebot.py` validates CSS values against groups (`GROUPS`), reads
  and upserts marked StyleBot blocks inside `css.extra_css`, extracts blocks
  from PDFs/preview and maps preview points to page coordinates.
- `mdprint/qt_gui/stylebot_panel.py` provides `StyleBotPanel`, `PdfBlockPicker`
  and `resolve_block_selector`; picking a block in Live preview targets it.
- `mdprint css doctor` (`css_doctor.py` + `cssdoctor/rules.py`) reports stable
  finding codes for unknown/unused/shadowed/duplicate variables, contrast, units
  and selectors, with checked dry-run fixes; `CONTRAST_PAIRS`, `LENGTH_PROPERTIES`,
  `SEVERITIES`, `FIX_ACTIONS` are exported.

## Theme and contrast

`mdprint colour` parses/contrasts colours; CSS variables layer style modules,
theme variables and user overrides. Contrast checks run in the CSS doctor and
are visible in the Qt variables inspector. `mdprint explain KEY` shows the
effective value and the layer that decided it.

## Related docs

- [SETTINGS.md](SETTINGS.md) — every setting key, kind, default and help
- [ARCHITECTURE.md](ARCHITECTURE.md) — module ownership and settings/job I/O
- [HISTORY.md](HISTORY.md) — delivered programmes and changelog
