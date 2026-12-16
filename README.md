# mdprint — Markdown to print-ready PDFs (GUI + CLI)

Turn one Markdown file into whatever the printer needs: a folded booklet, a dense
multi-column DIN A4 sheet, an N-up handout, a one-sheet zine (that is the PocketMod
imposition) or a Pocketfold gate fold.

```
python -m mdprint                         # open the desktop window
python -m mdprint gui note.md             # open a document in the GUI
python -m mdprint --help                  # list automation commands
python -m mdprint build note.md --mode booklet --style 09-swiss-minimal
python -m mdprint plan  note.md --mode nup --pages-per-sheet 4   # sheet map only
python -m mdprint check note.md --imposition a7-booklet-a4           # control sheet + report
python -m mdprint print note.md --imposition a7-booklet-a4 --show    # what would be sent, 100 % A4
python -m mdprint build note.md --imposition a4-1sheet --columns 3   # preset + tweak
python -m mdprint build note.md --cover-page --lang en           # blank cover, English hyphenation
python -m mdprint presets                 # built-in + own presets
python -m mdprint styles                  # catalogue
python -m mdprint doctor                  # environment check
```

**Default output: DIN A4, four text columns, one page per sheet, single-sided** (mode
`pages`, format preset `a4-4column`, style catalogue default). `--mode`, a preset or the mode picker changes that;
every default lives in a preset you can edit (see *Presets*).

## Getting started

Use Python 3.10 or later. For desktop use, install Tkinter and run in a graphical session.
On Windows, double-click `mdprint.cmd` to create the local environment and open the window.
For a source installation on Linux or macOS, run these commands from the repository root.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m mdprint
```

Open a Markdown file, choose the paper and layout, then press **Ctrl+B** to build.
If browser printing is unavailable, choose **WeasyPrint** under **PDF renderer**.
For headless use, run `python -m mdprint build examples/demo.md --renderer weasyprint`.
The CLI and `serve` work without opening a desktop window.

See [30 proposed improvements](docs/IMPROVEMENTS.md) for future work.

## Qt desktop workbench

The new PySide6 desktop is available alongside the default Tk app. Use a graphical session
and install the optional Qt PDF package from the repository root.

```sh
python -m pip install -e '.[qt,weasyprint]'
python -m mdprint gui-qt examples/demo.md
```

Open Markdown files or a saved job, then choose Imposition, Style, and Output in the settings
panel. Search finds settings across all three tabs. The Sheet PDF and Reading PDF views offer
page navigation, thumbnails, bookmarks, and search. For a finished build, select a cell in
**Sheet map** to jump to its reading page. **Find on sheet** takes you back to the imposed
side. **Compare builds** opens the two most recent imposed PDFs with linked page and zoom
controls.

The plan starts as an estimate. **Auto draft** previews the opening of the document and
**Build + preview** (Ctrl+B) opens the final PDF. **Print** confirms the current PDF, paper,
printer, copies, and scaling. It uses the same printer backends as the CLI.

The Qt app is currently a source installation. The existing Windows portable build opens the
Tk desktop. Qt can be tested headlessly with
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_qt_gui`.

## Print set-up from presets, fonts, and current-work ergonomics

* The **Sheet** tab has an imposition picker. Selecting a name opens its comparison.
  **· modified** indicates a sheet setting has changed since applying the preset.
* A font whose first choice is **not installed** shows up in the CSS-variable table
  (orange rows for `--mdp-body-font` / `--mdp-heading-font` / `--mdp-mono-font`), so a
  style that would silently fall back (e.g. *Inter* → *Segoe UI*) names the real face.
* The renderer **pre-warms** at idle, so the first build/preview skips the 3.5–5 s cold
  start. *Help → Copy diagnostics* puts a support bundle (versions, paths, doctor, recent
  log) on the clipboard. The window keeps its geometry and a File → **Open recent** list.
* `--auto-rotate` (or *Auto-rotate* on the Sheet tab) is N-up rotation: it keeps the
  logical page portrait and turns it 90° on a landscape cell — the page shape changes,
  and it only matters when the sheet/grid is forced into landscape cells (the natural
  grid already prefers portrait cells).

## Output modes

| mode | result | typical settings |
|:--|:--|:--|
| `pages` | plain document, N content columns, one logical page per sheet face | A4 portrait, 1–6 columns |
| `nup` | N logical pages per sheet, reading order, duplex aware | 4-up handout, 2/4/6/8/9/16 |
| `booklet` | saddle-stitch signature, nested over all sheets | A7 on A4 (16/sheet), A6, A5, A4 on A3 |
| `zine` | one-sheet 8-page mini zine, single-sided, one cut — **this is the PocketMod** | A4 landscape |
| `pocketfold` | Pocketfold gate fold (3 Skulls), single-sided, no cut | A4 landscape |

Booklet mode reproduces the layout of the original *Markdown_Droplet* (A4 landscape,
16 A7 pages per sheet, `4 x 2` grid) — verified in `tests/test_impose.py` against a
re-implementation of that placement — and generalises it to other page sizes and to
multi-sheet booklets (the first printed sheet is the outermost).

## Front ends

| start | what | measured |
|:--|:--|:--|
| `mdprint.cmd` (no arguments) or `python -m mdprint gui` | **Tkinter window** — native widgets, big square single-page preview (shows the print sheet, *all pages* to page through; optional auto-update), two preset lists (print set-up / look), a format sidebar with every look setting *and* the CSS variables, sheet-map canvas, threaded builds, control-sheet button, cache housekeeping, HiDPI-aware with its own icon | start + first plan **0.6 s**, edit → plan **2 ms**, keystroke returns in **0.9 ms** |
| `python -m mdprint build …` | CLI — scriptable, no window | — |

GUI layout (every border is a draggable sash):

```
┌ Live type (1:1) ──┬ Inputs ──────────────┬ Print sheet preview (all inputs combined) ─┬ Look (tabs) ──────────────┬ Output ───────────┐
│ the logical page  │ Output mode          │  ◀ Page 1/N ▶  Sheet/ (s)                   │  Type │ Page │ Blocks │   │ Imposition plan   │
│ at real size,     │ Presets · print setup│  Reading pages  Zoom:                       │  Style │ Document │ Vars  │  Sheet · Output   │
│ live while you    │ Presets · look       │  Fit / Width / Real / %                     │  ───────────────────────   │                   │
│ edit (on by       │ Style gallery        │  all pages ▢  Guides ▢                      │  Body text · Headings ·    │  Geometry         │
│ default)          │ Style list           ├─────────────────────────────────────────────┤  Paragraphs · Layout ·     │                   │
│                   │                      │ Geometry                                    │  Scaling · Lists · Code ·  │                   │
└───────────────────┴──────────────────────┴─────────────────────────────────────────────┴────────────────────────────┴───────────────────┘
Log                                                  Plan · Preview · Build · Type sample…
```

