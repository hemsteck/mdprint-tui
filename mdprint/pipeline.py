"""End-to-end build: Markdown → HTML → PDF → (imposition) → files on disk."""
from __future__ import annotations

import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import cssbuild, geometry, impose, mdrender, overlay, pdfops, preflight, printlog, render
from .geometry import Geometry
from .keys import stable_digest
from .merge import PAGEBREAK_FENCE, merged_markdown  # noqa: F401  (re-exported)
from .spec import Job
from .styles import Style, get_style

#: Above this the document is too big for an automatic page count; the caller keeps its
#: estimate instead of paying for a full render just to fill the sheet map.
COUNT_MAX_CHARS = 250_000

RESULT_DIRNAME = "mdprint-out"


@dataclass
class BuildResult:
    source: str
    mode: str
    style: str
    style_name: str
    print_pdf: str
    reader_pdf: str = ""
    instructions: str = ""
    instructions_path: str = ""
    css_path: str = ""
    html_path: str = ""
    job_path: str = ""
    engine: str = ""
    logical_pages: int = 0
    padded_pages: int = 0
    sheets: int = 0
    blank_slots: int = 0
    seconds: float = 0.0
    stats: dict = field(default_factory=dict)
    geometry: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    #: every image the Markdown referenced, resolved to a file on disk (for `--bundle`)
    assets: list[str] = field(default_factory=list)
    #: the durable originals that produced this PDF (a combined build: every chapter, in
    #: order; a plain build: the one input) — never the temporary merged file
    sources: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()

    def summary(self) -> str:
        g = self.geometry
        bits = [f"{Path(self.print_pdf).name}"]
        if self.reader_pdf:
            bits.append(f"Reading pages: {Path(self.reader_pdf).name}")
        bits.append(f"{self.logical_pages} logical pages → {self.sheets} sheets "
                    f"({g.get('cols')}x{g.get('rows')} per printed side)")
        return " | ".join(bits)


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    i = 2
    while True:
        cand = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not cand.exists():
            return cand
        i += 1


#: Job keys that describe *where/how it ran*, not the setting: a delta must ignore them.
_COSMETIC_KEYS = frozenset({"inputs", "output_dir", "open_after"})


def _flatten(data: dict, prefix: str = "") -> dict:
    """Nested spec dicts → dotted leaf keys (`content.columns`), so a diff reads plainly."""
    out: dict = {}
    for key, value in (data or {}).items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten(value, name + "."))
        else:
            out[name] = value
    return out


def settings_delta(previous: Job, current: Job) -> str:
    """One line naming the settings that changed between two jobs, or "" when none did.

    Cosmetic keys (the input path, the output folder, open-after) are ignored: they say
    nothing about what a build produced.  Only the last segment of a key is shown, the way
    the setting is spoken about (`pages_per_sheet 4 → 2`, not `sheet.pages_per_sheet`).
    """
    old, new = _flatten(previous.to_dict()), _flatten(current.to_dict())
    changes: list[str] = []
    for key in sorted(set(old) | set(new)):
        if key.split(".", 1)[0] in _COSMETIC_KEYS:
            continue
        before, after = old.get(key), new.get(key)
        if before != after:
            changes.append(f"{key.rpartition('.')[2]} {before} → {after}")
    if not changes:
        return ""
    return "changed since the last build: " + ", ".join(changes)


def job_delta(job_path: Path, current: Job) -> str:
    """The delta against the job JSON already written at `job_path`, or "" if there is none."""
    if not job_path.is_file():
        return ""
    try:
        previous = Job.load(job_path)
    except Exception:                    # a corrupt/hand-edited job file is not worth failing a build
        return ""
    try:
        return settings_delta(previous, current)
    except Exception:                    # a delta is a courtesy; never let it break the build
        return ""


def keep_previous_job(job_path: Path, prev_path: Path) -> None:
    """Copy the job JSON about to be replaced to `prev_path` (best effort)."""
    try:
        prev_path.write_bytes(job_path.read_bytes())
    except OSError:
        pass  # a missing .prev only costs the *next* delta; never fail the build over it


_IMG_SRC = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.I)


