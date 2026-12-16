"""Run PDF and printer operations serially, then deliver results on the Qt main thread."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .. import pipeline
from ..desktop_state import Finished as Finished
from ..desktop_state import revision
from ..geometry import resolve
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


def style_for(job):
    return get_style(job.effective_style_id(), job.css.style_dir or None)


def geometry_for(job):
    job.validate()
    return resolve(job, style_for(job))


class Worker(QObject):
    finished = Signal(str, object, object, str)
    progress = Signal(str)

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