**Two separate previews, on purpose:**

* **Print sheet preview** (centre) — the *full imposed print sheet of all input files
  combined*, built with the real build path and cached by content + settings in
  `.cache/full_preview/` (the current preview plus two spares stay).  This is the complete
  publication: change a setting or type a character and the debounce rebuilds it once.
* **Live type (1:1)** — its **own left sidebar pane**: the logical page (columns applied,
  *no* imposition) at real size, default zoom *Real (4K 27″)*.  Page 1 is cut from the
  full preview's reader PDF, so it costs no second browser render.  Toggle it with the tick
  in its header or *View ▸ Live type pane*.

The right-hand **Look** column is a notebook: *Type* (Body text, Headings, Paragraphs), *Page*
(Layout, Scaling), *Blocks* (Lists, Code, Tables, Quotes & figures), *Style* (Style, Colour),
*Document* (Document, CSS) and *Variables* (the `--mdp-*` table, with **Name · Setting ·
Value · From** columns). **A tab builds when it is opened** — the sidebar is 118 rows of
widgets, and building them all at launch cost a third of the start path for tabs most
sessions never open.

*presets never mix*: the look presets (columns, body size) and the print set-up presets
(paper, imposition, output) live in two lists and apply through `kind`; choosing one half
never overwrites the other.  The default is `a4-4column` with A4.

The window is split along exactly one line: **everything that shapes the look** (style,
columns, type, text area, scaling, document, CSS plus the CSS variables) lives in the tabbed
Look notebook, and **the print set-up** (mode, paper, imposition, marks, output files) is in
the output column beside the plan.

The CSS-variables table at the foot of the sidebar lists every `--mdp-*` variable that can
apply, its effective value and **where the value comes from**: `setting` (the job/geometry
computes it — page size, margins, body size, …), `style` (the selected stylesheet declares it)
or `default` (neither sets it, so the shared base stylesheet `00_base.css` applies; shown in
grey). The summary line under the table counts each group, so a style that leaves a value to
the foundation is visible at a glance.

The desktop, CLI and HTTP service share the settings in `mdprint/fields.py`.
Use `python -m mdprint settings` to list them or `python -m mdprint explain content.columns`
to see how a particular value is resolved.

### Plan, build, and print

Open a Markdown file or change a setting to update the plan. In the Tk desktop,
**Auto-update** drafts the full combined layout after a short pause (500 ms by default).
The Qt workbench uses a first-sheet draft. When a source or setting changes,
the preview signals that the final PDF is out of date. **Build + preview** (Ctrl+B)
generates and opens the complete PDF in the preview pane. Use Ctrl+R to view the current
PDF or build it if the job has changed.

Right-click a setting or press Shift+F10 with focus in its control to choose **Explain setting**.
It shows the effective value and its source using the same logic as `mdprint explain`.
Dimension fields accept lengths such as `3mm` or `0.3cm`. An invalid value is highlighted
beside its field and blocks the next build while the last valid preview stays visible.

**Print** opens a confirmation showing the imposed PDF filename, printer, paper, copies,
and scaling. With a stale preview, **Rebuild and print** builds the current revision and
then opens that confirmation. The Windows shell fallback shows which values come from
the printer defaults.

**The type sample is its own window** (`Type sample…` in the action bar, *Build ▸ Type
sample*, **Ctrl+Shift+T**, Esc closes): the document's opening typeset with the current
stylesheet at 100 %, so a 7.5 pt body is 7.5 pt on screen.  It used to be the preview pane's
third source — selecting it *replaced* the sheet you were looking at and nothing re-rendered
while you kept editing.  Now it sits beside the pane, **live**: while it is open (and the
`live` box is ticked) it re-renders whenever the look or the document changes, including the
type-area guides at the logical page's geometry.  Its own budget stays at 3 000 characters —
a 1:1 sample is *one* page of type.

**Zoom and pan**: the preview starts fitted (page inside a square frame, *Fit*), and the
zoom box / `−` `+` / `1:1` buttons switch to fixed magnifications (50 % … 300 %; 100 % ≈ real
size at 96 dpi) or *Width* (fills the pane's width, scrolls vertically).  Zoomed in, the mouse
wheel scrolls, Shift+wheel scrolls sideways, dragging with the left or middle button pans,
Ctrl+wheel zooms a step, and the raster is re-rendered for the magnification actually shown (no
post-scaling blur).

**Spread & guides**: the **two pages side by side** toggle draws consecutive pages side by side
(stepping then moves a whole spread).  **Guides (type area)** overlays the type area — on
reader pages the margins and column rules exactly in mm; on print sheets each cell plus the type
area inside it, with the columns turned when the cell is rotated — and prints the numbers next to
the checkbox (`Margins 2/2/2/2 mm · 3 columns · reading page (exact)`).

**`ins PDF:` (dropdown next to the guides checkbox; `--guides-overlay LEVEL` on the CLI)**
stamps the same overlay into the built PDFs, in five steps: `off`, `area` (type area only),
`area+columns` (+ column rules), `area+columns+cells` (+ the blue cell outlines of a multi-cell
sheet) and `all` (+ mm rulers along the top and left edge).  The type area and rules are stamped
onto every *logical* page, so they appear in the imposed sheets and in `_Leseseiten.pdf` alike;
cell outlines and rulers belong to the sheet and are drawn there.  Screen and paper take their
rectangles from the same module (`mdprint/overlay.py`) and the per-cell rotation from the
imposition itself, so the preview cannot promise something the PDF omits — the dropdown literally
says which level the preview is showing (`… · PDF: area`), and both preview and PDF honour the
clicked level.  The build reports it as a warning: such a PDF is a control sheet, not the final
print.  Guides are **strokes only** — the mm numbers exist on screen but not in the PDF, because
text in the margin would land in the page's text layer and corrupt text extraction (a test pins
this down: `tests/test_overlay.py::test_overlay_never_adds_text`).

The window waits for a pause in typing before recalculating the plan. A worker thread
renders previews so you can keep editing.

## Serving the plan over HTTP — `mdprint serve`

The optional HTTP service returns plain text or JSON so a phone or tablet can
inspect a job and request a build.

```
mdprint serve thesis.md --port 8765
```

