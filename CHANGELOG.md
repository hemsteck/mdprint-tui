# Changelog

All notable changes to mdprint. Version numbers follow `mdprint/__init__.py`.

## 1.2.0

### Fixed
- **The idle pre-warm never ran.** `_prewarm_thread` did `del render` and then called
  `render.render_html_to_pdf(...)`; the `NameError` was swallowed by the best-effort
  `except Exception: pass`, so "the first build is fast" was a no-op. Caught by the new
  ruff gate (`F821`). Verified: one warm render, `warmbrowser.stats()['starts'] == 1`.
- Removed a dead local and two ambiguous one-letter names (`l`) that the lint gate flags.

### Changed
- **One unit table** (`mdprint/units.py`, pinned by `tests/test_units.py`): the three
  near-identical length parsers (`paper.parse_mm`, `geometry._length_var`,
  `cssbuild.parse_len`) delegate to it. The disagreements that mattered — a bare number is
  millimetres in a style variable but points in CSS — are preserved and now stated once.
  `paper` re-exports `PT_PER_MM`/`parse_mm`, so existing imports keep working.
- `ruff check mdprint` runs clean; import order normalised, ~20 unused imports removed.

### Added
- **Reproducible output** (`MDPRINT_REPRODUCIBLE=1` or `SOURCE_DATE_EPOCH`): two builds of
  the same input become byte-identical. Timestamps are fixed and every trailer `/ID` is
  rewritten in place to a content-derived value (same length, so no xref offset shifts).
  Verified end to end — print and reading PDFs identical across runs, still valid with
  intact bookmarks and page text.

## 1.1.0

### Fixed
- **Cache keys were per-process.** Every cache stamp used `abs(hash(...))`, and Python
  salts `str`/`bytes` hashing per process — so style samples, previews and page counts
  were re-rendered on every start while the cache filled with duplicates. Keys are now
  a stable blake2b digest (`mdprint/keys.py`).
- **`mdit-py-plugins` missing from `requirements.txt`** while `mdrender` imports it
  unconditionally: a clean install could not render footnotes or definition lists.
- Opening a PDF / the manual preview no longer selects the reading copy
  (`_Leseseiten.pdf`) ahead of the imposed sheet.
- The GUI build worker runs on a copy of the job instead of the live object the UI keeps
  editing (the other workers already snapshotted).
- The rendered document language was hard-coded `de`, so English text was hyphenated with
  German rules. It now comes from the front matter (`lang:` / `sprache:`), the new
  `content.doc_lang` field, or the English default; `html_document()` defaults to `en`.
- German strings removed from the GUI, the CLI and `mdprint.cmd` (the interface is
  English; on-disk names like `_Leseseiten.pdf` stay as they are, they are data).
- `mdprint --help` no longer crashes on a `%` in a subcommand help string.

### Added
- **`sheet.cover_page` / `--cover-page`**: a blank first page, inserted after page
  numbering so the cover keeps no number and page 1 stays the first content page.
- **Print to a printer**: `mdprint print FILE.md [--printer NAME] [--copies N] [--show]`
  and the GUI's *Print…* (Ctrl+Shift+P, File menu, action bar). Sends the imposed PDF at
  100 % on the chosen paper — SumatraPDF when present (`-print-settings "1x,100%,paper=A4"`),
  otherwise the system print verb with an explicit note about what it cannot fix.
- **1:1 type sample preview**: *Type sample 1:1* on the preview bar renders the first
  3000 characters of the real document with the current CSS at 100 % (`SAMPLE_CHARS`).
- **Language field** (`content.doc_lang`, `--lang`) so hyphenation and metadata language
  can be set per job.
- GUI: every pane resizable (the window body is a horizontal sash), no outer margins, a
  compact option layout, left/right padding on the tables, wheel scrolling anywhere over
  a scroll pane, higher-contrast scrollbars, and a debounced style filter.
- `pyproject.toml` with a `mdprint` console script (installable with `pipx install .`),
  GitHub Actions CI (fast browser-free job on push, full Edge job nightly), `ruff` config.
- Regression tests: `tests/test_cache_keys.py` (cross-process key stability),
  `tests/test_packaging.py` (import every module, declared dependencies),
  `tests/test_lang.py`, `tests/test_cover.py`, `tests/test_printout.py`.

### Removed
- Options that were declared, exposed and serialised but never consumed anywhere:
  `SheetSpec.fold_marks_on_folded`, `ContentSpec.hanging_indent_mm`,
  `Job.heading_max_chars` (and its entries in the preset kind tables).
