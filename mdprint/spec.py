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

MODES = ('pages', 'nup', 'labels', 'booklet', 'zine', 'pocketfold')
MODE_ALIASES = {'pocketmod': 'zine', 'cards': 'labels', 'badges': 'labels'}
ORIENTATIONS = ('auto', 'portrait', 'landscape')
COLUMN_RULES = ('style', 'none', 'hairline', 'solid', 'dashed')
GUIDES = ('style', 'none', 'fold', 'fold+cut', 'crop', 'frame')
MARKS = ('none', 'corners', 'crosses')
PAGE_LABELS = ('off', 'frontmatter')
SHEET_IDENTIFY = ('off', 'compact', 'verbose')
CROP_MARKS = ('off', 'corner', 'full')
BLEED_MAX_MM = 10.0
CREEP_MAX_MM = 5.0

@dataclass(slots=True)
class ContentSpec:
    """Typography and column behaviour of the *logical* page."""
    columns: int = 0
    column_gap_mm: float | None = None
    column_rule: str = 'style'
    balance_columns: bool = True
    body_size_pt: float | None = None
    leading: float | None = None
    weight: int | None = None
    body_font: str | None = None
    mono_font: str | None = None
    margins_mm: list[float] | None = None
    binding_mm: float = 0.0
    spacing_preset: str = 'style'
    scale_all: float | None = None
    patterns: dict[str, dict] = field(default_factory=dict)
    text_wrap: str = 'auto'
    keep_headings_with_next: bool = True
    keep_figures_together: bool = True
    keep_quotes_together: bool = True
    keep_lists_together: bool = False
    bleed_mm: float = 0.0
    headings_scale: float = 1.0
    code_scale: float = 1.0
    inline_code_scale: float = 1.0
    table_scale: float = 1.0
    list_scale: float = 1.0
    quote_scale: float = 1.0
    image_scale: float = 1.0
    para_gap_mm: float | None = 0.8
    heading_gap_mm: float | None = None
    list_indent_mm: float | None = None
    list_step_mm: float | None = None
    first_line_indent_mm: float = 0.0
    hyphenate: bool = True
    justify: bool = False
    text_direction: str = 'ltr'
    doc_lang: str = ''
    smart_quotes: bool = False
    code_autofit: bool = True
    code_min_pt: float = 3.0
    code_font_ratio: float = 0.6
    code_block_font: str = ''
    code_block_pt: float | None = None
    code_ascii_art: str = 'preserve'
    code_auto_language: str = ''
    code_wrap: bool = True
    tab_size: int = 4
    auto_scale: bool = True
    scale_exponent: float = 0.25
    scale_override: float | None = None
    scale_spacing: bool = True
    span_wide_tables: bool = True
    table_span: str = 'auto'
    span_min_table_cols: int = 2
    frontmatter_mode: str = 'title-block'
    heading_decoration: str = 'style'
    section_numbering: bool = False
    drop_caps: bool = False
    figure_captions: bool = True
    widows: int | None = None
    orphans: int | None = None
    small_caps: bool = False
    letter_spacing: str = ''
    table_banding: str = 'off'
    table_spacing: str = ''
    pdf_embed_dpi: int = 144
    table_wrap: str = 'off'
    wide_table_flow: str = 'compact'
    table_page_floats: bool = True
    table_repeat_headers: bool = True
    table_continuation_caption: bool = False
    table_row_break: str = 'avoid'
    toc: bool = False
    toc_page_numbers: bool = False
    toc_title: str = ''
    footnotes: bool = True
    named_blocks: bool = True
    markdown_flavor: str = 'auto'
    markdown_comments: bool = True
    markdown_tables: bool = True
    markdown_tasks: bool = True
    task_style: str = 'box'
    task_visibility: str = 'all'
    markdown_alerts: bool = True
    markdown_wikilinks: bool = True
    markdown_emoji: bool = True
    markdown_math: str = 'source'
    markdown_mermaid: str = 'source'
    geojson_rendering: str = 'source'
    stl_rendering: str = 'source'
    markdown_attachments: str = 'link'
    media_treatment: str = 'link'
    markdown_embeds: bool = True
    vault_dir: str = ''
    footnote_marker: str = 'bracket'
    footnote_numbers: str = 'arabic'
    footnote_separator: bool = True
    title_block: bool = True
    boxes: bool = True
    variables: dict[str, str] = field(default_factory=dict)
    ink_color: str = ''
    muted_color: str = ''
    accent_color: str = ''
    rule_color: str = ''
    heading_color: str = ''
    heading_font: str = ''
    heading_weight: int | None = None
    heading_leading: float | None = None
    heading_transform: str = 'style'
    heading_gap_below_mm: float | None = None
    measure: str = ''
    optical_sizing: str = 'style'
    figure_spacing: str = 'style'
    discretionary_ligatures: str = 'style'
    font_axes: str = ''
    hyphen_languages: str = ''
    h1_spacing: str = ''
    h2_spacing: str = ''
    h3_spacing: str = ''
    h4_spacing: str = ''
    h5_spacing: str = ''
    h6_spacing: str = ''
    font_features: str = ''
    caption_numbers: str = 'off'
    sidenotes: bool = False
    inline_footnote_style: str = 'endnote'
    sidenote_side: str = 'right'
    sidenote_width_mm: float = 34.0
    list_marker: str = 'style'
    marker_color: str = ''
    list_numbers: str = 'arabic'
    list_item_gap_mm: float | None = None
    dl_style: str = 'style'
    code_bg: str = ''
    code_ink: str = ''
    link_color: str = ''
    hr_color: str = ''
    code_border: str = 'style'
    highlight: bool = True
    highlight_theme: str = 'auto'
    code_line_numbers: bool = False
    code_highlight: str = ''
    code_caption: bool = True
    code_pad_mm: float | None = 0.8
    code_pad: str = ''
    cell_pad: str = ''
    cell_pad_mm: float | None = 0.6
    head_bg: str = ''
    table_layout: str = 'style'
    table_column_min_mm: float = 0.0
    table_column_max_mm: float = 31.75
    keep_tables_together: bool = False
    table_rules: str = 'style'
    table_width_from_dashes: bool = False
    table_caption: str = 'above'
    quote_pad_mm: float | None = 0.8
    quote_pad: str = ''
    quote_bg: str = ''
    block_gap_mm: float | None = 0.9
    baseline_grid_mm: float = 0.0
    baseline_snap_headings: bool = True
    baseline_snap_floats: bool = True
    chapter_breaks: bool = False
    chapter_dividers: bool = False
    bibliography: bool = False