| Request | What comes back |
|---|---|
| `GET /` or `/text` | the plan as text — mode, paper, columns, pages, sheets, blank slots, font notes |
| `GET /plan.json` | the same as JSON; the imposition plan comes from geometry alone, so it is instant |
| `GET /set?content.table_rules=cols&sheet.running_head={chapter}` | applies settings through the field table, then reports the new plan |
| `GET /build` | renders and reports pages, sheets, seconds, engine, warnings and the markup statistics |
| `GET /pdf` | the PDF of the last build |

It binds `127.0.0.1` unless given `--host`, and says so on startup when it does not. The only
file it ever serves is the PDF it built itself, so a request cannot reach anything else. Before
the first `/build` the page count is a guess, and the plan says which guess:
`assumed (8) — GET /build to find out for real`, or `from the command line` after `--pages 16`.
An unknown setting is a 400 with a suggestion rather than a traceback:

```
$ curl -s "http://127.0.0.1:8765/set?content.table_rulez=cols"
--set content.table_rulez=cols: no such setting — did you mean content.table_rules?
```

## Presets

Use an **Imposition** preset for paper, duplex, folding, grid placement, and physical
marks. Use a **Style preset** for typography, columns, page margins, headers, numbering,
watermarks, and inline CSS. The job controls inputs, file paths, output options, and the renderer.

Older mixed presets appear in both pickers. Each picker applies the fields it owns.
Opening the store leaves the original mixed entries intact. To edit one group of a mixed
preset, select that group and use **Save as…** with a new name. A saved job still contains the
complete recipe.

User presets live in `%LOCALAPPDATA%/mdprint/presets.json` or under the platform configuration
directory. Set `MDPRINT_PRESETS` to choose another file. The store uses `output` and `format`
as the serialized kind names. Built-ins can be shadowed by user presets of the same kind.

Built-in presets and their kinds:

| preset | kind | what it sets |
|:--|:--|:--|
| `a4-1sheet` | output | **default print set-up** — A4 portrait, one page per sheet, single-sided, mode `pages` (legacy name `a4-1seite` still resolves) |
| `a7-booklet-a4` | output | A7 saddle-stitch booklet, 16 pages per A4 sheet (A4 landscape, duplex) |
| `a6-booklet-a4` | output | A6 saddle-stitch booklet, 8 pages per A4 sheet (duplex) |
| `a5-booklet-a4` | output | A5 saddle-stitch booklet, 4 pages per A4 sheet (A4 landscape, duplex) |
| `nup-4-handout` | output | 4-up handout, single-sided |
| `zine-a4` | output | one-sheet 8-page zine — use this for a PocketMod |
| `pocketfold-a4` | output | Pocketfold gate fold (A4 landscape, no cut) |
| `a4-4column` | format | **default look** — four text columns, body size 7.5 pt |
| `a4-2column` | format | two text columns, body size 7.5 pt |
| `a4-3column` | format | three text columns, body size 6.0 pt |

A fresh session combines `a4-1sheet` and `a4-4column`. It opens in single-sided A4
with **four text columns**.

Select a preset in its tab to see how many fields would change and how many pins would
block changes. **Details…** shows the current value and proposed value for each field.
**Apply** updates the job. **Save as…** captures the selected group, and **Update**
(Ctrl+Shift+S) writes that group back to the selected preset. The mode picker loads
the matching imposition while keeping the current style.

### Locking values ("pin")

Every option row in the GUI carries a small **pin** checkbox. Whatever is pinned there is
**never overwritten when a preset is loaded** — the preset wins for everything else, and the
log names the values it kept. The lock set is global, shown next to the presets (the count
and the field keys, *"3 pinned: content.columns, sheet.paper…"*) and stored in
`%LOCALAPPDATA%\mdprint\locks.json` (`MDPRINT_LOCKS` overrides the path), so it survives a
restart. *Release all locks* (button and menu) clears it.

CLI flags and `--set` supply explicit values independently of desktop pins.
Use `mdprint locks` to list or edit the desktop's pins.

### Window theme: light or dark

*Theme* in the menu bar switches the GUI between **light** (the default) and **dark** — both drawn by the
app, so the GUI looks the same on any Windows theme. The choice is remembered in
`%LOCALAPPDATA%\mdprint\gui.json`, and can be forced per start with `mdprint gui --theme light|dark`
(or `MDPRINT_THEME`). The title bar and menu bar belong to Windows and keep the system colours.
(The old Windows-native and Windows-classic themes were removed; a saved `native` or `classic` setting
simply opens as light.)

The preview pane shows the **full print sheet** (the imposed page — exactly what goes
on paper), which is also its **default source** and the first entry on its source bar;
switch to *Reading pages* for the reader copy (only offered once a build has written it —
otherwise the bar falls back to *Sheet*). The 1:1 **type sample** has moved out of the pane
into its own live window (see above). To the right of the preview sit two
full-height, resizable sidebars — **CSS options** (every look section plus the CSS variables) and
**Output options**, whose top shows the **imposition plan** for the first output sheet (pages 1–2).

**Why the pane is quick**: a raster is only computed when its file is missing or older than
the PDF, and *Fit* snaps the raster dpi to a 12-dpi grid so dragging a sash reuses one
raster instead of producing one per pixel of width (*Width* stays exact — it promises to
fill the pane).  The last six decoded page images are kept in memory, so zooming or paging
back and forth never re-reads a PNG from disk, and the neighbouring page is rastered in idle
time so `▶` only has to blit.  The pane deliberately does **not** hold the PDF open: on
Windows that locks the file, which would block a rebuild overwriting it or the user deleting
it.

### Fonts: search, installed, favourites

`Ctrl+T` (Styles → *Fonts…*) or the **Aa…** button beside *Font family* / *Monospace stack* opens the font
browser: every installed TrueType/OpenType family (bitmap and stroke fonts are left out — a browser cannot
print them), a live search (`seg ui` finds *Segoe UI*), a *Show* filter (all / ★ favourites / monospace /
serif / sans-serif / script / font folder), a preview in the selected face, and **Apply** to body text or
code. Click the ★ column (or `Space`, `Ctrl+D`) to mark a favourite; favourites are kept in
`%LOCALAPPDATA%\mdprint\fonts.json`, and one that is later uninstalled stays listed as *not installed*.

```
mdprint fonts seg ui                 # search installed fonts
mdprint fonts --mono --json          # monospace families with their CSS stacks
mdprint fonts --fav "Segoe UI"       # add a favourite        (--unfav to remove)
mdprint fonts --favourites           # list favourites
```

### Style swatches and the style gallery

