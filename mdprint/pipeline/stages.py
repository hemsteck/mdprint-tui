"""End-to-end build stages: file and job builds."""
from __future__ import annotations

from .. import flow, sheet_identity
from .cache import register_settled
from .common import (
    CancelledError,
    Document,
    Geometry,
    Job,
    Path,
    Style,
    _default_pages_per_sheet,
    _unique,
    cssbuild,
    geometry,
    get_style,
    impose,
    job_delta,
    keep_previous_job,
    local_resource_stamps,
    overlay,
    pdfops,
    preflight,
    printlog,
    render,
    render_key,
    render_raw,
    source_map,
    sys,
    table_preflight,
    tablecaptions,
    tempfile,
    time,
)
from .models import BuildResult
from .report import _find_toc_headings, _outdir, _toc_page_numbers, resolve_assets


def build_file(job: Job, md: str | Path, *, style: Style | None = None,
               progress=None, emit_extras: bool = True, base: str | None = None,
               outdir: str | Path | None = None, proof_dir: Path | None = None,
               log_build: bool = True, cancelled=None, track_table_sources: bool = False) -> BuildResult:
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

    geom = geometry.resolve(job, style)
    say("layout", geom.describe())
    document = Document(job, md, style, geom, notes=warnings,
                        track_table_sources=track_table_sources and job.renderer == "vivliostyle")
    typeset = document.typeset
    html_text, stats = typeset()
    dependencies = document.source_stamps + local_resource_stamps(html_text, document.base) + tuple(
        stats.get("embed_stamps", {}).values())
    say("render", f"{len(document.source):,} characters Markdown → {len(html_text):,} characters HTML")

    outdir = Path(outdir).expanduser() if outdir is not None else _outdir(job, md)
    outdir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{job.name_suffix}" if job.name_suffix else ""
    base = base or f"{md.stem}{suffix}_{job.mode}_{style.id}"
    print_pdf = _unique(outdir / f"{base}.pdf")
    reader_dir = outdir if job.sheet.reader_pdf else proof_dir
    reader_pdf = _unique(reader_dir / f"{base}_Leseseiten.pdf") if reader_dir else None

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

        # Key the first unpaginated draft so the workbench can verify that
        # an existing proof still has exactly the same renderer input.
        proof_key = ""

        def render_pdf(html):
            nonlocal proof_key
            if cancelled and cancelled():
                raise CancelledError()
            options = {"cancelled": cancelled} if cancelled else {}
            key = render_key(html, md, job.renderer)
            if not proof_key:
                proof_key = key
            return render_raw(html, key, job.renderer, html_path, raw_pdf, **options)

        have_toc = bool(job.content.toc and stats["outline"])
        column_bands = job.renderer == "vivliostyle"
        engine = render_pdf(html_text)
        register_settled(job, md, style, html_text, raw_pdf)
        # Bounded proof retry for wide tables that continue across pages: measure the
        # rendered tail rows and try one companion plan bounded to that fragment.
        flow_retry = None
        kept_retry_tails = False
        if (job.renderer == "vivliostyle" and job.content.wide_table_flow == "compact"
                and document.table_cells):
            original_html, original_stats = html_text, stats
            original_cells = list(document.table_cells)
            try:
                initial_hits = source_map.peek_table_hits(
                    raw_pdf, document.table_prefix, original_cells, cover=job.sheet.cover_page)
                tails = flow.measure_table_tails(initial_hits)
                multi = {idx: info for idx, info in tails.items()
                         if len(info["pages"]) > 1 and info["height"] > 0}
                if multi:
                    initial_pages = pdfops.count_pages(raw_pdf)
                    initial_findings = table_preflight.inspect_tables(
                        html_text, raw_pdf, document.table_prefix, original_cells,
                        initial_hits, cover=job.sheet.cover_page)
                    setattr(job, "_flow_measured_tails",
                            {idx: info["height"] for idx, info in multi.items()})
                    retry_html, retry_stats = typeset()
                    retry_pdf = tmpdir / "flow-retry.pdf"
                    retry_key = render_key(retry_html, md, job.renderer)
                    retry_options = {"cancelled": cancelled} if cancelled else {}
                    retry_engine = render_raw(
                        retry_html, retry_key, job.renderer,
                        tmpdir / "flow-retry.html", retry_pdf, **retry_options)
                    retry_hits = source_map.peek_table_hits(
                        retry_pdf, document.table_prefix, document.table_cells,
                        cover=job.sheet.cover_page)
                    retry_findings = table_preflight.inspect_tables(
                        retry_html, retry_pdf, document.table_prefix, document.table_cells,
                        retry_hits, cover=job.sheet.cover_page)
                    retry_pages = pdfops.count_pages(retry_pdf)
                    verified = (len(retry_findings) <= len(initial_findings)
                                and len(retry_hits) >= len(initial_hits))
                    denser = (retry_pages < initial_pages
                              or (retry_pages == initial_pages
                                  and len(retry_findings) < len(initial_findings)))
                    keep_retry = bool(verified and denser)
                    flow_retry = {
                        "attempted": True, "kept": "retry" if keep_retry else "initial",
                        "initial_pages": initial_pages, "retry_pages": retry_pages,
                        "initial_findings": len(initial_findings),
                        "retry_findings": len(retry_findings),
                        "measured_tails": {str(idx): info for idx, info in multi.items()},
                    }
                    if keep_retry:
                        raw_pdf.write_bytes(retry_pdf.read_bytes())
                        html_text, stats, engine = retry_html, retry_stats, retry_engine
                        proof_key = retry_key
                        kept_retry_tails = True
                    else:
                        document.table_cells = original_cells
                        html_text, stats = original_html, original_stats
                else:
                    flow_retry = {"attempted": False, "reason": "no multi-page wide table",
                                  "measured_tails": tails}
            except (OSError, RuntimeError, ValueError) as error:
                warnings.append(f"Wide-table measured retry skipped: {error}")
                document.table_cells = original_cells
                html_text, stats = original_html, original_stats
                flow_retry = {"attempted": False, "error": str(error)}
            finally:
                if not kept_retry_tails and hasattr(job, "_flow_measured_tails"):
                    delattr(job, "_flow_measured_tails")
        if flow_retry is not None:
            stats["flow_retry"] = flow_retry
        toc_entries = []
        if have_toc and job.content.toc_page_numbers:
            toc_entries = _find_toc_headings(typeset, render_pdf, raw_pdf, stats, column_bands=column_bands)
            numbers = _toc_page_numbers(stats, toc_entries)
            html_text, stats = typeset(toc_pages=numbers)
            engine = render_pdf(html_text)
            say("toc", f"{len(numbers)} TOC entries with page numbers")
        outline_pages = pdfops.resolve_outline_pages(
            raw_pdf, stats["outline"], after_contents=have_toc, column_bands=column_bands)
        if have_toc and not outline_pages:
            if toc_entries:
                outline_pages = toc_entries
            else:
                outline_pages = _find_toc_headings(typeset, render_pdf, raw_pdf, stats, column_bands=column_bands)
                engine = render_pdf(html_text)
        if have_toc and job.content.toc_page_numbers and outline_pages != toc_entries:
            # Some renderer/font combinations can repaginate after the numbers are filled.
            numbers = _toc_page_numbers(stats, outline_pages)
            html_text, stats = typeset(toc_pages=numbers)
            engine = render_pdf(html_text)
            resolved = pdfops.resolve_outline_pages(
                raw_pdf, stats["outline"], after_contents=True, column_bands=column_bands)
            if resolved:
                outline_pages = resolved
            if _toc_page_numbers(stats, outline_pages) != numbers:
                warnings.append("The renderer moved headings after numbering the contents. Check the TOC.")
        say("pdf", engine)
        table_hits = source_map.take_table_hits(
            raw_pdf, document.table_prefix, document.table_cells, cover=job.sheet.cover_page,
        ) if document.table_cells else ()
        table_findings = table_preflight.inspect_tables(
            html_text, raw_pdf, document.table_prefix, document.table_cells, table_hits, cover=job.sheet.cover_page,
        )
        table_caption_infos = (tablecaptions.tables_from_html(html_text)
                               if job.content.table_continuation_caption else [])
        if document.table_cells:
            html_text = source_map.clean_html(html_text, document.table_prefix)
        if not pdfops.size_matches(raw_pdf, geom.page_w_mm, geom.page_h_mm):
            say("normalize", "renderer page size deviating, correcting")
            warnings.append("page size corrected in the PDF (links in the PDF are lost)")
            logical_raw = tmpdir / "logical_raw.pdf"
            pdfops.normalize_to(raw_pdf, logical_raw, geom.page_w_mm, geom.page_h_mm)
            table_hits = ()
        else:
            logical_raw = raw_pdf
        if table_caption_infos:
            continued = tmpdir / "table-continuations.pdf"
            try:
                drawn = tablecaptions.stamp_table_continuations(
                    logical_raw, continued, table_caption_infos)
            except (OSError, ValueError, RuntimeError) as error:
                warnings.append(f"Table continuation captions could not be stamped: {error}")
            else:
                if drawn:
                    logical_raw = continued
                    say("captions", f"{drawn} table continuation caption(s) stamped")

        content_findings = []
        if job.renderer == "vivliostyle":
            from ..vivliostyle import inspect_content

            content_findings = inspect_content(html_text, raw_pdf)
            warnings.extend(message for _, message in content_findings)

        logical = tmpdir / "logical.pdf"
        # the resolved outline is needed when a running head names the chapter *and* when page
        # labels have to find the body's first page; both read the same map
        want_labels = str(getattr(job.sheet, "page_labels", "off") or "off") == "frontmatter"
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
        cover = int(bool(job.sheet.cover_page))
        entries = [[level, title, page + cover] for level, title, page in outline_pages]
        content_findings = [
            (next(iter(plan.faces_by_page.get(page + cover + 1, ())), None) if page is not None else None, message)
            for page, message in content_findings
        ]
        for issue in table_findings:
            face = next(iter(plan.faces_by_page.get(issue.page + 1, ())), None) if issue.page is not None else None
            message = issue.message()
            content_findings.append((face, message))
            warnings.append(message)
        pdf_meta = pdfops.metadata_from_frontmatter(
            md, stats.get("frontmatter"), mode=job.mode, style=style.id, engine=engine)
        if entries:
            say("outline", f"{len(entries)} bookmarks")
        if impose.can_copy_logical_pdf(plan, job):
            print_pdf.write_bytes(Path(logical).read_bytes())
            if impose.back_rotation_required(plan, job):
                with pdfops.open_pdf(print_pdf) as pdf:
                    impose.rotate_back_faces(pdf, plan)
                    pdf.saveIncr()
            if sheet_identity.enabled(job):
                with pdfops.open_pdf(print_pdf) as pdf:
                    sheet_identity.stamp_document(pdf, plan, job)
                    pdf.saveIncr()
            pdfops.apply_outline(print_pdf, entries, metadata=pdf_meta)
            result_sheets = plan.sheet_count
        else:
            impose.render_plan(plan, logical, print_pdf, job)
            pdfops.apply_outline(print_pdf, impose.sheet_outline(plan, entries),
                                 metadata=pdf_meta)
            result_sheets = plan.sheet_count
        say("impose", f"{plan.sheet_count} sheets, {plan.blank_slots} empty slots")

        if reader_pdf and (job.mode != "pages" or job.renderer == "vivliostyle"):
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
    warnings.extend(dict.fromkeys(stats.get("markdown_warnings", ())))
    report = check_preflight(job, style, geom, print_pdf)
    warnings.extend(preflight.build_warnings(report))

    files: dict[str, str] = {}
    if emit_extras:
        css_path = _unique(outdir / f"{base}.css")
        css_path.write_text(document.css, encoding="utf-8")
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

    if flow_retry is not None:
        stats["flow_retry"] = flow_retry
    if kept_retry_tails and hasattr(job, "_flow_measured_tails"):
        delattr(job, "_flow_measured_tails")
    result = BuildResult(
        source=str(md), mode=job.mode, style=style.id, style_name=style.name,
        print_pdf=str(print_pdf), reader_pdf=str(reader_pdf or ""),
        instructions=instructions, instructions_path=files.get("instructions", ""),
        css_path=files.get("css", ""),
        html_path=files.get("html", ""), job_path=files.get("job", ""),
        engine=engine, logical_pages=pages, padded_pages=plan.padded,
        sheets=result_sheets, blank_slots=plan.blank_slots,
        seconds=round(time.time() - started, 2),
        stats={key: value for key, value in stats.items() if key not in {"embed_stamps", "outline_ids"}},
        geometry={**geom.__dict__ | {"page_paper_name": geom.page_paper_name},
                  "column_w_mm": round(geom.column_w_mm, 3),
                  "cell": [round(geom.cell_w_mm, 3), round(geom.cell_h_mm, 3)]},
        warnings=warnings + geom.notes + sidenote_warnings(job, geom),
        assets=resolve_assets(html_text, md.resolve().parent),
        sources=[str(md)],
        dependency_stamps=dependencies, proof_key=proof_key,
        plan=plan,
        proof_report=report,
        content_findings=content_findings,
        table_hits=table_hits,
        table_findings=table_findings,
    )
    result.instructions = instructions
    if job.open_after:
        try:
            render.open_with_default_app(print_pdf)
        except Exception as exc:  # pragma: no cover - viewer dependent
            result.warnings.append(f"PDF could not be opened automatically: {exc}")
    # one record per build.  The log must never break a build: a full disk or a read-only
    # folder is a warning, not a failure.
    if log_build:
        try:
            printlog.record_build(result, job)
        except OSError as exc:
            print(f"mdprint: warning: print-run log not written ({exc})", file=sys.stderr)
    return result