def resolve_assets(html_text: str, base: Path) -> list[str]:
    """The on-disk files behind every `<img>` the renderer emitted, in order.

    The Markdown has already been parsed (MarkdownIt produced the `<img>` tags), so this
    reads the finished markup rather than re-parsing the source — reference-style images
    and Obsidian embeds included.  Remote (`http:`, `data:`) sources name no local file and
    are skipped; a relative src resolves against the same directory the renderer used.
    """
    from urllib.parse import unquote, urlparse

    found: list[str] = []
    for raw in _IMG_SRC.findall(html_text or ""):
        src = raw.strip()
        if not src or src.startswith(("data:", "#", "mailto:")):
            continue
        low = src.lower()
        if low.startswith(("http://", "https://")):
            continue
        if low.startswith("file:"):
            src = unquote(urlparse(src).path)
        else:
            src = unquote(src)
        if re.match(r"^/[A-Za-z]:", src):     # a URL path on Windows: "/C:/…" → "C:/…"
            src = src[1:]
        path = Path(src)
        if not path.is_absolute():
            path = base / path
        try:
            if path.is_file() and str(path.resolve()) not in found:
                found.append(str(path.resolve()))
        except OSError:
            continue                     # an unreadable path simply is not an asset we can bundle
    return found


def _outdir(job: Job, md: Path) -> Path:
    if job.output_dir:
        d = Path(job.output_dir).expanduser()
    else:
        d = md.parent
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_pages_per_sheet(job: Job) -> int | None:
    """Sensible pages-per-sheet default for a mode/paper combination."""
    if job.sheet.pages_per_sheet:
        return int(job.sheet.pages_per_sheet)
    key = str(job.sheet.paper).upper()
    if job.mode == "booklet":
        return 16 if key in ("A4", "A3", "LETTER") else 8
    if job.mode == "nup":
        return 4
    if job.mode == "labels":
        # label sheets are bought in fixed grids; 21 (3 x 7) is the common A4 sheet
        return 21 if key in ("A4", "A3", "LETTER") else 12
    return None


_default_pages_per_sheet = default_pages_per_sheet   # backwards compatible alias


