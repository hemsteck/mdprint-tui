"""Live check: the GUI learns the real page count instead of assuming 8.

Run: ./.venv/Scripts/python.exe tools/gui_count_check.py [markdown]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint import pipeline, render                        # noqa: E402
from mdprint.gui.app import MdprintGui                      # noqa: E402

SOURCE = sys.argv[1] if len(sys.argv) > 1 else "examples/demo_long.md"


def pump(app, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        time.sleep(0.02)


def main() -> int:
    app = MdprintGui(inputs=[SOURCE])
    app.withdraw()
    app.update()
    print(f"preview source default : {app.preview.var_source.get()}  (want print)")
    print(f"pages loaded at start  : {app.preview.page_count}  "
          f"(0 until a preview/build exists; then 1 by default)")
    print(f"plan says              : {app._pages_source}")
    deadline = time.time() + 120
    while app._counting or app._pages_source == "geschätzt":
        pump(app, 0.3)
        if time.time() > deadline:
            print("count never arrived")
            break
    pages = app.job.__dict__.get("_preview_pages")
    print(f"after counting         : {app._pages_source} -> {pages} logical pages")
    info = app.text_info.get("1.0", "end").strip().splitlines()[-1]
    print(f"info pane says         : {info}")
    real, how = pipeline.count_logical_pages(app.job, SOURCE)
    print(f"independent count      : {real} ({how})  -> match: {real == pages}")
    print(f"plan sheets/blanks     : {app.plan.sheet_count} sheets, "
          f"{app.plan.blank_slots} empty")
    app.destroy()
    render.stop_warm()
    return 0


if __name__ == "__main__":
    sys.exit(main())
