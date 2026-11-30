"""Launch the GUI, drive it, and screenshot the window (development helper).

Usage:  python tools/gui_shot.py out/shot.png [--job out/…job.json] [files…]

Runs the real Tk event loop in short slices so the window is genuinely mapped,
then grabs the window rectangle (needs Pillow).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint.gui.app import MdprintGui          # noqa: E402


def pump(app, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        time.sleep(0.02)


def main(out: str, job: str | None, inputs: list[str]) -> int:
    app = MdprintGui(inputs=inputs, job_path=job)
    app.deiconify()                       # keep the maximised state
    if "1440" in out:                     # optional small-window check
        app.state("normal")
        app.geometry("1440x900+40+40")
    pump(app, 1.2)
    if job is None and inputs:
        app.var_mode.set("booklet")
        app.on_mode_change()
    pump(app, 0.6)
    app.action_render_preview()          # needs a built PDF; silently skips otherwise
    pump(app, 3.0)
    app.lift()
    try:
        app.attributes("-topmost", True)
    except Exception:
        pass
    app.focus_force()
    app.update_idletasks()
    pump(app, 1.0)                        # let the compositor repaint the window
    x, y = app.winfo_rootx(), app.winfo_rooty()
    w, h = app.winfo_width(), app.winfo_height()
    # layout sanity: status bar, log and preview must be inside the window
    for name, widget in (("statusbar", app.preview.master),
                         ("log", app.log.text), ("preview canvas", app.preview.canvas),
                         ("map", app.map), ("notebook", app._notebook())):
        bottom = widget.winfo_rooty() + widget.winfo_height()
        print(f"  {name:15} {widget.winfo_width():5}x{widget.winfo_height():5} "
              f"at y+{widget.winfo_rooty() - y:5} bottom offset "
              f"{bottom - y} / {h}  {'OK' if bottom - y <= h + 2 else 'CLIPPED'}")
    print("  preview:", app.preview.label_info.cget("text"),
          "| canvas items:", len(app.preview.canvas.find_all()))
    from PIL import ImageGrab
    image = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    # extra crops for close inspection (absolute screen coordinates)
    crop = image.crop((0, max(0, h - 300), w, h))
    crop.save(Path(out).with_name(Path(out).stem + "-bottom.png"))
    pc = app.preview.canvas
    px, py = pc.winfo_rootx() - x, pc.winfo_rooty() - y
    crop = image.crop((max(0, px - 12), max(0, py - 40),
                       min(w, px + pc.winfo_width() + 12),
                       min(h, py + pc.winfo_height() + 12)))
    crop.save(Path(out).with_name(Path(out).stem + "-preview.png"))
    print(f"  preview crop = ({px - 12},{py - 40})-({px + pc.winfo_width() + 12},"
          f"{py + pc.winfo_height() + 12}) in {w}x{h}")
    print(f"saved {out}  {image.width}x{image.height}  window at {x},{y} {w}x{h}")
    print("status:", app.var_status.get())
    app.destroy()
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    out = args[0] if args else "out/gui.png"
    job = args[1] if len(args) > 1 and args[1].endswith(".json") else None
    files = [a for a in args[1:] if not a.endswith(".json")]
    sys.exit(main(out, job, files))
