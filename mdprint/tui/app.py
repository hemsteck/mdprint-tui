"""mdprint TUI: a form-driven terminal app for print-ready PDFs.

Layout
    left    input files, mode/preset, style catalogue
    centre  option tabs — one per section of the field table (`fields.SECTIONS`:
            Sheet · Output · Style · Layout · Body text · Headings · Paragraphs · Lists ·
            Code · Tables · Quotes & figures · Colour · Scaling · Document · CSS · …)
    right   geometry summary, sheet map preview, build log
    bottom  actions (Plan · Build · Open · Job · CSS)

Keys:  F5 build · F6 plan · F7 open · Ctrl+S save job · Ctrl+O load job · Ctrl+Q quit
"""
from __future__ import annotations

import traceback
from pathlib import Path

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    RichLog,
    Select,
    Static,
    Switch,
    TabbedContent,
    TabPane,
    TextArea,
)
from textual.widgets.select import InvalidSelectValueError

from .. import cssbuild, geometry, impose, pipeline, planinfo, presets
from ..planview import geometry_lines, plan_markup
from ..session import Session
from ..spec import Job
from ..styles import get_style, load_styles
from . import fields as F

TUI_CSS = """
Screen { layers: base; }
#body { height: 1fr; }
#left { width: 40; border: round $primary; }
#left-scroll { height: 1fr; }
#centre { width: 1fr; border: round $primary; }
#right { width: 54; border: round $primary; }
.panel-title { background: $panel; width: 100%; padding: 0 1; text-style: bold; }
.field-row { height: auto; padding: 0 1; }
.field-label { width: 30; color: $text-muted; }
.field-help { color: $text-disabled; width: 1fr; }
Input, Select { width: 1fr; }
Switch { width: auto; }
.mode-row { height: 3; padding: 0 1; }
#files { height: 8; border: round $secondary; }
#scanned { height: 7; border: round $secondary; }
#styles { height: 10; border: round $secondary; }
#style-info { height: auto; padding: 0 1; color: $text-muted; }
#actions { height: 3; padding: 0 1; }
#actions Button { margin-right: 1; }
#preview { height: auto; padding: 0 1; }
#map { height: auto; padding: 0 1; }
#log { height: 1fr; border-top: solid $primary; }
#vars { height: 1fr; }
#css-text { height: 12; }
.plan-mono { color: $text; }
"""


def _wid(key: str) -> str:
    return "f_" + key.replace(".", "_")


def _tab_id(name: str) -> str:
    """Stable, valid Textual id for a tab label (labels may contain spaces)."""
    safe = "".join(c if (c.isalnum() or c in "-_") else "-" for c in name.lower())
    return "tab-" + safe