def build_file(job: Job, md: str | Path, *, style: Style | None = None,
               progress=None, emit_extras: bool = True, base: str | None = None,
               outdir: str | Path | None = None) -> BuildResult:
    """Build one Markdown file into PDF(s).  Raises on hard errors.

    ``outdir`` is an explicit destination for the artifacts.  It exists so a caller that
    renders from a temporary file (the combined build, whose merged Markdown lives in a
    scratch dir that is deleted on return) can still write the finished PDFs into a durable
    folder — the output directory is resolved *before* the scratch dir is entered.
    """
    started = time.time()
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    if md.suffix.lower() not in (".md", ".markdown", ".mdown", ".mkd", ".txt"):
        raise ValueError(f"unsupported input format: {md.suffix}")

    def say(stage: str, detail: str = ""):
        if progress:
            progress(stage, detail)

    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    job.sheet.pages_per_sheet = _default_pages_per_sheet(job)
    warnings = job.validate()

    source = md.read_text(encoding="utf-8-sig")
    geom = geometry.resolve(job, style)
    say("layout", geom.describe())

    css = cssbuild.build_css(job, style, geom)
    override = cssbuild.override_vars(job, style, geom)
    code_pt = float(str(override["--mdp-code-size"]).removesuffix("pt") or 3.5)

    def typeset(toc_pages: dict | None = None, toc: bool | None = None):
        """Markdown → HTML for one pass of the render."""
        markup, _body, stats = mdrender.build_html(source, geom, style, job, code_pt,
                                                   toc_pages=toc_pages, toc=toc)
        text = mdrender.html_document(markup, css, base_url=md.resolve().parent.as_uri() + "/",
                                      lang=stats.get("lang") or "en",
                                      direction=job.content.text_direction)
        return text, stats

    html_text, stats = typeset()
    say("render", f"{len(source):,} characters Markdown → {len(html_text):,} characters HTML")

    outdir = Path(outdir).expanduser() if outdir is not None else _outdir(job, md)
    outdir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{job.name_suffix}" if job.name_suffix else ""
    base = base or f"{md.stem}{suffix}_{job.mode}_{style.id}"
    print_pdf = _unique(outdir / f"{base}.pdf")
    reader_pdf = _unique(outdir / f"{base}_Leseseiten.pdf")

    # The scratch dir holds `input.html` and the browser's `raw.pdf`.  On Windows an Edge
    # child can still hold either when this block exits (the renderer is done, the mapped
    # file is not released yet), and `shutil.rmtree` then raises
    # `PermissionError: [WinError 32]` from *this* line — intermittent, load-dependent,
    # and nothing to do with the PDF in the output folder.  Same rule as the merge dir
    # below and render.py's throw-away profile: a leftover scratch file must not fail a
    # finished build (the OS cleans %TEMP% eventually).
    with tempfile.TemporaryDirectory(prefix="mdprint_",
                                     ignore_cleanup_errors=True) as tmp:
        tmpdir = Path(tmp)
        html_path = tmpdir / "input.html"
        raw_pdf = tmpdir / "raw.pdf"

        if job.content.toc and job.content.toc_page_numbers:
            # A TOC lists every heading, so the *first* place a heading's text appears in the
            # rendered PDF is the TOC itself — searching there would put every entry on page
            # 1. Pass 1 therefore renders without the TOC and finds the real pages; pass 2
            # measures what the TOC costs in pages (its page column is fixed-width, so its
            # height does not depend on the numbers); pass 3 prints the final numbers.
            plain_html, plain_stats = typeset(toc=False)
            html_path.write_text(plain_html, encoding="utf-8")
            render.render_html_to_pdf(html_path, raw_pdf, renderer=job.renderer)
            found = pdfops.resolve_outline_pages(raw_pdf, plain_stats.get("outline") or [])
            before = pdfops.count_pages(raw_pdf)

            placeholder_html, _ignored = typeset()
            html_path.write_text(placeholder_html, encoding="utf-8")
            render.render_html_to_pdf(html_path, raw_pdf, renderer=job.renderer)
            shift = max(0, pdfops.count_pages(raw_pdf) - before)

            html_text, stats = typeset(toc_pages={
                str(title): int(page) + shift for _level, title, page in found})
            say("toc", f"{len(found)} TOC entries with page numbers"
                       + (f" ({shift} page(s) used by the TOC itself)" if shift else ""))

        html_path.write_text(html_text, encoding="utf-8")
        engine = render.render_html_to_pdf(html_path, raw_pdf, renderer=job.renderer)
        say("pdf", engine["engine"])
        if not pdfops.size_matches(raw_pdf, geom.page_w_mm, geom.page_h_mm):
            say("normalize", "renderer page size deviating, correcting")
            warnings.append("page size corrected in the PDF (links in the PDF are lost)")
            logical_raw = tmpdir / "logical_raw.pdf"
            pdfops.normalize_to(raw_pdf, logical_raw, geom.page_w_mm, geom.page_h_mm)
        else:
            logical_raw = raw_pdf

        logical = tmpdir / "logical.pdf"
        # the resolved outline is needed when a running head names the chapter *and* when page
        # labels have to find the body's first page; both read the same map
        want_labels = str(getattr(job.sheet, "page_labels", "off") or "off") == "frontmatter"
        outline_pages = (pdfops.resolve_outline_pages(logical_raw, stats.get("outline") or [])
                         if (job.sheet.running_head or want_labels) else None)
        pages = pdfops.stamp_page_numbers(
            logical_raw, logical, geom, job.sheet,
            title=str((stats.get("frontmatter") or {}).get("title") or md.stem),
            style=style.id,
            # the chapter map, resolved against the same file being stamped: the running head
            # needs to know which page each chapter started on, and only the typeset document
            # knows that
            outline_pages=outline_pages)
        if want_labels and pdfops.frontmatter_body_start(outline_pages) is None:
            # the honest outcome: with no body boundary there is nothing to split into front
            # matter and body, so nothing is labelled — rather than labelling everything i or
            # pretending the whole document is front matter
            warnings.append(
                "page labels: nothing was labelled — no front matter was found before the "
                "body (the document has no chapter heading to mark where the body starts, or "
                "its body already begins on page 1)")
        if job.sheet.watermark:
            stamped = tmpdir / "watermark.pdf"
            pdfops.add_watermark(logical, stamped, job.sheet.watermark, geom)
            logical = stamped
        if overlay.overlay_enabled(job):
            # stamped onto the *logical* pages, so it lands in the imposed sheets and
            # in the reading-order PDF alike (job.validate() already warns about it)
            overlaid = tmpdir / "overlay.pdf"
            drawn = overlay.stamp_type_area(str(logical), str(overlaid), geom)
            say("overlay", f"type area on {drawn} logical pages")
            logical = overlaid
        if job.sheet.cover_page:
            # the cover is added last, so it stays a plain blank page — no page number,
            # no watermark and no guides — while the first content page keeps number 1
            with_cover = tmpdir / "cover.pdf"
            pdfops.add_blank_first(logical, with_cover, geom)
            logical = with_cover
            pages += 1
            if want_labels:
                # the cover shifted every page by one; re-apply the tree so the cover stays
                # unnumbered and the front matter still reads i, ii, iii
                boundary = pdfops.frontmatter_body_start(outline_pages)
                if boundary is not None:
                    pdfops.stamp_page_labels(logical, boundary, cover_pages=1)
            say("cover", "blank cover page inserted (unnumbered)")
        say("pages", f"{pages} logical pages at "
                     f"{geom.page_w_mm:.2f}x{geom.page_h_mm:.2f}mm")

        plan = impose.build_plan(pages, geom, job)
        # headings → PDF bookmarks; the pages come from the logical PDF, so an imposed
        # sheet gets them mapped onto the face that actually carries the chapter
        entries = pdfops.resolve_outline_pages(logical, stats.get("outline") or [])
        pdf_meta = pdfops.metadata_from_frontmatter(
            md, stats.get("frontmatter"), mode=job.mode, style=style.id)
        if entries:
            say("outline", f"{len(entries)} bookmarks")
        # Copying the logical PDF is the only way the links and page labels survive untouched
        # — but it is only equivalent to an imposition while the sheet is *not* grown.  A
        # bleed or crop marks need room outside the trim, and only `render_plan` grows the
        # media box and moves the content out with it (`marks.grow`); copying would silently
        # ship an unbled, unmarked sheet.  The margin (third value, in pt) is what the media
        # box grows by: it is 0 for a default job, and the style string next to it is truthy
        # even when it says "off", so the margin — not `any(...)` — is the test.
        _, _, grown_by = impose.bleed_settings(job)
        if (job.mode == "pages" and plan.padded == pages and not plan.cut_lines
                and not grown_by):
            print_pdf.write_bytes(Path(logical).read_bytes())   # links preserved
            pdfops.apply_outline(print_pdf, entries, metadata=pdf_meta)
            result_sheets = plan.sheet_count
        else:
            impose.render_plan(plan, logical, print_pdf, job)
            pdfops.apply_outline(print_pdf, impose.sheet_outline(plan, entries),
                                 metadata=pdf_meta)
            result_sheets = plan.sheet_count
        say("impose", f"{plan.sheet_count} sheets, {plan.blank_slots} empty slots")

        if job.sheet.reader_pdf and job.mode in ("booklet", "zine",
                                                 "pocketfold", "nup"):
            reader_pdf.write_bytes(Path(logical).read_bytes())
            pdfops.apply_outline(reader_pdf, entries, metadata=pdf_meta)
        else:
            reader_pdf = None

        instructions = impose.assembly_instructions(plan, job)

    # reproducible builds: the trailer /ID is time-derived, so it must be normalised after
    # the *last* write to each PDF (apply_outline appends an incremental update)
    pdfops.normalise_ids(print_pdf)
    if reader_pdf:
        pdfops.normalise_ids(reader_pdf)
    warnings.extend(preflight_warnings(job, style, geom, print_pdf))

    files: dict[str, str] = {}
    if emit_extras:
        css_path = _unique(outdir / f"{base}.css")
        css_path.write_text(css, encoding="utf-8")
        files["css"] = str(css_path)
        txt_path = _unique(outdir / f"{base}_Montage.txt")
        txt_path.write_text(instructions + "\n", encoding="utf-8")
        files["instructions"] = str(txt_path)
        if job.keep_html:
            html_out = _unique(outdir / f"{base}.html")
            html_out.write_text(html_text, encoding="utf-8")
            files["html"] = str(html_out)
        # The job JSON keeps a *stable* name (unlike the PDFs, which are _unique): it records
        # the settings, so a repeated build of the same input overwrites it.  The copy it
        # replaces is kept as `.job.prev.json`, which is what the next build diffs against.
        job_path = outdir / f"{base}.job.json"
        delta = job_delta(job_path, job)
        if delta:
            warnings.append(delta)
        if job_path.is_file():
            keep_previous_job(job_path, outdir / f"{base}.job.prev.json")
        job_path.write_text(job.to_json(), encoding="utf-8")
        files["job"] = str(job_path)
        say("files", ", ".join(Path(v).name for v in files.values()))

    result = BuildResult(
        source=str(md), mode=job.mode, style=style.id, style_name=style.name,
        print_pdf=str(print_pdf), reader_pdf=str(reader_pdf or ""),
        instructions=instructions, instructions_path=files.get("instructions", ""),
        css_path=files.get("css", ""),
        html_path=files.get("html", ""), job_path=files.get("job", ""),
        engine=engine["engine"], logical_pages=pages, padded_pages=plan.padded,
        sheets=result_sheets, blank_slots=plan.blank_slots,
        seconds=round(time.time() - started, 2), stats=stats,
        geometry={**geom.__dict__ | {"page_paper_name": geom.page_paper_name},
                  "column_w_mm": round(geom.column_w_mm, 3),
                  "cell": [round(geom.cell_w_mm, 3), round(geom.cell_h_mm, 3)]},
        warnings=warnings + geom.notes + sidenote_warnings(job, geom),
        assets=resolve_assets(html_text, md.resolve().parent),
        sources=[str(md)],
    )
    result.instructions = instructions
    if job.open_after:
        try:
            render.open_with_default_app(print_pdf)
        except Exception as exc:  # pragma: no cover - viewer dependent
            result.warnings.append(f"PDF could not be opened automatically: {exc}")
    # one record per build.  The log must never break a build: a full disk or a read-only
    # folder is a warning, not a failure.
    try:
        printlog.record_build(result, job)
    except OSError as exc:
        print(f"mdprint: warning: print-run log not written ({exc})", file=sys.stderr)
    return result


