"""Run PDF and printer operations serially, then deliver results on the Qt main thread."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, Signal

from .. import impose, pipeline
from ..desktop_state import Finished as Finished
from ..desktop_state import revision
from ..geometry import resolve
from ..pdfops import open_pdf
from ..spec import Job
from ..styles import get_style


def canonical(path) -> str:
    """One spelling for a source path across inputs, results and revision keys.

    Windows temp folders come back in 8.3 form (`ADMINI~1`) while the renderer
    resolves them to the long path.  Comparing the raw strings produced a
    completed build that could not be matched to its request (KeyError in the
    window and a proof that instantly looked stale).
    """
    return str(Path(path).expanduser().resolve())


@dataclass(frozen=True)
class Request:
    job: Job
    revision: tuple
    source: str
    result_revisions: dict[str, tuple]

    @classmethod
    def capture(cls, job, source, *, all_files=False):
        source = canonical(source)
        snapshot = Job.from_dict(job.to_dict())
        snapshot.inputs = [canonical(name) for name in snapshot.inputs]
        if not job.combine and not all_files:
            snapshot.inputs = [source]
        sources = snapshot.inputs if all_files and not job.combine else [source]
        revisions = {name: revision(job, source=name) for name in sources}
        return cls(snapshot, revisions[source], source, revisions)


def draft(request, cancelled=None):
    job, source = request.job, request.source
    dependencies = []
    path = pipeline.render_first_page(job, source, style=style_for(job), char_limit=9000,
                                      pages=2, dependencies=dependencies, cancelled=cancelled)
    return path, tuple(dependencies)


def full_proof(request, workspace, cancelled):
    """Keep automatic full proofs in a scratch directory owned by the UI."""
    scratch = TemporaryDirectory(dir=workspace, ignore_cleanup_errors=True)
    try:
        job = request.job
        job.open_after = False
        job.sheet.reader_pdf = True
        result = pipeline.build_file(job, request.source, outdir=Path(scratch.name),
                                     emit_extras=False, log_build=False, cancelled=cancelled,
                                     track_table_sources=True)
        if cancelled():
            raise CancelledError()
        return Finished.capture(result), scratch
    except BaseException:
        scratch.cleanup()
        raise


def proof_signatures(result, cancelled):
    """Fingerprint reading pages and imposed faces at thumbnail resolution."""
    def pages(path):
        signatures = []
        with open_pdf(path) as pdf:
            for page in pdf:
                if cancelled():
                    raise CancelledError()
                pixmap = page.get_pixmap(dpi=24, alpha=False, annots=False)
                size = round(page.rect.width, 2), round(page.rect.height, 2)
                signatures.append((size, sha256(pixmap.samples_mv).digest()))
        return tuple(signatures)

    faces = pages(result.print_pdf)
    reading = pages(result.reader_pdf) if result.reader_pdf and result.reader_pdf != result.print_pdf else faces
    return reading, faces


@dataclass(frozen=True)
class ProofVersion:
    proof: Finished
    reading: tuple
    faces: tuple


@dataclass(frozen=True)
class ProofVersions:
    current: ProofVersion
    proposed: ProofVersion
    scratch: TemporaryDirectory

    def files_current(self):
        return self.current.proof.files_current() and self.proposed.proof.files_current()

    def close(self):
        self.scratch.cleanup()


def compare_candidate_proofs(current, proposed, workspace, cancelled, *, cached_current=None):
    """Compare the proposal with a current build or render both in scratch space."""
    scratch = TemporaryDirectory(dir=workspace, ignore_cleanup_errors=True)
    try:
        versions = []
        for label, request in (("current", current), ("proposed", proposed)):
            if cancelled():
                raise CancelledError()
            finished = cached_current if label == "current" else None
            if finished and (finished.result.reader_pdf or
                             (finished.result.mode == "pages" and request.job.renderer != "vivliostyle")):
                # The UI checked the job revision. Assets or output files may have
                # changed while this comparison was waiting for the worker.
                if finished.files_current():
                    versions.append(ProofVersion(finished, *proof_signatures(finished.result, cancelled)))
                    continue
            job = replace(request.job, sheet=replace(request.job.sheet, reader_pdf=True), open_after=False)
            source = job.inputs[0] if job.combine and job.inputs else request.source
            result = pipeline.build_file(job, source, outdir=Path(scratch.name) / label,
                                         emit_extras=False, log_build=False, cancelled=cancelled)
            versions.append(ProofVersion(Finished.capture(result), *proof_signatures(result, cancelled)))
        return ProofVersions(*versions, scratch)
    except BaseException:
        scratch.cleanup()
        raise


def style_for(job):
    return get_style(job.effective_style_id(), job.css.style_dir or None)


def geometry_for(job):
    job.validate()
    return resolve(job, style_for(job))


def density_options(request):
    """Measure reader pages and imposed sheets for nearby column counts."""
    job = request.job
    style = style_for(job)
    current = resolve(job, style).content_columns
    options = []
    for columns in sorted({3, 4, 5, current}):
        trial = replace(job, content=replace(job.content, columns=columns))
        geom = resolve(trial, style)
        if geom.content_columns != columns:
            continue
        pages, _ = pipeline.count_logical_pages(trial, request.source, style=style, max_chars=0)
        pages += int(bool(trial.sheet.cover_page))
        plan = impose.build_plan(pages, geom, trial)
        options.append((columns, geom.column_w_mm, pages, plan.sheet_count, columns == current))
    return options


class Worker(QObject):
    finished = Signal(str, object, object, str)
    progress = Signal(str)
    build_progress = Signal(object, int, int, str, str)

    def __init__(self, parent):
        super().__init__(parent)
        # PDF operations in PyMuPDF use a single worker. Qt PDF has its own renderer.
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mdprint")

    def start(self, action, request, run):
        future = self.pool.submit(run, request)

        def completed(result):
            if result.cancelled():
                return
            try:
                payload = result.result()
            except CancelledError:
                self.finished.emit(action, request, None, "")
            except Exception as error:
                self.finished.emit(action, request, None, str(error) or type(error).__name__)
            else:
                self.finished.emit(action, request, payload, "")

        future.add_done_callback(completed)

    def shutdown(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