The style list has a rendered **Style sample** underneath it: the built-in sample document
(heading, paragraph, list, quote, table, code) typeset in the selected style at the current
paper, columns and margins. A sample costs a full browser render (~1.8 s the first time) and is
cached by a key derived from style + settings, so **nothing renders by itself**: the pane shows
the cached sample if there is one and otherwise a hint pointing at *New*. Two opt-in switches
bring the old behaviour back — *automatic* follows the selected style again, *prepare all*
pre-renders the whole catalogue in the background (16 browser runs; that is what used to slow
startup down). *New* forces a re-render; `mdprint swatch` does the same from the CLI. Each
entry shows its **density** and recommended use (*Density n/5 · <usage>*, *Use: …*).

**Pick style…** (button, *Styles ▸ Pick style (gallery)…* or Ctrl+G) opens a gallery that shows
**all styles as swatch cards side by side** (5–6 per row on a full-screen window, reflowing on
resize) with family filter and free-text filter. Missing swatches are rendered one after another
by the same single worker that feeds the pane — nothing renders twice — and each card is filled
in as it arrives. Click selects (card highlighted, details below), double-click or *Apply*
applies the style, `Esc` cancels. Because the cards use the *current* paper, columns and margins,
the gallery answers "which style fits this job" rather than "what does the catalogue look like".

The CLI now takes explicit preset groups. Replace the former `--preset NAME` with
`--imposition NAME` or `--format-preset NAME`. To replay both parts of a mixed preset,
pass the same name to both flags.

```sh
python -m mdprint presets                       # list by kind
python -m mdprint presets --json
python -m mdprint preset-save my-style --kind style --columns 3 --body-size 8.5
python -m mdprint preset-save my-layout --kind imposition --paper A5
python -m mdprint preset-delete my-style
python -m mdprint preset-export share.json      # --name X to export a selection
python -m mdprint preset-import share.json      # --keep to leave existing intact
python -m mdprint build note.md --imposition my-layout --format-preset my-style
python -m mdprint cache                           # show the size, --prune / --clear
python -m mdprint locks --lock content.columns  # presets must not overwrite this field
python -m mdprint swatch --style swiss --out out/style-samples
```

## Options (all also available as CLI flags and as GUI fields)

**Any of them by name, from the command line** — `mdprint settings` lists every setting with
its kind and its choices (filter with `--tab`, `--kind`, `--grep`; `--keys` prints just the
names, for scripting), and `--set KEY=VALUE` sets one, coerced by the field's own declared
kind, so the CLI cannot drift away from the GUI:

```bash
mdprint settings --grep table          # what can I set about tables?
mdprint build doc.md --set content.table_rules=cols \
                     --set content.code_line_numbers=1 \
                     --set content.footnote_numbers=roman
```

An enum is checked against its choices, a number is parsed as a number, and an empty value
clears a nullable numeric field (how "let the stylesheet decide" is spelled). A typo is
answered with the near miss, not a stack trace: `--set content.table_rule=cols` →
*no such setting — did you mean content.table_rules?*

**Sheet / imposition** — paper (A4/A3/A5/A6/A7/Letter/Legal/Tabloid…), orientation,
pages per sheet, explicit rows/cols grid, duplex, flip edge (short/long), gap, gutter,
paper thickness (`--paper-thickness`, gives the spine estimate), booklet creep
(`--creep`) and signature length (`--signature`),
fold ticks / fold lines / cut lines / cell frames / crop marks, registration marks,
page numbers (center/outer/top/off), start number, watermark, blank cover page
(`--cover-page`), pad-to-even, reading-order
PDF, extra cut lines, and the **type-area guides overlay** (`--guides-overlay`, the GUI's
*Guides (type area)* checkbox with its *ins PDF:* level dropdown) which prints the type area,
the column rules and the sheet cells into the PDF as dashed guides for checking margins on
paper or in a viewer (the build warns that such a PDF is not for the final print).

The **Format** side of the window is grouped by *what you adjust*, not by where the value
lands: **Style**, **Layout**, **Body text**, **Headings**, **Paragraphs**, **Lists**,
**Code**, **Tables**, **Quotes & figures**, **Colour**, **Scaling**, **Document**, **CSS**.
An element's own multiplier and colour live with that element (headings own the heading
scale and heading colour, code owns the code scale and code background, and so on); only the
things that affect the whole sheet — global scaling, the four document inks — sit in
*Scaling* and *Colour*. 118 fields in all, 37 of them sliders.

**One row per field, help on hover.** A row is the label, the control and a small pin; the
help text is a tooltip (wrapped beside the control after a moment), not a permanent line under
every field — as a line it doubled the height of the sidebar. The pin is a faint `▪` in the
row's right corner that lights up amber when set (the row label goes bold too): a preset must
not overwrite a pinned value. A slider whose box is empty shows the number actually in force
in small grey type next to its ↺ button, so *empty = the style decides* is visible at a glance.

**Padding and margins: all the same, or four values.** *Cell padding*, *Code padding* and
*Quote padding* each offer a uniform mm slider plus a `T,R,B,L` box (comma or space
separated: one value = all sides, two = vertical/horizontal, four = top,right,bottom,left);
the `T,R,B,L` box wins when it is filled and also takes a hand-written CSS value
(`0.12mm 0.2mm`, `0.4em`, `inherit`). *Block spacing* sets the space around blocks (tables,
code, quotes, figures), and the page margins have had exactly this pair all along.

**Sliders.** A scaling value is a range widget with a number box beside it. The **box is the
source of truth**; dragging the slider writes the snapped number into it, and typing a number
moves the handle. An empty box means *the style decides* — that is the resting state — so the
handle parks at the value actually in force (read back from the composed CSS variables), the
hint names it (`0.34mm`, `1.13`) and the **↺** button puts it back. Dragging therefore always
creates an explicit override; to keep following the style, clear the box.

**Colour fields** carry a live swatch next to the box: any CSS colour is accepted (`#1f3a5f`,
`1f3a5f`, `red`, `rgb(31,58,95)`), the swatch shows what it resolves to, and a picker button
opens the system colour chooser. Values are injected into the generated `:root` block, so a
value that would break out of a declaration (it contains `;`, `{` or `}`) is dropped rather
than written — the stylesheet cannot be corrupted from a field.

**Layout / body text** — content columns (1–12, `0` = style default), column gap,
column rule (style/none/hairline/solid/dashed), column balancing, body size (pt),
leading, weight, body & mono font stacks, page margins (uniform or top,right,bottom,left),
paragraph gap, list indent/step, first-line indent, justification,
hyphenation, **measure** (extra `max-width` for text, e.g. `38em`), and **OpenType
features** (`font-feature-settings`, e.g. `tabular-nums, lining-nums`).