def combined_base(job: Job, first: str | Path, style: Style) -> str:
    """Output base name for a combined build: FIRST[_suffix]_GESAMT_<mode>_<style>."""
    stem = Path(first).stem
    tag = f"_{job.name_suffix}" if job.name_suffix else ""
    return f"{stem}{tag}_gesamt_{job.mode}_{style.id}"


def sidenote_warnings(job: Job, geom: Geometry) -> list[str]:
    """A sidenote floats inside the text column, so the *column* has to be wider than the note.

    The failure is quiet in both directions — too wide and the line beside the note is squeezed to
    a sliver, wider than the column and the note takes the whole line — so the numbers get compared
    here, against the column the layout actually resolved.  Nothing is said when the geometry has no
    column width to offer; a warning about a number nobody set is noise.
    """
    if not getattr(job.content, "sidenotes", False):
        return []
    try:
        width = float(getattr(job.content, "sidenote_width_mm", 34.0) or 34.0)
    except (TypeError, ValueError):
        width = 34.0
    try:
        column = float(getattr(geom, "column_w_mm", 0) or 0)
    except (TypeError, ValueError):
        column = 0.0
    if column and width > column * 0.6:
        return [f"a {width:.0f}mm sidenote in a {column:.0f}mm column leaves the text beside it "
                f"only {column - width:.0f}mm wide — narrow the note or the column gap"]
    return []


