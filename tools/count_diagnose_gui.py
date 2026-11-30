"""Instrument the GUI's page-count worker: what job and geometry does it count?

Run: ./.venv/Scripts/python.exe tools/count_diagnose_gui.py [markdown]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint import geometry, pipeline, presets, render      # noqa: E402
from mdprint.gui.app import MdprintGui                       # noqa: E402
from mdprint.styles import get_style                         # noqa: E402

SOURCE = sys.argv[1] if len(sys.argv) > 1 else "examples/demo_long.md"

real_count = pipeline.count_logical_pages


def traced(job, md, **kw):
    style = kw.get("style") or get_style(job.css.style_id or None, None)
    geom = geometry.resolve(job, style)
    result = real_count(job, md, **kw)
    print(f"  [worker] mode={job.mode} {job.sheet.paper}/{job.sheet.orientation} "
          f"cols={job.content.columns} pps={job.sheet.pages_per_sheet} "
          f"body={job.content.body_size_pt} vars={len(job.content.variables)} "
          f"css_vars={len(job.css.variables)} extra_css={bool(job.css.extra_css)}")
    print(f"  [worker] logical page {geom.page_w_mm:.1f} x {geom.page_h_mm:.1f} mm "
          f"-> {result}")
    return result


def main() -> int:
    pipeline.count_logical_pages = traced
    app = MdprintGui(inputs=[SOURCE])
    app.withdraw()
    app.update()
    job = app.job
    style = get_style(job.css.style_id or None, None)
    geom = geometry.resolve(job, style)
    print(f"GUI job at start: mode={job.mode} {job.sheet.paper}/{job.sheet.orientation} "
          f"cols={job.content.columns} pps={job.sheet.pages_per_sheet} "
          f"body={job.content.body_size_pt} style={job.css.style_id}")
    print(f"GUI geometry   : {geom.page_w_mm:.1f} x {geom.page_h_mm:.1f} mm")
    deadline = time.time() + 90
    while app._counting or app._pages_source == "geschätzt":
        app.update()
        time.sleep(0.05)
        if time.time() > deadline:
            break
    print(f"result: {app._pages_source} -> _preview_pages="
          f"{app.job.__dict__.get('_preview_pages')}")
    app.destroy()
    pipeline.count_logical_pages = real_count
    render.stop_warm()
    return 0


if __name__ == "__main__":
    sys.exit(main())
