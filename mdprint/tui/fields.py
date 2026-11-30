"""Field definitions: every option, its widget type and where it lives in the UI.

Keeping the option surface declarative means the TUI, the CLI flags and the job
JSON stay in sync: a field is added once here and appears in the form.

Every field also declares its **group**, which is what a preset carries:

* ``output`` — the print set-up: paper, imposition, marks, files (notebook tabs)
* ``format`` — the look: columns, type, margins, CSS (the GUI's format sidebar)

so an output preset and a format preset can be picked independently.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..paper import PAPERS
from ..spec import MODES  # noqa: F401  (re-exported: F.MODES is used by front ends)

GROUPS = ("output", "format")
#: sections shown as notebook tabs (output) and as sidebar blocks (format), in order
SECTIONS_OUTPUT = ("Sheet", "Output")
SECTIONS_FORMAT = ("Style", "Columns", "Typesetting", "Text area", "Scaling",
                   "Document", "CSS")
SECTIONS = SECTIONS_OUTPUT + SECTIONS_FORMAT
#: every section in one tuple — the TUI still renders one tab per section
TABS = SECTIONS


@dataclass(frozen=True)
class Field:
    key: str                    # dotted path into Job, e.g. "content.columns"
    label: str
    kind: str = "text"          # text|int|float|bool|enum|multiline|path
    choices: tuple = ()
    help: str = ""
    tab: str = "Sheet"
    width: int = 22
    group: str = "output"

    def as_kwargs(self) -> dict:
        return {"kind": self.kind, "choices": list(self.choices), "help": self.help,
                "label": self.label, "width": self.width}


PAPER_CHOICES = tuple(sorted(PAPERS))
GUIDE_CHOICES = ("style", "fold", "fold+cut", "frame", "crop", "none")
MARK_CHOICES = ("none", "corners", "crosses")
NUMBER_CHOICES = ("footer-center", "footer-outer", "header-outer", "off")
RULE_CHOICES = ("style", "none", "hairline", "solid", "dashed")


def _sheet(key, label, kind="text", choices=(), help="", width=22):
    return Field(key, label, kind, choices, help, "Sheet", width, "output")


def _out(key, label, kind="text", choices=(), help="", width=22):
    return Field(key, label, kind, choices, help, "Output", width, "output")


def _fmt(key, label, section, kind="text", choices=(), help="", width=22):
    return Field(key, label, kind, choices, help, section, width, "format")


FIELDS: tuple[Field, ...] = (
    # ------------------------------------------------------- output · Sheet
    _sheet("sheet.paper", "Paper size", "enum", PAPER_CHOICES,
           "The paper that goes into the printer — A4, A5, Letter…"),
    _sheet("sheet.orientation", "Orientation", "enum", ("auto", "portrait", "landscape"),
           "auto picks the orientation that makes the grid fit the finished panel"),
    _sheet("sheet.pages_per_sheet", "Pages per sheet", "int",
           (), "booklet: 4/8/16 · nup: 2/4/6/8/9/16 — with duplex that is half per "
               "printed side"),
    _sheet("sheet.cols", "Grid columns", "int", (), "empty = automatic", 16),
    _sheet("sheet.rows", "Grid rows", "int", (), "empty = automatic", 16),
    _sheet("sheet.duplex", "Duplex", "bool", (),
           "off prints one side only; folded modes ignore it"),
    _sheet("sheet.auto_rotate", "Auto-rotate", "bool", (),
           "nup: keep the logical page portrait and turn it 90° onto a landscape cell "
           "(instead of reshaping the page to the cell) — the page shape changes"),
    _sheet("sheet.flip", "Flip on", "enum", ("short", "long"),
           "short edge for top-bound booklets, long edge for side-bound"),
    _sheet("sheet.gap_mm", "Gap (mm)", "float", (),
           "space around every page on the sheet"),
    _sheet("sheet.gutter_mm", "Gutter (mm)", "float", (),
           "extra margin at the spine"),
    _sheet("sheet.paper_thickness_mm", "Paper thickness (mm)", "float", (),
           "one sheet — used for the spine estimate and to derive the booklet creep "
           "(e.g. 0.10 for 100 g/m², 0.13 for 120 g/m²)"),
    _sheet("sheet.creep_mm", "Creep (mm)", "float", (),
           "booklet creep compensation: the innermost leaf is shifted this far toward the "
           "spine so a folded, untrimmed booklet lines up (empty + a paper thickness "
           "derives it from the leaf count)"),
    _sheet("sheet.signature_pages", "Signature (pages)", "int", (),
           "booklet only: split the document into signatures of this many pages, each "
           "folded and stapled on its own (empty = one signature; rounded up to whole sheets)"),
    _sheet("sheet.guides", "Fold/cut guides", "enum", GUIDE_CHOICES,
           "style = a sensible default for the mode: fold lines, the cut line of a zine, "
           "a frame for handouts"),
    _sheet("sheet.marks", "Crop marks", "enum", MARK_CHOICES,
           "corner ticks or crosses at the sheet edges"),
    _sheet("sheet.guides_overlay", "Type area into the PDF", "enum",
           ("off", "area", "area+columns", "area+columns+cells", "all"),
           "off=nothing · area=margins · +columns=column rules · +cells=sheet cells · "
           "all=+mm rulers — for proofing, not for the final print"),
    _sheet("sheet.page_numbers", "Page numbers", "enum", NUMBER_CHOICES,
           "where the number sits on the sheet"),
    _sheet("sheet.page_offset", "First number", "int", (),
           "number printed on the first page"),
    _sheet("sheet.pad_to_even", "Pad to even pages", "bool", (),
           "keeps front and back together when printing duplex"),
    _sheet("sheet.reader_pdf", "Also write a reading copy", "bool", (),
           "logical pages in reading order, as NAME_Leseseiten.pdf"),
    _sheet("sheet.cover_page", "Blank cover page", "bool", (),
           "inserts one empty page before page 1 (the cover carries no page number)"),
    _sheet("sheet.watermark", "Watermark", "text", (),
           "e.g. DRAFT — printed diagonally across the page"),
    _sheet("sheet.pages_per_sheet_preview", "Preview page count", "int", (),
           "how many logical pages the plan assumes before a build; a background count "
           "replaces it automatically"),

    # ------------------------------------------------------ output · Output
    _out("output_dir", "Output folder", "path", (),
         "empty = next to the input file"),
    _out("name_suffix", "Name suffix", "text", (),
         "appended to every file name"),
    _out("renderer", "PDF renderer", "enum", ("auto", "chromium", "weasyprint"),
         "auto = the shared Edge/Chrome renderer; WeasyPrint only as a fallback"),
    _out("open_after", "Open the PDF after building", "bool", (),
         "open the finished PDF in the system viewer as soon as the build ends"),
    _out("combine", "Combine files", "bool", (),
         "build all inputs as ONE document, each file starting on a new page"),
    _out("keep_html", "Also save the HTML", "bool", (),
         "writes the intermediate HTML next to the PDF"),

    # ------------------------------------------------------ format · Style
    _fmt("css.style_id", "Style", "Style", "text", (),
         "the selected style — pick one in the style list (Ctrl+G opens the gallery)"),
    _fmt("css.style_dir", "Style folder", "Style", "path", (),
         "folder holding catalog.json and the *.css files"),
    _fmt("css.font_dir", "Font folder", "Style", "path", (),
         ".ttf/.otf files in here are embedded as @font-face"),

    # ---------------------------------------------------- format · Columns
    _fmt("content.columns", "Text columns", "Columns", "int", (),
         "0 = the style's own default (1…12); a new job starts with 2 columns", 16),
    _fmt("content.column_gap_mm", "Column gap (mm)", "Columns", "float", (),
         "space between two text columns"),
    _fmt("content.column_rule", "Column rule", "Columns", "enum", RULE_CHOICES,
         "style = what the style defines"),
    _fmt("content.balance_columns", "Balance columns", "Columns", "bool", (),
         "off fills the first column completely before the next"),

    # ------------------------------------------------- format · Typesetting
    _fmt("content.body_size_pt", "Body size (pt)", "Typesetting", "float", (),
         "empty = the style's value scaled to the logical page size"),
    _fmt("content.leading", "Line height", "Typesetting", "float", (),
         "line-height factor, e.g. 1.13"),
    _fmt("content.weight", "Font weight", "Typesetting", "int", (),
         "300…900 (400 = normal, 700 = bold)"),
    _fmt("content.body_font", "Font family", "Typesetting", "text", (),
         "full CSS font stack, e.g. 'Inter', 'Segoe UI', sans-serif"),
    _fmt("content.mono_font", "Monospace stack", "Typesetting", "text", (),
         "font-family used for code and tabular figures"),

    # -------------------------------------------------- format · Text area
    _fmt("content.margin_mm", "Margin (mm)", "Text area", "float", (),
         "the same margin on all four sides"),
    _fmt("content.margins_explicit", "Margins T,R,B,L (mm)", "Text area", "text", (),
         "e.g. 12,8,12,8 — overrides the single margin"),
    _fmt("content.para_gap_mm", "Paragraph spacing (mm)", "Text area", "float", (),
         "space between two paragraphs"),
    _fmt("content.heading_gap_mm", "Heading spacing (mm)", "Text area", "float", (),
         "space above a heading"),
    _fmt("content.list_indent_mm", "List indent (mm)", "Text area", "float", (),
         "indent of list text"),
    _fmt("content.list_step_mm", "List step (mm)", "Text area", "float", (),
         "extra indent per nesting level"),
    _fmt("content.first_line_indent_mm", "First-line indent (mm)", "Text area", "float",
         (), "0 = block paragraphs separated by spacing instead"),
    _fmt("content.justify", "Justified text", "Text area", "bool", (),
         "flush left and right edges"),
    _fmt("content.hyphenate", "Hyphenation", "Text area", "bool", (),
         "break long words at the line end"),
    _fmt("content.drop_caps", "Drop caps", "Text area", "bool", (),
         "the paragraph after a heading opens with a large decorated initial"),
    _fmt("content.widows", "Widows (min lines left)", "Text area", "int", (),
         "fewest lines a paragraph may leave behind on a page — 1 allows a "
         "paragraph to end with a single orphaned line, 2+ keeps them paired"),
    _fmt("content.orphans", "Orphans (min lines kept)", "Text area", "int", (),
         "fewest lines a paragraph may carry onto a fresh page"),
    _fmt("content.small_caps", "Small caps", "Text area", "bool", (),
         "render text in small capitals (font-variant)"),
    _fmt("content.letter_spacing", "Letter spacing", "Text area", "text", (),
         "extra tracking, e.g. 0.02em or 0.3pt — empty = the style's value"),
    _fmt("content.table_banding", "Table banding", "Text area", "enum",
         ("off", "shade", "accent"),
         "zebra rows: off · shade = a grey tint · accent = a tint of the "
         "style's accent colour"),
    _fmt("content.table_spacing", "Table spacing", "Text area", "text", (),
         "extra margin AROUND tables, e.g. \"1.5mm\" — empty = the style's "
         "block gap (usually 0.3mm)"),
    _fmt("content.table_wrap", "Wrap text around tables", "Text area", "enum",
         ("off", "left", "right"),
         "off = the table fills the column · left/right = the table floats "
         "there and the following paragraphs flow around it (narrower tables "
         "work best — set a Table spacing to give it a gutter)"),
    _fmt("content.heading_decoration", "Heading decoration", "Text area", "enum",
         ("style", "plain", "none"), "style = what the style defines"),
    _fmt("content.boxes", "Boxes/shading", "Text area", "bool", (),
         "off = purely typographic, no backgrounds"),

    # ----------------------------------------------------- format · Scaling
    _fmt("content.scale_mode", "Scaling", "Scaling", "enum", ("auto", "manual", "none"),
         "auto: type follows the logical page size — an A7 panel gets smaller type than "
         "an A4 page"),
    _fmt("content.scale_override", "Scale ×", "Scaling", "float", (),
         "only with manual scaling, e.g. 1.2"),
    _fmt("content.scale_exponent", "Scaling exponent", "Scaling", "float", (),
         "0.25 = subtle, 0.5 = stronger reaction to page size"),
    _fmt("content.scale_spacing", "Scale spacing too", "Scaling", "bool", (),
         "mm-based rhythm (paragraphs, headings) follows the scale"),
    _fmt("content.headings_scale", "Headings ×", "Scaling", "float", (),
         "multiplier on the style's heading size"),
    _fmt("content.code_scale", "Code ×", "Scaling", "float", (),
         "multiplier on code blocks"),
    _fmt("content.inline_code_scale", "Inline code ×", "Scaling", "float", (),
         "multiplier on `code` inside text"),
    _fmt("content.table_scale", "Tables ×", "Scaling", "float", (),
         "multiplier on table type"),
    _fmt("content.list_scale", "Lists ×", "Scaling", "float", (),
         "multiplier on list type"),
    _fmt("content.quote_scale", "Quotes ×", "Scaling", "float", (),
         "multiplier on block-quote type"),
    _fmt("content.image_scale", "Images ×", "Scaling", "float", (),
         "maximum width of images"),
    _fmt("content.code_autofit", "Shrink long code lines", "Scaling", "bool", (),
         "keeps overlong code inside the column instead of clipping it"),
    _fmt("content.code_min_pt", "Code minimum (pt)", "Scaling", "float", (),
         "shrinking never goes below this size"),
    _fmt("content.code_font_ratio", "Character width (em)", "Scaling", "float", (),
         "advance width of the monospace font — Consolas/Cascadia ≈ 0.60"),
    _fmt("content.code_wrap", "Wrap code", "Scaling", "bool", (),
         "alternative to shrinking: long lines are wrapped"),
    _fmt("content.tab_size", "Tab width", "Scaling", "int", (),
         "spaces per tab character in code blocks"),
    _fmt("content.span_wide_tables", "Wide tables span the columns", "Scaling", "bool", (),
         "a table is widened to as many text columns as it is wide — in a 4-column "
         "layout a 2-column table spans 2, a 3-column one 3, a 4-column one all 4 (it "
         "breaks out of the column flow, so text does not run beside it)"),
    _fmt("content.span_min_table_cols", "…from at least this many table columns",
         "Scaling", "int",
         (), "floor: a table needs at least this many table columns before it is "
             "widened (default 2 — 1-column tables always stay inside their column)"),

    # ---------------------------------------------------- format · Document
    _fmt("content.title_block", "Title block from front matter", "Document", "bool", (),
         "use title/author/date from the front matter as a title block"),
    _fmt("content.frontmatter_mode", "Front matter", "Document", "enum",
         ("title-block", "verbatim", "both", "hide"),
         "title-block = rendered · verbatim = as raw text · both · hide"),
    _fmt("content.toc", "Table of contents", "Document", "bool", (),
         "built from h1–h3 (tick page numbers below to print the page each heading is on)"),
    _fmt("content.toc_page_numbers", "TOC page numbers", "Document", "bool", (),
         "print the page for every TOC entry — costs two extra renders, because the pages "
         "are only known once the document has been typeset"),
    _fmt("content.footnotes", "Footnotes", "Document", "bool", (),
         "on: [^1] becomes a real endnote; off keeps the literal marker"),
    _fmt("content.doc_lang", "Language", "Document", "text", (),
         "BCP-47 tag for hyphenation and accessibility (e.g. en, de, fr) — empty = "
         "the front matter's lang:, else en"),
    _fmt("content.section_numbering", "Number sections", "Document", "bool", (),
         "prepends 1., 1.1 … to headings"),
    _fmt("content.figure_captions", "Figure captions", "Document", "bool", (),
         "an image with alt text becomes a captioned figure (its alt text is the "
         "caption; a title in the link wins)"),

    # --------------------------------------------------------- format · CSS
    _fmt("css.extra_css_file", "CSS file", "CSS", "path", (),
         "loaded before the text box below"),
    _fmt("css.extra_css", "CSS overrides (text)", "CSS", "multiline", (),
         "wins last: override any --mdp-* variable or add your own rules here"),
    _fmt("css.disable_base_css", "Disable base CSS", "CSS", "bool", (),
         "drops the shared foundation — only for debugging a style"),
    _fmt("css.disable_style_css", "Disable style CSS", "CSS", "bool", (),
         "drops the selected style, keeping the base and your overrides"),
)

FIELDS_BY_KEY = {f.key: f for f in FIELDS}
SECTION_GROUP = {name: "output" for name in SECTIONS_OUTPUT}
SECTION_GROUP.update({name: "format" for name in SECTIONS_FORMAT})


def fields_of_section(section: str) -> list[Field]:
    return [f for f in FIELDS if f.tab == section]


#: older callers ask by "tab"; a section is the same thing
fields_of_tab = fields_of_section


def fields_of_group(group: str) -> list[Field]:
    return [f for f in FIELDS if f.group == group]


def group_of(key: str) -> str:
    """Which preset kind owns a field key (unknown keys count as output)."""
    field = FIELDS_BY_KEY.get(key)
    return field.group if field else "output"


def get_value(job, key: str):
    """Read a dotted job attribute, normalising the composite UI-only fields."""
    if key == "content.margin_mm":
        m = job.content.margins_mm
        return m[0] if m and len(set(m)) == 1 else (m[0] if m else None)
    if key == "content.margins_explicit":
        m = job.content.margins_mm
        return "" if not m or len(set(m)) == 1 else ",".join(str(x) for x in m)
    if key == "content.scale_mode":
        if job.content.scale_override:
            return "manual"
        return "auto" if job.content.auto_scale else "none"
    if key == "sheet.pages_per_sheet_preview":
        return getattr(job, "_preview_pages", 8)
    obj, attr = _container(job, key)
    return getattr(obj, attr)


def set_value(job, key: str, raw) -> None:
    """Write a dotted job attribute, parsing the way the field type demands."""
    f = FIELDS_BY_KEY.get(key)
    if key == "sheet.pages_per_sheet_preview":
        job.__dict__["_preview_pages"] = int(raw or 8)
        return
    if key == "content.scale_mode":
        if raw in ("manual", "manuell"):
            job.content.auto_scale = True
            if job.content.scale_override is None:
                job.content.scale_override = 1.0
        elif raw in ("none", "keine"):
            job.content.auto_scale = False
            job.content.scale_override = None
        else:
            job.content.auto_scale = True
            job.content.scale_override = None
        return
    if key == "content.margin_mm":
        val = _as_float(raw)
        if val is None:
            job.content.margins_mm = None
        elif not job.content.margins_mm or len(set(job.content.margins_mm)) == 1:
            job.content.margins_mm = [val] * 4
        return
    if key == "content.margins_explicit":
        text = str(raw or "").strip()
        if not text:
            m = job.content.margins_mm
            if m and len(set(m)) > 1:
                job.content.margins_mm = [m[0]] * 4
            return
        parts = [p for p in text.replace(";", ",").split(",") if p.strip()]
        vals = [_as_float(p) for p in parts]
        if all(v is not None for v in vals) and len(vals) in (1, 4):
            job.content.margins_mm = [float(v) for v in vals] * (4 if len(vals) == 1 else 1)
        return
    obj, attr = _container(job, key)
    kind = f.kind if f else "text"
    if kind == "bool":
        value = bool(raw)
    elif kind == "int":
        value = _as_int(raw)
    elif kind == "float":
        value = _as_float(raw)
    elif kind == "path":
        text = "" if raw is None else str(raw).strip()
        value = text or None
    else:
        value = "" if raw is None else str(raw)
    setattr(obj, attr, value)


def get_locked_values(job, keys) -> dict:
    """Effective values of the given field keys.

    Used before a preset is applied: whatever the user pinned with the GUI's lock
    checkboxes (or ``mdprint locks --lock``) is read here and written back afterwards,
    so a preset can never silently overwrite a pinned value.
    """
    out: dict = {}
    for key in keys or ():
        if key in FIELDS_BY_KEY:
            out[key] = get_value(job, key)
    return out


def set_locked_values(job, values) -> list[str]:
    """Write pinned values back into a job; returns the keys that were restored."""
    restored: list[str] = []
    for key, value in (values or {}).items():
        if key not in FIELDS_BY_KEY:
            continue
        try:
            set_value(job, key, value)
            restored.append(key)
        except Exception:                    # a broken pin must not stop the load
            continue
    return sorted(restored)


def _container(job, key: str):
    """Resolve 'content.columns' → (job.content, 'columns'); bare keys → the job."""
    if "." not in key:
        return job, key
    head, attr = key.split(".", 1)
    obj = {"content": job.content, "sheet": job.sheet, "css": job.css}.get(head)
    return (obj if obj is not None else job), attr


def _as_int(raw):
    if raw is None or str(raw).strip() == "":
        return None
    return int(float(str(raw).replace(",", ".")))


def _as_float(raw):
    if raw is None or str(raw).strip() == "":
        return None
    return float(str(raw).replace(",", "."))
