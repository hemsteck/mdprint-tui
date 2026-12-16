"""Run PDF and printer operations serially, then deliver results on the Qt main thread."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from .. import impose, pipeline
from ..desktop_state import revision
from ..geometry import resolve
from ..spec import Job
from ..styles import get_style
from ..typesetting import file_stamp


@dataclass(frozen=True)
class Request:
    job: Job
    revision: tuple
    source: str

    @classmethod
    def capture(cls, job, source):
        return cls(Job.from_dict(job.to_dict()), revision(job), source)


@dataclass(frozen=True)
class Draft:
    sheet_pdf: str
    reader_pdf: str
    pages: int


@dataclass(frozen=True)
class Finished:
    result: pipeline.BuildResult
    sheet_stamp: tuple
    assets: tuple

    @classmethod
    def capture(cls, result):
        return cls(result, file_stamp(result.print_pdf),
                   tuple(file_stamp(path) for path in result.assets))

    def files_current(self):
        return (file_stamp(self.result.print_pdf) == self.sheet_stamp
                and len(self.sheet_stamp) > 2
                and all(file_stamp(stamp[0]) == stamp for stamp in self.assets))


def draft(request):
    job, source = request.job, request.source
    style = style_for(job)
    # Identical character limits share the same logical render in the pipeline.
    sheet = pipeline.render_first_sheet(job, source, style=style, char_limit=9000, faces=2)
    reader = pipeline.render_first_page(job, source, style=style, char_limit=9000)
    count, _ = pipeline.count_logical_pages(job, source, style=style, max_chars=9000)
    if count and job.sheet.cover_page:
        count += 1
    return Draft(str(sheet), str(reader), count)


def style_for(job):
    return get_style(job.effective_style_id(), job.css.style_dir or None)


def plan_for(job, pages):
    geom = resolve(job, style_for(job))
    return impose.build_plan(pages, geom, job)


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
            except Exception as error:
                self.finished.emit(action, request, None, str(error) or type(error).__name__)
            else:
                self.finished.emit(action, request, payload, "")

        future.add_done_callback(completed)

    def shutdown(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
