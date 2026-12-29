# mdprint — Markdown to print-ready PDFs (GUI + CLI)

**Read in one place:** [`docs/MDPRINT-COMPLETE.md`](docs/MDPRINT-COMPLETE.md) embeds all
hand-written project and root Markdown docs in an intelligent reading order with a
clickable, section-level table of contents (`tools/build_complete_docs.py` regenerates it).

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

## Style workbench (current)

The seven style ideas are implemented and documented in
[`docs/STYLE-SYSTEM-8-PLAN.md`](docs/STYLE-SYSTEM-8-PLAN.md):

- **Roles/groups** over all 138 variable-owning tokens (`mdprint/style_registry/`), grouped
  `:root` emission and Source/Group/Role views in the CSS workspace.
- **Style doctor**: Qt-free `mdprint/cssdoctor/` with stable codes, dry-run proof-digest
  fixes, CLI `mdprint css doctor [--json]` and a Diagnostics tab.
- **Inspector 2.0**: `data-mdp-role` selectors, Element/Tokens/Rules dock and undoable
  overrides via `JobDocument`.
- **Varsets**: five sparse variable-group scopes (Ink & paper, Type, Rhythm, Tables, Code)
  applied per-key through one undo.
- **Block patterns**: data-driven `mdprint/styles/patterns/` (tinted callout, ruled pull
  quote, stat strip), job schema **v3** with migration/backup, and a Patterns panel.
- **External CSS**: source-mapped diagnostics (`mdprint/css_sourcemap.py`) and a live
  debounced watcher with stale-result rejection.
- **Specimen gallery**: `mdprint/styles/specimen.md`, per-group cache keys, CLI
  `mdprint gallery --specimen --json`, and a Specimens tab in the Style Gallery.

Core pipeline packages `pipeline/`, `mdpasses/`, `impose/` and `pdfops/` are split behind
stable facades; Qt workbench controllers (`AppController`, `StyleController`,
`PreviewController`, `InspectorController`), `TaskService` and notification centre live
under `mdprint/qt_gui/`.

## Getting started

Use Python 3.10 or later. On Windows, double-click `mdprint.cmd` to install the
desktop dependencies and open the Qt window. To run from a source checkout in a
graphical session, create a virtual environment and install the Qt and renderer extras.

```sh
python -m pip install -e '.[qt]'
python -m mdprint gui examples/demo.md
```

For headless automation, run
`python -m mdprint build examples/demo.md --renderer auto --columns 4`.
The CLI and `serve` run without Qt. The portable Windows executable includes Qt.
See the [packaging instructions](docs/PORTABLE-EXE.md) and the [roadmap](ROADMAP.md)
for layout, missing desktop controls, and print verification.

## Plan, build, and print in Qt

