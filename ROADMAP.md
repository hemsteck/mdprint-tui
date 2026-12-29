# mdprint feature roadmap

Print Markdown packets in as few physical sheets as practical while preserving legibility, source order, table rows, and code. Use Qt for **Plan → compare proofs → build → print**. Keep the CLI and `mdprint serve` available for automation. Style presets own logical margins, typography, and CSS. Imposition presets own stock, duplex, folding, and physical marks. A print recipe references the two presets, an ordered style module stack, and a printer profile.

See the [missing features catalog](MISSING-FEATURES.md) for user priorities, researched alternatives, and acceptance checks.

Active combined programme (goal + ordered plan): [docs/HERMES-GOAL-STYLE-SYSTEM-8.md](docs/HERMES-GOAL-STYLE-SYSTEM-8.md) and [docs/STYLE-SYSTEM-8-PLAN.md](docs/STYLE-SYSTEM-8-PLAN.md) — seven style ideas (role layer, variable doctor, Inspector 2.0, varsets, block patterns, live external CSS, specimen gallery) paired with the compatible system rewrite (`JobDocument`, controllers, `TaskService`, registry extraction) and modularisation sweeps (`pipeline.py`, `mdpasses.py`, `impose.py`, `pdfops.py`, `cli*.py`, `window.py`, `settings.py`, `proof_work.py`, `fields.py`, `presets.py`) behind stable facades.

Also active: [docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md](docs/HERMES-GOAL-UI-MODULAR-TABLES-VIVLIOSTYLE.md) and its [ordered plan](docs/UI-MODULAR-TABLES-VIVLIOSTYLE-PLAN.md) — all slices delivered: Layout/Design right sidebars, compact density/style cleanup, measured auto table columns with refined table/span controls, Vivliostyle flow panel in a split bottom bar, off/compact/verbose sheet identification overlay (verbose default), cleaned mdprint skills, combined `docs/MDPRINT-COMPLETE.md` reading order with TOC, and CSS grouping/expanded defaults + StyleBot block editor. Full suite 1481 tests OK; ruff/audit clean; no portable rebuild.

**Active top-level goal (2026-12-29, user instruction):** [docs/HERMES-GOAL-CODEBASE-RENEWAL.md](docs/HERMES-GOAL-CODEBASE-RENEWAL.md) + [ordered plan](docs/CODEBASE-RENEWAL-PLAN.md) — full-codebase inspection, aggressive clutter/dead-code pruning, from-scratch rewrites of all samples, tests, roadmaps and Markdown docs, and five net-new CLI features (`health`, `samples`, `find`, `tidy`, `docs`) with zero functionality loss.

Also queued behind renewal: [docs/HERMES-GOAL-DENSE-TABLES-CONTINUATION.md](docs/HERMES-GOAL-DENSE-TABLES-CONTINUATION.md) + [ordered plan](docs/DENSE-TABLES-CONTINUATION-PLAN.md) — continuation-page companion prose, mixed-width bands, measured gap-fix before/after trials, measured budget ranking metrics, and rejected-placement layout trace.

Also open: [docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md](docs/HERMES-GOAL-VIVLIOSTYLE-PRODUCTION.md) and its [ordered plan](docs/VIVLIOSTYLE-PRODUCTION-PLAN.md) — remaining production-hardening items; its P1-1 partial-gap items are owned by the queued dense-tables goal.

## Current baseline

GitHub import (2026-12-24): composable Markdown filters (path/text/glob include, subfolder/recursive scope, Markdown/text toggle, default+editable excludes, min/max size, sort, live counts, select-all-filtered, remembered filter + named presets, filter-aware cache, CLI/JSON parity) are available in the dialog and `mdprint github`.

