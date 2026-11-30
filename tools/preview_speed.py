"""Measure the style-sample cost and prove nothing renders by itself.

Run: ./.venv/Scripts/python.exe tools/preview_speed.py [seconds-to-observe]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint import presets, swatch as swatchlib            # noqa: E402
from mdprint.gui.app import MdprintGui                      # noqa: E402
from mdprint.styles import get_style, load_styles           # noqa: E402

OBSERVE = float(sys.argv[1]) if len(sys.argv) > 1 else 6.0


def pump(app, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        time.sleep(0.02)


def main() -> int:
    started = time.perf_counter()
    app = MdprintGui()
    app.withdraw()
    app.update()
    start_and_plan = time.perf_counter() - started
    swatch_dir = app._swatch_dir
    before = {p.name for p in swatch_dir.glob("*.png")} if swatch_dir.is_dir() else set()
    print(f"start + window        : {start_and_plan * 1000:7.0f} ms")
    t0 = time.perf_counter()
    app.refresh_plan()
    print(f"plan                  : {(time.perf_counter() - t0) * 1000:7.1f} ms")
    print(f"prewarm timer         : {app._prewarm_timer!r}   (None = nothing scheduled)")
    print(f"swatch auto / prewarm : {app.var_swatch_auto.get()} / {app.var_swatch_prewarm.get()}"
          f"   (both must be False)")
    # observe past the old 4 s auto-prewarm moment
    pump(app, OBSERVE)
    after = {p.name for p in swatch_dir.glob("*.png")} if swatch_dir.is_dir() else set()
    new = sorted(after - before)
    print(f"observed {OBSERVE:.0f}s          : worker={app._swatch_thread!r} "
          f"queue={len(app._swatch_pending)} new samples={len(new)} {new[:3]}")
    app.destroy()

    # what one sample costs (the unit that used to run 16x at startup)
    styles = load_styles()
    job = presets.default_job()
    cache = Path(__file__).resolve().parents[1] / ".cache" / "speed-probe"
    style = get_style(styles[0].id)
    t0 = time.perf_counter()
    swatchlib.swatch_png(job, style, cache, style_id=styles[0].id)
    one = time.perf_counter() - t0
    print(f"one style sample      : {one * 1000:7.0f} ms  ->  16 of them "
          f"= {one * 16:.1f} s of browser runs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
