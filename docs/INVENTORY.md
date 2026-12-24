# Component and licence inventory

`mdprint inventory` reports what the running installation actually contains:
mdprint's own version and schema/token metadata, the Python runtime, installed
Python components with their declared licences, and renderer availability. It is
offline, read-only and free of credentials or absolute home paths, so it can be
attached to a release report or support ticket.

```bash
mdprint inventory
mdprint inventory --json
mdprint inventory --json -o inventory.json --quiet
```

## Included data

- `mdprint`: version, `schema_version`, `token_version`, token count, registry hash,
  `frozen` flag (portable build or source checkout)
- `python`: version, implementation, platform system and machine
- `components`: one row per tracked distribution (`name`, `version`, `license`,
  `role`, `required`, `installed`). Tracked: mdprint, PySide6/PySide6-Essentials,
  pymupdf, weasyprint, tinycss2, cssselect2, tinyhtml5, pyphen, fonttools, lxml,
  pillow, cffi, pydyf, pyinstaller and ruff (build-time tools included when installed).
- `renderers`:
  - `chromium`: available, executable basename, bundled flag
  - `weasyprint`: available, version
  - `vivliostyle`: available, version (from bundled `package.json` when present),
    bundled flag, browser note
- `notes`: optional-renderer requirements and a reminder to review full licence files
  before redistribution

The licence string is taken from distribution metadata (`License-Expression`,
`License`, or licence classifiers); some distributions only publish the licence in
their own files, so the inventory says `see distribution metadata` instead of
guessing. PySide6 is LGPL/GPL/commercial; PyMuPDF is AGPL/commercial; WeasyPrint is
BSD-3-Clause. Always review the full notices for redistribution.

Implementation: `mdprint/inventory.py`; CLI: `mdprint/cli_inventory.py`; tests:
`tests/test_inventory.py`.