class MdprintApp(App):
    """The interactive front end."""

    CSS = TUI_CSS
    TITLE = "mdprint"
    SUB_TITLE = "Markdown → Booklet · A4 columns · Zine · PocketMod"
    BINDINGS = [
        Binding("f5", "build", "Build"),
        Binding("f6", "plan", "Plan"),
        Binding("f7", "open_pdf", "Open PDF"),
        Binding("f8", "show_css", "CSS"),
        Binding("ctrl+s", "save_job", "Save job"),
        Binding("ctrl+o", "load_job", "Load job"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self, inputs: list[str] | None = None, job_path: str | None = None):
        super().__init__()
        self.job: Job = presets.default_job()     # DIN A4, one page per sheet
        #: derived state (the page count and where it came from) is the sitting's, not
        #: the job's — a preset must never serialise a value the TUI guessed
        self.session: Session = Session()
        self.style = None
        self.style_list = []
        self.plan = None
        self.last_results: list[pipeline.BuildResult] = []
        self.preview_text = ""
        self.map_text = ""
        self._plan_timer = None
        self._initial_inputs = list(inputs or [])
        self._job_path = job_path

    # ------------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="body"):
            with Vertical(id="left"):
                with VerticalScroll(id="left-scroll"):
                    yield Label("Inputs (Markdown)", classes="panel-title")
                    with Horizontal(classes="mode-row"):
                        yield Input(placeholder="path to the .md file", id="md-path")
                        yield Button("+", id="add-file", variant="primary")
                    yield ListView(id="files")
                    yield Button("Remove files", id="clear-files")
                    with Horizontal(classes="mode-row"):
                        yield Input(placeholder="scan folder…", id="scan-dir")
                        yield Button("Scan", id="scan")
                    yield ListView(id="scanned")
                    yield Label("Mode / preset", classes="panel-title")
                    with Horizontal(classes="mode-row"):
                        yield Select([(m, m) for m in
                                      ("pages", "booklet", "nup", "zine",
                                       "pocketfold")], value="pages", id="mode",
                                     allow_blank=False)
                    with Horizontal(classes="mode-row"):
                        yield Select([(name, name) for name in sorted(presets.all_presets())],
                                     prompt="choose preset", id="preset")
                    yield Button("Apply preset", id="apply-preset")
                    yield Label("Styles", classes="panel-title")
                    yield Input(placeholder="filter (name, family, tag)", id="style-filter")
                    yield ListView(id="styles")
                    yield Static("", id="style-info")
            with Vertical(id="centre"):
                with TabbedContent(initial=_tab_id(F.TABS[0])):
                    for tab in F.TABS:
                        with TabPane(tab, id=_tab_id(tab)):
                            with VerticalScroll():
                                for field in F.fields_of_tab(tab):
                                    with Horizontal(classes="field-row"):
                                        yield Label(field.label, classes="field-label")
                                        yield self._widget_for(field)
                                        if field.help:
                                            yield Label(field.help, classes="field-help")
                    with TabPane("Variables", id="tab-variables"):
                        yield DataTable(id="vars", zebra_stripes=True)
            with Vertical(id="right"):
                yield Label("Preview", classes="panel-title")
                yield Static("", id="preview")
                yield Static("", id="map", classes="plan-mono")
                yield Label("Log", classes="panel-title")
                yield RichLog(id="log", markup=True, wrap=True, max_lines=400)
        with Horizontal(id="actions"):
            yield Button("Plan (F6)", id="btn-plan", variant="default")
            yield Button("Build (F5)", id="btn-build", variant="success")
            yield Button("Open PDF (F7)", id="btn-open")
            yield Button("Save job", id="btn-save")
            yield Button("Load job", id="btn-load")
            yield Button("Show CSS (F8)", id="btn-css")
        yield Footer()

    def _widget_for(self, field: F.Field):
        wid = _wid(field.key)
        if field.kind == "bool":
            return Switch(value=bool(F.get_value(self.job, field.key, self.session) or False), id=wid)
        if field.kind == "enum":
            value = F.get_value(self.job, field.key, self.session)
            options = [(str(c), c) for c in field.choices]
            return Select(options, value=value, id=wid, allow_blank=False)
        if field.kind == "multiline":
            return TextArea(str(F.get_value(self.job, field.key, self.session) or ""), id=wid,
                            classes="css-text")
        value = F.get_value(self.job, field.key, self.session)
        return Input(value="" if value is None else str(value), id=wid)

    # ------------------------------------------------------------------- setup
    def on_mount(self) -> None:
        self.style_list = load_styles()
        self._refresh_styles()
        self._refresh_files()
        self._refresh_vars()
        self.style = get_style(self.job.css.style_id or None)
        if not self.job.css.style_id:
            self.job.css.style_id = self.style.id
            self._set_widget(self.query_one("#" + _wid("css.style_id"), Input),
                             F.FIELDS_BY_KEY["css.style_id"], self.style.id)
        self._refresh_plan()
        log = self.query_one("#log", RichLog)
        info = pipeline.doctor()
        log.write(f"[b]Renderer:[/b] {info.get('browser') or 'not found (Edge/Chrome missing!)'}")
        log.write(f"[b]Styles:[/b] {info.get('styles')} · Python {info.get('python')}")
        if self._job_path:
            try:
                self.job = Job.load(self._job_path)
                self._load_into_form()
                log.write(f"Job loaded: {self._job_path}")
            except Exception as exc:
                log.write(f"[red]Job could not be loaded: {exc}[/red]")
        for item in self._initial_inputs:
            self._add_input(item)
        self._apply_mode_defaults()

    def _refresh_styles(self, needle: str = "") -> None:
        view = self.query_one("#styles", ListView)
        view.clear()
        needle = needle.strip().lower()
        shown = 0
        for style in self.style_list:
            haystack = f"{style.id} {style.name} {style.family} {' '.join(style.tags)}"
            if needle and needle not in haystack.lower():
                continue
            shown += 1
            view.append(ListItem(Label(f"{style.id} · {style.name}  [{style.density}]")))
        self._style_ids = [s.id for s in self.style_list
                           if not needle or needle in
                           f"{s.id} {s.name} {s.family} {' '.join(s.tags)}".lower()]
        info = self.query_one("#style-info", Static)
        info.update(f"{shown} of {len(self.style_list)} styles"
                    + (f" · active: {self.job.css.style_id}" if self.job.css.style_id else ""))

    def _refresh_files(self) -> None:
        view = self.query_one("#files", ListView)
        view.clear()
        for item in self.job.inputs:
            view.append(ListItem(Label(Path(item).name)))
        if not self.job.inputs:
            view.append(ListItem(Label("[no file – enter a path and press +]")))

    def _add_input(self, path: str) -> None:
        p = Path(path.strip().strip('"'))
        if not p.is_file():
            self.query_one("#log", RichLog).write(f"[red]File not found:[/red] {p}")
            return
        if str(p) not in self.job.inputs:
            self.job.inputs.append(str(p))
            self._refresh_files()
            self.query_one("#log", RichLog).write(f"Added: {p.name}")
            self._refresh_plan()

    def _load_into_form(self) -> None:
        for field in F.FIELDS:
            try:
                widget = self.query_one("#" + _wid(field.key))
            except Exception:
                continue
            value = F.get_value(self.job, field.key, self.session)
            self._set_widget(widget, field, value)
        mode = self.query_one("#mode", Select)
        mode.value = self.job.mode
        self._refresh_styles()
        self._refresh_files()
        self._refresh_vars()

    @staticmethod
    def _set_widget(widget, field: F.Field, value) -> None:
        if field.kind == "bool":
            widget.value = bool(value)
        elif field.kind == "enum":
            try:
                widget.value = value
            except InvalidSelectValueError:
                pass                      # a value outside the Select's choices is left as-is
        elif field.kind == "multiline":
            widget.text = "" if value is None else str(value)
        else:
            widget.value = "" if value is None else str(value)

    def _collect(self) -> Job:
        """Read every widget back into the job."""
        for field in F.FIELDS:
            try:
                widget = self.query_one("#" + _wid(field.key))
            except Exception:
                continue
            if field.kind == "bool":
                raw = widget.value
            elif field.kind == "multiline":
                raw = widget.text
            else:
                raw = widget.value
                if raw is Select.BLANK:
                    continue
            F.set_value(self.job, field.key, raw, self.session)
        try:
            self.job.mode = str(self.query_one("#mode", Select).value)
        except NoMatches:
            pass                          # the mode Select is not mounted; keep the job's mode
        self.job.style_id = self.job.css.style_id
        return self.job

    # ------------------------------------------------------------------ actions
    def _apply_mode_defaults(self) -> None:
        """When the mode changes, load the matching preset completely."""
        self._collect()                     # keep whatever the user already typed
        preset_name = {
            "pages": "a4-1sheet", "booklet": "a7-booklet-a4", "nup": "nup-4-handout",
            "zine": "zine-a4", "pocketfold": "pocketfold-a4",
        }.get(self.job.mode)
        if not preset_name:
            return
        try:
            chosen = presets.get_preset(preset_name)
        except KeyError:
            return
        keep = F.get_locked_values(self.job, presets.load_locks())
        self.job = presets.apply_to_job(self.job, chosen)
        self.job.sheet.pages_per_sheet = pipeline._default_pages_per_sheet(self.job)
        F.set_locked_values(self.job, keep)
        self._load_into_form()

    def _refresh_plan(self) -> None:
        """Recompute geometry + sheet map for the nominal preview page count."""
        try:
            self._collect()
            self.style = get_style(self.job.css.style_id, self.job.css.style_dir or None)
            if not self.job.css.style_id:
                self.job.css.style_id = self.style.id
            geom = geometry.resolve(self.job, self.style)
            pages = int(self.session.preview_pages or 16)
            plan = impose.build_plan(pages, geom, self.job)
            self.plan = plan
            # one line + the warnings, from the same plan shape serve and the CLI use, so the
            # sheet map's numbers never disagree with `plan --json`
            info = planinfo.plan_dict(self.job, self.style, geom, pages,
                                      pages_source=self.session.pages_source or "estimated",
                                      plan=plan)
            self.preview_text = "\n".join(geometry_lines(geom, self.style))
            self.summary_text = planinfo.summary_line(info)
            map_lines = [self.summary_text, "", plan_markup(plan, max_sheets=2)]
            if info["warnings"]:
                map_lines += ["", "[yellow]Warnings[/yellow]"]
                map_lines += [f"[yellow]⚠ {warning}[/yellow]" for warning in info["warnings"]]
            self.map_text = "\n".join(map_lines)
            self.query_one("#preview", Static).update(self.preview_text)
            self.query_one("#map", Static).update(self.map_text)
            log = self.query_one("#log", RichLog)
            for note in plan.notes:
                log.write(f"[yellow]{note}[/yellow]")
            self._refresh_vars()
        except Exception as exc:
            self.map_text = f"Error: {exc}"
            # the plan can be recomputed by a debounce timer after the app was torn
            # down, so never assume the widgets are still mounted in the error path
            try:
                self.query_one("#map", Static).update(f"[red]{exc}[/red]")
            except NoMatches:
                pass                      # the map is already unmounted; the text is kept anyway

    def on_unmount(self) -> None:
        """Stop the debounce timer, otherwise it fires on unmounted widgets."""
        if self._plan_timer is not None:
            try:
                self._plan_timer.stop()
            except RuntimeError:
                pass                      # the timer belongs to an app already torn down
            self._plan_timer = None

    @on(Button.Pressed, "#btn-plan")
    def _btn_plan(self) -> None:
        self.action_plan()

    @on(Button.Pressed, "#btn-build")
    def _btn_build(self) -> None:
        self.action_build()

    @on(Button.Pressed, "#btn-open")
    def _btn_open(self) -> None:
        self.action_open_pdf()

    @on(Button.Pressed, "#btn-save")
    def _btn_save(self) -> None:
        self.action_save_job()

    @on(Button.Pressed, "#btn-load")
    def _btn_load(self) -> None:
        self.action_load_job()

    def action_plan(self) -> None:
        self._refresh_plan()
        self.query_one("#log", RichLog).write("Plan updated (without rendering).")

    def action_build(self) -> None:
        self._collect()
        if not self.job.inputs:
            self.query_one("#log", RichLog).write("[red]No input file.[/red]")
            return
        self.query_one("#log", RichLog).write(
            f"[b]Starting build:[/b] {self.job.mode} · style {self.job.css.style_id} · "
            f"{len(self.job.inputs)} file(s)")
        self.query_one("#btn-build", Button).disabled = True
        self._build_worker()

    @work(thread=True, exclusive=True)
    def _build_worker(self) -> None:
        job = self.job
        results: list[pipeline.BuildResult] = []
        errors: list[str] = []

        def progress(stage: str, detail: str = "") -> None:
            self.call_from_thread(self._log, f"[dim]{stage:9}[/dim] {detail}")

        for md in list(job.inputs):
            try:
                res = pipeline.build_file(job, md, progress=progress)
                results.append(res)
                self.call_from_thread(self._log, f"[green]done:[/green] {res.summary()}")
                for w in res.warnings:
                    self.call_from_thread(self._log, f"[yellow]! {w}[/yellow]")
            except Exception as exc:
                errors.append(f"{md}: {exc}")
                self.call_from_thread(self._log, f"[red]Error in {Path(md).name}: "
                                                 f"{exc}[/red]")
                self.call_from_thread(self._log,
                                      f"[dim]{traceback.format_exc()[-600:]}[/dim]")
        self.call_from_thread(self._build_done, results, errors)

    def _build_done(self, results, errors) -> None:
        self.last_results = results
        self.query_one("#btn-build", Button).disabled = False
        if results:
            last = results[-1]
            self.session.preview_pages = max(16, last.padded_pages)
            self._load_into_form()
            self._refresh_plan()
            self.preview_text = (self.preview_text
                                 + f"\n\nCreated: {len(results)} print PDF(s)\n"
                                 + "\n".join(f"  {Path(r.print_pdf).name}" for r in results))
            self.query_one("#preview", Static).update(self.preview_text)
        if errors:
            self.query_one("#log", RichLog).write(f"[red]{len(errors)} errors[/red]")
        else:
            self.query_one("#log", RichLog).write("[green]All files created.[/green]")

    def action_open_pdf(self) -> None:
        from ..render import open_with_default_app
        target = None
        if self.last_results:
            target = self.last_results[-1].print_pdf
        else:
            outs = sorted(Path(self.job.output_dir or ".").glob("*booklet*.pdf"))
            if outs:
                target = str(outs[-1])
        if not target or not Path(target).is_file():
            self.query_one("#log", RichLog).write(
                "[yellow]No PDF available – build first (F5).[/yellow]")
            return
        try:
            open_with_default_app(target)
            self.query_one("#log", RichLog).write(f"Opened: {target}")
        except Exception as exc:
            self.query_one("#log", RichLog).write(f"[red]Opening failed: {exc}[/red]")

    def action_save_job(self) -> None:
        self._collect()
        target = Path(self.job.output_dir or ".") / f"mdprint-{self.job.mode}.job.json"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            self.job.save(target)
            self.query_one("#log", RichLog).write(f"Job saved: {target}")
        except Exception as exc:
            self.query_one("#log", RichLog).write(f"[red]{exc}[/red]")

    def action_load_job(self) -> None:
        try:
            path = self.query_one("#scan-dir", Input).value.strip()
        except Exception:
            path = ""
        candidate = Path(path) if path.lower().endswith(".json") else None
        if not candidate or not candidate.is_file():
            self.query_one("#log", RichLog).write(
                "[yellow]For 'Load job', enter the path to the .job.json in the scan "
                "field.[/yellow]")
            return
        try:
            self.job = Job.load(candidate)
            self._load_into_form()
            self.query_one("#log", RichLog).write(f"Job loaded: {candidate}")
        except Exception as exc:
            self.query_one("#log", RichLog).write(f"[red]{exc}[/red]")

    def action_show_css(self) -> None:
        self._collect()
        try:
            self.style = get_style(self.job.css.style_id, self.job.css.style_dir or None)
            geom = geometry.resolve(self.job, self.style)
            css = cssbuild.build_css(self.job, self.style, geom)
            out = Path(self.job.output_dir or ".") / "mdprint-preview.css"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(css, encoding="utf-8")
            self.query_one("#log", RichLog).write(f"CSS written: {out}")
            self._log(f"[dim]@page: {cssbuild.at_page_rule(geom)}[/dim]")
        except Exception as exc:
            self.query_one("#log", RichLog).write(f"[red]{exc}[/red]")

    # ------------------------------------------------------------------- events
    @on(Button.Pressed, "#add-file")
    def _add_file(self) -> None:
        self._add_input(self.query_one("#md-path", Input).value)

    @on(Input.Submitted, "#md-path")
    def _submit_file(self, event: Input.Submitted) -> None:
        self._add_input(event.value)

    @on(Button.Pressed, "#clear-files")
    def _clear_files(self) -> None:
        self.job.inputs.clear()
        self._refresh_files()

    @on(Button.Pressed, "#scan")
    def _scan(self) -> None:
        folder = Path(self.query_one("#scan-dir", Input).value.strip().strip('"') or ".")
        view = self.query_one("#scanned", ListView)
        view.clear()
        if not folder.is_dir():
            self.query_one("#log", RichLog).write(f"[red]Folder not found:[/red] {folder}")
            return
        found = sorted([p for p in folder.glob("*.md")] + [p for p in folder.glob("*.markdown")])
        self._scanned = found[:80]
        for p in self._scanned:
            view.append(ListItem(Label(p.name)))
        self._log(f"{len(self._scanned)} Markdown files in {folder}")

    @on(ListView.Selected, "#scanned")
    def _pick_scanned(self, event: ListView.Selected) -> None:
        index = event.list_view.index
        if index is not None and 0 <= index < len(getattr(self, "_scanned", [])):
            self._add_input(str(self._scanned[index]))

    @on(Input.Submitted, "#style-filter")
    def _filter_styles_input(self, event: Input.Submitted) -> None:
        self._refresh_styles(event.value)

    @on(Input.Changed, "#style-filter")
    def _filter_styles(self, event: Input.Changed) -> None:
        self._refresh_styles(event.value)

    @on(ListView.Selected, "#styles")
    def _pick_style(self, event: ListView.Selected) -> None:
        index = getattr(event, "index", None)
        if index is None:
            index = getattr(event.list_view, "index", None)
        if index is not None:
            self.select_style_by_index(index)

    def select_style_by_index(self, index: int) -> None:
        """Apply the style at `index` of the currently filtered list."""
        ids = getattr(self, "_style_ids", [])
        if index is None or index < 0 or index >= len(ids):
            return
        style_id = ids[index]
        self.job.css.style_id = style_id
        self.style = get_style(style_id)
        try:
            self.query_one("#" + _wid("css.style_id"), Input).value = style_id
        except NoMatches:
            pass                          # the style id field is not mounted
        self._style_ids = ids
        style = self.style
        self.query_one("#style-info", Static).update(
            f"[b]{style.name}[/b] ({style.family})\n{style.description}\n"
            f"Base {style.base_pt():.2f} pt · density {style.density}/5 · "
            f"use: {style.usage}")
        self._refresh_styles(self.query_one("#style-filter", Input).value)
        self._refresh_plan()

    @on(Select.Changed, "#mode")
    def _mode_changed(self, event: Select.Changed) -> None:
        if event.value is Select.BLANK:
            return
        self.job.mode = str(event.value)
        self._apply_mode_defaults()
        self._refresh_plan()

    @on(Select.Changed, "#preset")
    def _preset_changed(self, event: Select.Changed) -> None:
        if event.value is Select.BLANK:
            return
        self._apply_preset(str(event.value))

    def _apply_preset(self, name: str) -> None:
        """Load every value of a preset (built-in or your own); inputs stay.

        Fields pinned with ``mdprint locks --lock``/the GUI's "locked" checkboxes keep
        their current value.
        """
        self._collect()
        try:
            selected = presets.get_preset(name)
        except KeyError:
            return
        keep = F.get_locked_values(self.job, presets.load_locks())
        self.job = presets.apply_to_job(self.job, selected)
        kept = F.set_locked_values(self.job, keep)
        self._load_into_form()
        self._refresh_plan()
        self._log(f"Preset applied: {name} ({presets.describe(name, selected)})")
        if kept:
            self._log(f"kept locked: {', '.join(kept)}")

    @on(Button.Pressed, "#apply-preset")
    def _apply_preset_button(self) -> None:
        value = self.query_one("#preset", Select).value
        if value is not Select.BLANK and value is not None:
            self._apply_preset(str(value))

    def _schedule_plan(self, delay: float = 0.18) -> None:
        """Coalesce rapid edits: one plan/vars update per burst, not one per keystroke."""
        if self._plan_timer is not None:
            try:
                self._plan_timer.stop()
            except RuntimeError:
                pass                      # the timer belongs to an app already torn down
        self._plan_timer = self.set_timer(delay, self._deferred_plan)

    def _deferred_plan(self) -> None:
        self._plan_timer = None
        self._collect()
        self._refresh_plan()

    @on(Switch.Changed)
    def _switch_changed(self, event: Switch.Changed) -> None:
        self._collect()
        self._schedule_plan()

    @on(Input.Changed)
    def _input_changed(self, event: Input.Changed) -> None:
        if event.input.id in ("md-path", "scan-dir", "style-filter"):
            return
        self._collect()
        self._schedule_plan()

    @on(Select.Changed)
    def _select_changed(self, event: Select.Changed) -> None:
        if event.select.id in ("mode", "preset"):
            return
        self._collect()
        self._schedule_plan()

    # ------------------------------------------------------------------ helpers
    def _log(self, message: str) -> None:
        self.query_one("#log", RichLog).write(message)

    def _refresh_vars(self, force: bool = False) -> None:
        """Rebuild the (large) variable table only when its tab is on screen."""
        try:
            tabs = self.query_one(TabbedContent)
            active = tabs.active
        except Exception:
            active = "tab-variables"
        if active != "tab-variables" and not force:
            return
        try:
            style = get_style(self.job.css.style_id, self.job.css.style_dir or None)
            geom = geometry.resolve(self.job, style)
            pairs = cssbuild.css_summary(self.job, style, geom)
        except Exception:
            pairs = []
        table = self.query_one("#vars", DataTable)
        if not table.columns:
            table.add_columns("Variable", "effective value")
        table.clear()
        for name, value in pairs:
            table.add_row(name, value)


def run(inputs: list[str] | None = None, job_path: str | None = None) -> int:
    """Start the TUI (blocking) and return a process exit code."""
    app = MdprintApp(inputs=inputs, job_path=job_path)
    app.run()
    return 0