Style-system subsystem (2026-12-24): role registry and Role views, style doctor
(`mdprint css doctor` + Diagnostics tab), Inspector 2.0 dock, sparse variable-group
presets, data-driven block patterns with schema v3, external-CSS source map/watcher,
and the cached specimen gallery (CLI `mdprint gallery --specimen --json` + Style Gallery
Specimens tab) are implemented and covered by tests. Core `pipeline.py`, `mdpasses.py`,
`impose.py` and `pdfops.py` are split into packages behind stable facades; the Qt
workbench has `JobDocument`/controller/TaskService rails and `window.py` is 455 lines.

| State | What is available |
|---|---|
| Integrated workbench | Qt uses stylesheet renderers. Vivliostyle provides measured wide-table spans, compact and prose-below layouts, adjacent-page table floats, and Markdown span annotations. Auto, Chromium, and WeasyPrint remain available. Qt has grouped Style and CSS controls, an embedded variables inspector, inline editing, a rendered style gallery, font search, a live 1:1 reading pane, GitHub import (repository link or search, README or all Markdown files with local images), AI style presets from a plain-language description, offline Mermaid SVG rendering, and local PDF page embeds with page/range selectors. The code and proof tools use the stylesheet rendering path. |
| Proof and file handling | Qt combines or separately builds Markdown files, opens linked reader and imposed views, shows stale state and preflight findings, and can inspect column guides, text blocks, PDF extraction order, and gaps. The workbench also has recent jobs, preset rename/delete/import/export, opening the current print PDF, sheet-map SVG export, rebuild-bundle export with a versioned digest manifest, and **File → Open rebuild bundle…** review/extract. |
| Print | The current confirmation shows stock, copies, sheet use, duplex edge, and scaling. Named recipes resolve separate style and imposition presets and printer profiles. Saved printer offsets and a duplex test PDF provide the starting point for registration. |
| Budget comparison | Vivliostyle renders candidate reading and imposed PDFs, lists changed pages, and asks for approval before applying a tighter trial. |

The integrated Linux workbench retains the grouped style sidebar, live 1:1 proof, modular presets and recipes, and the CSS workspace. Qt workspace layouts support named quick restore (`Ctrl+Shift+1…9`), compact layout (`Ctrl+Shift+C`), draggable/tabbable Documents, Proof, Settings and Console docks, and crash-safe autosave of arrangement, active proof tab and open documents. Packaging and physical printing on Windows remain release checks.

## Next release · Layout, Markdown, and CSS

The editing loop is **Inspect element → adjust size or style → compare the proof → apply**. Keep the final print PDF as the source of truth for measurements and sheet counts. Use the same parsed blocks and source locations for the inspector, the Markdown feature report, and the layout planner.

### 1. Inspect an element on the page

**Available.** Open **View → Inspect element** in Qt and select a text run or image on the reading proof. The inspector shows its measured bounding box and page coordinates. Text exposes the PDF font, size, and color. Images expose their pixel dimensions. Arrow keys move through the page’s inspectable elements. The inspection overlay stays outside the print PDF.

**Table source links.** On a Vivliostyle reading proof, click a mapped table cell and choose **Open source row…**. The inspector gives the original filename, line, and table column, and selects the row in a read-only Markdown view. This covers single files and combined chapters, including continued tables and repeated headers. Proofs with expanded note transclusions or corrected page geometry have generic element inspection available.

**Table preflight.** For mapped Vivliostyle tables, Qt reports unlocated rows and cells by Markdown line, uncertain text extraction by cell, and measured text outside the reading page. The panel offers a source jump and opens an imposed face when its reading page is known. Printing preserves the existing review prompt for content findings.

**Now.** Choose **Block layout** or **Explain CSS** on the reading proof. The first opens job-local constraints and full proof comparison. The second traces the selected element in a print-media draft.

**Next.** Preserve source provenance through note expansion and extend the table mappings to other block kinds and imposed sheet faces. Link fragments from the same source block. Show planned constraints beside measured dimensions and explain keeps, wraps, clipping, and empty space. Label details inferred from PDFs separately from renderer-provided facts.

