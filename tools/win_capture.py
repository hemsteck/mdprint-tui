"""Capture a Tk window's own rendering with the Win32 PrintWindow API.

Screen grabs (Pillow ImageGrab) capture whatever the compositor has on screen, which
lags behind a freshly laid-out Tk window.  PrintWindow asks the window to render
itself into a bitmap, so verification screenshots show the true widget layout even
if the window is behind another one.

Usage: python tools/win_capture.py out.png --job out/x.job.json
"""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint.gui.app import MdprintGui          # noqa: E402

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
PW_RENDERFULLCONTENT = 0x00000002


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def capture(hwnd: int, out: Path, crop_from: tuple[int, int] | None = None) -> tuple[int, int]:
    from PIL import Image
    rect = wintypes.RECT()
    user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    width, height = rect.right - rect.left, rect.bottom - rect.top
    hdc = user32.GetWindowDC(wintypes.HWND(hwnd))
    memdc = gdi32.CreateCompatibleDC(hdc)
    bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
    gdi32.SelectObject(memdc, bitmap)
    ok = user32.PrintWindow(wintypes.HWND(hwnd), memdc, PW_RENDERFULLCONTENT)
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height          # top-down
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memdc, bitmap, 0, height, buffer, ctypes.byref(info), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(wintypes.HWND(hwnd), hdc)
    image = Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1)
    image = image.convert("RGB")
    if crop_from:
        x, y = crop_from
        ruler = image.crop((x, y, min(width, x + 400), min(height, y + 300)))
        ruler.save(out.with_name(out.stem + "-marker.png"))
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    return width, height, ok


def pump(app, seconds: float) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        time.sleep(0.02)


def main(out: str, job: str | None, inputs: list[str]) -> int:
    app = MdprintGui(inputs=inputs, job_path=job)
    app.deiconify()
    pump(app, 1.5)
    app.action_render_preview()
    pump(app, 3.0)
    app.update_idletasks()
    pump(app, 0.5)
    hwnd = int(app.wm_frame(), 16)
    width, height, ok = capture(hwnd, Path(out))
    print(f"PrintWindow ok={ok}  {width}x{height}")
    print("status:", app.var_status.get())
    # objective layout check on the captured pixels
    from PIL import Image
    image = Image.open(out).convert("RGB")
    px = image.load()
    dark_rows = zero_rows = 0
    for y in range(0, height, 2):
        dark = any(px[x, y][0] < 60 and px[x, y][2] < 60 for x in range(0, width, 9))
        dark_rows += 1 if dark else 0
    print(f"rows with near-black pixels: {dark_rows} of {height // 2}")
    app.destroy()
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    out = args[0] if args else "out/gui-printwindow.png"
    job = args[1] if len(args) > 1 and args[1].endswith(".json") else None
    files = [a for a in args[1:] if not a.endswith(".json")]
    sys.exit(main(out, job, files))
