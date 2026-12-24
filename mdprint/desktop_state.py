"""Freshness checks shared by planning, preview workers and the print dialog."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from .styles import BASE_CSS, CATALOG, STYLE_DIR, get_style, style_dir
from .typesetting import file_stamp

if TYPE_CHECKING:
    from .pipeline import BuildResult


def dependencies(job, style_folder=None):
    files = list(job.inputs)
    if job.css.extra_css_file:
        files.append(job.css.extra_css_file)
    if job.css.font_dir:
        files.append(job.css.font_dir)
    folder = style_dir(style_folder or job.css.style_dir or None)
    files.extend([folder, folder / BASE_CSS, folder / CATALOG, STYLE_DIR / BASE_CSS])
    try:
        path = get_style(job.effective_style_id(), folder).path
        if path:
            files.append(path)
    except (OSError, KeyError, ValueError):
        # A broken catalog stays in the revision so the draft can report the error.
        files.extend(sorted(folder.glob("*.css")))
    try:
        from . import watch
        for entry in watch.local_assets(job):
            files.append(entry.path)
        if job.css.extra_css_file:
            files.extend(entry.path for entry in
                         watch.css_import_dependencies(Path(job.css.extra_css_file)))
    except (OSError, ValueError):
        pass
    if getattr(job.content, "vault_dir", ""):
        files.append(job.content.vault_dir)
    return tuple(file_stamp(path) for path in dict.fromkeys(Path(path).expanduser() for path in files))


def revision(job, style_folder=None, *, source=None):
    # Job's dataclass repr includes every nested setting and ordered input, and
    # excludes transient session metadata like the provisional page count.
    if source and not job.combine and job.inputs != [source]:
        job = replace(job, inputs=[source])
    return repr(job), dependencies(job, style_folder)


@dataclass(frozen=True)
class Finished:
    """Keep the exact output and dependency stamps for a completed proof."""

    result: BuildResult
    outputs: tuple
    dependencies: tuple

    @classmethod
    def capture(cls, result):
        outputs = (result.print_pdf, result.reader_pdf)
        return cls(result, tuple(file_stamp(path) for path in outputs if path),
                   result.dependency_stamps or tuple(file_stamp(path) for path in result.assets))

    def files_current(self):
        return bool(self.outputs and len(self.outputs[0]) > 2
                    and stamps_current(self.outputs + self.dependencies))


def stamps_current(stamps):
    return all(file_stamp(stamp[0]) == stamp for stamp in stamps)