**Acceptance.** Click a continued table row and an embedded callout in a combined packet. Each selection finds its original source, the other proof fragments, and the correct sheet face. Selection stays accurate at every zoom and for rotated pages. Changing the proof invalidates obsolete selections.

### 2. Advanced sizing for all content

**Available on Vivliostyle.** [The panel and code example](examples/oversize-blocks.md) uses ten source columns, two repeated identifiers and a three-column directory tree. See the [usage guide](README.md) for the annotation syntax, Qt controls and CLI replay. Saved job choices override the matching annotation properties.

Provide book-wide defaults, defaults by element kind, and optional per-block overrides. A sizing control should expose a preferred value, an allowed minimum and maximum, and what the planner may do when the value cannot fit. Use physical units where a print dimension matters, relative units where type scaling matters, and column spans for the page grid. Keep requested and measured values visible together.

| Elements | Sizing and layout controls |
|---|---|
| Paragraphs, headings, quotes, callouts | Type size and minimum, line height, text measure, first-line and hanging indents, padding and spacing, column span, widows and orphans, keep rules, line breaks, and hyphenation. Provide level-specific heading sizes, per-callout overrides, and sizing for nested content. |
| Ordered, unordered, definition, and task lists | Type size, marker width, nesting indent, item spacing and line height, tight or loose spacing, wrapping of long items, and page-break rules. Keep markers and items aligned across continuations. |
| Tables and cells | Auto or explicit column span, table width, column and cell width limits, type floor, padding, wrapping and alignment, repeated headers, row splitting, caption position and size, and whether following prose can occupy adjacent columns. Compare wrap, widen, and shrink before applying a choice. |
| Inline code, fenced code, and folder trees | Separate type sizes and floors, tab stops, line spacing, padding, wrap or shrink limits, span, line-number width, horizontal alignment, and split rules that retain indentation. |
| Images, figures, linked media, and diagrams | Natural size, width and height caps, span, aspect ratio, contain or crop, raster resolution or scale, figure padding, and caption size and placement. Allow float and keep behavior to be set independently. |
| Math, links, tags, highlights, and inline marks | Inline versus display sizing, equation limits and overflow handling, emphasis without unwanted line-height growth, and word-break behavior for long links, tags, identifiers, and unit values. |
| Footnotes, sidenotes, captions, and contents | Separate type floors, leading and spacing, note width and placement, marker and leader widths, indentation, and keeping each note or caption with its reference or figure. |
| Embedded notes, HTML blocks, collapsible sections, and separators | Inherit type and measure from the host or set scoped overrides. Control indentation, open or closed print style, thickness and gaps for dividers, and break behavior for embedded blocks. Apply the same sizing rules to recognized children. |

Store a per-block override in an explicit Markdown annotation or a job-local override, with a choice in the UI and a preview before any source edit. Use `inherit` and `auto` consistently. Show the effective value and its layer. Offer a reset for a single property, a block, or the document’s temporary layout overrides. Resolve constraints before rendering and name the affected block when the minimum type size, available width, or permitted break rules make the request impossible. Sizes belong to the style and logical document. Paper stock, fold, duplex, and physical marks stay with imposition.

**Acceptance.** A combined packet exercises every element family with its default and at least one override. A constrained table gains a column or wraps before it shrinks below the chosen type floor. Every table row, code line, caption, and navigation target remains findable in the proof. Save, reopen, and build the job from the CLI with equivalent sizes and page placement.

### 3. Edit and diagnose CSS in Qt

**In Qt.** Use **View → Inspect element → Edit CSS and sizing** to select a mapped table cell or unique block. Under **Sizing**, find matching rules and add a scoped override. Use **Compare draft proof** for all reading pages and imposed faces. Review page changes before applying. The selector follows the HTML structure and can change after a source edit.

**Module CSS.** Choose a scope in the CSS workspace. Enter declarations such as `--measure: 8pt; font-size: var(--measure)` for the whole scope or rules such as `td { padding: 1mm }` for individual listed elements. A later module supplying CSS for the same scope replaces that scope’s CSS. The module CSS pin protects all scopes. Review changes in **Print recipes → Show setting sources**. The library stores up to 25 previous versions per user style or module.

