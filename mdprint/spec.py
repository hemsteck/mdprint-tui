"""Job specification: every option the GUI and the CLI expose lives here.

The spec is the single source of truth.  ``cssbuild`` turns it into CSS custom
properties, ``impose`` reads the sheet/geometry part, ``mdrender`` reads the
content part.  Everything is JSON-serialisable so jobs can be saved, shared and
replayed (``--job job.json``).
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .job_migrations import JOB_SCHEMA_VERSION, backup_path, migrate_job_data

MODES = ("pages", "nup", "labels", "booklet", "zine", "pocketfold")
#: modes of older jobs/presets that were merged into another mode on load.  The
#: PocketMod is the classic one-cut zine fold, so its mode maps onto `zine`; `cards`
#: and `badges` are the spellings a user reaches for when they mean labels.
MODE_ALIASES = {"pocketmod": "zine", "cards": "labels", "badges": "labels"}
ORIENTATIONS = ("auto", "portrait", "landscape")
COLUMN_RULES = ("style", "none", "hairline", "solid", "dashed")
GUIDES = ("style", "none", "fold", "fold+cut", "crop", "frame")
MARKS = ("none", "corners", "crosses")
#: PDF page labels (/PageLabels).  "off" leaves every existing job's output exactly as it
#: was; "frontmatter" labels the pages before the body i, ii, iii and restarts the body at 1.
PAGE_LABELS = ("off", "frontmatter")
SHEET_IDENTIFY = ("off", "compact", "verbose")
#: Crop marks drawn in the margin *outside* the trim box.  "off" (the default) changes no
#: existing job's output; "corner" is four L-marks at the page corners, "full" adds a register
#: tick at each edge midpoint.  They need a margin: the sheet grows by the bleed, or by 3 mm
#: when the bleed is smaller than a mark needs (see mdprint.marks).
CROP_MARKS = ("off", "corner", "full")
#: how far the sheet may grow beyond the paper for a bleed, in mm
BLEED_MAX_MM = 10.0
#: booklet creep is a nudge, not a re-layout: the innermost leaf moves at most this far
CREEP_MAX_MM = 5.0


def _f(value, default=None):
    if value is None or value == "":
        return default
    return float(value)


def _i(value, default=None):
    if value is None or value == "":
        return default
    return int(float(value))


@dataclass(slots=True)
class ContentSpec:
    """Typography and column behaviour of the *logical* page."""

    columns: int = 0                    # 0 = the style's default_columns
    column_gap_mm: float | None = None
    column_rule: str = "style"          # style|none|hairline|solid|dashed
    balance_columns: bool = True

    body_size_pt: float | None = None   # None → style default
    leading: float | None = None        # line-height factor
    weight: int | None = None           # 300..900
    body_font: str | None = None        # full CSS font stack override
    mono_font: str | None = None

    margins_mm: list[float] | None = None   # [top,right,bottom,left]; None → style
    #: extra *inner* margin for a bound document: applied with @page :left/:right so the
    #: spine side of every page gets the room and the type block keeps its width
    binding_mm: float = 0.0
    #: one knob for the whole vertical rhythm: tight/normal/airy multiplies the same factor
    #: the "scale spacing too" switch uses, so the style still sets the shape and an explicit
    #: gap field still wins over both
    spacing_preset: str = "style"       # style|tight|normal|airy
    #: one knob for "make everything bigger": type and spacing together (a page for someone
    #: who reads at arm's length), on top of whatever else the job does
    scale_all: float | None = None
    #: Data-driven block patterns in application order: ``{pattern_id: {option: value}}``.
    #: Empty by default so existing jobs render exactly as before (schema v3).
    patterns: dict[str, dict] = field(default_factory=dict)
    #: Chromium 117+: "pretty" lets the breaker avoid a one-word last line, "balance" evens
    #: out headings; "auto" is the browser's own greedy breaker
    text_wrap: str = "auto"
    # ---- keeps: what may not be split across a page (CSS `break-inside` / `break-after`)
    keep_headings_with_next: bool = True     # a heading never sits alone at the foot of a page
    keep_figures_together: bool = True       # a figure and its caption stay on one page
    keep_quotes_together: bool = True        # a pull quote is not sliced by a page break
    keep_lists_together: bool = False        # a long list must be allowed to break
    bleed_mm: float = 0.0

    # Relative content scaling (multipliers on the style's own values).
    headings_scale: float = 1.0
    code_scale: float = 1.0
    inline_code_scale: float = 1.0
    table_scale: float = 1.0
    list_scale: float = 1.0
    quote_scale: float = 1.0
    image_scale: float = 1.0

    #: generous defaults: these beat each style's own tight values unless the user
    #: clears the field or sets another one ("more padding everywhere, small gaps")
    para_gap_mm: float | None = 0.8
    heading_gap_mm: float | None = None
    list_indent_mm: float | None = None
    list_step_mm: float | None = None
    first_line_indent_mm: float = 0.0

    hyphenate: bool = True
    justify: bool = False
    text_direction: str = "ltr"
    doc_lang: str = ""                  # BCP-47 tag for hyphenation/metadata; "" → front matter, else "en"
    #: Replace straight quotes with the document language's typographic pair — German „…“ and
    #: ‚…‘, English “…” and ‘…’ — and turn `--`/`---` into a dash.  Off by default, so an
    #: existing document's output is byte-for-byte what it was; code spans, code fences and link
    #: titles are never touched, and a language with no pair table is left as written and
    #: reported on the render warnings.
    smart_quotes: bool = False

    code_autofit: bool = True           # shrink overlong code lines to fit
    code_min_pt: float = 3.0            # shrinking never goes below this size
    code_font_ratio: float = 0.60       # monospace advance width in em
    code_block_font: str = ""
    code_block_pt: float | None = None
    code_ascii_art: str = "preserve"   # preserve|wrap
    code_auto_language: str = ""       # default lexer for fences without a language
    code_wrap: bool = True              # wrap long code lines by default
    tab_size: int = 4
    auto_scale: bool = True             # scale type with the logical page size
    scale_exponent: float = 0.25        # f = (page area / reference area) ** exponent
    scale_override: float | None = None # 1.0 disables scaling
    scale_spacing: bool = True          # also scale mm-based rhythm variables
    span_wide_tables: bool = True       # wide tables break out of the text columns (auto mode)
    table_span: str = "auto"            # auto|column|half|full — explicit table width
    span_min_table_cols: int = 2        # floor: narrower tables stay inside their column;
                                        # the span itself follows the table's width
    frontmatter_mode: str = "title-block"   # title-block|verbatim|both|hide
    heading_decoration: str = "style"   # style|plain|none
    section_numbering: bool = False
    drop_caps: bool = False             # initial caps on the paragraph after a heading
    figure_captions: bool = True        # ![alt](url) becomes a captioned figure
    widows: int | None = None           # None → the stylesheet (00_base says 3)
    orphans: int | None = None          # min lines a paragraph must keep on the page
    small_caps: bool = False
    letter_spacing: str = ""            # e.g. "0.02em" or "0.6pt"
    table_banding: str = "off"          # off|shade|accent — zebra rows
    table_spacing: str = ""             # extra margin AROUND tables, e.g. "1.5mm"
    pdf_embed_dpi: int = 144            # raster resolution for local PDF page embeds
    table_wrap: str = "off"             # off|left|right — text flows around the table
    wide_table_flow: str = "compact"    # compact|prose-below
    table_page_floats: bool = True      # allow compact captioned tables at the foot of a page
    table_repeat_headers: bool = True   # repeat the header row on continuation pages
    table_continuation_caption: bool = False  # stamp "Table N ... (continued)" on continuations
    table_row_break: str = "avoid"       # avoid|auto — allow a tall row to split across pages
    toc: bool = False
    toc_page_numbers: bool = False      # page numbers in the TOC (needs extra renders)
    toc_title: str = ""                 # heading printed above the TOC (e.g. "Contents")
    footnotes: bool = True               # [^1] footnotes + Term/: definition lists
    named_blocks: bool = True            # :::note … ::: containers and {.lead} paragraphs
    # ---- markdown dialect --------------------------------------------------------------
    markdown_flavor: str = "auto"        # auto|commonmark|gfm|obsidian|both
    markdown_comments: bool = True       # drop %%comments%% (Obsidian's hidden text)
    markdown_tables: bool = True
    markdown_tasks: bool = True
    task_style: str = "box"              # box|glyph|plain — task checkbox appearance
    task_visibility: str = "all"         # all|hide-checked|hide-unchecked
    markdown_alerts: bool = True
    markdown_wikilinks: bool = True
    markdown_emoji: bool = True          # :shortcode: → unicode glyph in GitHub modes
    markdown_math: str = "source"      # source|hide|report|mathml
    markdown_mermaid: str = "source"   # source|hide|report|image
    geojson_rendering: str = "source"  # source|map — static SVG for GeoJSON fences
    stl_rendering: str = "source"      # source|figure — static SVG mesh for ASCII STL
    markdown_attachments: str = "link" # link|source|hide
    media_treatment: str = "link"      # link|card|hide — audio/video/other attachments
    markdown_embeds: bool = True         # resolve ![[note]] and ![[image.png]] (Obsidian)
    vault_dir: str = ""                  # where [[…]]/![[…]] are looked for, besides the
    #                                      source file's own folder
    footnote_marker: str = "bracket"     # bracket|[1] | super — the shape of the reference
    footnote_numbers: str = "arabic"     # arabic|alpha|roman — the numbering of the notes
    footnote_separator: bool = True      # the rule between text and footnotes
    title_block: bool = True
    boxes: bool = True                  # style keeps its fenced boxes/shading
    variables: dict[str, str] = field(default_factory=dict)  # raw CSS var overrides

    # ---- ink & accent: one place to restyle a whole document ----------------
    # Empty = whatever the style (and 00_base.css) define.  These are the variables
    # every style already tunes, so overriding them here recolours rules, numbers,
    # links and shaded boxes at once instead of style by style.
    ink_color: str = ""                 # --mdp-ink: the text colour
    muted_color: str = ""               # --mdp-ink-2: captions, secondary text
    accent_color: str = ""              # --mdp-accent: rules, numbers, drop caps
    rule_color: str = ""                # --mdp-rule: generic hairlines
    heading_color: str = ""             # --mdp-heading-color (defaults to ink)

    # ---- headings beyond the scale ------------------------------------------
    heading_font: str = ""              # --mdp-heading-font ("" = inherit body font)
    heading_weight: int | None = None   # --mdp-heading-weight, 300…900
    heading_leading: float | None = None    # --mdp-heading-leading, e.g. 1.07
    heading_transform: str = "style"    # style|none|uppercase|small-caps
    heading_gap_below_mm: float | None = None   # 0.55 × the gap above by default

    # ---- the text block ----------------------------------------------------
    measure: str = ""                   # --mdp-measure: extra max-width, e.g. "38em"
    optical_sizing: str = "style"
    figure_spacing: str = "style"
    discretionary_ligatures: str = "style"
    font_axes: str = ""
    hyphen_languages: str = ""
    h1_spacing: str = ""
    h2_spacing: str = ""
    h3_spacing: str = ""
    h4_spacing: str = ""
    h5_spacing: str = ""
    h6_spacing: str = ""
    font_features: str = ""             # --mdp-font-features, e.g. "tabular-nums"

    #: "Figure 1." / "Table 3." in front of every caption: `document` counts through the whole
    #: document, `section` numbers by chapter (`Figure 2.1`), `off` leaves captions as written.
    #: A caption may carry a label — `{#fig:flow}` / `{#tbl:bench}` at its end — which
    #: `@fig:flow` / `@tbl:bench` in the text then resolves to its number.
    caption_numbers: str = "off"        # off|document|section
    #: `^^[text]` puts a note in the margin beside the line it belongs to.  Chromium has no
    #: `float: footnote` (that is WeasyPrint), so this is a float pulled out by a negative margin:
    #: the note stays where its paragraph is — which is exactly what makes it a sidenote rather
    #: than a footnote — and cannot be collected at the foot of the page.  Off by default, so a
    #: document containing `^^[` renders as written until this is turned on.
    sidenotes: bool = False
    inline_footnote_style: str = "endnote"  # endnote|margin — ^[inline] notes
    #: which side the notes hang on.  Chromium cannot know which page is the outer one, so the
    #: side is a choice rather than "outer".
    sidenote_side: str = "right"        # right|left
    #: how wide a note is; it hangs `width + 4mm` beyond the text column, so the page margin
    #: should be at least that wide (the build says so when it is not).
    sidenote_width_mm: float = 34.0
    # ---- lists -------------------------------------------------------------
    list_marker: str = "style"          # style|disc|square|dash|dot|none
    marker_color: str = ""              # --mdp-marker-color
    list_numbers: str = "arabic"        # arabic|alpha|roman — an ordered list's numbering
    list_item_gap_mm: float | None = None  # space between two items of the same list
    dl_style: str = "style"             # style|inline|none — Term/: definition lists

    # ---- code --------------------------------------------------------------
    code_bg: str = ""                   # --mdp-code-bg
    code_ink: str = ""                  # --mdp-code-ink: code block text colour
    link_color: str = ""                # --mdp-link-color: links and cross references
    hr_color: str = ""                  # --mdp-hr-color: thematic break rule
    code_border: str = "style"          # style|none|left|full
    highlight: bool = True              # syntax colour in fenced code blocks (needs pygments)
    highlight_theme: str = "auto"       # auto | a Pygments style name (inline colours)
    code_line_numbers: bool = False     # number the lines of a code block
    code_highlight: str = ""            # e.g. "3,5-7" — those lines get the highlighter's mark
    code_caption: bool = True           # a fence's title="…" becomes a caption under the block
    code_pad_mm: float | None = 0.8     # --mdp-code-pad, all sides
    code_pad: str = ""                  # --mdp-code-pad, "T,R,B,L" in mm (wins)

    # ---- tables ------------------------------------------------------------
    cell_pad: str = ""                  # --mdp-cell-pad, "T,R,B,L" in mm (wins)
    cell_pad_mm: float | None = 0.6     # --mdp-cell-pad, all sides
    head_bg: str = ""                   # --mdp-head-bg
    table_layout: str = "style"         # style|fixed|auto
    table_column_min_mm: float = 0.0    # auto column floor; 0 = longest unbreakable word
    table_column_max_mm: float = 31.75  # preferred auto-column cap (~90 pt)
    keep_tables_together: bool = False  # no table is split across a page
    table_rules: str = "style"          # style|none|rows|cols|all — which rules are drawn
    table_width_from_dashes: bool = False  # the delimiter row's dashes hint the column widths
    table_caption: str = "above"        # above|below|off — where a "Table:" caption sits

    # ---- boxes around blocks (quotes, figures, rules) ----------------------
    quote_pad_mm: float | None = 0.8    # --mdp-quote-pad, all sides
    quote_pad: str = ""                 # --mdp-quote-pad, "T,R,B,L" in mm (wins)
    quote_bg: str = ""                  # --mdp-quote-bg: block quote background
    block_gap_mm: float | None = 0.9    # --mdp-block-gap: space around a block
    baseline_grid_mm: float = 0.0       # 0 = off; snap leading/gaps to this grid
    baseline_snap_headings: bool = True  # snap heading spacing to the baseline grid
    baseline_snap_floats: bool = True    # snap float/block spacing to the baseline grid

    # ---- document ----------------------------------------------------------
    chapter_breaks: bool = False        # every h1 starts a new page
    chapter_dividers: bool = False      # every h1 gets its own centered divider page
    bibliography: bool = False           # collect external links into a References section


@dataclass(slots=True)
class SheetSpec:
    """One printed sheet: paper, the grid, marks and the output files.

    `slots=True` here and on `ContentSpec` (not on `Job`, which deliberately carries
    transient front-end state such as `_preview_pages`): a misspelled field name used to
    create a stray attribute and the setting silently did nothing — `sheet.per_sheet = 2`
    wrote a value that no code ever read.  With slots that is an immediate AttributeError.
    The mode is **not** here: `Job.mode` decides it and drives the build.
    """

    paper: str = "A4"
    orientation: str = "auto"
    duplex: bool = True
    flip: str = "short"                 # short|long

    sheet_margin_mm: float = 0.0        # printer non-printable inset
    rows: int | None = None             # grid on the sheet (nup/booklet)
    cols: int | None = None
    pages_per_sheet: int | None = None  # logical pages per printed sheet
                                        # (nup: both sides add up; duplex=False → per face)
    #: labels/cards mode: how many copies of the first page to print.  The sheet count follows
    #: from the grid (`pages_per_sheet`), so 70 labels at 21 per sheet is four sheets, the last
    #: one partly empty.
    label_count: int | None = None
    label_start_slot: int = 1          # skip used positions on the first sheet
    label_fill: str = "repeat"          # repeat page 1 or place each page once
    gap_mm: float = 0.0                 # gap between imposed pages
    trim_width_mm: float = 0.0          # logical panel trim, zero follows the grid
    trim_height_mm: float = 0.0
    fit: str = "auto"                   # auto (legacy), actual-size, fit
    paper_thickness_mm: float = 0.0     # one sheet, for the spine estimate and creep
    creep_mm: float = 0.0               # booklet creep: shift of the innermost leaf (mm);
                                        # 0 + a thickness derives it from the leaf count
    bleed_mm: float = 0.0               # printer's bleed: the media box grows by this much on
                                        # every side, the trim box stays the paper size
    crop_marks: str = "off"             # CROP_MARKS: marks outside the trim box
    signature_pages: int = 0            # booklet: pages per folded signature (0 = one)
    equal_signatures: bool = False      # pad the last signature to the full group size
    pad_to_even: bool = True            # blank page so duplex pairs stay aligned
    guides: str = "style"               # GUIDES
    marks: str = "none"                 # MARKS (registration/crop marks)
    page_numbers: str = "footer-center"  # off|footer-center|footer-outer|header-outer
    #: PDF page labels (/PageLabels): "off" (the default) changes no existing job's output;
    #: "frontmatter" labels the pages before the body's first chapter i, ii, iii and restarts
    #: the body at 1, the way a real book counts — a reader who jumps to "page 12" lands on
    #: the twelfth printed body page.  The boundary is the first chapter heading the table of
    #: contents machinery resolves; a document with no front matter (or no heading to mark
    #: where the body begins) is labelled not at all, and the build says so.
    page_labels: str = "off"
    reader_pdf: bool = True             # also emit reading-order PDF (booklet/zine)
    cover_page: bool = False            # force blank first page
    auto_rotate: bool = False           # nup: keep the logical page portrait and turn
                                        # it on a landscape cell instead of reshaping it
    page_offset: int = 1                # number of the first logical page
    watermark: str = ""
    #: A running head, stamped at the PDF stage (only the finished document knows which page a
    #: chapter landed on).  Tokens: {title} {chapter} {page} {pages} {mode} {style} {date} —
    #: an unknown token is printed as written rather than silently dropped.
    running_head: str = ""
    #: off by default, so adding this feature changed no existing job's output
    running_head_position: str = "off"  # off|header-center|header-outer|footer-center|footer-outer
    running_head_rule: bool = True      # a hairline under a head, the way a book has one
    guides_overlay: str = "off"         # type-area parts printed into the PDF
                                        # off|area|area+columns|area+columns+cells|all
    sheet_identify: str = "verbose"     # bottom sheet-margin identification overlay
                                        # off|compact|verbose; verbose defaults for new jobs


@dataclass
class CssSpec:
    style_id: str = ""                 # "" = preferred default of the catalogue
    style_dir: str = ""                 # alternative styles/ folder
    font_dir: str = ""                  # optional folder with local .ttf/.otf faces
    extra_css: str = ""                 # appended last (wins)
    module_css: dict[str, str] = field(default_factory=dict)
    extra_css_file: str = ""
    disable_style_css: bool = False     # use 00_base.css only
    disable_base_css: bool = False
    variables: dict[str, str] = field(default_factory=dict)


@dataclass
class Job:
    inputs: list[str] = field(default_factory=list)
    mode: str = "booklet"
    style_id: str = ""                 # "" = preferred default of the catalogue
    content: ContentSpec = field(default_factory=ContentSpec)
    sheet: SheetSpec = field(default_factory=SheetSpec)
    css: CssSpec = field(default_factory=CssSpec)
    output_dir: str = ""
    name_suffix: str = ""
    open_after: bool = False
    combine: bool = False                 # build all inputs as ONE document
    combine_page_break: bool = True       # insert a page break before each combined file
    keep_html: bool = False
    renderer: str = "auto"              # vivliostyle|auto|chromium|weasyprint
    calibration_printer: str = ""
    calibration_x_mm: float = 0.0
    calibration_y_mm: float = 0.0
    block_layouts: dict[str, dict] = field(default_factory=dict)
    setting_sources: dict[str, list[str]] = field(default_factory=dict, repr=False, compare=False)
    #: Runtime-only origin map ("explicit"/"preset") for settings; excluded from job JSON so
    #: existing files/presets stay byte-compatible.  Absence means the spec/style default.
    field_provenance: dict[str, str] = field(default_factory=dict, repr=False, compare=False)
    #: Persisted JSON schema version; older documents are upgraded by job_migrations.
    schema_version: int = JOB_SCHEMA_VERSION

    # ---------------------------------------------------------------- helpers
    def effective_style_id(self) -> str:
        return self.css.style_id or self.style_id

    @property
    def migration_report(self) -> dict:
        """Report of the schema migration applied when this job was loaded."""
        report = self.__dict__.get("_migration_report")
        if report:
            return dict(report)
        return {"from": int(self.schema_version), "to": int(self.schema_version), "changes": []}

    @property
    def migration_backup(self) -> str:
        """Path of the one-time ``.vN.bak`` copy written by ``Job.load`` after a migration."""
        return str(self.__dict__.get("_migration_backup", ""))

    def clone(self) -> "Job":
        """Independent deep copy of this job (including runtime provenance)."""
        from .job_ops import clone_job
        return clone_job(self)

    def diff(self, other: "Job"):
        """Structured recursive difference from this job to *other*."""
        from .job_ops import diff_jobs
        return diff_jobs(self, other)

    def merge(self, other: "Job", base: "Job | None" = None, *, prefer: str = "other") -> "Job":
        """Merge *other* over a clone of this job; see ``job_ops.merge_jobs``."""
        from .job_ops import merge_jobs
        return merge_jobs(self, other, base=base, prefer=prefer)

    def apply_patch(self, patch, *, inplace: bool = False, validate: bool = True) -> "Job":
        """Apply a ``JobDiff``/change list/path→value mapping and return the job."""
        from .job_ops import apply_job_patch
        return apply_job_patch(self, patch, inplace=inplace, validate=validate)

    def validate_findings(self):
        """Structured validation issues (``code``/``severity``/``key``/``hint``/``message``)."""
        from .validation import validation_issues
        return validation_issues(self)

    def settings(self, session=None):
        """Typed settings accessor for this job (see ``mdprint.settings_access``)."""
        from .settings_access import Settings
        return Settings(self, session)

    def set_mode(self, mode: str) -> "Job":
        mode = mode.strip().lower()
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        self.mode = mode
        return self

    def to_dict(self) -> dict[str, Any]:
        data = dataclasses.asdict(self)
        data.pop("field_provenance", None)      # runtime-only, never persisted
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Job":
        data = dict(data or {})
        data.pop("field_provenance", None)      # never accepted from saved JSON
        # a mode that was merged away (e.g. pocketmod → zine) is migrated on load, so
        # jobs and presets written before the change keep working
        requested = str(data.get("mode", "") or "").strip().lower()
        data, migration_report = migrate_job_data(data)
        if requested in MODE_ALIASES:
            data["mode"] = MODE_ALIASES[requested]
        job = cls._from_dict_unmigrated(data)
        if not isinstance(job.setting_sources, dict) or any(
                not isinstance(key, str) or not isinstance(lines, list)
                or not all(isinstance(line, str) for line in lines)
                for key, lines in job.setting_sources.items()):
            raise ValueError("Invalid job setting history.")
        if requested in MODE_ALIASES:
            job.__dict__["_migrated_mode"] = requested
            # the legacy mode was stated on the portrait face; the fold it maps onto
            # needs the landscape face (4 columns x 2 rows for A7 panels)
            if job.sheet.orientation == "portrait":
                job.sheet.orientation = "landscape"
                job.__dict__["_migrated_orientation"] = True
        from .token_migrations import migrate_job
        migrate_job(job)
        if migration_report.get("changes"):
            job.__dict__["_migration_report"] = migration_report
        return job

    @classmethod
    def _from_dict_unmigrated(cls, data: dict[str, Any]) -> "Job":
        content = ContentSpec(**{k: v for k, v in (data.pop("content", None) or {}).items()
                                 if k in ContentSpec.__dataclass_fields__})
        sheet = SheetSpec(**{k: v for k, v in (data.pop("sheet", None) or {}).items()
                             if k in SheetSpec.__dataclass_fields__})
        css = CssSpec(**{k: v for k, v in (data.pop("css", None) or {}).items()
                         if k in CssSpec.__dataclass_fields__})
        known = cls.__dataclass_fields__
        rest = {k: v for k, v in data.items() if k in known}
        return cls(content=content, sheet=sheet, css=css, **rest)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "Job":
        return cls.from_dict(json.loads(text))

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.write_text(self.to_json(), encoding="utf-8")
        return p

    @classmethod
    def load(cls, path: str | Path) -> "Job":
        p = Path(path)
        text = p.read_text(encoding="utf-8")
        job = cls.from_json(text)
        report = job.migration_report
        semantic = [change for change in report.get("changes", [])
                    if change.get("path") != "schema_version"]
        if report.get("from", report.get("to", 0)) != report.get("to") and semantic:
            backup = backup_path(p, report["from"])
            if not backup.exists():
                backup.write_text(text, encoding="utf-8")
            job.__dict__["_migration_backup"] = str(backup)
        return job

    def validate(self) -> list[str]:
        """Return human-readable warnings; raise only on impossible geometry."""
        issues = self.validate_findings()
        for issue in issues:
            if issue.severity == "error":
                raise ValueError(issue.message)
        return [issue.message for issue in issues if issue.severity == "warning"]


# --------------------------------------------------------------------------- presets
def _p(**kw) -> dict[str, Any]:
    return kw


MODE_PRESETS: dict[str, Job] = {}

# A preset carries one *kind* of settings:
#   output  — mode, paper, imposition, marks (the "print set-up")
#   format  — content/typography/columns and the style choice (the "look")
#   css     — CSS overrides, CSS variables and inline stylesheet rules
# They are applied independently, so any output set-up can be combined with any look
# and CSS recipe.
PRESET_KINDS = ("output", "format", "css")
#: kind of every built-in preset (user presets carry theirs in the store)
PRESET_KIND: dict[str, str] = {}
#: a fresh session starts from these two
DEFAULT_OUTPUT_PRESET = "a4-1sheet"
#: legacy names that must keep resolving (old CLI flags, stored jobs, scripts)
PRESET_ALIASES = {"a4-1seite": "a4-1sheet"}
DEFAULT_FORMAT_PRESET = "a4-4column"


def _register(name: str, job: Job, kind: str = "output") -> None:
    """Register one built-in preset, strictly one kind of settings.

    An **output** preset carries mode/paper/imposition/marks only and an empty look;
    a **format** preset carries typography/columns/CSS only and no sheet or mode.  So a
    print set-up can never quietly change the columns and a look can never change the
    paper — the two lists in the GUI and `apply_to_job(kind=…)` enforce the same split.
    """
    if kind == "output":
        job.content = ContentSpec()
        job.css = CssSpec()
        job.style_id = ""
    elif kind == "format":
        job.sheet = SheetSpec()
        job.mode = "pages"
    MODE_PRESETS[name] = job
    PRESET_KIND[name] = kind


# ---- print set-up presets (imposition only — no columns, no typography) ---------------
_register("a4-1sheet", Job(mode="pages",
    sheet=SheetSpec(paper="A4", orientation="portrait", pages_per_sheet=1,
                    duplex=False, guides="none", marks="none")))

_register("a7-booklet-a4", Job(mode="booklet",
    sheet=SheetSpec(paper="A4", orientation="landscape", pages_per_sheet=16,
                    duplex=True, flip="short", guides="fold")))

_register("a6-booklet-a4", Job(mode="booklet",
    sheet=SheetSpec(paper="A4", orientation="auto", pages_per_sheet=8,
                    duplex=True, flip="short", guides="fold")))

_register("a5-booklet-a4", Job(mode="booklet",
    sheet=SheetSpec(paper="A4", orientation="landscape", pages_per_sheet=4,
                    duplex=True, flip="short", guides="fold")))

_register("nup-4-handout", Job(mode="nup",
    sheet=SheetSpec(paper="A4", orientation="auto", pages_per_sheet=4, duplex=False,
                    flip="long", guides="frame")))

_register("zine-a4", Job(mode="zine",
    sheet=SheetSpec(paper="A4", orientation="landscape", duplex=False, guides="fold+cut")))

# PocketMod: no own mode — the PocketMod is this zine fold (one sheet, one cut, 8
# pages).  An old job/preset that still says `pocketmod` is loaded as `zine`
# (spec.MODE_ALIASES) and reported as such.

_register("pocketfold-a4", Job(mode="pocketfold",
    sheet=SheetSpec(paper="A4", orientation="landscape", duplex=False,
                    guides="fold")))

# ---- look presets (typography/columns only — no sheet, no mode) ------------------------
_register("a4-4column", Job(content=ContentSpec(columns=4, body_size_pt=7.5)), kind="format")

_register("a4-3column", Job(content=ContentSpec(columns=3, body_size_pt=6.0)), kind="format")

_register("a4-2column", Job(content=ContentSpec(columns=2, body_size_pt=7.5)), kind="format")


def preset_names() -> list[str]:
    return sorted(MODE_PRESETS)


def preset(name: str) -> Job:
    if name not in MODE_PRESETS:
        raise KeyError(f"unknown preset {name!r}: {', '.join(preset_names())}")
    job = Job.from_dict(MODE_PRESETS[name].to_dict())
    job.__dict__["_preset_kind"] = PRESET_KIND[name]
    return job
