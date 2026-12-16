"""Freshness checks shared by planning, preview workers and the print dialog."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .styles import get_style
from .typesetting import file_stamp


def dependencies(job):
    files = list(job.inputs)
    if job.css.extra_css_file:
        files.append(job.css.extra_css_file)
    try:
        path = get_style(job.effective_style_id(), job.css.style_dir or None).path
        if path:
            files.extend([path, path.parent / "00_base.css", path.parent / "catalog.json"])
    except (OSError, KeyError, ValueError):
        pass
    return tuple(file_stamp(Path(path).expanduser()) for path in files)


def revision(job):
    # Job's dataclass repr includes every nested setting and ordered input, and
    # excludes transient session metadata like the provisional page count.
    return repr(job), dependencies(job)


@dataclass
class Workflow:
    building: tuple | None = None
    finished: tuple | None = None
    output: tuple | None = None
    drafting: tuple | None = None
    watched: tuple | None = None
    print_after: bool = False
    confirming_print: bool = False
    ticks: int = 0

    def current(self, job):
        return bool(self.finished and self.finished == revision(job) and self.output
                    and self.output == file_stamp(self.output[0]) and len(self.output) > 2)

    def complete(self, job, target):
        self.finished = revision(job)
        self.output = file_stamp(target)
        self.watched = self.finished[1]
