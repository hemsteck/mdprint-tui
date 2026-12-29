"""What belongs to a sitting, not to a job.

A *job* is what you save and reuse: paper, imposition, type, style.  A *sitting* is what is
true right now: how many pages the last plan guessed, where that guess came from, and how the
last build ended.

They were once the same object, and the cost was concrete: the GUI stored the preview page
count in `job.__dict__["_preview_pages"]`, so a value derived on the fly sat inside the thing
that presets serialise — which is how `_collect()` later wrote derived values back into a
preset.  The field table had to special-case the key, and a virtual row (`content.scale_mode`)
ended up existing in three places instead of one.

`inputs`, `output_dir` and `open_after` deliberately stay on the `Job`: they are what a
one-shot CLI build needs, they are set from the same flags as the rest of the job, and a
preset already leaves them out.  The split that matters is *derived* state, and that lives
here.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Session:
    """A sitting: the values that are computed, not configured."""
    preview_pages: int = 8
    pages_source: str = 'estimated'
    pages_fingerprint: tuple | None = None

    def note_pages(self, pages: int, source: str) -> None:
        """Record a page count and where it came from."""
        self.preview_pages = max(1, int(pages))
        self.pages_source = source