def preflight_warnings(job: Job, style: Style, geom: Geometry, pdf: str | Path) -> list[str]:
    """Font embedding and image resolution, read back from the PDF that was just written.

    The finished file is the only place these two facts exist: the renderer has already
    decided which faces it could embed, and the imposition has scaled every page into its
    cell — so the resolution a RIP will use is the one in *this* PDF, not in the source image.
    Reading it back costs one open and one walk over the pages, against a render that took
    a browser start.

    It must never fail a build.  Only PyMuPDF's own read errors are caught — a bug in the
    preflight itself must stay visible — and the warning then says the PDF could not be
    checked, so nobody mistakes "no findings" for "verified clean".
    """
    try:
        stacks = preflight.stacks_from_vars(cssbuild.effective_vars(job, style, geom),
                                           style.id)
        report = preflight.read(pdf, stacks=stacks)
    except preflight.READ_ERRORS as exc:
        return [f"preflight not possible (PyMuPDF error: {exc}) — font embedding and "
                f"image resolution are unverified"]
    return preflight.build_warnings(report)


def font_warnings(job: Job, style: Style) -> list[str]:
    """How the effective font stacks will actually resolve on *this* machine.

    Two different things come out of one lookup: a *warning* when nothing in a stack is
    installed (the generic family decides, which is never what a style intended), and an
    informational substitution when the style's first face is a download and the chain falls
    through to an installed one.  `mdprint check` warns at sign-off; this is the same
    information where the surprise happens — on the build.

    Nothing here is fatal, and nothing here is silent: a wrong face is a fact about the print.
    """
    from . import fonts as fontlib
    try:
        geom = geometry.resolve(job, style)
        table = cssbuild.effective_vars(job, style, geom)
        stacks = {"body text": table.get("--mdp-body-font", ""),
                  "headings": table.get("--mdp-heading-font", ""),
                  "code": table.get("--mdp-mono-font", "")}
        return fontlib.check_stacks(stacks) + fontlib.stack_notes(stacks)
    except Exception:                    # a font listing must never break a build
        return []