@dataclass(slots=True)
class SheetSpec:
    """One printed sheet: paper, the grid, marks and the output files.

    `slots=True` here and on `ContentSpec` (not on `Job`, which deliberately carries
    transient front-end state such as `_preview_pages`): a misspelled field name used to
    create a stray attribute and the setting silently did nothing — `sheet.per_sheet = 2`
    wrote a value that no code ever read.  With slots that is an immediate AttributeError.
    The mode is **not** here: `Job.mode` decides it and drives the build.
    """
    paper: str = 'A4'
    orientation: str = 'auto'
    duplex: bool = True
    flip: str = 'short'
    sheet_margin_mm: float = 0.0
    rows: int | None = None
    cols: int | None = None
    pages_per_sheet: int | None = None
    label_count: int | None = None
    label_start_slot: int = 1
    label_fill: str = 'repeat'
    gap_mm: float = 0.0
    trim_width_mm: float = 0.0
    trim_height_mm: float = 0.0
    fit: str = 'auto'
    paper_thickness_mm: float = 0.0
    creep_mm: float = 0.0
    bleed_mm: float = 0.0
    crop_marks: str = 'off'
    signature_pages: int = 0
    equal_signatures: bool = False
    pad_to_even: bool = True
    guides: str = 'style'
    marks: str = 'none'
    page_numbers: str = 'footer-center'
    page_labels: str = 'off'
    reader_pdf: bool = True
    cover_page: bool = False
    auto_rotate: bool = False
    page_offset: int = 1
    watermark: str = ''
    running_head: str = ''
    running_head_position: str = 'off'
    running_head_rule: bool = True
    guides_overlay: str = 'off'
    sheet_identify: str = 'verbose'

