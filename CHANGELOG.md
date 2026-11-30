# Changelog

All notable changes to mdprint. Version numbers follow `mdprint/__init__.py`.

## 1.5.0

### Added
- **A live 1:1 pane on the left** (*Live type (1:1)*, the tick in its header, or
  *Theme ▸ Live type pane (left)*; remembered in `gui.json`). It shows the logical page
  while the centre pane keeps the imposed sheet, so the type you are setting never scrolls
  out of view. The tick pauses it *and* hides the pane; *Pop out* hands the same view to the
  detached window. It rides the auto-preview's debounce and renders **only while it is
  visible** — a second browser render per edit (≈+0.35 s), which is why it is switched
  separately — and its header says what it cost (`live · 320 ms · logical page 1`). It is
  **off by default**: five panes squeeze the options sidebar below what a slider row needs on
  a 1500 px window, and paying a render for a pane nobody is looking at is not a gift.
- **The options sidebar is much denser and the help moved to tooltips.** A field's hint was
  a permanent grey line under every row, which doubled the height of a 112-field sidebar
  (**5476 px → 3784 px** of scrolling): hints are now shown on hover, wrapped beside the
  control. The row is label + control + pin, nothing else.
- **The pin is a small mark, not a checkbox, and it is built only when it is needed.**
  It was a "pin" `Checkbutton` per row — as loud as the control it protects, 112 times over.
  It is now a quiet `▪` in the row's right corner that lights up amber when set (the row label
  still goes bold, the explanation is a tooltip). Only its *state* exists per row; the mark
  widget is built when the row is hovered or actually pinned, because 118 `tk.Label`s cost
  ~150 ms of the start path and almost every row is unpinned: **start 1314 → 1131 ms**, and
  nothing is built for the rows you never touch.
- **The value in force is visible without hovering.** A slider whose box is empty (meaning
  *the style decides*) shows the number actually in effect in small grey type beside its ↺
  button; the tooltip gives the sentence (`space before a heading → in force: 2.19mm`).
- **Padding and margins come as "all the same" or four values.** *Cell padding*,
  *Code padding* and *Quote padding* each got a uniform mm slider plus a `T,R,B,L` box, and
  *Block spacing* got a slider for the space around blocks. The four-value box wins when it
  is filled, accepts comma *or* space separated numbers, and hands anything that is not a
  bare number straight to CSS (`0.12mm 0.2mm`, `0.4em`, `inherit` — old jobs and presets keep
  working unchanged). Page margins already worked this way.

### Fixed
- **The list scale multiplier did nothing visible.** `list_scale` only stretched the indent
  and the 0.07 mm list gap while every other multiplier resized its text (measured on paper:
  heading 1.60×, quote 1.60×, table 1.60×, code 1.60× — list 1.00×). There is now a
  `--mdp-list-size` the list text follows (list 1.60×), declared in the base stylesheet *and*
  the generated engine block.
