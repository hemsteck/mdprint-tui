"""Shared imports and constants for the build pipeline package."""
from __future__ import annotations

import re
import sys
import tempfile
import time
from collections import defaultdict, deque
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from pathlib import Path

from .. import (
    cssbuild,
    geometry,
    impose,
    overlay,
    pdfops,
    preflight,
    printlog,
    render,
    source_map,
    table_preflight,
    tablecaptions,
)
from ..geometry import Geometry
from ..geometry import default_pages_per_sheet as default_pages_per_sheet
from ..keys import stable_key
from ..merge import PAGEBREAK_FENCE as PAGEBREAK_FENCE
from ..merge import merged_markdown as merged_markdown
from ..pipeline_jobs import _unique, job_delta, keep_previous_job
from ..pipeline_jobs import settings_delta as settings_delta
from ..spec import Job
from ..styles import Style, get_style
from ..typesetting import Document, local_resource_stamps, render_key, render_raw, source_paths

COUNT_MAX_CHARS = 250_000
RESULT_DIRNAME = "mdprint-out"
_IMG_SRC = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.I)
_default_pages_per_sheet = default_pages_per_sheet   # backwards compatible alias

__all__ = ['COUNT_MAX_CHARS', 'CancelledError', 'Document', 'Geometry', 'Job', 'PAGEBREAK_FENCE', 'Path', 'RESULT_DIRNAME', 'Style', '_IMG_SRC', '_default_pages_per_sheet', '_unique', 'annotations', 'cssbuild', 'dataclass', 'default_pages_per_sheet', 'defaultdict', 'deque', 'field', 'geometry', 'get_style', 'impose', 'job_delta', 'keep_previous_job', 'local_resource_stamps', 'merged_markdown', 'overlay', 'pdfops', 'preflight', 'printlog', 're', 'render', 'render_key', 'render_raw', 'settings_delta', 'source_map', 'source_paths', 'stable_key', 'sys', 'table_preflight', 'tablecaptions', 'tempfile', 'time']  # re-exported shared names
