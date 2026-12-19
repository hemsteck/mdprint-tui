"""Run PDF and printer operations serially, then deliver results on the Qt main thread."""
from collections import OrderedDict
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, Signal

from .. import impose, pipeline
from ..desktop_state import Finished as Finished
from ..desktop_state import revision, stamps_current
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


class ProofCache:
    """Worker-owned LRU. Each review owns its own copies of the PDF files."""

    def __init__(self, budget=32 * 1024 * 1024):
        self.budget = budget
        self.entries = OrderedDict()
        self.signatures = OrderedDict()

    def baseline(self, finished, cancelled):
        key = finished.outputs
        if key not in self.signatures:
            self.signatures[key] = proof_signatures(finished.result, cancelled)
            if len(self.signatures) > 8:
                self.signatures.popitem(last=False)
        self.signatures.move_to_end(key)
        return ProofVersion(finished, *self.signatures[key])

    def get(self, key, folder):
        entry = self.entries.get(key)
        if not entry:
            return None
        version, reading, faces = entry
        if not stamps_current(version.proof.dependencies):
            del self.entries[key]
            return None
        self.entries.move_to_end(key)
        folder.mkdir()
        reader, sheet = folder / "reader.pdf", folder / "sheet.pdf"
        reader.write_bytes(reading)
        sheet.write_bytes(faces)
        result = replace(version.proof.result, reader_pdf=str(reader), print_pdf=str(sheet))
        return replace(version, proof=Finished.capture(result))

    def put(self, key, version):
        result = version.proof.result
        if not result.engine or not result.reader_pdf or not version.proof.files_current():
            return
        paths = (Path(result.reader_pdf), Path(result.print_pdf))
        if sum(path.stat().st_size for path in paths) > self.budget:
            return
        self.entries[key] = (version, *(path.read_bytes() for path in paths))
        while len(self.entries) > 6 or sum(len(reader) + len(sheet)
                                          for _, reader, sheet in self.entries.values()) > self.budget:
            self.entries.popitem(last=False)


def comparison_key(request):
    """Match the renderer's reuse policy for dynamic HTML and changing local resources."""
    from ..typesetting import Document, render_key

    job = request.job
    job = replace(job, sheet=replace(job.sheet, pages_per_sheet=pipeline.default_pages_per_sheet(job)))
    style = style_for(job)
    source = Path(job.inputs[0] if job.combine and job.inputs else request.source)
    document = Document(job, source, style, resolve(job, style),
                        track_table_sources=job.renderer == "vivliostyle")
    html, _ = document.typeset()
    try:
        return request.revision, render_key(html, source, job.renderer)
    except (RuntimeError, OSError):
        # Let the normal build path handle unavailable engines.
        return None


def compare_candidate_proofs(current, proposed, workspace, cancelled, *, cached_current=None, cache=None):
    """Compare the proposal with a current build or render both in scratch space."""
    scratch = TemporaryDirectory(dir=workspace, ignore_cleanup_errors=True)
    try:
        versions = []
        for label, request in (("current", current), ("proposed", proposed)):
            if cancelled():
                raise CancelledError()
            finished = cached_current if label == "current" else None
            key = comparison_key(request) if cache or (finished and finished.result.proof_key) else None
            if finished and finished.result.proof_key and (not key or key[1] != finished.result.proof_key):
                finished = None
            if finished and (finished.result.reader_pdf or
                             (finished.result.mode == "pages" and request.job.renderer != "vivliostyle")):
                if finished.files_current():
                    versions.append(cache.baseline(finished, cancelled) if cache else
                                    ProofVersion(finished, *proof_signatures(finished.result, cancelled)))
                    continue
            folder = Path(scratch.name) / label
            if cache and key and (prior := cache.get(key, folder)):
                versions.append(prior)
                continue
            job = replace(request.job, sheet=replace(request.job.sheet, reader_pdf=True), open_after=False)
            source = job.inputs[0] if job.combine and job.inputs else request.source
            tracking = {"track_table_sources": True} if job.renderer == "vivliostyle" else {}
            result = pipeline.build_file(job, source, outdir=folder, emit_extras=False, log_build=False,
                                         cancelled=cancelled, **tracking)
            version = ProofVersion(Finished.capture(result), *proof_signatures(result, cancelled))
            if (cache and key and (not result.proof_key or result.proof_key == key[1]) and not cancelled()
                    and revision(request.job, source=request.source) == request.revision):
                cache.put(key, version)
            versions.append(version)
        if cancelled():
            raise CancelledError()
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