**Typography.** Under **Body text**, enter axes such as `wght=450, wdth=95` and language overrides such as `de=auto, en=manual`. Under **Headings**, enter space above and below each level, for example `2mm 0.5mm`. Check the result in **View → Renderer support and PDF fonts**. The mixed-script fixture moved H2 by about 22 pt and rendered red 13 pt table text in both Vivliostyle and WeasyPrint.

- **From element to rule.** From an inspector selection, show the matching editable rule, computed value, and winning declaration where the renderer exposes it. Include selector, file and line, inheritance, specificity and priority, and applicable print media or page rules. Keep the current declared-variable table useful for job-wide editing.
- **From rule to proof.** Provide an editor with line numbers, search and replace, completions for variables and properties, color and unit controls, undo, and file reload conflict handling. Distinguish the editable job override, preset CSS, and external CSS from generated and packaged stylesheets. Offer a scoped override for the selected block without modifying a source stylesheet automatically.
- **Preview and apply.** Parse locally, highlight malformed CSS, missing fonts or resources, unsupported print selectors, and declarations that alter page boxes or conflict with sizing floors. Debounce edits and retain the prior valid reading and imposed PDFs until the replacement finishes. Compare selected regions and sheet counts before applying. Export assembled CSS or save the editable rules to the job or style preset.
- **Verify with the actual renderer.** Where computed or paged values are unavailable, show declared values and measured output with their provenance. Keep CSS and asset resolution consistent for a Qt build, the saved CLI job, and an extracted rebuild bundle. Let users examine the source of a discrepancy when Chromium, WeasyPrint, or Vivliostyle place a block differently.

**Acceptance.** Select a table cell affected by an inherited CSS variable and a print rule, edit its padding, see the resulting width and any changed sheets, then revert. Invalid edits leave the last usable proof visible. The same saved CSS affects the standalone CLI build.

### 4. GitHub and Obsidian Markdown profiles

The current parser already has dialect selection and several corresponding features. These include GFM tables, tasks, strikethrough, links, and alerts, plus Obsidian wikilinks, note and image embeds, highlights, tags, comments, callouts, and task states. Build a verified support matrix from the published syntax rather than counting a feature solely because it parsed successfully. Audit baseline CommonMark, the formal GFM extensions, GitHub’s additional rendering features, Obsidian’s core syntax, and supported built-in embed types separately.

| Coverage | Options and print behavior to ship |
|---|---|
| CommonMark | Verify headings and IDs, paragraphs, breaks, nested lists and quotes, reference and inline links and images, fenced and indented code, escapes, entities, thematic breaks, and raw HTML. Add a report for ambiguous constructs and validate links through to PDF destinations. |
| GitHub Flavored Markdown | Verify table alignment, escaped pipes and pipes in code spans, extended autolinks, strikethrough, nested task lists, and tag filtering. Add options for checkbox appearance and unchecked, checked, or hidden tasks. |
| GitHub rendering features | Handle footnote references and backlinks, alerts, anchors and section links, emoji shortcodes, and related issue, pull request, commit, and user references. Resolve repository-relative references when a repository base is supplied, with a readable fallback for missing context. Offer site-style versus plain print presentation where useful. |
| GitHub rich blocks | Add print choices for inline and display math, Mermaid, GeoJSON, TopoJSON and STL blocks, collapsible HTML, screenshots and figure captions, and code highlighting. Use static figures or readable source fallbacks for interactive content and preserve captions and dimensions. Cover supported HTML attributes and element handling with fixtures. |
| Obsidian links, metadata, and embeds | Verify aliases, headings, block IDs, relative and vault links, image dimensions, YAML properties and tags, note and block transclusion, and PDF page references. Handle duplicate note names, missing targets, cycles, and same-name assets across chapters. Surface unresolved embeds with their source locations. |
| Obsidian formatting and media | Verify callout aliases, nested and foldable callouts, tasks and custom states, comment handling inside code spans, highlights, tags, footnotes, tables, LaTeX, and Mermaid. Define static print forms for images, PDFs, audio and video, and separately inventory core app embeds such as Canvas and Bases. Track community plugin syntaxes as named extensions with explicit support status. |