1. **Add Markdown** or open a saved job. The plan immediately shows stock and the
   sheet grid. New jobs combine files in the order shown. Choose **Separate PDFs**
   to build the selected file. Use **Build › Build all separate PDFs** for the batch.
   **GitHub…** (also **File › Import GitHub repository…**) accepts a repository link
   such as `https://github.com/owner/repo` or `owner/repo`, or searches public GitHub
   repositories by words. Select one repository, or several (Ctrl/Shift-click) to combine
   their documents in order. Choose **README.md only** or **All Markdown files** (plus an
   optional branch—**Choose…** loads the repository's branches—and subfolder), optionally
   download referenced local images, and
   the fetched files are appended in order with combining enabled. Set
   `GITHUB_TOKEN` (or `GH_TOKEN` / `MDPRINT_GITHUB_TOKEN`) for private repositories or a
   higher rate limit; the token is never stored or printed. Cached downloads are reused
   offline when they match; tick **Refresh cached download** (or pass `--refresh` on the
   CLI) to fetch from GitHub again.
   **Style › AI style preset…** (also **AI style…** in the Style sidebar) turns a
   plain-language description into a previewed style preset. It calls an OpenAI-compatible
   chat endpoint; configure it with `MDPRINT_AI_API_KEY`, `MDPRINT_AI_BASE_URL` and
   `MDPRINT_AI_MODEL` (or `OPENAI_*`), or use a local Ollama server at
   `http://127.0.0.1:11434/v1`. **Generate 3 versions** always produces three alternatives
   and opens them in a side-by-side comparison with differences highlighted and a preview
   of the selected version; choose one, then save the preset. Press **Fetch models** to load
   model names from the endpoint's `/models` list, and save endpoint, model and API key as a
   named provider with **Save provider** (stored locally in `ai-providers.json`, never
   printed or copied into presets/history/bundles). After generating, add follow-up feedback
   and press **Refine style** to revise the chosen proposal. Choose a built-in **Prompt
   preset** to fill the brief, or open **History…** to reuse a previous generation (history
   keeps the last 20 and never stores API keys). The same integrations are available
   from the CLI: `mdprint github owner/repo --all --build OUT` (or several repositories:
   `mdprint github one/a two/b --all --build OUT`; add filters such as
   `--filter "docs *.md" --exclude node_modules,vendor --max-size-kb 100 --sort name`;
   also `--search QUERY`, or `--branches`
   to list branches) and `mdprint ai-style "warm academic handout" --pick 2 --save`
   (also `--list-prompts`, `--prompt-preset NAME`, `--history`, `--restore N`,
   `--provider NAME`, `--save-provider NAME`, `--list-providers`, `--list-models`).
2. **Choose Imposition and Style independently.** Search across settings and expand
   **Show all settings** for more controls. Right-click a setting for its effective
   value and source. Dimensions such as `3mm` or `0.3cm` are accepted. Invalid values
   stay highlighted beside their controls, and the last valid PDF stays visible.
3. **Build & preview** (Ctrl+B) saves the print PDF and opens the exact proof.
   The same action opens an already-current proof immediately. Use **Rebuild & preview**
   (Ctrl+Shift+B) to render again. Before
   a build, Auto draft shows sample reading pages after a pause. The plan gets page
   and sheet counts from the exact PDF. Ctrl+R refreshes the draft.
4. **Inspect the proof.** Use PDF search, bookmarks, thumbnails, and the linked sheet
   map. Select a preflight issue to open its PDF face or setting. For a low-resolution
   image, the sheet sidebar highlights its position. **Compare builds**
   opens the two most recent proofs with linked page and zoom controls.
   The sheet map draws trim, gutters, folds and cuts before a build. After a build it
   adds page placement, front and back faces, signatures, and assembly instructions.
   Press **F11** to hide the Documents and Settings panels for more preview space.
   Documents, Proof, Settings and Console are dockable panels: drag their titles to
   rearrange, dock, float or tab them, and toggle them from **View**. **View →
   Compact layout** (`Ctrl+Shift+C`) narrows the sidebars and shortens their labels
   for small screens. Named layouts are saved with **View → Save workspace layout…**
   and restored from **View → Restore saved layout…** (`Ctrl+Shift+1…9`) or by
   pressing 1–9 in **Manage workspace layouts…**. The current arrangement, active
   proof tab and open documents are auto-saved and restored after restart, including
   after an unexpected exit.
5. **Print** confirms printer, copies, physical stock, actual size, duplex edge, and the
   number of sheets required. For a stale proof, rebuild before confirming. When direct print is unavailable,
   open the saved PDF and apply those settings manually.

The Build menu can save CSS, job JSON, and assembly instructions with the next build.
Enable **Reading PDF** in Output to save a separate reading copy. The reading-order tab
is also available for imposed jobs when their reading copy is only needed for proofing.

### Stylesheet rendering and measured flow

All Qt jobs use the stylesheet renderers (Chromium/Edge by default, WeasyPrint as the
fallback, or Vivliostyle for measured multi-column flow). The former built-in Dense
renderer has been removed, so every style, CSS variable and colour setting now reaches
the proof.


Local PDF pages embed as figures with page selectors: `![Caption](report.pdf#page=2-4)`
or Obsidian `![[report.pdf#page=2|Caption]]`. Pages are rasterised and cached at
**PDF embed resolution (DPI)** (default 144); out-of-range pages are reported with warnings.

Obsidian transclusion supports block IDs (`![[Note#^block-id]]`) and heading ranges
(`![[Note#Heading#EndHeading]]`) in addition to whole notes, images and PDF pages.

Mermaid fences can render offline to cached SVG with a local `mmdc` CLI when **Mermaid
handling** is set to `image` (`MDPRINT_MERMAID_CLI` or PATH; otherwise the diagram falls
back to source with a warning). `image="diagram.svg"` in the fence info uses a supplied file.

Choose **Vivliostyle** in Output for a CSS-based layout with measured table spans.
Compact captioned tables can move to the foot of the same or following reading page.
Following paragraphs can use the remaining columns beside an inline table, with a
following heading kept with its opening block.
In **Style**, set **Wide-table flow** to **prose-below** to keep following text beneath
each wide table, or use **compact** to fill the space beside it. For a wide table continuing across
pages, the compact planner measures the rendered last fragment and performs one bounded proof retry
when that can improve density without losing verified rows or prose.
**View › Inspect text flow** shows the reading proof with column guides, text block outlines,
numbered PDF text order, or gaps in text and image coverage. The overlays are for review.
In **View › Inspect element**, a mapped Vivliostyle table cell shows its source file,
line, and column. **Open source row…** selects that row in a read-only Markdown view.
The **Preflight** panel also opens source rows for table findings. It distinguishes
unlocated rows, cell text that could not be verified, and text outside the reading page.
**View › Inspect element** lets you select text or images on the reading proof to see
their printed bounds, PDF type properties, or image pixel size.
During **Build & preview**, the progress bar shows the current PDF and build stage.
Combined documents count as one PDF and separate builds advance one PDF at a time.
Choose **Explain CSS** on a selected element to see the winning declaration, its
source, competing rules, and the reason it won. The inspector uses a Chromium
print-media draft with scripts and external loads disabled. The PDF supplies
printed bounds and fonts. **Edit CSS and sizing** opens the selector for editing.
Compare all reading pages and imposed faces before applying changes. The inline
editor supports undo.
**Style › Block layout and table panels** works on top-level Vivliostyle blocks.
Choose a block from the list or use **Block layout** on a selected proof element.
Set span and type limits, review both proofs, then apply and save the job.
**Inherit** removes the selected job override. The saved choices belong to the
document, outside both style and imposition presets. Run
`mdprint build --job packet.job.json --json` to reproduce them and read
`stats.block_layouts`. A changed block that no longer matches a saved choice
produces a Markdown warning. Identical blocks are distinguished by occurrence.

For a portable layout, put a comment on its own line with a blank line before
the block or its caption. The [four-panel example](examples/oversize-blocks.md)
combines annotations with a [saved job](examples/oversize-blocks.json). From
the repository root, run `mdprint build --job examples/oversize-blocks.json --json`.

```markdown
<!-- mdprint:span=2 panel_columns=2 repeat=1,2 decimal=3:dot,4:comma rows=keep -->

| Cell | Bench | Capacity | Drift |
|---|---|---:|---:|
| A01 | East | 2.81 Ah | +0,45% |
```

- Column numbers start at 1. Panels repeat the first column by default.
  `repeat=none` disables repetition. `panel_columns` counts data columns only.
  Use `panels=off` to disable splitting. `decimal=auto`, `dot`, `comma`, or
  `off` sets the whole table. A list such as `3:dot,4:comma` selects individual
  columns. Richly formatted values keep their original markup.
- `span=2` fixes the block at two columns. Add `max_span=4` to let it grow.
  For trees and listings, try `min_span=1 max_span=4 size_pt=7 min_pt=6 overflow=shrink`.
  The planner tries wider spans first. `overflow=wrap` permits breaking long
  lines. `overflow=stop` reports an impossible fit. For figures, `min_mm`,
  `width_mm`, and `max_mm` constrain image width.
- Saved job options take precedence over matching Markdown options.
- A **Styling workbench** dock at the bottom keeps styling interactive while you preview:
**Quick style** colours (swatch, hex, saved-value tooltips), type sliders (body size, line
height, heading scale); **CSS workbench** with the live variable table, override editor and
inline CSS; **Modules** for an ordered enableable stack with live preview; and **AI styles**
for three preview cards with an expandable comparison table and optional installation of
AI-suggested fonts.

**Style › Set Markdown block span** to write just a span back to the source.

The style gallery renders a sample with the active renderer before you apply a style.
Qt opens the reader and imposed sheets together and refreshes the full proof after
edits pause. **Build › Compare layouts for a sheet budget** builds temporary proofs for
nearby column counts and the type and spacing limits you set. Compare reading pages or
imposed faces side by side, jump to changed pages, and apply either layout. If every
candidate is over budget, a tighter trial needs your approval before it can be applied.
**Style › CSS workspace** shows declared values
and their sources, edits overrides, and exports the assembled stylesheet.
**Style › Set Markdown block span** writes a portable
annotation into the source. **Build & preview** saves the print PDF.
See the [Vivliostyle packaging instructions](docs/PORTABLE-EXE.md#vivliostyle-offline-runtime)
and [roadmap](ROADMAP.md).

In **Imposition**, use **Panel width**, **Panel height**, and **Panel fitting** to size the
finished piece independently of its stock. A booklet can end in a shorter signature.
Enable **Equal-sized signatures** when the last signature needs the same number of sheets.
In labels mode, **First label position** skips used positions and **Label contents** selects
repeated or one-per-page labels. These controls are also available through CLI `--set`.

Use **File › Print recipes** to save and reuse a style preset, an imposition preset,
an ordered stack of style modules, and a printer profile. The modules apply after
the full style preset in the order shown. Applying a recipe reads the current presets and
calibration, honors pinned settings, and selects the printer for print confirmation.
Recipes follow preset and module renames. If a custom preset is deleted, reopen the
recipe and choose a replacement. Use **Repair missing presets…** to review and replace
a shared missing reference across several saved recipes.
Use **File → Import presets…** to compare incoming settings and choose which presets
to add, keep, replace, or import under a new name. Replacing a compatible custom
preset preserves its links to saved recipes.
Choose **Compare proofs** to review the complete recipe before applying it.
**Highlight changed regions** marks differing tiles on the current reading page or
imposed face in paired thumbnails.
Use **Printer calibration** to update a named profile for future jobs.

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
| `GET /pdf` | the PDF of the current build, or 404 when a rebuild is needed |
| `GET /print` | sends the current built PDF using the configured printer and copies |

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

Open **Style → Modular style presets** to save or apply settings for tables, code,
blocks and figures, typography, or reading layout. The dialog previews each changed
setting, identifies the source of the proposed value, and preserves pinned values.
Choose **Compare proofs** to jump through changed, added, or removed reading pages
and imposed faces before applying the module. Modules leave other style settings, custom CSS,
file paths, and imposition intact. Saved modules use the same JSON import and export
as full presets.

```bash
python -m mdprint build document.md --format-preset a4-4column --style-module "Ruled tables" --style-module "Wrapped code"
python -m mdprint preset-save "My tables" --kind style --module tables --style-module "Compact tables"
```

The CLI applies modules in the order given after the full style preset. Explicit
build settings take precedence.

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
**Apply** updates the job. **Save as…** captures the selected group. The mode picker loads
the matching imposition while keeping the current style.

### Locking values ("pin")

Every option row in the GUI carries a small **pin** checkbox. Whatever is pinned there is
**never overwritten when a preset is loaded** — the preset wins for everything else, and the
log names the values it kept. The lock set is global, shown next to the presets (the count
and the field keys, *"3 pinned: content.columns, sheet.paper…"*) and stored in
`%LOCALAPPDATA%\mdprint\locks.json` (`MDPRINT_LOCKS` overrides the path), so it survives a
restart.

CLI flags and `--set` supply explicit values independently of desktop pins.
Use `mdprint locks` to list or edit the desktop's pins.

### Theme and fonts

Start with `mdprint gui --theme dark` or `--theme light` to set the remembered theme.
Use `mdprint fonts` to search installed fonts and manage favourites.

```
mdprint fonts seg ui                 # search installed fonts
mdprint fonts --mono --json          # monospace families with their CSS stacks
mdprint fonts --fav "Segoe UI"       # add a favourite        (--unfav to remove)
mdprint fonts --favourites           # list favourites
```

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

When a legacy combined preset replaces a style or imposition preset through the CLI,
only settings from the destination scope are imported.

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
PDF, extra cut lines, and the **type-area guides overlay** (`--guides-overlay` or the matching setting in the Style tab) which prints the type area,
the column rules and the sheet cells into the PDF as dashed guides for checking margins on
paper or in a viewer (the build warns that such a PDF is not for the final print).

The Qt settings panel groups imposition, style, and output separately.
The controls accept units and give field-specific help on hover. Use the pin beside
a field to protect it when you apply another preset.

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

The [GitHub and Obsidian sample](examples/github-obsidian-markdown.md) contains paired
examples of dialect syntax, including supported print forms, source fallbacks, and
intentionally missing attachment references. Choose **Both** to exercise both dialects.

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
for besides the source file's own folder. Document settings individually control tables,
task boxes, alerts, wikilinks and transclusions. Math can use MathML in a compatible
renderer. Mermaid can use a supplied static image, such as a fence with
`image="diagram.svg"`. Both offer source, hide, or report. Report keeps the source visible
and adds a build notice. Local Obsidian media
attachments can be printed as links, kept as source, or hidden.

In **Code** settings, set a separate font stack and point size for block code, or a
default Pygments lexer for unlabeled fences. The existing monospace stack sets inline
code and the block fallback. Fences labeled `ascii`, `asciiart`, or `ascii-art` use the
ASCII-art wrapping setting and skip syntax coloring to preserve the drawn grid.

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
python -m mdprint print note.md --set sheet.bleed_mm=3mm --stock A3              # larger physical stock
python -m mdprint print note.md --show                             # print the command only
```

The Qt **Print** action and `mdprint print` use SumatraPDF on Windows or CUPS
on Linux and macOS. The adapters request actual size, printer stock, copy count,
and simplex or duplex with the selected edge. Windows' generic shell handoff
cannot express those settings. Open the saved PDF to print manually.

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

Builds once, then rebuilds whenever an input **or any dependency** changes: Markdown
chapters, referenced local assets/embeds/links, recursive local CSS `@import` files,
style/font/vault folders and the loaded `--job` file. Missing dependencies stay in the
snapshot, so a file that appears later triggers a rebuild. `--settle SECONDS` (default
0.2) coalesces rapid editor saves; each trigger is logged, e.g.
`--- build 2 — 12:04:11 — pic.png (asset) appeared ---`. Generated output under `--out`,
bundles and saved-job files are ignored so a build cannot trigger itself.
`--interval` sets the poll interval (floor 0.2 s), `--iterations N` stops after N builds
(used by the tests), Ctrl+C stops it. A failing build — a syntax error, a job that cannot
be imposed — is reported and *does not* end the watch; a file that does not exist yet is
waited for rather than treated as an error.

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
  qt_gui/       Qt window, settings, PDF navigation, proof and print confirmation
  fields.py     shared field definitions, defaults and job access
  overrides.py  setting overrides for CLI and HTTP requests
  styles/       00_base.css, 16 style files, catalog.json, CONTRACT.md
tools/          check_styles.py · verify_outputs.py · check_imposition.py
                warm_probe.py (warm vs one-shot renderer)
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
* **The plan uses geometry immediately.** The desktop renders a small typography draft
  after a pause. Exact page counts and sheet placement come from the finished PDF.
* **Shared render cache.** A logical render can be reused when the inputs, typesetting,
  and local resources are unchanged. `mdprint cache` reports scratch storage use.

## Tests

```
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The [CI workflow](.github/workflows/ci.yml) lists the tests that run on every push.
The scheduled Windows run includes Edge rendering. Qt workflow tests run offscreen. The suite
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
plus end-to-end renders through headless Edge.