def build_job(job: Job, *, progress=None, emit_extras: bool = True,
              style: Style | None = None) -> list[BuildResult]:
    """Build every input of a job; per-file errors are collected, not raised.

    With `job.combine` (and more than one input) all files are built as ONE document
    instead — merged in input order, each file starting on a new page.
    """
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    if progress:
        for warning in font_warnings(job, style):
            progress("fonts", warning)
    results: list[BuildResult] = []
    errors: list[tuple[str, Exception]] = []
    if job.combine and len(job.inputs) > 1:
        # Resolve the destination BEFORE the scratch dir exists: the merged input lives in
        # a TemporaryDirectory that is deleted on return, and `_outdir` would otherwise point
        # into it — the build reported success and left no PDF behind (R1).  Without an
        # explicit output the first real input's folder is the destination.
        first = Path(str(job.inputs[0])).expanduser()
        dest = Path(str(job.output_dir)).expanduser() if job.output_dir else first.parent
        sources = [str(Path(str(item)).expanduser()) for item in job.inputs]
        try:
            with tempfile.TemporaryDirectory(prefix="mdprint_merge_",
                                             ignore_cleanup_errors=True) as tmp:
                merge_notes: list[str] = []
                merged = merged_markdown(job, Path(tmp) / "gesamt.md", notes=merge_notes)
                if progress:
                    progress("combine",
                             f"{len(job.inputs)} files → {Path(merged).name}")
                result = build_file(job, merged, style=style, progress=progress,
                                    emit_extras=emit_extras,
                                    base=combined_base(job, job.inputs[0], style),
                                    outdir=dest)
                # durable provenance: the chapters, not the deleted scratch file
                result.source = sources[0]
                result.sources = sources
                for note in merge_notes:
                    result.warnings.append(note)
                results.append(result)
        except Exception as exc:
            errors.append((str(job.inputs[0]), exc))
    else:
        for item in job.inputs:
            try:
                results.append(build_file(job, item, style=style, progress=progress,
                                          emit_extras=emit_extras))
            except Exception as exc:
                errors.append((str(item), exc))
    if errors and not results:
        raise errors[0][1]
    for src, exc in errors:
        results.append(BuildResult(source=src, mode=job.mode, style=style.id,
                                   style_name=style.name, print_pdf="",
                                   warnings=[f"ERROR: {exc}"]))
    return results


def _default_cache_dir() -> Path:
    """Scratch folder for preview documents (``MDPRINT_CACHE`` overrides)."""
    from . import cache as cachelib
    return cachelib.cache_dir()


def _typeset_html(job: Job, md: Path, style: Style,
                  char_limit: int | None) -> tuple[str, object]:
    """(html, geometry) for one document, optionally truncated to ``char_limit`` chars.

    The shared half of the preview render and the page count: same CSS, same code-size
    fitting, same base URL, so a preview and a full render typeset identically.
    """
    job.sheet.pages_per_sheet = default_pages_per_sheet(job)
    geom = geometry.resolve(job, style)
    override = cssbuild.override_vars(job, style, geom)
    code_pt = float(str(override["--mdp-code-size"]).removesuffix("pt") or 3.5)
    source = md.read_text(encoding="utf-8-sig")
    if char_limit and len(source) > char_limit:
        cut = source.rfind("\n\n", 0, char_limit)
        source = source[: cut if cut > 0 else char_limit]
    markup, _body, _stats = mdrender.build_html(source, geom, style, job, code_pt)
    css = cssbuild.build_css(job, style, geom)
    html = mdrender.html_document(markup, css, base_url=md.resolve().parent.as_uri() + "/",
                                  lang=_stats.get("lang") or "en",
                                  direction=job.content.text_direction)
    return html, geom


