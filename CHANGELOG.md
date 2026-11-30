# Changelog

All notable changes to mdprint. Version numbers follow `mdprint/__init__.py`.

## 1.3.0

### Added
- **Imposition as SVG** (`mdprint plan --svg out.svg`, new `mdprint/svgexport.py`):
  the sheet map written as real vector geometry with a viewBox in millimetres, so it
  measures as it prints and can go straight to a plotter. Cells, page numbers, fold and
  cut strokes and the face captions; `--svg-type-area` adds the type area and column rules.
  Pure geometry — no renderer, no PDF library.
- **Booklet creep (shingling) compensation** (`sheet.creep_mm`, `--creep`): a folded
  signature pushes its inner leaves outward, so their content is now shifted toward the
  spine by an amount that grows with the leaf's depth. Left unset, a
  `sheet.paper_thickness_mm` / `--paper-thickness` derives it as `(leaves − 1) × thickness`.
- **Multi-signature booklets** (`sheet.signature_pages`, `--signature`): split a long
  document into signatures of N pages, each printed, folded and stapled on its own. Every
  signature numbers its own pages (signature 2 repeats signature 1's layout plus the
  offset), the creep depth restarts per signature, and the last one is padded with blanks
  rather than invented pages.
- **Spine estimate**: with a paper thickness, `plan` and the assembly instructions report
  the spine width of the signature and of the whole book.
- **`mdprint watch FILE.md`** — the edit loop: rebuilds whenever an input changes,
  survives a failing build, `--interval`, and `--iterations` to stop after N builds.
- **TOC page numbers** (`content.toc_page_numbers`, `--toc-pages`): the table of contents
  now prints the page each heading lands on. Costs two extra renders, because the pages are
  only known once the document has been typeset — see *Fixed* below for why.
- `build_parser()` is now separate from `main()`, so tests and scripts can get an argument
  namespace without running anything.

### Fixed
- **The TOC page column was a promise the code never kept** (its help text said "with page
  numbers where they can be resolved"). It is now real, and it needed care: a TOC lists
  every heading, so the *first* place a heading's text appears in the rendered PDF is the
  TOC itself — resolving pages from that document puts every entry on page 1. The build
  therefore renders once without the TOC to find the real pages, once with it to measure
  what it costs in pages, and once with the final numbers (fixed-width placeholders keep
  the TOC's height stable, so filling them in cannot shift the layout).
- **Dark theme: the sheet map kept its light palette.** Canvas *items* are not widget
  options, so the theme swap never reached them — dark grey captions and cut lines on a
  near-black canvas. `theme.apply` now asks any widget that defines `_mdp_redraw` to
  repaint, and `SheetMap` picks its palette from the live theme (paper stays light, the
  chrome follows the window).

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