@dataclass
class CssSpec:
    style_id: str = ''
    style_dir: str = ''
    font_dir: str = ''
    extra_css: str = ''
    module_css: dict[str, str] = field(default_factory=dict)
    extra_css_file: str = ''
    disable_style_css: bool = False
    disable_base_css: bool = False
    variables: dict[str, str] = field(default_factory=dict)

@dataclass
class Job:
    inputs: list[str] = field(default_factory=list)
    mode: str = 'booklet'
    style_id: str = ''
    content: ContentSpec = field(default_factory=ContentSpec)
    sheet: SheetSpec = field(default_factory=SheetSpec)
    css: CssSpec = field(default_factory=CssSpec)
    output_dir: str = ''
    name_suffix: str = ''
    open_after: bool = False
    combine: bool = False
    combine_page_break: bool = True
    keep_html: bool = False
    renderer: str = 'auto'
    calibration_printer: str = ''
    calibration_x_mm: float = 0.0
    calibration_y_mm: float = 0.0
    block_layouts: dict[str, dict] = field(default_factory=dict)
    setting_sources: dict[str, list[str]] = field(default_factory=dict, repr=False, compare=False)
    field_provenance: dict[str, str] = field(default_factory=dict, repr=False, compare=False)
    schema_version: int = JOB_SCHEMA_VERSION

    def effective_style_id(self) -> str:
        return self.css.style_id or self.style_id

    @property
    def migration_report(self) -> dict:
        """Report of the schema migration applied when this job was loaded."""
        report = self.__dict__.get('_migration_report')
        if report:
            return dict(report)
        return {'from': int(self.schema_version), 'to': int(self.schema_version), 'changes': []}

    @property
    def migration_backup(self) -> str:
        """Path of the one-time ``.vN.bak`` copy written by ``Job.load`` after a migration."""
        return str(self.__dict__.get('_migration_backup', ''))

    def clone(self) -> 'Job':
        """Independent deep copy of this job (including runtime provenance)."""
        from .job_ops import clone_job
        return clone_job(self)

    def diff(self, other: 'Job'):
        """Structured recursive difference from this job to *other*."""
        from .job_ops import diff_jobs
        return diff_jobs(self, other)

    def merge(self, other: 'Job', base: 'Job | None'=None, *, prefer: str='other') -> 'Job':
        """Merge *other* over a clone of this job; see ``job_ops.merge_jobs``."""
        from .job_ops import merge_jobs
        return merge_jobs(self, other, base=base, prefer=prefer)

    def apply_patch(self, patch, *, inplace: bool=False, validate: bool=True) -> 'Job':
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

    def set_mode(self, mode: str) -> 'Job':
        mode = mode.strip().lower()
        if mode not in MODES:
            raise ValueError(f'mode must be one of {MODES}')
        self.mode = mode
        return self

    def to_dict(self) -> dict[str, Any]:
        data = dataclasses.asdict(self)
        data.pop('field_provenance', None)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'Job':
        data = dict(data or {})
        data.pop('field_provenance', None)
        requested = str(data.get('mode', '') or '').strip().lower()
        data, migration_report = migrate_job_data(data)
        if requested in MODE_ALIASES:
            data['mode'] = MODE_ALIASES[requested]
        job = cls._from_dict_unmigrated(data)
        if not isinstance(job.setting_sources, dict) or any((not isinstance(key, str) or not isinstance(lines, list) or (not all((isinstance(line, str) for line in lines))) for key, lines in job.setting_sources.items())):
            raise ValueError('Invalid job setting history.')
        if requested in MODE_ALIASES:
            job.__dict__['_migrated_mode'] = requested
            if job.sheet.orientation == 'portrait':
                job.sheet.orientation = 'landscape'
                job.__dict__['_migrated_orientation'] = True
        from .token_migrations import migrate_job
        migrate_job(job)
        if migration_report.get('changes'):
            job.__dict__['_migration_report'] = migration_report
        return job

    @classmethod
    def _from_dict_unmigrated(cls, data: dict[str, Any]) -> 'Job':
        content = ContentSpec(**{k: v for k, v in (data.pop('content', None) or {}).items() if k in ContentSpec.__dataclass_fields__})
        sheet = SheetSpec(**{k: v for k, v in (data.pop('sheet', None) or {}).items() if k in SheetSpec.__dataclass_fields__})
        css = CssSpec(**{k: v for k, v in (data.pop('css', None) or {}).items() if k in CssSpec.__dataclass_fields__})
        known = cls.__dataclass_fields__
        rest = {k: v for k, v in data.items() if k in known}
        return cls(content=content, sheet=sheet, css=css, **rest)

    def to_json(self, indent: int=2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> 'Job':
        return cls.from_dict(json.loads(text))

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.write_text(self.to_json(), encoding='utf-8')
        return p

    @classmethod
    def load(cls, path: str | Path) -> 'Job':
        p = Path(path)
        text = p.read_text(encoding='utf-8')
        job = cls.from_json(text)
        report = job.migration_report
        semantic = [change for change in report.get('changes', []) if change.get('path') != 'schema_version']
        if report.get('from', report.get('to', 0)) != report.get('to') and semantic:
            backup = backup_path(p, report['from'])
            if not backup.exists():
                backup.write_text(text, encoding='utf-8')
            job.__dict__['_migration_backup'] = str(backup)
        return job

    def validate(self) -> list[str]:
        """Return human-readable warnings; raise only on impossible geometry."""
        issues = self.validate_findings()
        for issue in issues:
            if issue.severity == 'error':
                raise ValueError(issue.message)
        return [issue.message for issue in issues if issue.severity == 'warning']

def _p(**kw) -> dict[str, Any]:
    return kw
MODE_PRESETS: dict[str, Job] = {}
PRESET_KINDS = ('output', 'format', 'css')
PRESET_KIND: dict[str, str] = {}
DEFAULT_OUTPUT_PRESET = 'a4-1sheet'
PRESET_ALIASES = {'a4-1seite': 'a4-1sheet'}
DEFAULT_FORMAT_PRESET = 'a4-4column'

def _register(name: str, job: Job, kind: str='output') -> None:
    """Register one built-in preset, strictly one kind of settings.

    An **output** preset carries mode/paper/imposition/marks only and an empty look;
    a **format** preset carries typography/columns/CSS only and no sheet or mode.  So a
    print set-up can never quietly change the columns and a look can never change the
    paper — the two lists in the GUI and `apply_to_job(kind=…)` enforce the same split.
    """
    if kind == 'output':
        job.content = ContentSpec()
        job.css = CssSpec()
        job.style_id = ''
    elif kind == 'format':
        job.sheet = SheetSpec()
        job.mode = 'pages'
    MODE_PRESETS[name] = job
    PRESET_KIND[name] = kind
_register('a4-1sheet', Job(mode='pages', sheet=SheetSpec(paper='A4', orientation='portrait', pages_per_sheet=1, duplex=False, guides='none', marks='none')))
_register('a7-booklet-a4', Job(mode='booklet', sheet=SheetSpec(paper='A4', orientation='landscape', pages_per_sheet=16, duplex=True, flip='short', guides='fold')))
_register('a6-booklet-a4', Job(mode='booklet', sheet=SheetSpec(paper='A4', orientation='auto', pages_per_sheet=8, duplex=True, flip='short', guides='fold')))
_register('a5-booklet-a4', Job(mode='booklet', sheet=SheetSpec(paper='A4', orientation='landscape', pages_per_sheet=4, duplex=True, flip='short', guides='fold')))
_register('nup-4-handout', Job(mode='nup', sheet=SheetSpec(paper='A4', orientation='auto', pages_per_sheet=4, duplex=False, flip='long', guides='frame')))
_register('zine-a4', Job(mode='zine', sheet=SheetSpec(paper='A4', orientation='landscape', duplex=False, guides='fold+cut')))
_register('pocketfold-a4', Job(mode='pocketfold', sheet=SheetSpec(paper='A4', orientation='landscape', duplex=False, guides='fold')))
_register('a4-4column', Job(content=ContentSpec(columns=4, body_size_pt=7.5)), kind='format')
_register('a4-3column', Job(content=ContentSpec(columns=3, body_size_pt=6.0)), kind='format')
_register('a4-2column', Job(content=ContentSpec(columns=2, body_size_pt=7.5)), kind='format')
from .spec_presets import preset as preset