**Headings** — heading font (own stack or *inherit*), weight, line height, letter case
(style/uppercase/lowercase/capitalize), the gap below a heading, and the heading colour.
The scale ladder stays per level (h1…h6 multipliers in the style), the single *heading
scale* slider multiplies the whole ladder.

**Paragraphs · Lists · Code · Tables · Quotes** — per element: scale multiplier, and the
element-specific knobs — widows/orphans and first-line indent (paragraphs); marker glyph
(*style*, disc, square, `–`, `·`) and indent step (lists); wrap long lines, border
(style/none/left/full), tab width (code); cell padding, `table-layout` and *keep tables
together* (tables); quote indent and scale (quotes and figures). *Keep tables together* is a
CSS variable (`--mdp-table-break`); *each h1 on a new page* is **markup**, because a CSS
`break-before: page` on an `h1` is demoted to a column break inside the multicol container
(`main`) — the build emits the column-spanning break element before every chapter after the
first (the same element the ```pagebreak fence uses).

**Relative content sizing** — independent multipliers for headings, code, inline code,
tables, lists, quotes and images, plus code auto-fit (shrink long code lines to the
column, span all columns when needed, minimum pt, monospace advance ratio, or wrap
instead) and tab width.

**Table widening (graded spans)** — a table is widened to as many text columns as it is
wide: in a **4-column** layout a 2-column table spans **2** columns, a 3-column table
spans **3**, and a 4-column (or wider) table spans all **4**. A 1-column table always
stays inside its column. `span_min_table_cols` (default **2**) is the floor — raise it to
4 and only wide tables break out; `span_wide_tables = false` turns the widening off.
The rule lives in `mdprint/mdrender.py` `_tables()`.

Browsers only allow `column-span: all|none`, so a *partial* span is expressed as a width:
the table carries `.mdp-span` (breaks out of the column flow) plus `.mdp-span-N`, and the
CSS sets `width: calc(N * var(--mdp-column-width) + (N-1) * var(--mdp-column-gap))` — the
engine publishes `--mdp-column-width` for exactly this. Consequence worth knowing: the
widened table does **not** have text running beside it; the remaining column space on those
lines stays empty. The full-width case needs no width rule (`table { width: 100% }` already
spans the text). Rules ship in `00_base.css` *and* in the generated engine block, so they
work with or without the base stylesheet.

**Scaling with page size** — stylised as `scale = (page area / reference area) ** exponent`
(default exponent 0.25). Each style declares the paper its base sizes were tuned for
(`ref`), so a style that looks right on A7 also looks right on A4 without hand-tuning.
Disable with `--no-auto-scale`, override with `--scale 1.4`, or force a size with
`--body-size`.

**CSS** — the composed sheet is always `00_base.css` → style file → generated `:root`
overrides → your CSS. Override *anything* with `--css "…"`, `--css-file`, or
`--css-var name=value` (e.g. `--css-var mdp-accent=#b00`). `--font-dir` turns any
`.ttf/.otf` folder into `@font-face` rules; `--style-dir` points at your own style
catalogue (`catalog.json` + `*.css`, see `mdprint/styles/CONTRACT.md`). `--no-base-css`
and `--no-style-css` let you start from scratch. Each run also writes the composed
`.css` next to the PDF so you can keep editing.

**Content** — title block from YAML front matter (or verbatim / both / hidden),
document language (`--lang`, or the front matter's `lang:`/`sprache:` — drives hyphenation
and accessibility),
table of contents (h1–h3), section numbering, heading decoration (style/plain/none),
fenced boxes on/off, and **footnotes** (`[^1]` → real numbered notes at the end of the
document, with definition lists from `Term` / `: definition`; `--no-footnotes` keeps the
markers as literal text).  The visible label of a repeated reference stays the note number
(`[1]`, not `[1:1]`) while each reference keeps its own anchor and back-arrow.

**Combining files** — `--combine` (GUI field *Combine files*): all inputs are
built as **one** document, in list order, each file starting on a fresh logical page.
The first file's front matter becomes the document's title block and PDF metadata; later
files' front matter is dropped, their headings join the bookmarks.  The output is named
`NAME_gesamt_<mode>_<style>.pdf` (NAME = first file) — and `mdprint check --combine`
writes one control sheet for the whole thing.  Inside a single document a
` ```pagebreak ` fence forces a page break the same way.  Without `--combine`, every
input keeps getting its own PDF.

Combined builds are safe to run without `--out`: the PDFs and the saved job go to the
**first input's folder** (an explicit `--out` is still honoured).  Each chapter's relative
image links are resolved against that chapter's own folder *before* merging — including
`![[image.png]]` embeds and reference-style `[label]: pic.png` definitions — so two files
named `pic.png` in different folders stay two different pictures; a missing image is
reported as a warning naming the chapter and the reference.  A bundle (`--bundle out.zip`)
carries every chapter, its images and the job, and its `README.txt` lists every input in the
rebuild command.

## PDF extras: bookmarks and metadata

Every build writes an **outline (bookmarks)** and document **metadata**:

* The PDF metadata comes from your front matter first — `title`/`titel`, `author`/`autor`,
  `subject`/`description`/`untertitel`, `keywords`/`tags` — and falls back to the file name
  plus an mdprint line (`mode`, style). `creator`/`producer` name the toolchain.
* The **reading-order PDF** gets a flat outline of the headings (h1–h3) with their pages.
* The **print PDF** gets a tree: one node per printed face (`Sheet 1 · Front`,
  `Sheet 1 · Back`, …) with the chapters that land on that face nested underneath —
  so you can jump to a chapter in an imposed booklet instead of counting cells.

Heading pages are found by searching the *logical* pages for the heading text (in document
order, so repeated headings resolve to successive occurrences; a wrapped heading falls back
to a shorter prefix). A heading that cannot be located is left out rather than pointed at
the wrong page, and outline levels are flattened so the hierarchy is always valid.

### Table of contents with page numbers

`--toc` prints a table of contents from h1–h3; `--toc-pages` (or the **TOC page numbers**
field) adds the page each heading lands on:

```
python -m mdprint build note.md --toc-pages
```

A TOC lists every heading, so the *first* place its text appears in the rendered PDF is the
TOC itself — resolving pages from such a document puts every entry on page 1. The build
therefore renders once **without** the TOC to find the real pages, once **with** it to learn
how many pages it costs, and once again with the final numbers. That is two extra renders,
which is why it is off by default; the entry's page column is a fixed-width placeholder in
the earlier passes, so filling it in cannot shift the layout. Verified: TOC `Alpha 2 ·
Bravo 3 · Cygnus 4 · Delta 5` matches the pages those headings actually sit on.

## Sheet map as SVG — `mdprint plan --svg`

`plan` prints the imposition *without* rendering, and can write the sheet map as SVG:

```
python -m mdprint plan note.md --mode booklet --pages 16 --svg out/booklet.svg
python -m mdprint plan note.md --mode zine --pages 8 --svg out/zine.svg --svg-type-area
```

The SVG viewBox is in **millimetres** (1 user unit = 1 mm), so the file measures as it
prints and can be scaled 1:1 to paper — or sent to a plotter. It draws the sheet and cell
outlines, the page number in every cell, the fold creases (dashed grey) and the cut lines
(dashed red), plus a caption per face; `--svg-type-area` adds the type area and the column
rules. Pure geometry: no renderer and no PDF library are involved, so it costs milliseconds.

## Markdown dialects — GitHub and Obsidian

`mdprint` reads **GitHub-flavoured Markdown** and **Obsidian-flavoured Markdown** as well as
CommonMark, and `markdown_flavor` decides which: `auto` (the default) follows what the document
actually uses — a sheet with `==`, `[[` or `%%` is read as Obsidian (which is GFM plus its own
syntax), one with `> [!note]`, a task list or a `~~strike~~` as GitHub's — and `commonmark`
turns both off, which is how you find out whether a construct came from your document or from
the engine.

```markdown
> [!warning] Before you print this
> The gutter is 5 mm, not 8.

An ==important phrase== with a #tag and a [[Some note|wikilink]].

![[diagram.png|The wiring]]
![[Some note#The section that matters]]
```

| Reads as | Becomes |
|---|---|
| `> [!note]`, `[!tip]`, `[!warning]`, `[!caution]`, `[!important]`, plus Obsidian's names (`info`, `todo`, `success`, `question`, `danger`, `bug`, `example`, `quote`, …) | a styled callout, with the title on the marker line, nesting supported; an invented `> [!banana]` still prints as a neutral callout rather than vanishing |
| `==highlight==` | `<mark>` |
| `#tag`, `#nested/tag` | a styled tag |
| `[[Note]]`, `[[Note\|alias]]`, `[[Note#Heading]]` | the text it displays (the target is recorded, so you can see what was linked) |
| `![[image.png\|alt]]` | a normal image, so it gets the same caption, scaling and border as any other |
| `![[Note]]`, `![[Note#Heading]]` | the note, read and inlined — 3 levels deep, cycles stopped; a missing target prints `[embed: name]` and is reported |
| `%%comment%%` | dropped from the print (inline or block, never inside a code fence) |
| `- [-]` `- [/]` `- [?]` | cancelled, in-progress and question boxes |
| `^blockref` | dropped — scaffolding, not prose |
| bare URLs, and in the Obsidian dialect `--`, `...`, `"quotes"` | links; en dashes, ellipses, curly quotes |

Code fences are left **verbatim**: a `==`, a `%%` or a `![[…]]` inside one is text a reader is
meant to see, which is why the syntax is applied by parser rules and fence-aware passes rather
than one substitution over the document.

`--vault DIR` (or the *Vault folder* setting) is where `[[Note]]` and `![[Note]]` are looked
for besides the source file's own folder. Not typeset, and never silently: `$math$` and mermaid
fences stay code blocks, because a browser print path cannot render them.

## Styles

16 selectable styles in four families, each a complete design decision (typeface
class, heading system, column device, table and list treatment, colour, rhythm):

* **Technical** `01-ieee-compact` · `02-blueprint-nested` · `03-ledger-mono` · `04-signal-matrix`
* **Editorial** `05-journal-serif` · `06-gazette-four` · `07-pocket-reader` · `08-atlas-marginalia`
* **Swiss** `09-swiss-minimal` · `10-hairline-grid` · `11-condensed-index` · `12-tabular-report`
* **Expressive** `13-zine-punk` · `14-flashcard-large` · `15-terminal-sheet` · `16-boxed-modular`

Every style is a CSS fragment that only sets `--mdp-*` variables plus decoration rules,
so the GUI can retune it without editing files. Font stacks start with optional
dropped-in faces (Inter, Roboto Condensed, Linux Libertine, Go, Noto Sans Display
Condensed) and fall back to fonts that are installed on Windows.

## Files produced per input

```
NAME_<mode>_<style>.pdf           print-ready imposition (A4/A3 sheets)
NAME_<mode>_<style>_Leseseiten.pdf logical pages in reading order
NAME_<mode>_<style>.css           composed stylesheet (base + style + overrides)
NAME_<mode>_<style>_Montage.txt   assembly instructions (cuts, folds, duplex edge)
NAME_<mode>_<style>.job.json      the exact job, replayable with --job
```

The file names on disk keep their historic German stems (`_Leseseiten.pdf`, `_Montage.txt`,
`_Kontrolle.txt`, `_Kontrolle.pdf`, `mdprint-check/`, `NAME_<mode>_<style>_Leseseiten.pdf`);
they are data, not interface text.  A few status words are likewise still *accepted* as input
for backwards compatibility even though the interface shows the English ones: the guides level
`aus`, the scale mode `manuell`/`keine` and the zoom levels `Anpassen`/`Breite` all still load.

Existing files are never overwritten (`_2`, `_3`, … are appended). The source
Markdown is never modified.  Both PDFs carry metadata from your front matter and an outline
(bookmarks): the reading-order PDF lists the headings, the imposed one lists the printed
faces with the chapters nested underneath (see *PDF extras*).

## Machine-readable output — `--json`

* `build --json` (and `check`, `plan`, `serve`) reserve **stdout for exactly one JSON
  document**.  Progress, warnings, proof/bundle notes and the human summary go to stderr,
  with or without `--quiet`.  Parse `stdout` in one call; no slicing.
* A failed input in a batch is never silent: its row may have an empty `print_pdf` and an
  `ERROR:` warning in the JSON, and stderr always names it (`missing.md: FAILED — …`), even
  under `--quiet`.  The exit code is `1`; the other inputs still produce their PDFs.
  `print` with any failed input sends **nothing** to the printer and says so.
* `mdprint diff A.pdf B.pdf` is a **structural** check (page count, page sizes, embedded
  fonts, page-1 vector drawing count, extracted text).  Its JSON carries `scope.checked` and
  `scope.not_checked`; exit 0 means "no differences in checked properties", not "visually
  identical" — a red rectangle replaced by a blue one on page 2 passes this check.
* `mdprint watch --iterations N` returns the status of the **last attempt** (0 = the final
  build succeeded); an unbounded watch keeps going after a failed build and returns 0 on
  Ctrl+C.

## Control sheet — `mdprint check`

One command to sign a print job off before it goes to the printer:

```
python -m mdprint check note.md --imposition a7-booklet-a4 [--level all] [--json]
```

In the window the same thing is the **Control sheet** button (or `Ctrl+K`, or
*Build ▸ Make control sheet…*): it picks the overlay level from the row above the
action bar (default *as in the job*), runs the check in a worker thread, logs the verdict and
opens the finished report (*Open report*).  A failing sheet raises a warning and shows
`Control sheet: FAIL` next to the progress bar.

It builds the job **with the type-area guides overlay on** (default level `all`, i.e. rulers
included), proves the imposition, measures the result and writes a report.  Exit code is
`0` when everything checks out, `1` when a cell deviates or a page format mixes.

What it verifies — the same proof the `tools/check_imposition.py` helper runs, from one
implementation (`mdprint/check.py`):

* every sheet/face/cell really contains the logical page the plan claims (the text found
  inside the cell has to start with the text of the reading page; 180° placements are
  accepted either way round) — this catches mirrored backs, shifted signatures and
  off-by-one nesting;
* slots that the plan leaves empty are *empty* in the print (padding slots of a booklet
  count as blank, not as deviations);
* all pages of both PDFs have the same size (a mixed-format PDF never reaches a printer
  unnoticed here);
* the measured median type size, so a silent scale-down is visible.

What it reports: mode, style, sheet format and orientation, grid and cell count, duplex
and flip edge, logical page size, number of text columns with gap, column width, type
area, the four margins, body size (style setting and measured), typographic scale, page
counts (logical, padded, sheets, blank slots), print/reader page counts, the overlay level
and every warning the build produced.

Files land in `mdprint-check/` beside the job's output (`--out DIR` to override), so they
can never be mistaken for the deliverable:

```
mdprint-check/NAME_<mode>_<style>.pdf           the control sheet (overlay inside)
mdprint-check/NAME_<mode>_<style>_Leseseiten.pdf
mdprint-check/NAME_Kontrolle.pdf                one-page report with sheet thumbnails
mdprint-check/NAME_Kontrolle.txt                the same report as text (greppable)
```

`--json` prints the whole report as JSON (`passed`, `verdict`, `strict`, `findings`,
`cells.rows`), which makes the check usable in a script or a CI step.  With
`--fail-on-warning` the exit code is `1` for *any* warning as well — except the
type-area guides notice the check itself forces (that one is expected and never counts).

## Sending to a printer

`mdprint print FILE.md …` builds (every usual option and preset applies) and then sends the
*print* PDF to a printer at **100 % / actual size** on the job's paper (DIN A4 by default):

```
python -m mdprint print note.md --imposition a7-booklet-a4              # default printer
python -m mdprint print note.md --printer "HP LaserJet" --copies 2
python -m mdprint print note.md --show                             # print the command only
```

The PDF is already imposed and already sized, so nothing may scale it and the driver must not
add its own booklet mode.  Where **SumatraPDF** is installed those settings are fixed on the
command line (`-print-settings "1x,100%,paper=A4"` with `-print-to-default` / `-print-to NAME`);
otherwise the system print verb is used and the log states exactly what it could not guarantee.
In the window it is the action bar's **Print…** button, *File ▸ Print…* or **Ctrl+Shift+P**.

What the backends can actually control is checked before anything is sent:

* the Windows shell print verb cannot choose a **printer** or a **copy count** — a request
  with `--printer` or `--copies > 1` is refused with an actionable message (install
  SumatraPDF or print manually); a plain hand-off to the default printer is still allowed,
  and reported as "printer default / printer's own scale" rather than claiming 100 %.  The
  same policy covers `mdprint serve`'s `/print`.
* if the finished PDF page is **larger than the chosen stock** (a bleed or trim marks grew it,
  e.g. 216×303 mm on A4), the print is refused for both `--show` and a real dispatch: mdprint
  will not scale it to fit.  Print on larger stock at 100 % or export without bleed/marks.
  `mdprint plan --json` reports `trim_mm`, `media_mm`, `bleed_mm` and `crop_marks`, and its
  warnings say so too.
* `mdprint print --json` writes a versioned report: `{ "version": 1, "dry_run": false,
  "builds": […], "dispatch": […] }` — the build array keeps its old shape.

## Reproducible output

Two builds of the same input are byte-identical with `MDPRINT_REPRODUCIBLE=1` (or the
standard `SOURCE_DATE_EPOCH`):

```
MDPRINT_REPRODUCIBLE=1 python -m mdprint build note.md --out out/a
MDPRINT_REPRODUCIBLE=1 python -m mdprint build note.md --out out/b   # identical hashes
```

MuPDF otherwise writes the current time into `creationDate`/`modDate` and derives the
trailer `/ID` from the time — measured, those are the *only* differences between two
identical builds (118 bytes in the two `/ID` entries). With the switch on, the timestamps
are fixed and every trailer `/ID` is rewritten in place to a content-derived value (same
length, so no xref offset can shift). Useful for hashing output in CI or diffing a
regression.

## Printing

* 100 % / actual size, **no** "booklet" option in the printer driver (the PDF is
  already imposed), duplex over the edge named in the instructions.
* `booklet`: cut the sheets along the horizontal/vertical cut guides into folios,
  fold each folio down the middle, then nest the folios by the printed page numbers.
* `zine`: fold every crease, cut the dashed centre line, collapse the sheet like a
  concertina until page 1 is on the front. This is also how a **PocketMod** is folded —
  the PocketMod is this imposition, so there is no separate `pocketmod` mode.
* `pocketfold`: gate fold, no cutting — fold lengthwise, then widthwise, then bring the
  two outer arms inward (see `docs/folding.md` for the maps and their sources).

A job or preset that still says `mode: pocketmod` loads as `zine` (rotated to landscape
if needed) and says so in the validation warnings; see `spec.MODE_ALIASES`.

### Saddle-stitch creep, signatures and the spine

A folded signature pushes its inner leaves outward, so an untrimmed booklet no longer lines
up: the inner pages need to move toward the spine. Two fields cover it:

```
python -m mdprint build note.md --imposition a7-booklet-a4 --paper-thickness 0.10 --creep 1.2
python -m mdprint build book.md --imposition a7-booklet-a4 --paper-thickness 0.13 --signature 16
```

* `--paper-thickness MM` — one sheet (0.10 for 100 g/m²). It produces the **spine estimate**
  in `plan` and in the assembly instructions, and — if `--creep` is left empty — derives the
  creep as `(leaves − 1) × thickness`.
* `--creep MM` — the shift applied to the **innermost** leaf, in mm, toward the spine
  (0 = outermost, full value = innermost, interpolated by leaf depth). Cells left of the
  sheet's centre move right, cells right of it move left.
* `--signature PAGES` — booklet only: split a long document into signatures of N pages, each
  printed, folded and stapled on its own (rounded up to whole sheets). Every signature
  numbers its own pages — signature 2 repeats signature 1's layout plus the offset — and the
  creep depth restarts at each signature's outermost sheet. The last signature is padded
  with blank cells, never with invented page numbers.

Both are also reachable in the window (the same fields in the sheet options) and through a
preset/job replay.

## Watching a file — `mdprint watch`

```
python -m mdprint watch note.md --imposition a7-booklet-a4 --out out --interval 1
```

Builds once, then rebuilds whenever an input file changes (mtime or size), so the PDF
follows your editor. `--interval` sets the poll interval (floor 0.2 s), `--iterations N`
stops after N builds (used by the tests), Ctrl+C stops it. A failing build — a syntax
error, a job that cannot be imposed — is reported and *does not* end the watch; a file that
does not exist yet is waited for rather than treated as an error.

## Layout

```
mdprint/
  paper.py      paper formats, unit parsing, grid fitting
  spec.py       Job/ContentSpec/SheetSpec/CssSpec (JSON serialisable) + preset table
  presets.py    preset store: capture/apply, CRUD, rename, import/export, default job,
                and the lock set (which fields a preset may not overwrite)
  preset_scope.py  field ownership, preset composition and comparison
  typesetting.py   shared Markdown/CSS render path and raw PDF reuse
  setting_info.py  effective values and explanations for the GUI and CLI
  swatch.py     style swatches: sample document, cached one-page render + PNG
  geometry.py   page/sheet/grid/margin/scale resolution
  overlay.py    type-area guides overlay: type area/cells in mm + PDF stamp (preview shares it)
  check.py      `mdprint check`: imposition proof, measurements, one-page report
  printout.py   send the finished PDF to a printer at 100 % on a fixed paper
  keys.py       stable cache keys (blake2b; `hash()` is per-process)
  units.py      the one length parser (mm/pt semantics, shared by spec/geometry/CSS)
  styles.py     style catalogue, :root parsing, fallback style
  cssbuild.py   CSS composition (base → style → overrides → user CSS)
  mdrender.py   Markdown → HTML: frontmatter, TOC, code fitting, tables, tasks
  render.py     headless Edge/Chrome: warm CDP path + one-shot --print-to-pdf fallback
  warmbrowser.py one shared headless browser (CDP over a stdlib WebSocket client)
  cache.py      scratch-cache budget: stats, oldest-first prune, clear
  pdfops.py     size normalisation, page numbers, watermark, guides, marks
  impose.py     page maps + sheet rendering (all six modes) + instructions
  folds.py      verified fold templates and saddle signatures + simulator
  planview.py   ASCII sheet maps and geometry summaries
  pipeline.py   end-to-end build, outputs, doctor(), preview + page count
  cli.py        argparse front end (gui | build | print | plan | styles | presets |
                swatch | cache | check | doctor …)
  gui/          Tkinter window: app.py + widgets.py (form grid, sheet-map canvas,
                page preview, log), threaded builds, debounced previews, icon PNGs
  fields.py     shared field definitions, defaults and job access
  overrides.py  setting overrides for CLI and HTTP requests
  styles/       00_base.css, 16 style files, catalog.json, CONTRACT.md
tools/          check_styles.py · verify_outputs.py · check_imposition.py
                gui_shot.py / win_capture.py / gui_layout_check.py (window capture
                and objective layout measurement for verification)
                warm_probe.py (warm vs one-shot renderer) · preview_speed.py (start,
                plan, style samples: what the app renders and when)
pyproject.toml  PEP 621 metadata + the `mdprint` console script (pipx install .)
CHANGELOG.md    what changed per version
.github/        CI: browser-free suite on push, full Edge/GUI suite nightly
```

## Performance notes

* **One browser per process.** `render.py` prints through a single headless Chromium kept
  alive over CDP (`warmbrowser.py`), so a render costs ~0.7 s instead of ~1.9 s of browser
  start-up. Failures fall back to the one-shot `--print-to-pdf` path, and
  `MDPRINT_WARM_BROWSER=0` forces that path (used by some tests). The browser is per
  process, with its own profile under the cache, and is shut down on exit.
* **One page per preview.** `pipeline.render_first_page(pages=1)` trims the browser output
  to its first page: a dense A7 preview used to carry four pages into the pane.
* **Nothing renders style samples by itself.** A sample is a browser run (~2.4 s), so the
  pane shows cached samples and renders only on request (`New`, the gallery, *prepare
  all*) — the switches *automatic* and *prepare all* restore the old
  behaviour. `mdprint cache` shows what all of this leaves behind and prunes it.
* **The plan uses the real page count.** `pipeline.count_logical_pages` renders the whole
  document once (cached, ≤250 kB) so sheet counts and blanks are facts, not the old
  "assume 8 pages" guess; the GUI does it in the background and prefers the count a build
  just produced.

## Tests

```
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The [CI workflow](.github/workflows/ci.yml) lists the tests that run on every push.
The scheduled Windows run includes Edge rendering and Tk widget tests. The suite
covers geometry/grid selection, imposition invariants (nesting, mirrored backs,
compatibility with the original A7 placement), booklet creep and signature splitting,
the SVG sheet map, CSS composition and scaling, Markdown
rendering (footnotes, definition lists, page breaks, TOC page numbers), file combining,
fold maps, the
preset store (full-value apply, CRUD, shadowing, import/export,
the A4/1-page default), the CLI (`presets`,
`preset-save/delete/import/export`, `--imposition`, `--format-preset`, `check`, `--combine`,
`--fail-on-warning`), the watcher's change detection and failure tolerance,
the unit table and the Python 3.10 parse of every module,
the type-area guides overlay
(`parts`/level parsing, per-level drawing counts, the "guides never add text" invariant,
fold rotation agreement), PDF bookmarks and metadata (heading→page resolution including
repeated and wrapped headings, level flattening, sheet trees) and `mdprint check`
(imposition proof on synthetic sheets, padding slots counting as blank, report text/PDF),
plus end-to-end renders through headless Edge. The Tk tests use a hidden
window to exercise real widgets, threaded builds, rendered previews, preset management,
auto-preview scheduling, overlay levels, control sheets and editing latency.