def render_first_page(job: Job, md: str | Path, *, style: Style | None = None,
                      char_limit: int = 4200, progress=None,
                      cache_dir: Path | None = None, pages: int = 1) -> Path:
    """Quick preview render of the first ``pages`` page(s): no imposition, no stamps.

    Typeset with the same CSS as a real build but from a truncated copy of the
    source, so the preview arrives in ~1 s instead of a full document render.
    The result is trimmed to ``pages`` page(s): a live preview only ever needs the
    page in view, and trimming keeps the pane's paging, its raster cache and its
    memory at one page even when the truncated source would run to several.
    Returns the path of the preview PDF in the scratch cache.
    """
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    html, geom = _typeset_html(job, md, style, char_limit)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    stamp = stable_digest(html, geom.page_w_mm, geom.page_h_mm, pages, digits=8)
    html_path = cache / f"preview_{stamp}.html"
    pdf_path = html_path.with_suffix(".pdf")
    if not pdf_path.exists():
        html_path.write_text(html, encoding="utf-8")
        if progress:
            progress("preview", "rendering first page")
        render.render_html_to_pdf(html_path, pdf_path, renderer=job.renderer)
        _trim_pdf(pdf_path, pages)
    return pdf_path


def count_logical_pages(job: Job, md: str | Path, *, style: Style | None = None,
                        cache_dir: Path | None = None,
                        max_chars: int = COUNT_MAX_CHARS) -> tuple[int, str]:
    """How many logical pages the document typesets to: ``(pages, how)``.

    Renders the **whole** document once (no truncation) and caches the result, because
    the plan cannot otherwise know how many sheets and blanks a job really has — the
    preview deliberately stops at one page, and the assumption "8 pages" is a guess.
    ``how`` is ``"gezaehlt"`` (freshly rendered), ``"cache"`` (re-used) or ``"zu_gross"``
    (the source is above ``max_chars``, so the caller keeps its estimate).
    """
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    if max_chars and md.stat().st_size > max_chars:
        return 0, "zu_gross"
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    html, geom = _typeset_html(job, md, style, None)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    stamp = stable_digest(html, geom.page_w_mm, geom.page_h_mm, "count", digits=8)
    html_path = cache / f"count_{stamp}.html"
    pdf_path = html_path.with_suffix(".pdf")
    fresh = not pdf_path.exists()
    if fresh:
        html_path.write_text(html, encoding="utf-8")
        render.render_html_to_pdf(html_path, pdf_path, renderer=job.renderer)
    import pymupdf as fitz
    doc = fitz.open(str(pdf_path))
    try:
        return doc.page_count, ("gezaehlt" if fresh else "cache")
    finally:
        doc.close()


def render_first_sheet(job: Job, md: str | Path, *, style: Style | None = None,
                       char_limit: int = 4200, progress=None,
                       cache_dir: Path | None = None) -> Path:
    """Quick preview of the FIRST IMPOSED SHEET (the full printed page).

    Unlike ``render_first_page`` (a bare logical page) this runs the same
    geometry/impose path as a real build but from a truncated copy of the
    source, so the preview shows the sheet exactly as it will print — slots,
    duplex faces, fold guides included — in roughly the same ~1 s budget.
    Returns the path of a one-sheet preview PDF in the scratch cache.
    """
    md = Path(md).expanduser()
    if not md.is_file():
        raise FileNotFoundError(f"Markdown file not found: {md}")
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    job.sheet.pages_per_sheet = _default_pages_per_sheet(job)
    html, geom = _typeset_html(job, md, style, char_limit)
    cache = Path(cache_dir) if cache_dir else _default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    stamp = stable_digest(html, geom.page_w_mm, geom.page_h_mm, job.mode,
                          job.sheet.duplex, job.sheet.pages_per_sheet,
                          job.name_suffix, digits=8)
    html_path = cache / f"sheet_{stamp}.html"
    pdf_path = html_path.with_suffix(".pdf")
    if not pdf_path.exists():
        html_path.write_text(html, encoding="utf-8")
        if progress:
            progress("preview", "rendering first sheet")
        raw = cache / f"sheet_{stamp}_raw.pdf"
        render.render_html_to_pdf(html_path, raw, renderer=job.renderer)
        try:
            import pymupdf as fitz
        except ImportError:
            fitz = None
        if fitz is not None:
            # count the logical pages the truncated source really typeset to
            doc = fitz.open(str(raw))
            pages = doc.page_count
            doc.close()
        else:
            pages = 1
        plan = impose.build_plan(pages, geom, job)
        impose.render_plan(plan, raw, pdf_path, job)
        _trim_pdf(pdf_path, 1)
        # The raw PDF is kept: it IS the logical document this render produced, and the 1:1
        # live pane takes page 1 from it (see `sheet_first_pages`) instead of paying a
        # second browser render for the same page.  Cache pruning owns it like any other
        # scratch file.
    return pdf_path