def combined_base(job: Job, first: str | Path, style: Style) -> str:
    """Output base name for a combined build: FIRST[_suffix]_gesamt_<mode>_<style>."""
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


def check_preflight(job: Job, style: Style, geom: Geometry, pdf: str | Path) -> preflight.Report:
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
        stacks = preflight.stacks_from_vars(cssbuild.effective_vars(job, style, geom), style.id)
        return preflight.read(pdf, stacks=stacks)
    except preflight.READ_ERRORS as exc:
        return preflight.Report(str(pdf), error=f"PyMuPDF error: {exc}")


def font_warnings(job: Job, style: Style) -> list[str]:
    """How the effective font stacks will actually resolve on *this* machine.

    Two different things come out of one lookup: a *warning* when nothing in a stack is
    installed (the generic family decides, which is never what a style intended), and an
    informational substitution when the style's first face is a download and the chain falls
    through to an installed one.  `mdprint check` warns at sign-off; this is the same
    information where the surprise happens — on the build.

    Nothing here is fatal, and nothing here is silent: a wrong face is a fact about the print.
    """
    from .. import fonts as fontlib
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
              style: Style | None = None, proof_dir: Path | None = None,
              document_progress=None, track_table_sources: bool = True) -> list[BuildResult]:
    """Build every input of a job; per-file errors are collected, not raised.

    With `job.combine` (and more than one input) all files are built as ONE document
    instead — merged in input order, each file starting on a new page.
    """
    style = style or get_style(job.css.style_id or job.style_id,
                               job.css.style_dir or None)
    font_notes = font_warnings(job, style)
    if progress:
        for warning in font_notes:
            progress("fonts", warning)
    results: list[BuildResult] = []
    errors: list[tuple[str, Exception]] = []
    combined = job.combine and len(job.inputs) > 1
    inputs = job.inputs[:1] if combined else job.inputs
    for index, item in enumerate(inputs):
        source = Path(item).expanduser()

        def report(stage, detail):
            if progress:
                progress(stage, detail)
            if document_progress:
                document_progress(index, len(inputs), source.name, stage)

        if document_progress:
            document_progress(index, len(inputs), source.name, "start")
        try:
            if combined and progress:
                progress("combine", f"{len(job.inputs)} files → one document")
            result = build_file(job, item if not combined else source, style=style,
                                progress=report if progress or document_progress else None,
                                emit_extras=emit_extras,
                                base=combined_base(job, source, style) if combined else None, proof_dir=proof_dir,
                                track_table_sources=track_table_sources)
            if combined:
                result.sources = [str(Path(path).expanduser()) for path in job.inputs]
            results.append(result)
        except Exception as exc:
            errors.append((str(item), exc))
            if document_progress:
                document_progress(index, len(inputs), source.name, "failed")
        else:
            if document_progress:
                document_progress(index, len(inputs), source.name, "done")
    if errors and not results:
        raise errors[0][1]
    for src, error in errors:
        results.append(BuildResult(source=src, mode=job.mode, style=style.id,
                                   style_name=style.name, print_pdf="",
                                   warnings=[f"ERROR: {error}"]))
    for result in results:
        result.font_notes = font_notes
    return results
