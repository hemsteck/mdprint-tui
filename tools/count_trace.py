"""Trace _pages_counted: which job object receives the count, and what survives.

Run: ./.venv/Scripts/python.exe tools/count_trace.py [markdown]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint import render                                  # noqa: E402
from mdprint.gui.app import MdprintGui                      # noqa: E402

SOURCE = sys.argv[1] if len(sys.argv) > 1 else "examples/demo_long.md"

original = MdprintGui._pages_counted


def traced(self, pages, how, fingerprint):
    print(f"  [counted] pages={pages} how={how} job_id={id(self.job)} "
          f"before={self.job.__dict__.get('_preview_pages')} "
          f"fp_match={fingerprint == self._pages_fingerprint()}")
    original(self, pages, how, fingerprint)
    print(f"  [counted] after original: _preview_pages="
          f"{self.job.__dict__.get('_preview_pages')} source={self._pages_source}")
    print(f"  [counted] plan sees {self.plan.blank_slots} blanks on "
          f"{self.plan.sheet_count} sheets" if self.plan else "  [counted] no plan")
    print(f"  [counted] info tail: "
          f"{self.text_info.get('1.0', 'end').strip().splitlines()[-1]}")


def main() -> int:
    MdprintGui._pages_counted = traced
    app = MdprintGui(inputs=[SOURCE])
    app.withdraw()
    app.update()
    print(f"start: job_id={id(app.job)} _preview_pages="
          f"{app.job.__dict__.get('_preview_pages')}")
    deadline = time.time() + 90
    while app._counting or app._pages_source == "geschätzt":
        app.update()
        time.sleep(0.05)
        if time.time() > deadline:
            print("timeout waiting for the count")
            break
    app.update()
    print(f"end: job_id={id(app.job)} _preview_pages="
          f"{app.job.__dict__.get('_preview_pages')} source={app._pages_source}")
    print(f"end: info tail: {app.text_info.get('1.0', 'end').strip().splitlines()[-1]}")
    app.destroy()
    MdprintGui._pages_counted = original
    render.stop_warm()
    return 0


if __name__ == "__main__":
    sys.exit(main())