def sheet_first_pages(sheet_pdf: str | Path, pages: int = 1) -> Path | None:
    """The first logical ``pages`` from a first-sheet render's raw PDF, or None.

    ``render_first_sheet`` rendered the truncated document into ``sheet_<stamp>_raw.pdf``
    before imposing the sheet.  That raw file *is* the logical document, so the 1:1 pane
    can take page 1 from it in a few milliseconds instead of paying a second browser render.
    Returns None when the raw PDF is absent (an older cache entry, a caller that mocked the
    sheet path) or has fewer than ``pages`` pages — the caller then falls back to
    ``render_first_page`` with its own character budget.
    """
    sheet = Path(sheet_pdf)
    raw = sheet.with_name(sheet.stem + "_raw.pdf")
    if not raw.is_file():
        return None
    target = sheet.with_name(f"{sheet.stem}_first{pages}.pdf")
    if target.is_file():
        return target
    try:
        import pymupdf as fitz
    except ImportError:
        return None
    try:
        doc = fitz.open(str(raw))
    except Exception:
        return None
    try:
        if doc.page_count < pages:
            return None
        doc.select(list(range(pages)))
        doc.save(str(target))
    except Exception:
        return None
    finally:
        doc.close()
    return target if target.is_file() else None


def _trim_pdf(pdf: Path, pages: int) -> None:
    """Keep only the first ``pages`` page(s) of ``pdf`` (no-op when already that short).

    The browser always writes the whole truncated document; the preview only needs the
    page in view.  Rewriting a second page away is cheap and keeps the preview pane's
    paging, raster cache and memory at one page.
    """
    if pages <= 0:
        return
    try:
        import pymupdf as fitz
    except ImportError:
        return
    try:
        doc = fitz.open(str(pdf))
    except Exception:
        return
    tmp = pdf.with_name(pdf.name + ".tmp")
    try:
        if doc.page_count <= pages:
            return
        doc.select(list(range(pages)))
        doc.save(str(tmp))
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass                     # a temp file we cannot remove does not block the return
        return
    finally:
        doc.close()
    try:
        tmp.replace(pdf)
    except OSError:
        pass                     # the untrimmed PDF is still valid; a skipped trim is cosmetic


def doctor(*, with_cache: bool = True) -> dict:
    """Environment check for the TUI's start screen.

    `with_cache=False` skips the cache size: measuring it walks the scratch folder,
    which is the slowest part of the check and pointless on a start path that does not
    show the number (the GUI reports it in its own cache dialog on demand).
    """
    from .styles import load_styles
    info: dict = {"python": None, "browser": None, "styles": 0, "folds": False,
                  "weasyprint": False, "tmp": None}
    import sys
    info["python"] = sys.version.split()[0]
    b = render.find_browser()
    info["browser"] = str(b) if b else None
    try:
        info["styles"] = len(load_styles())
    except Exception as exc:
        info["styles_error"] = str(exc)
    try:
        from . import folds
        info["folds"] = bool(folds.zine_template())
    except Exception:
        info["folds"] = False
    try:
        import weasyprint  # noqa: F401
        info["weasyprint"] = True
    except ImportError:
        pass                     # WeasyPrint is an optional fallback engine
    try:
        from . import warmbrowser
        info["warm_renderer"] = not warmbrowser.disabled()
    except Exception:
        info["warm_renderer"] = False
    if with_cache:
        try:
            from . import cache as cachelib
            info["cache_mb"] = cachelib.stats()["mb"]
        except Exception:
            info["cache_mb"] = None
    info["tmp"] = tempfile.gettempdir()
    return info