Keep **Auto**, **CommonMark**, **GitHub**, **Obsidian**, and **Both** as profile choices. Offer overrides per feature for **Render**, **Show source**, **Hide** where hiding is intentional, or **Report** for review. In mixed packets, show the detected profile and feature choices per chapter. Add a preflight Markdown report of parsed, preserved, unresolved, and unsupported constructs with links to the source file and line. Keep code, escaped syntax, and comments distinguishable through the parsing pipeline.

**Acceptance.** Maintain a fixture and expected output for every row of the detailed feature matrix, including nesting, malformed input, and conflicting dialect syntax. Test both profiles and mixed mode on the same packet. Verify that every supported construct prints or follows its selected fallback explicitly, and that running the same job from Qt and the CLI yields equivalent content.

### Implementation order

1. Add source locations to the integrated proof inspector and define the sizing schema and Markdown support matrix.
2. Ship the first end-to-end loop for one table, one image, and one code block. Inspect, select a sizing constraint, edit a scoped CSS rule, compare, save, reopen, and build from the CLI.
3. Extend the loop across the sizing families, add element-level CSS diagnostics, and fill gaps across continued tables without losing rows or reading order.
4. Close core Markdown coverage gaps first, then add offline-capable math, diagrams, and static media representations. Run renderer parity and packaging checks on the combined regression packet.

