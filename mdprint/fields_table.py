"""Field registry rows extracted from fields.py; fields re-exports FIELDS."""
from __future__ import annotations

from . import fields as F
from .tokens import CSS_VARIABLE_FIELDS

FIELDS: tuple[F.Field, ...] = (
    # ------------------------------------------------------- output · Sheet
    F._sheet("sheet.paper", "Paper size", "enum", F.PAPER_CHOICES,
           "The paper that goes into the printer — A4, A5, Letter…"),
    F._sheet("sheet.orientation", "Orientation", "enum", ("auto", "portrait", "landscape"),
           "auto picks the orientation that makes the grid fit the finished panel"),
    F._sheet("sheet.pages_per_sheet", "Pages per sheet", "int",
           (), "booklet: 4/8/16 · nup: 2/4/6/8/9/16 — with duplex that is half per "
               "printed side"),
    F._sheet("sheet.label_count", "Labels to print", "int", (),
           "labels/cards mode: how many copies of the first page — the sheet count follows from "
           "the grid (70 labels at 21 per sheet is four sheets, the last one partly empty); "
           "empty = exactly one sheet"),
    F._sheet("sheet.label_start_slot", "First label position", "int", (),
           "One-based position on the first sheet, counting left to right."),
    F._sheet("sheet.label_fill", "Label contents", "enum", ("repeat", "sequential"),
           "Repeat page 1, or use one label per logical page."),
    F._sheet("sheet.cols", "Grid columns", "int", (), "empty = automatic", 16),
    F._sheet("sheet.rows", "Grid rows", "int", (), "empty = automatic", 16),
    F._sheet("sheet.duplex", "Duplex", "bool", (),
           "off prints one side only; folded modes ignore it"),
    F._sheet("sheet.auto_rotate", "Auto-rotate", "bool", (),
           "nup: keep the logical page portrait and turn it 90° onto a landscape cell "
           "(instead of reshaping the page to the cell) — the page shape changes"),
    F._sheet("sheet.flip", "Flip on", "enum", ("short", "long"),
           "short edge for top-bound booklets, long edge for side-bound"),
    F._sheet_slider("sheet.gap_mm", "Gap (mm)", 0, 20, 0.5, 0.0,
                  "space around every page on the sheet"),
    F._sheet_slider("sheet.trim_width_mm", "Panel width (mm)", 0, 600, 0.5, 0.0,
                  "Finished logical panel width. Set both dimensions, or leave both at zero for automatic."),
    F._sheet_slider("sheet.trim_height_mm", "Panel height (mm)", 0, 850, 0.5, 0.0,
                  "Finished logical panel height, independently of stock and grid."),
    F._sheet("sheet.fit", "Panel fitting", "enum", ("auto", "actual-size", "fit"),
           "Actual size preserves panel dimensions. Fit scales proportionally into the available cell."),
    F._sheet_slider("sheet.paper_thickness_mm", "Paper thickness (mm)", 0, 0.6, 0.01, 0.0,
                  "one sheet — used for the spine estimate and to derive the booklet creep "
                  "(0.10 for 100 g/m², 0.13 for 120 g/m²)"),
    F._sheet_slider("sheet.creep_mm", "Creep (mm)", 0, 5, 0.1, 0.0,
                  "booklet creep compensation: in a folded signature the inner sheets sit "
                  "further from the fold, so each sheet's content is shifted toward the spine "
                  "by a share that grows with its depth — 0 on the outermost sheet, this value "
                  "on the innermost (empty + a paper thickness derives it from the leaf count)"),
    F._sheet("sheet.signature_pages", "Signature (pages)", "int", (),
           "booklet only: split the document into signatures of this many pages, each "
           "folded and stapled on its own (empty = one signature; rounded up to whole sheets)"),
    F._sheet("sheet.equal_signatures", "Equal-sized signatures", "bool", (),
           "Add blank sheets to make the last signature the same size as the others."),
    F._sheet("sheet.guides", "Fold/cut guides", "enum", F.GUIDE_CHOICES,
           "style = a sensible default for the mode: fold lines, the cut line of a zine, "
           "a frame for handouts"),
    F._sheet("sheet.marks", "Crop marks", "enum", F.MARK_CHOICES,
           "corner ticks or crosses at the sheet edges"),
    F._sheet("sheet.guides_overlay", "Type area into the PDF", "enum",
           ("off", "area", "area+columns", "area+columns+cells", "all"),
           "off=nothing · area=margins · +columns=column rules · +cells=sheet cells · "
           "all=+mm rulers — for proofing, not for the final print"),
    F._sheet("sheet.sheet_identify", "Sheet identification", "enum",
           ("off", "compact", "verbose"),
           "printed in the bottom sheet margin and shown in the sheet preview: "
           "off=none · compact=date/time · sheet N/M · pages · verbose (default) adds "
           "job title, face, mode, style, renderer and duplex/single-sided"),
    F._fmt("sheet.page_numbers", "Page numbers", "Document", "enum", F.NUMBER_CHOICES,
           "where the number sits on the sheet"),
    F._fmt("sheet.page_labels", "Page labels", "Document", "enum", F.PAGE_LABEL_CHOICES,
           "frontmatter = label the pages before the first chapter i, ii, iii and restart the "
           "body at 1 (a reader's page 12 is the twelfth printed body page, and {page} in a "
           "running head follows the label); off by default, so no existing job's output changes"),
    F._sheet_slider("sheet.bleed_mm", "Bleed (mm)", 0, 10, 0.5, 0.0,
                  "printer's bleed: the sheet (PDF media box) grows this far on every side "
                  "while the trim box stays the paper size. The reserved area does not extend "
                  "existing artwork past trim. Zero keeps the sheet exactly the "
                  "paper (off by default)"),
    F._sheet("sheet.crop_marks", "Trim marks", "enum", F.CROP_MARK_CHOICES,
           "crop marks drawn outside the trim box, in the bleed margin: corner = four "
           "L-marks, full = L-marks plus register ticks at the edge midpoints; they never "
           "print inside the trimmed page. A bleed smaller than 3 mm still gets 3 mm of "
           "margin, because a mark has to sit outside the trim (off by default)"),
    F._fmt("sheet.running_head", "Running head", "Document", "text", (),
         "printed on every page, filled at the PDF stage where the page each chapter started "
         "on is known — tokens: {title} {chapter} {page} {pages} {mode} {style} {date}; an "
         "unknown token stays as written, e.g. \"{chapter} · {page}/{pages}\""),
    F._fmt("sheet.running_head_position", "Head position", "Document", "enum",
         ("off", "header-center", "header-outer", "footer-center", "footer-outer"),
         "outer swaps sides on facing pages, the way a book does it"),
    F._fmt("sheet.running_head_rule", "Head rule", "Document", "bool", (),
         "a hairline under a header (not under a footer)"),
    F._fmt("sheet.page_offset", "First number", "Document", "int", (),
           "number printed on the first page"),
    F._sheet("sheet.pad_to_even", "Pad to even pages", "bool", (),
           "keeps front and back together when printing duplex"),
    F._sheet_slider("sheet.sheet_margin_mm", "Printer inset (mm)", 0, 20, 0.5, 0.0,
                  "keep the placed page this far inside every cell: the edge a desktop "
                  "printer cannot reach. Trim marks stay on the real cell corner"),
    F._out("sheet.reader_pdf", "Also write a reading copy", "bool", (),
           "logical pages in reading order, as NAME_Leseseiten.pdf"),
    F._sheet("sheet.cover_page", "Blank cover page", "bool", (),
           "inserts one empty page before page 1 (the cover carries no page number)"),
    F._fmt("sheet.watermark", "Watermark", "Document", "text", (),
           "e.g. DRAFT — printed diagonally across the page"),
    F._sheet("sheet.pages_per_sheet_preview", "Preview page count", "int", (),
           "how many logical pages the plan assumes before a build; a background count "
           "replaces it automatically"),

    # ------------------------------------------------------ output · Output
    F._out("output_dir", "Output folder", "path", (),
         "empty = next to the input file"),
    F._out("name_suffix", "Name suffix", "text", (),
         "appended to every file name"),
    F._out("renderer", "PDF renderer", "enum", ("vivliostyle", "auto", "chromium", "weasyprint"),
         "auto uses Edge/Chrome with a WeasyPrint fallback"),
    F._out("open_after", "Open the PDF after building", "bool", (),
         "open the finished PDF in the system viewer as soon as the build ends"),
    F._out("combine", "Combine files", "bool", (),
         "build all inputs as ONE document, each file starting on a new page"),
    F._out("combine_page_break", "Break pages between files", "bool", (),
         "when combining: start every file on a fresh page (off lets the files flow together)"),
    F._out("keep_html", "Also save the HTML", "bool", (),
         "writes the intermediate HTML next to the PDF"),

    # ------------------------------------------------------ format · Style
    F._fmt("css.style_id", "Style", "Style", "text", (),
         "the selected style — pick one in the style list (Ctrl+G opens the gallery)"),
    F._out("css.style_dir", "Style folder", "path", (),
         "folder holding catalog.json and the *.css files"),
    F._out("css.font_dir", "Font folder", "path", (),
         ".ttf/.otf files in here are embedded as @font-face"),
    F._fmt("content.boxes", "Boxes/shading", "Style", "bool", (),
         "off = purely typographic, no backgrounds"),

    # ----------------------------------------------------- format · Layout
    F._slider("content.columns", "Text columns", "Layout", 0, 12, 1, 2,
            "0 = the style's own default (1…12); a new job starts with 4 columns",
            var="--mdp-columns", integral=True),
    F._slider("content.column_gap_mm", "Column gap (mm)", "Layout", 0, 12, 0.1, 1.0,
            "space between two text columns", var="--mdp-column-gap"),
    F._fmt("content.column_rule", "Column rule", "Layout", "enum", F.RULE_CHOICES,
         "style = what the style defines"),
    F._fmt("content.balance_columns", "Balance columns", "Layout", "bool", (),
         "off fills the first column completely before the next"),
    F._slider("content.sidenote_width_mm", "Sidenote width (mm)", "Layout", 12, 70, 1.0, 34.0,
            "how wide a margin note is; it hangs width + 4 mm beyond the text column, so the "
            "page margin wants at least that much room"),
    F._slider("content.margin_mm", "Margin (mm)", "Layout", 0, 40, 0.5, 2.0,
            "the same margin on all four sides", var="--mdp-margin-t"),
    F._fmt("content.margins_explicit", "Margins T,R,B,L (mm)", "Layout", "text", (),
         "e.g. 12,8,12,8 — overrides the single margin"),
    F._slider("content.bleed_mm", "Edge safety (mm)", "Layout", 0, 10, 0.5, 0.0,
            "keeps the type this far from the page edge, withdrawn from the margin. NOT the "
            "printer's bleed: it does not grow the page or add anything outside the trim"),
    F._slider("content.binding_mm", "Binding margin (mm)", "Layout", 0, 20, 0.5, 0.0,
            "extra room on the spine side of every page, as @page :left/:right, for a bound "
            "book; the outer margin gives up the same amount so the text keeps its width. "
            "Needs at least two pages to be visible — the effect alternates verso/recto"),
    F._fmt("content.text_wrap", "Line breaking", "Layout", "enum",
         ("auto", "pretty", "balance"),
         "auto = the browser's greedy breaker; pretty = avoid a one-word last line "
         "(Chromium 117+); balance = even out headings"),
    F._fmt("content.spacing_preset", "Spacing", "Layout", "enum",
         ("style", "tight", "normal", "airy"),
         "one knob for the whole vertical rhythm: tight squeezes the gap family (0.85×), airy "
         "opens it (1.35×) — the style still sets the shape, and an explicit gap field wins"),
    F._slider("content.scale_all", "Everything ×", "Layout", 0.8, 1.6, 0.05, 1.0,
            "type and spacing together, for reading at arm's length: the em-based sizes "
            "(code, tables, quotes) and the heading ratios follow the body size"),
    F._fmt("content.keep_headings_with_next", "Keep a heading with its text", "Layout", "bool",
         (), "a heading never sits alone at the foot of a page"),
    F._fmt("content.keep_figures_together", "Keep a figure with its caption", "Layout", "bool",
         (), "an image and its caption stay on the same page"),
    F._fmt("content.keep_quotes_together", "Keep quotes whole", "Layout", "bool", (),
         "a pull quote is not sliced by a page break"),
    F._fmt("content.keep_lists_together", "Keep lists whole", "Layout", "bool", (),
         "off by default: a long list has to be allowed to break, or it leaves a page "
         "half empty"),
    F._fmt("content.measure", "Text measure", "Layout", "text", (),
         "extra max-width for the text block, e.g. 38em — empty = as wide as the columns "
         "allow"),
    F._fmt("content.text_direction", "Text direction", "Body text", "enum", ("ltr", "rtl"),
         "right-to-left (Arabic, Hebrew): the document gets dir=\"rtl\", the engine's own "
         "alignment flips and the base stylesheet's lists, quotes and TOC use logical sides, "
         "so they follow.  A style that sets physical left/right stays physical"),

    # ------------------------------------------------- format · Body text
    F._slider("content.body_size_pt", "Body size (pt)", "Body text", 3, 16, 0.25, 5.0,
            "empty = the style's value scaled to the logical page size",
            var="--mdp-body-size"),
    F._slider("content.leading", "Line height", "Body text", 0.9, 1.8, 0.01, 1.13,
            "line-height factor, e.g. 1.13", var="--mdp-leading"),
    F._slider("content.weight", "Font weight", "Body text", 300, 900, 50, 500,
            "300…900 (400 = normal, 700 = bold)", var="--mdp-body-weight",
            integral=True),
    F._fmt("content.body_font", "Font family", "Body text", "text", (),
         "full CSS font stack, e.g. 'Inter', 'Segoe UI', sans-serif"),
    F._fmt("content.mono_font", "Monospace stack", "Body text", "text", (),
         "font-family used for code and tabular figures"),
    F._fmt("content.optical_sizing", "Optical sizing", "Body text", "enum", ("style", "auto", "none"),
         "Adapt outlines to the type size with an optical-size variable font"),
    F._fmt("content.figure_spacing", "Number spacing", "Body text", "enum", ("style", "tabular-nums", "proportional-nums"),
         "Tabular figures give digits equal advances when available"),
    F._fmt("content.discretionary_ligatures", "Discretionary ligatures", "Body text", "enum",
         ("style", "discretionary-ligatures", "no-discretionary-ligatures"), "Optional font ligatures"),
    F._fmt("content.font_axes", "Variable font axes", "Body text", "text", (), "Example wght=450, wdth=95"),
    F._fmt("content.hyphen_languages", "Hyphenation by language", "Body text", "text", (),
         "Language overrides such as de=auto, en=manual, fr=none"),
    *(F._fmt(f"content.h{level}_spacing", f"H{level} spacing", "Headings", "text", (),
           "Space above and below, for example 2mm 0.5mm") for level in range(1, 7)),
    F._fmt("content.font_features", "Font features", "Body text", "text", (),
         "OpenType features, e.g. \"tabular-nums, lining-nums\" — empty = the style's value"),
    F._fmt("content.letter_spacing", "Letter spacing", "Body text", "text", (),
         "extra tracking, e.g. 0.02em or 0.3pt — empty = the style's value"),
    F._fmt("content.small_caps", "Small caps", "Body text", "bool", (),
         "render text in small capitals (font-variant)"),
    F._fmt("content.justify", "Justified text", "Body text", "bool", (),
         "flush left and right edges"),
    F._fmt("content.hyphenate", "Hyphenation", "Body text", "bool", (),
         "break long words at the line end"),

    # -------------------------------------------------- format · Headings
    F._slider("content.headings_scale", "Heading scale ×", "Headings", 0.5, 2.5, 0.05, 1.0,
            "multiplier on the style's whole heading ladder (h1…h6)"),
    F._fmt("content.heading_font", "Heading font", "Headings", "text", (),
         "font-family for headings — empty = inherit the body font"),
    F._slider("content.heading_weight", "Heading weight", "Headings", 300, 900, 50, 750,
            "300…900 — empty = the style's value", var="--mdp-heading-weight",
            integral=True),
    F._slider("content.heading_leading", "Heading line height", "Headings", 0.9, 1.6, 0.01,
            1.07, "line-height factor for headings", var="--mdp-heading-leading"),
    F._fmt("content.heading_transform", "Heading case", "Headings", "enum",
         F.TRANSFORM_CHOICES, "style = what the style defines"),
    F._color("content.heading_color", "Heading colour", "Headings",
           "e.g. 1f3a5f — empty = the text colour"),
    F._fmt("content.heading_decoration", "Heading decoration", "Headings", "enum",
         ("style", "plain", "none"), "style = what the style defines"),
    F._slider("content.heading_gap_mm", "Space above (mm)", "Headings", 0, 8, 0.05, 0.34,
            "space before a heading — empty = the style's value",
            var="--mdp-heading-gap-above"),
    F._slider("content.heading_gap_below_mm", "Space below (mm)", "Headings", 0, 6, 0.05, 0.18,
            "space after a heading (55 % of the space above by default)",
            var="--mdp-heading-gap-below"),
    F._fmt("content.section_numbering", "Number sections", "Headings", "bool", (),
         "prepends 1., 1.1 … to headings"),
    F._fmt("content.chapter_breaks", "Each h1 on a new page", "Headings", "bool", (),
         "a chapter starts on a fresh page — a sensible default for long texts"),
    F._fmt("content.chapter_dividers", "Chapter divider pages", "Headings", "bool", (),
         "each h1 gets its own centred title page; chapter text starts on the next page"),
    F._fmt("content.bibliography", "References list from links", "Document", "bool", (),
         "collect external http(s) links in order of first appearance into a References "
         "section at the end; repeated URLs are listed once"),

    # ----------------------------------------------- format · Paragraphs
    F._slider("content.para_gap_mm", "Paragraph spacing (mm)", "Paragraphs", 0, 5, 0.02, 0.8,
            "space between two paragraphs — empty = the style's value",
            var="--mdp-para-gap"),
    F._slider("content.first_line_indent_mm", "First-line indent (mm)", "Paragraphs",
            0, 8, 0.25, 0.0,
            "0 = block paragraphs separated by spacing instead"),
    F._slider("content.widows", "Widows (min lines left)", "Paragraphs", 1, 5, 1, 3,
            "fewest lines a paragraph may leave behind on a page — the base says 3, a "
            "style may say 2; empty = the style decides",
            var="--mdp-widows", integral=True),
    F._slider("content.orphans", "Orphans (min lines kept)", "Paragraphs", 1, 5, 1, 3,
            "fewest lines a paragraph may carry onto a fresh page", var="--mdp-orphans",
            integral=True),
    F._slider("content.baseline_grid_mm", "Baseline grid (mm)", "Layout", 0, 12, 0.1, 0.0,
            "0 = off. Snaps body line height to whole multiples of this grid (one to many "
            "baselines) and rounds paragraph and block gaps to whole grid steps"),
    F._fmt("content.baseline_snap_headings", "Snap heading spacing to grid", "Layout", "bool",
         (), "on: heading gaps above/below are rounded to grid steps; off: headings may "
         "break the baseline grid"),
    F._fmt("content.baseline_snap_floats", "Snap float/block spacing to grid", "Layout",
         "bool", (), "on: block and float gaps are rounded to grid steps; off: figures, "
         "tables and other blocks may break the baseline grid"),
    F._slider("content.block_gap_mm", "Block spacing (mm)", "Paragraphs", 0, 6, 0.02, 0.3,
            "space above and below a block (table, code, quote, figure) — empty = the "
            "style's value", var="--mdp-block-gap"),
    F._fmt("content.auto_scale", "Scale type to the page", "Scaling", "bool", (),
         "on (the default) the type grows and shrinks with the logical page size, so an A7 "
         "handout is not set in A4 type; off keeps the point sizes exactly as chosen"),
    F._fmt("content.drop_caps", "Drop caps", "Paragraphs", "bool", (),
         "the paragraph after a heading opens with a large decorated initial"),

    # ----------------------------------------------------- format · Lists
    F._slider("content.list_scale", "List scale ×", "Lists", 0.5, 2, 0.05, 1.0,
            "multiplier on list type"),
    F._slider("content.list_indent_mm", "Indent (mm)", "Lists", 0, 6, 0.1, 1.8,
            "indent of list text — empty = the style's value", var="--mdp-list-indent"),
    F._slider("content.list_step_mm", "Step (mm)", "Lists", 0, 6, 0.05, 1.45,
            "extra indent per nesting level — empty = the style's value",
            var="--mdp-list-step"),
    F._fmt("content.list_marker", "Marker", "Lists", "enum", F.MARKER_CHOICES,
         "bullet character — style = what the style defines"),
    F._color("content.marker_color", "Marker colour", "Lists",
           "empty = the style's value"),
    F._fmt("content.list_numbers", "Numbering", "Lists", "enum",
         ("arabic", "alpha", "roman"),
         "what a numbered list counts with — 1. / a. / i.; nested levels still alternate"),
    F._slider("content.list_item_gap_mm", "Item gap (mm)", "Lists", 0, 4, 0.1, 0.0,
            "extra space between two items of the same list — 0 = the style's own gap"),
    F._fmt("content.dl_style", "Definition lists", "Lists", "enum",
         ("style", "inline", "none"),
         "the Term/: syntax — style = term and definition on separate lines · inline = "
         "term, then the definition beside it · none = plain paragraphs"),

    # ------------------------------------------------------ format · Code
    F._slider("content.code_scale", "Code scale ×", "Code", 0.4, 1.6, 0.05, 1.0,
            "multiplier on code blocks"),
    F._slider("content.inline_code_scale", "Inline code ×", "Code", 0.5, 1.5, 0.05, 1.0,
            "multiplier on `code` inside text"),
    F._fmt("content.code_block_font", "Code block font stack", "Code", "text", (),
         "Monospace font stack for fenced and indented code blocks."),
    F._slider("content.code_block_pt", "Code block type size", "Code", 1, 72, 0.1, 7.5,
         "Set the code block size in points. Clear to inherit the style."),
    F._fmt("content.code_ascii_art", "ASCII art wrapping", "Code", "enum", ("preserve", "wrap"),
         "Choose wrapping for ascii, asciiart and ascii-art fences. Preserve keeps the horizontal grid."),
    F._fmt("content.code_auto_language", "Default code lexer", "Code", "text", (),
         "Pygments language for code blocks without a language, for example python or text."),
    F._fmt("content.code_autofit", "Shrink long code lines", "Code", "bool", (),
         "keeps overlong code inside the column instead of clipping it"),
    F._fmt("content.code_wrap", "Wrap code", "Code", "bool", (),
         "alternative to shrinking: long lines are wrapped"),
    F._fmt("content.highlight", "Syntax colour", "Code", "bool", (),
         "fenced code is coloured by its language (python, json, sh …) — an unknown tag "
         "stays plain, and a missing Pygments simply prints black text"),
    F._fmt("content.highlight_theme", "Colour palette", "Code", "enum", F.HIGHLIGHT_CHOICES,
         "auto follows the style: a light palette on a light code background, a dark one on "
         "a dark background"),
    F._fmt("content.code_line_numbers", "Line numbers", "Code", "bool", (),
         "number the lines of every code block (needs the syntax highlighter)"),
    F._fmt("content.code_highlight", "Mark lines", "Code", "text", (),
         "lines to mark in every block, e.g. 3,5-7 — a fence's own {3,5-7} wins over this"),
    F._fmt("content.code_caption", "Captions from the fence", "Code", "bool", (),
         "a fence written ```python title=\"listing 1\" gets that as a caption underneath"),
    F._slider("content.code_min_pt", "Code minimum (pt)", "Code", 1, 6, 0.1, 3.0,
            "shrinking never goes below this size"),
    F._slider("content.code_font_ratio", "Character width (em)", "Code", 0.4, 0.8, 0.01, 0.60,
            "advance width of the monospace font — Consolas/Cascadia ≈ 0.60"),
    F._slider("content.tab_size", "Tab width", "Code", 1, 12, 1, 4,
            "spaces per tab character in code blocks", var="--mdp-tab-size",
            integral=True),
    F._color("content.code_bg", "Code background", "Code",
           "empty = the style's value; transparent for none"),
    F._color("content.code_ink", "Code text", "Code",
           "text colour inside fenced and inline code; empty = the style's value"),
    F._fmt("content.code_border", "Code border", "Code", "enum", F.BORDER_CHOICES,
         "style = what the style defines · none · left bar · full frame"),
    F._slider("content.code_pad_mm", "Code padding (mm)", "Code", 0, 4, 0.01, 0.8,
            "space between the code and its frame, all four sides — empty = the style's "
            "value", var="--mdp-code-pad"),
    F._fmt("content.code_pad", "Padding T,R,B,L", "Code", "text", (),
         "four values, comma or space separated (top,right,bottom,left); one value = all "
         "sides, two = vertical,horizontal — this beats the uniform padding above"),

    # ----------------------------------------------------- format · Tables
    F._slider("content.table_scale", "Table scale ×", "Tables", 0.4, 1.6, 0.05, 1.0,
            "multiplier on table type"),
    F._fmt("content.table_banding", "Row banding", "Tables", "enum",
         ("off", "shade", "accent"),
         "zebra rows: off · shade = a grey tint · accent = a tint of the style's accent"),
    F._slider("content.cell_pad_mm", "Cell padding (mm)", "Tables", 0, 3, 0.01, 0.6,
            "padding inside every cell, all four sides — empty = the style's value",
            var="--mdp-cell-pad"),
    F._fmt("content.cell_pad", "Padding T,R,B,L", "Tables", "text", (),
         "four values, comma or space separated (top,right,bottom,left); one value = all "
         "sides, two = vertical,horizontal — this beats the uniform padding above and also "
         "takes a hand-written CSS value like \"0.12mm 0.2mm\""),
    F._color("content.head_bg", "Header background", "Tables",
           "empty = the style's value; transparent for none"),
    F._fmt("content.table_layout", "Column sizing", "Tables", "enum", F.TABLE_LAYOUT_CHOICES,
         "style = the stylesheet decides · fixed = columns share the width evenly · auto = "
         "measured content-proportional columns (min/max bounds, balanced slack, optional "
         "delimiter-dash weights)"),
    F._slider("content.table_column_min_mm", "Min column width (mm)", "Tables", 0, 60, 0.5, 0.0,
            "floor for auto-sized table columns; 0 = the longest unbreakable word plus cell "
            "padding (emergency word breaks only if the table still cannot fit)"),
    F._slider("content.table_column_max_mm", "Max column width (mm)", "Tables", 5, 120, 0.25, 31.75,
            "preferred-width cap for each auto-sized column (~31.75 mm = 90 pt); width beyond "
            "the preferred widths is shared evenly so one wide column cannot starve the rest"),
    F._fmt("content.keep_tables_together", "Keep tables on one page", "Tables", "bool", (),
         "no table is split across pages — a table taller than a page still breaks"),
    F._fmt("content.table_spacing", "Table spacing", "Tables", "text", (),
         "extra margin AROUND tables, e.g. \"1.5mm\" — empty = the style's block gap"),
    F._fmt("content.table_rules", "Rules", "Tables", "enum",
         ("style", "none", "rows", "cols", "all"),
         "which lines the table draws: style = the stylesheet decides · rows = horizontal "
         "only · cols = vertical only · all = a full grid · none = no rules at all"),
    F._fmt("content.table_width_from_dashes", "Widths from the delimiter row", "Tables", "bool",
         (), "the dashes of |:--:|------| hint the column proportions — the only width hint "
             "plain Markdown offers"),
    F._fmt("content.table_caption", "Caption from \"Table:\"", "Tables", "enum",
         ("above", "below", "off"),
         "a line reading \"Table: …\" directly above a table becomes its caption, with the "
         "same styling as a figure caption"),
    F._fmt("content.inline_footnote_style", "Inline footnotes ^[…]", "Document", "enum",
         ("endnote", "margin"),
         "endnote = ordinary endnote · margin = place ^[inline] footnotes in the margin "
         "as sidenotes when the column is wide enough; otherwise they fall back to endnotes"),
    F._fmt("content.sidenotes", "Sidenotes", "Document", "bool", (),
         "a note written as ^^[like this] hangs in the margin beside its line — Chromium has no "
         "float: footnote, so it stays with its paragraph and cannot move to the foot of the page; "
         "^[like this] is still an ordinary footnote"),
    F._fmt("content.sidenote_side", "Sidenote side", "Document", "enum", ("right", "left"),
         "which margin the notes hang in — Chromium cannot tell which page is the outer one, so "
         "this is a choice rather than \"outer\""),
    F._fmt("content.caption_numbers", "Caption numbers", "Document", "enum",
         ("off", "document", "section"),
         "\"Figure 1.\" / \"Table 3.\" in front of every caption — document counts through the "
         "whole file, section numbers by chapter (Figure 2.1); a caption ending in {#fig:name} "
         "or {#tbl:name} can then be referred to as @fig:name / @tbl:name"),
    F._fmt("content.wide_table_flow", "Wide-table flow", "Tables", "enum", ("compact", "prose-below"),
         "Compact uses the free columns beside a table. Prose below starts following text "
         "beneath the table across the reading width. Applies to Vivliostyle."),
    F._fmt("content.table_page_floats", "Float short captioned tables", "Tables", "bool", (),
         "Vivliostyle can put a compact wide table at the foot of a nearby reading page"),
    F._fmt("content.table_repeat_headers", "Repeat table headers", "Tables", "bool", (),
         "repeat the header row on every page a table continues onto — off prints headers once"),
    F._fmt("content.table_continuation_caption", "Continuation captions", "Tables", "bool", (),
         "stamp the table caption with \"(continued)\" above the repeated header on every page "
         "a captioned table continues onto (off default)"),
    F._fmt("content.table_row_break", "Row split policy", "Tables", "enum", ("avoid", "auto"),
         "avoid keeps each row on one page; auto lets a very tall row split across pages "
         "at the renderer's legal break points"),
    F._fmt("content.table_wrap", "Wrap text around tables", "Tables", "enum",
         ("off", "left", "right"),
         "off = the table fills the column · left/right = the table floats there at 48% of one "
         "column and following paragraphs flow around it (narrower tables work best — set a "
         "Table spacing to give it a gutter). A float stays in one column and wins over the "
         "table width strategy below."),
    F._fmt("content.table_span", "Table width", "Tables", "enum",
         ("auto", "column", "half", "full"),
         "explicit table width: auto grades by table columns, column keeps the table inside "
         "one text column, half spans half the page width, full spans all columns. Explicit "
         "modes override automatic wide-table grading; a floated table (Wrap text around "
         "tables) always stays in one column."),
    F._fmt("content.span_wide_tables", "Wide tables span the columns", "Tables", "bool", (),
         "a table is widened to as many text columns as it is wide — in a 4-column layout a "
         "2-column table spans 2, a 3-column one 3, a 4-column one all 4 (it breaks out of "
         "the column flow, so text does not run beside it). Used only while Table width is "
         "auto and the table is not floated."),
    F._slider("content.span_min_table_cols", "Span tables from (columns)", "Tables",
            1, 8, 1, 2,
            "floor for automatic wide-table grading: a table needs at least this many table "
            "columns before it widens (1-column tables always stay inside their column); "
            "ignored by explicit Table width modes and floats", integral=True),

    # -------------------------------------------- format · Quotes & figures
    F._slider("content.quote_scale", "Quote scale ×", "Quotes & figures", 0.5, 1.6, 0.05, 1.0,
            "multiplier on block-quote type"),
    F._slider("content.image_scale", "Image width ×", "Quotes & figures", 0.2, 1.0, 0.05, 1.0,
            "maximum width of images", var="--mdp-img-scale"),
    F._slider("content.pdf_embed_dpi", "PDF embed resolution (DPI)", "Quotes & figures",
            72, 300, 6, 144,
            "raster resolution used when a local PDF page is embedded as a figure "
            "(pages are cached by file, page and DPI)", integral=True),
    F._slider("content.quote_pad_mm", "Quote padding (mm)", "Quotes & figures", 0, 4, 0.01, 0.8,
            "space between a quote's text and its rule, all four sides — empty = the style's "
            "value", var="--mdp-quote-pad"),
    F._fmt("content.quote_pad", "Padding T,R,B,L", "Quotes & figures", "text", (),
         "four values, comma or space separated (top,right,bottom,left); one value = all "
         "sides, two = vertical,horizontal — this beats the uniform padding above"),
    F._color("content.quote_bg", "Quote background", "Quotes & figures",
           "background tint of a block quote; empty = the style's value"),
    F._fmt("content.figure_captions", "Figure captions", "Quotes & figures", "bool", (),
         "an image with alt text becomes a captioned figure (its alt text is the caption; "
         "a title in the link wins)"),

    # ------------------------------------------------ format · Colour
    F._color("content.accent_color", "Accent", "Colour",
           "rules, numbers, drop caps and shaded boxes at once (e.g. 1f3a5f)"),
    F._color("content.ink_color", "Text", "Colour", "the body text colour"),
    F._color("content.muted_color", "Secondary text", "Colour",
           "captions, page numbers, meta text"),
    F._color("content.rule_color", "Rules & hairlines", "Colour",
           "the colour of generic rules (table cell borders keep their own)"),
    F._color("content.link_color", "Link colour", "Colour",
           "colours links and cross references; empty = the style's value"),
    F._color("content.hr_color", "Horizontal rule", "Colour",
           "colour of the thematic break (---) line; empty = the style's value"),

    # --------------------------------------------------- format · Scaling
    F._fmt("content.scale_mode", "Scaling", "Scaling", "enum", ("auto", "manual", "none"),
         "auto: type follows the logical page size — an A7 panel gets smaller type than "
         "an A4 page"),
    F._slider("content.scale_override", "Scale ×", "Scaling", 0.5, 2, 0.05, 1.0,
            "only with manual scaling, e.g. 1.2 — 1.0 = unchanged"),
    F._slider("content.scale_exponent", "Scaling exponent", "Scaling", 0, 0.6, 0.01, 0.25,
            "0.25 = subtle, 0.5 = stronger reaction to page size"),
    F._fmt("content.scale_spacing", "Scale spacing too", "Scaling", "bool", (),
         "mm-based rhythm (paragraphs, headings) follows the scale"),

    # ---------------------------------------------------- format · Document
    F._fmt("content.title_block", "Title block from front matter", "Document", "bool", (),
         "use title/author/date from the front matter as a title block"),
    F._fmt("content.frontmatter_mode", "Front matter", "Document", "enum",
         ("title-block", "verbatim", "both", "hide"),
         "title-block = rendered · verbatim = as raw text · both · hide"),
    F._fmt("content.toc", "Table of contents", "Document", "bool", (),
         "built from h1–h3 (tick page numbers below to print the page each heading is on)"),
    F._fmt("content.toc_title", "TOC heading", "Document", "text", (),
         "label printed above the table of contents, e.g. Contents — empty = no label"),
    F._fmt("content.toc_page_numbers", "TOC page numbers", "Document", "bool", (),
         "print the page for every TOC entry — costs two extra renders, because the pages "
         "are only known once the document has been typeset"),
    F._fmt("content.footnotes", "Footnotes", "Document", "bool", (),
         "on: [^1] becomes a real endnote; off keeps the literal marker"),
    F._fmt("content.named_blocks", "Named blocks", "Document", "bool", (),
         "a paragraph can say what job it does: :::note … ::: (lead, aside, note, warning, "
         "tip, smallprint) or a {.lead} line before it; an unknown name stays plain text"),
    F._fmt("content.markdown_flavor", "Markdown dialect", "Document", "enum",
         ("auto", "commonmark", "gfm", "obsidian", "both"),
         "auto follows what the document uses: GitHub's syntax (> [!note] alerts, task "
         "lists, ~~strike~~, bare-URL links) and Obsidian's (==highlight==, %%comments%%, "
         "#tags, [[wikilinks]], ![[embeds]], callouts); commonmark turns both off"),
    F._fmt("content.markdown_comments", "Hide %%comments%%", "Document", "bool", (),
         "Obsidian's hidden text is dropped from the print, never printed by accident "
         "(text inside code fences is left alone)"),
    F._fmt("content.markdown_tables", "Markdown tables", "Document", "bool", (), "Parse pipe tables."),
    F._fmt("content.markdown_tasks", "Task checkboxes", "Document", "bool", (), "Style GitHub and Obsidian task markers."),
    F._fmt("content.task_style", "Task checkbox style", "Document", "enum", ("box", "glyph", "plain"),
         "box = drawn square · glyph = ☑ / ☐ · plain = literal [x] / [ ] text"),
    F._fmt("content.task_visibility", "Which task items print", "Document", "enum",
         ("all", "hide-checked", "hide-unchecked"),
         "all prints every task item; hide-checked or hide-unchecked drops those list items from the print"),
    F._fmt("content.markdown_alerts", "Alerts and callouts", "Document", "bool", (), "Style Markdown alert blocks."),
    F._fmt("content.markdown_wikilinks", "Obsidian wikilinks", "Document", "bool", (), "Format Obsidian wiki references."),
    F._fmt("content.markdown_emoji", "Emoji shortcodes", "Document", "bool", (),
         "convert :smile:, :rocket: and other known GitHub emoji names to Unicode glyphs "
         "outside code spans and fences"),
    F._fmt("content.markdown_math", "Math handling", "Document", "enum", ("source", "hide", "report", "mathml"),
         "Typeset equations as MathML, retain source, hide, or retain source with a notice."),
    F._fmt("content.markdown_mermaid", "Mermaid handling", "Document", "enum", ("source", "hide", "report", "image"),
         "image renders automatically with an offline Mermaid CLI (mmdc, or set MDPRINT_MERMAID_CLI); image=\"file.svg\" supplies a diagram, otherwise retain/hide/report source."),
    F._fmt("content.geojson_rendering", "GeoJSON blocks", "Document", "enum", ("source", "map"),
         "source keeps GeoJSON fences as code · map draws point, line and polygon geometry "
         "as a static SVG figure offline (TopoJSON stays source)"),
    F._fmt("content.stl_rendering", "STL blocks", "Document", "enum", ("source", "figure"),
         "source keeps ASCII STL fences as code · figure draws the triangle mesh as a "
         "shaded static SVG projection offline"),
    F._fmt("content.markdown_attachments", "Obsidian media attachments", "Document", "enum", ("link", "source", "hide"),
         "Link to local PDF, audio and video attachments, retain their source, or hide them."),
    F._fmt("content.media_treatment", "Audio/video attachment style", "Document", "enum",
         ("link", "card", "hide"),
         "link = ordinary Markdown link · card = shaded static media card with type badge, "
         "file size and link · hide = omit the attachment"),
    F._fmt("content.markdown_embeds", "Resolve ![[embeds]]", "Document", "bool", (),
         "an embedded image goes through the normal figure path; an embedded note is read "
         "and inlined (3 levels deep, cycles stopped); anything missing prints visibly as "
         "[embed: name] and is reported"),
    F._out("content.vault_dir", "Vault folder", "text", (),
         "where [[Note]] and ![[Note]] are looked for, besides the source file's own folder"),
    F._fmt("content.footnote_marker", "Footnote marker", "Document", "enum",
         ("bracket", "super"),
         "how a reference in the text looks: [1] in brackets, or a bare superscript 1"),
    F._fmt("content.footnote_numbers", "Footnote numbering", "Document", "enum",
         ("arabic", "alpha", "roman"),
         "what the notes count with — 1 / a / i, in the text and in the list"),
    F._fmt("content.footnote_separator", "Footnote rule", "Document", "bool", (),
         "the short line between the text and the notes at the end"),
    F._fmt("content.doc_lang", "Language", "Document", "text", (),
         "BCP-47 tag for hyphenation and accessibility (e.g. en, de, fr) — empty = "
         "the front matter's lang:, else en"),
    F._fmt("content.smart_quotes", "Smart quotes", "Document", "bool", (),
         "off by default: when on, straight quotes become the document language's "
         "typographic pair — German „…“ and ‚…‘, English “…” and ‘…’ — and -- becomes a "
         "dash. Code spans, code fences and link titles are left as written; a language "
         "with no pair is left untouched and reported"),
    F._fmt("content.patterns", "Block patterns", "Style", "patterns", (),
         "ordered pattern ids and typed option values; enable and edit them in the "
         "Patterns panel (schema v3; no CSS text is stored in the job)"),

    # --------------------------------------------------------- format · CSS
    F._out("css.extra_css_file", "CSS file", "path", (),
         "loaded before the text box below"),
    F._fmt("css.extra_css", "CSS overrides (text)", "CSS", "multiline", (),
         "wins last: override any --mdp-* variable or add your own rules here"),
    F._fmt("css.disable_base_css", "Disable base CSS", "CSS", "bool", (),
         "drops the shared foundation — only for debugging a style"),
    F._fmt("css.disable_style_css", "Disable style CSS", "CSS", "bool", (),
         "drops the selected style, keeping the base and your overrides"),
)


# Every remaining stylesheet variable gets a control.  These rows store their value in
# job.css.variables, so they feed the stylesheet directly (last in the cascade).
_EXTRA_CSS_FIELDS: tuple[F.Field, ...] = tuple(
    F._register(F.Field(key, label, "text", (), help, section, 22, var=var))
    for key, label, help, section, var in CSS_VARIABLE_FIELDS
)