- **The hint dictionary leaked foreign keys into every form.** `set_effective` wrote the
  value-in-force note for *every* key in the map, so each section's form held hints for fields
  it does not own (the old code silently no-op'd on a missing label). A form now only touches
  its own fields.
- **The CSS sidebar had to ask for its width.** A `PanedWindow` sizes panes from what they
  request, so the new left pane squeezed the options sidebar and a slider row's buttons fell
  off the edge; the two sidebars now request their width (320 / 290 px).
- **The style catalogue and the style sample were literally unreadable on the light theme.**
  Canvas items keep the colours they are drawn with (the theme walk reaches widget options,
  not `create_text` fills), and those literals measured **1.0–1.4:1** against the light
  canvas — captions and the "rendering …" placeholder were invisible. Canvas text now picks
  its ink from the window theme (`widgets.CANVAS_INK` / `CANVAS_INK_DIM`, 7.8:1 and 4.9:1 on
  light, 11.5:1 and 5.8:1 on dark), the sample note prints dark on the paper it sits on, and
  both canvases register a `_mdp_redraw` so a theme switch repaints them. The dim hint colour
  went from 4.35:1 to 5.6:1, and the free pin mark (`#cfcfcf`, 1.4:1) is now a findable grey.
- **The style list's columns did not fit the column.** 118+86+34 px of columns in a 247 px
  tree used to sum to 305 px: the "pt" column was entirely off the edge and the long ids were
  clipped, with no horizontal scrollbar to reach them. The columns are slimmer now and the
  tree has a horizontal scrollbar; the preset and style description labels wrap to their
  actual width instead of a fixed 330/320 px (the right end of every wrapped line was cut).
- **`sheet.gutter_mm` and `--gutter-mm` did nothing.** The field, the CLI flag and every
  preset carried it; no geometry, imposition or CSS code read it (`sheet.gap_mm` is the space
  between pages). Removed, and `tests/test_settings.py::ContractTest` now pins its absence.
- **Two variables were used but declared nowhere** (`--mdp-column-width`,
  `--mdp-table-spacing`): no style could see them and the variable table never listed them.
  Both are declared in the base sheet now — together with a test that walks every
  `var(--mdp-…)` in the base sheet and the engine block and fails on anything that is neither
  declared nor emitted. `--mdp-quote-indent`, which was declared *and* scaled but read by
  nothing, is gone from the contract (the same test would have flagged it).
- The dead `Lock.TCheckbutton` style went with the old pin checkbox.

## 1.4.0

### Changed
- **The auto-preview is twice as quick to settle and typesets twice as much.** The delay
  after the last edit is now **500 ms** (was 1 200) and it typesets the first **9 000**
  characters (was 4 200), so the sheet looks as full as the printed page while the pane still
  feels live: measured with the warm browser and a cold cache, 9 000 costs nothing against
  4 200 (0.44 s vs 0.44 s minimum on the booklet path — the browser's fixed print cost
  dominates; 20 000 would cost ~0.2 s more).
- **`Sheet` is the preview's default source and its first entry**; *Reading pages* is only
  offered once a build has written the reader copy, and the radio snaps back to *Sheet* if it
  is not there. The pane's labels say *Sheet* rather than the file name only.

### Added
- **The option surface was re-cut around what you adjust, and the scaling values became
  sliders** (112 fields, 33 sliders). The *Format* side of the window is now **Style,
  Layout, Body text, Headings, Paragraphs, Lists, Code, Tables, Quotes & figures, Colour,
  Scaling, Document, CSS**: an element's multiplier and colour sit with that element
  (headings own the heading scale and heading colour) instead of in one flat *Scaling* list,
  and only sheet-wide things stay in *Scaling* and *Colour*. Four new sections and these new
  settings: *measure* (`--mdp-measure`), OpenType features (`--mdp-font-features`), heading
  font/weight/line-height/letter case/gap-below/colour, the marker glyph for bullet lists,
  code border mode, code wrap, cell padding, `table-layout`, *keep tables together*
  (`--mdp-table-break`) and *start chapters on a new page* (`content.chapter_breaks`, emitted
  as the column-spanning break element — a CSS `break-before: page` on `h1` is demoted to a
  *column* break inside `main`'s multicol context, so the variable approach silently did
  nothing), plus the four document inks as colour fields with a live swatch and a system
  colour picker.  The new fields feed the same generated `:root` block, so the CLI reaches
  every one of them with `--css-var` (`--css-var accent=1f3a5f`) and the GUI/TUI reach them
  as fields.
- **A slider is a range widget with a number box, and the box stays the source of truth.**
  Dragging writes the snapped number into the box (the step decides the decimals); typing a
  number moves the handle. An **empty box means "the style decides"** — the resting state —
  and a front end can park the handle at the value actually in force (read back from the
  composed variables through `fields.effective_values`), name it in the hint and offer it
  back through the **↺** button. A slider whose variable the base stylesheet does not read is
  now caught by a test, which is how `--mdp-tab-size` was found to be emitted but ignored.
- **The 1:1 type sample is a window of its own** (`Type sample…`, *Build ▸ Type sample*,
  Ctrl+Shift+T, Esc closes) and it is **live**: while it is open it re-renders whenever the
  look or the document changes, with the same coalescing as the auto-preview, and it carries
  the logical page geometry so the type-area guides work in it. As a pane source it used to
  *replace* the sheet you were looking at and never refreshed; the pane now has two sources
  and the sample has its own 3 000-character budget (it is one page of type).

### Fixed
- **A slider field used to write a raw string into the job.** Values reached the job through
  the text path, so `content.leading` could hold `"1.13"` and the next plan failed on
  `float("")` when the box was cleared; sliders now share the numeric path, an integral
  slider writes an `int`, and a field whose spec default is a real number (`columns`, `ref`
  columns, `widows`, `tab_size`) falls back to that default instead of `None`.
- **`--mdp-tab-size` was emitted but never read**: `pre.mdp-code` hard-coded `tab-size: 4`.
  The setting now reaches the code block in both the base stylesheet and the generated
  engine block.
- **"Start chapters on a new page" did nothing.** It was emitted as `--mdp-h1-break: page`
  and read by `h1 { break-before: … }` — but all content sits inside a multicol container
  (`main`), where Chromium demotes a page break to a *column* break, so a two-chapter
  document stayed one page (verified with a real build: 1 page before, 2 after). The setting
  now emits the column-spanning break element (`.mdp-break`, the mechanism the ```pagebreak
  fence and file combining already use) before every `h1` but the first, and the variable is
  gone.
- **The preview pane no longer holds the shown PDF open.** A kept-open handle locks the file
  on Windows (WinError 32): a rebuild overwriting it or a user deleting it would fail. Rasters
  and decoded images are cached instead, which is where the time actually goes.
- **A vanished or unreadable preview file degrades instead of raising.** `load_pdf` and the
  render path now report *preview unavailable: …* in the label — before, a deleted PDF raised
  straight out of the pump.
- Pending `after()` jobs (resize debounce, neighbour prefetch) are cancelled in
  `PdfPreview.destroy()`, so they cannot fire on a widget that is going away.

### Performance (preview pane)
- **The sidebar scroll region is updated once per idle cycle, not once per row.** Setting
  `scrollregion` from inside a `<Configure>` handler starts another geometry pass, so building
  the 112-row option table row by row paid that cascade 112 times: the start path measured
  1.99 s before and 1.57 s after (same box, same load; the whole row count is ~4 widgets ×
  ~4 ms plus the layout pass). Pinning a field also no longer repaints every label in the
  form when nothing is pinned.
- **The last six decoded page images stay in memory** (keyed by raster path + mtime, so a
  re-rendered page can never be served stale): zooming and paging back and forth no longer
  re-reads and re-decodes the PNG through Tk on every paint.
- **The neighbouring page is rastered in idle time**, so `▶` finds its image on disk.
- ***Fit* snaps the raster dpi to a 12-dpi grid** (rounding down, so a Fit still fits):
  dragging a sash reuses one raster instead of creating a new cache file per pixel of width.
  *Width* is deliberately **not** snapped — it promises to fill the pane exactly.
- The auto-preview is **skipped while the window is minimised** and catches up on restore
  (`<Map>`), instead of rendering a sheet nobody can see.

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