Markdown scope references [GFM specification](https://github.github.com/gfm/) · [GitHub writing docs](https://docs.github.com/en/get-started/writing-on-github) · [Obsidian syntax](https://help.obsidian.md/syntax) · [Obsidian embeds](https://help.obsidian.md/embeds).

## Implementation audit

The Linux integration audit reproduced existing caption extraction, imposition verification, spacing, font discovery, and PDF golden failures on the pre-merge branch. Broad discovery reached the Vivliostyle rendering tests before its time limit. Focused runs cover the integrated Qt workbench, CSS settings, preset precedence, and Vivliostyle rendering. Separate Vivliostyle PDF checks verified MathML fractions and superscripts and measured the ASCII-art font at 9 pt.

| Area | Verified in this pass | Remaining work |
|---|---|---|
| Sizing | The CSS workspace generates scoped width, height, min/max, font-size, line-height, spacing, padding and margin declarations. Content presets and custom selectors use the same stylesheet path. | Top-level blocks have job-local constraints keyed by content and occurrence. Extend identity through edits and add nested layout controls. |
| Proof and CSS | Mapped cells and unique text selections can open a scoped selector. The CSS editor shows source lines, Chromium print-media values, and full reading and imposed proof comparisons. | Verify paginated cascades and map ambiguous selections through structural edits and embedded notes. |
| Markdown | Separate settings control GFM tables, task boxes and alerts, and Obsidian wikilinks, comments, transclusions and local attachments. MathML, static Mermaid image substitution, and source, hide and report policies are available. | Verify MathML across the supported renderers. Automatic offline rendering of Mermaid source remains open. Local media produces links. PDF-page embeds, rich media snapshots, block-target transclusion, and the complete published syntax matrix remain open. |
| Build progress | Qt shows the active build stage and document number, including separate-file batches. The previous proof remains visible during the build. | Expose renderer progress within long pagination stages where the selected engine provides it, and cancel a build without replacing the current proof. |
| Code | Code blocks have a separate font stack, point-size override and fallback lexer. Dedicated ASCII-art fences can preserve horizontal alignment and bypass syntax coloring. A Vivliostyle PDF verified the requested 9 pt size. | The planner measures available font files. Verify substitutions and tree lines at fragment boundaries. |
| Modular style presets | Qt saves table, code, blocks and figures, typography, and reading-layout modules. Linked proofs flag changed, added, and removed pages, and can highlight changed regions in paired thumbnails. Recipes follow renames and preview bulk repairs for deleted references. The import review compares settings and offers a choice for each name collision. | Saved jobs include recipe source traces. Add a comparison tolerance and jump from a changed region to its source block. |
| Integration | The grouped sidebar, live 1:1 pane, preset lists, proof inspector, budget trials, and recipe comparison coexist with the stylesheet renderers. | Verify the packaged desktop on Windows and check print calibration on a physical duplex device. |

## Related roadmap and release work

### 0. Verify the integrated workbench on Windows

- Check the grouped sidebar, embedded variables inspector, live pane, preset lists, and budget comparison in the Windows package. Verify that open previews allow a built PDF to be replaced.
- Keep the user's renderer selection explicit and show the actual engine and version on the proof. Test first-run renderer discovery with a real A4 page and usable text. Show actionable errors and let the user choose an available renderer.
- Run the Qt, print, combine, CSS, and real Vivliostyle tests after integration. Check repeated builds, old proof retention during edits, and stale-result rejection. Include a Windows path fixture whose short and long spellings resolve to the same job.

### 1. Finish style and CSS parity

- Audit the earlier Tkinter controls and the expanded Qt field registry by visible PDF effect. Start with body, heading and code fonts, spacing, table captions and rules, heading and block keeps, and explicit page breaks. Follow with asymmetric margins, spine allowance, column balance, direction and hyphenation, lists, figures, footnotes, sidenotes, and contents.
- Show a renderer-specific explanation at each affected control. Trace the value from base CSS, style, preset, job, override map, file, or inline CSS. Extend inspection to the resolved values of selected proof elements so selector specificity, conditional CSS, and page rules are visible. Diagnose custom page geometry that diverges from the sheet plan.
- Show inherited values beside empty inputs. Verify unit-aware controls, per-field reset to the preset value, and release-all-pins. Check style and font samples at real type size, optional sample prewarming, and display of requested, substituted, and embedded faces. Round-trip a style plus CSS and font names on a clean profile.
- Accept a field when changing it produces the expected PDF font, glyph position, drawing, or page break. Run the same packet through Qt and the saved CLI job. Use a small licensed fixture font to separate layout regressions from platform font discovery.

### 2. Compare layouts and choose a wide-block treatment

- Show the current layout beside a selected candidate with linked page and zoom. Switch between reader pages and imposed faces. Label actual sheets, blank backs, and budget misses. When every regular candidate misses, show a bounded tighter trial and ask before applying it.
- Extend the single-block comparison to nested elements. Locate the block in its original source. For tables, compare wrapping prose cells, using additional columns, and shrinking table type within a user-set floor. Keep numbers with their units where width permits. Persist approved span and layout choices as Markdown annotations and check for source edits before writing them.
- Extend comparison to independently chosen PDFs and prior builds. Show the first changed page, a text summary, raster difference regions, added or missing pages, and changed page boxes. Expose comparison resolution and tolerance. Keep a changed-page jump useful when one side has fewer pages.
- Verify a two- and three-column table in a four-column packet. Compare candidates with identical text but changed positions or color, a candidate that meets a budget, and a packet that cannot meet it. Confirm that closing or rejecting a trial preserves job settings and removes scratch files.

### 3. Fill gaps around continued tables

- **Available in Qt.** **Build → Compare wide-table flow…** compares Compact and Prose Below using linked, fully rendered Vivliostyle reading and imposed proofs. The review shows actual page and sheet counts and content findings. It reuses a compatible saved current proof and lets the user apply the alternative directly.
- **Continuation benchmark.** With A4 portrait and Swiss Minimal at the default 7.5 pt body setting, use four columns, a table spanning three columns with 144 data rows, and 85 following paragraphs. Vivliostyle placed the companion beside the last table fragment. Compact used four reading pages and Prose Below used three. An experimental increase in the companion height limit used five. All three builds retained the rows and paragraphs. Use the best existing proof as the baseline for page count, occupied area, and reading order. [CSS Grid fragmentation draft](https://github.com/w3c/csswg-drafts/blob/main/css-grid-2/Overview.bs#L5328)
- **Measured prose splitting available.** Wide-table companion planning measures a plain paragraph at a line boundary, fills the free columns with the fitting head and sends the remainder back to the full-width flow; headings and their lead paragraph move together only when both fit; hard breaks (```pagebreak fences, chapter dividers, rules) stop companion prose so later-page text is never pulled beside a table. A Vivliostyle fixture confirms all rows and companion prose appear once beside the last fragment. Mapped rendered table rows are now measured per table (`flow.measure_table_tails`, `source_map.peek_table_hits`) and a single bounded proof retry re-plans companion prose with the measured last-fragment height; it keeps the retry only when content verification holds and density improves (fewer pages, or equal pages with fewer findings), and records the outcome in `stats["flow_retry"]`.
- Measure neighboring blocks and their legal breakpoints before placing a wide table. Fill space above the table and let later prose use free columns across continuations. Keep headings with their opening paragraphs and stop at chapter or explicit page breaks. Maintain predictable reading order.
- Repeat headers on continuation pages. Handle a row taller than the printable region with a clear fallback or precise finding. Give long code and folder trees appropriate widths and split at real line boundaries. Preserve captions, `<details>` summaries and contents, figures, footnotes, and links.
- Extend the text-flow inspector from extracted order and gap bands to source-aware explanations. Show why a block moved, which keep or break reserved an empty region, and where a reported defect lands in the source and imposed face. Preserve the last valid proof when an invalid edit prevents a build.
- Compare occupied column area and physical sheets on the same fixtures, at the same stock, margins, and minimum type size. Verify all source rows, headings, code lines, text order, links, and overflow. Report the cost in readability alongside any sheet savings.

### 4. Make planning and preview faster

- Style module and recipe comparisons reuse compatible saved and automatic full proofs, with a bounded PDF cache. **Settled-render sharing available** for count, first-page/1:1 preview and registered build renders when HTML/CSS/fonts/dimensions/resources match; invalidation tests cover CSS variables, fonts and dimensions. Remaining: explicit estimated-vs-actual count labels in every Qt surface, keep the previous pair/page map visible, and cancel long comparisons.
- Reuse logical pages for imposition-only changes when page boxes, CSS, fonts, and dependencies match. Key candidate and raster caches by the rendered inputs or page content and bound their memory and disk use. Measure progressive painting, lazy settings widgets, and CSS caching before expanding them. Keep the PDF path as the reference for actual size.
- Add dependency-aware watch to CLI builds and optional rebuild-on-save in Qt. Use the existing Qt proof dependency stamps as the starting point. Track chapters, job files, referenced local assets, and stylesheet imports, including missing files that later appear. Coalesce editor saves, explain the trigger, and keep generated output outside the watch set.
- Record cold startup, time to first readable and full proofs, comparison time, navigation latency, and peak memory on small, combined, and fixed large fixtures. Prove that a changed image or font invalidates its proof, a PDF output write does not rebuild the job, and an imposition-only edit reuses compatible pages.

### 5. Finish print and repeat-job workflows

- Extend preflight from findings to named policies that warn or block dispatch of the exact final PDF. Use stable rule identifiers, affected faces, and actionable asset, font, trim, bleed, overflow, and stock values. Keep PDF export available when dispatch is blocked. Run the same policy for Qt, CLI, and `serve`.
- Check a device's printable area as well as nominal paper. Extend calibration acceptance to measured front/back placement by printer, stock, orientation, and flip. Preserve boxes, links, and marks.
- Reprint selected physical sheets from the exact stored PDF, with their original faces, intentional blanks, signature numbers, and marks. Add a guided manual-duplex export with separate front and back passes, a test pattern, and confirmed feed direction. Share the existing imposition map for both workflows.
- Expose the printable control or verification sheet from Qt, add raster sheet-map export where needed, and show blank backs, spoilage, physical stock, impressions, and optional user-entered costs. Check simplex, booklet, and partly used label stock against hand-checked plans.
- Test on a real duplex device with a second calibration target and a reprinted inner sheet. Keep physical checks separate from simulated dispatch and PDF coordinate tests.

### 6. Portable jobs, batch operations, and distribution

- Add a versioned rebuild manifest with ordered chapter paths, local asset mappings and digests, normalized settings, stylesheet references, and renderer information. Open and review a bundle in Qt and replay it from an extracted folder with a fresh destination. Report missing assets and font substitutions and keep installed font redistribution explicit.
- Show input order and planned destinations with collision warnings before a batch. Add per-document progress, cancel, open completed outputs, retry failures, and resume interrupted batches from unchanged inputs and existing outputs. Add unsaved-job recovery and build/print history with links to the exact saved PDFs and settings.
- Verify the portable runtime offline on Windows and Linux with a clean environment. Add renderer smoke coverage for Chromium/Edge, WeasyPrint, and Vivliostyle, test the supported Python floor, document third-party licenses, and check distribution sizes and startup. Verify the 1:1 view using a known screen measure.
- Offer cache management and a copyable diagnostic report with a preview and redaction of file paths and printer identifiers. Extend existing type-check coverage at the job, build-result, and printer-report boundaries.

### Later product extensions

- **Publication assembly** with chapter titles and numbering, recto starts, divider pages, optional separate cover stock, and consistent TOC, page labels, and bookmarks after inserted blanks.
- **Data-driven labels** with CSV mapping into Markdown, per-row quantity, partial-stock starts, duplicate names, overflow reports, and later paired backs with physical flip tests. Sequential PDF labels and an unused starting cell already exist.
- **More proof aids** including grayscale, facing-page and front/back views, step-by-step folds, a keyboard shortcut reference, live themes, and named panel layouts. Verify controls at narrow window widths and with keyboard navigation.
- **Layout and Markdown refinements** including rotation beyond the existing N-up path where applicable, explicit diagnostics for unbound figure captions, preserving inline code from Obsidian comment processing, styled callout titles, and evaluating math and Mermaid rendering. Reproduce historical issues on the current code before scheduling fixes.
- **Renderer research** for an optional local Prince adapter after per-block width decisions and reading order are stable. Keep Antenna House as an unverified comparison path until the runtime is available.

## Release fixtures and handoff

The primary layout fixture is a combined packet with chapter-local assets, a continuing wide table, a folder tree or code listing, and figures and footnotes. The [GitHub and Obsidian sample](examples/github-obsidian-markdown.md) exercises paired syntax examples, local assets, transclusions, and deliberate fallbacks. Keep the [small layout sample](examples/dense-print-sample.md) for fast checks and a fixed long packet for timing. Include same-name images in different chapter directories, clipped or missing content, a duplex booklet with blank faces, and a font fallback case.

For each release candidate, record reader pages, imposed faces, sheets, font sizes and substitutions, occupied column area, overflow, row and tree-line counts, linked bookmarks, and what the physical printer verified. Preserve the CLI JSON stream, failure and exit-status behavior, and original source paths during combine and bundle builds. Use pixel and geometry assertions for rendering claims, keep test inputs synthetic for uploaded diagnostics, and investigate new failures against the same baseline.

See [settings](docs/SETTINGS.md), [portable packaging](docs/PORTABLE-EXE.md), [folding](docs/folding.md), [typing](docs/MYPY.md), and the [CSS contract](mdprint/styles/CONTRACT.md) for operational references. The earlier analysis and benchmark notes remain available in Git history, including the Tk idle-loop reproduction and the old preview measurements. The Qt roadmap uses those measurements to prioritize work and takes a fresh baseline before setting performance targets.
