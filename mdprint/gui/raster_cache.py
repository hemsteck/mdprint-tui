"""In-memory page rasters for the preview pane (PPM → Tk photo, bounded LRU).

Kept out of `preview.py` so that module stays under the audit's 900-line ceiling.  The
measurements behind the PPM path live in `docs/PLAN-PREVIEW-PERF.md`:

* `get_pixmap` 2–8 ms; PNG save 20–29 ms @96 dpi and 182–212 ms @300 dpi; PNG decode ~20 ms.
* raw PPM bytes: 2–24 ms to produce, ~11–13 ms for Tk to decode.
* a 300-dpi A4 page is ~35 MB as a Tk photo, hence the byte budget as well as the count.
"""
from __future__ import annotations

import tkinter as tk
from collections import OrderedDict
from pathlib import Path


def remember(cache: "OrderedDict[str, tk.PhotoImage]", key: str, image: tk.PhotoImage,
             *, max_items: int, max_bytes: int) -> None:
    """Insert into the decoded-image LRU, bounded by count AND by bytes.

    Always keeps the newest entry (the page on screen), even when it alone exceeds
    ``max_bytes``.
    """
    cache[key] = image
    cache.move_to_end(key)

    def total_bytes() -> int:
        return sum(img.width() * img.height() * 4 for img in cache.values())

    while len(cache) > 1 and (len(cache) > max_items or total_bytes() > max_bytes):
        cache.popitem(last=False)          # the oldest is never the one being painted


def page_photo(cache: "OrderedDict[str, tk.PhotoImage]", pdf: Path | None, doc,
               index: int, dpi: int, *, max_items: int, max_bytes: int
               ) -> tuple[tk.PhotoImage, int, int]:
    """The page as a Tk photo, rasterised in memory as PPM — no PNG file round trip.

    Cached under the PDF identity (path + mtime) + page + dpi, so repaints and the
    neighbour prefetch cost nothing after the first.
    """
    page = doc[index]
    try:
        mtime = Path(pdf).stat().st_mtime_ns if pdf is not None else 0
    except OSError:
        mtime = 0
    key = f"{pdf}|{mtime}|{index}|{dpi}"
    cached = cache.get(key)
    if cached is not None:
        cache.move_to_end(key)
        return cached, cached.width(), cached.height()
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    image = tk.PhotoImage(data=pix.tobytes("ppm"))
    remember(cache, key, image, max_items=max_items, max_bytes=max_bytes)
    return image, pix.width, pix.height


def image_from_file(cache: "OrderedDict[str, tk.PhotoImage]", path: Path, *,
                    max_items: int, max_bytes: int) -> tk.PhotoImage:
    """A decoded image from a file, reused while the file is unchanged.

    Kept for callers that hand over a raster path; the pane itself uses `page_photo`.
    """
    try:
        key = f"{path}|{path.stat().st_mtime_ns}"
    except OSError:
        key = str(path)
    cached = cache.get(key)
    if cached is not None:
        cache.move_to_end(key)
        return cached
    image = tk.PhotoImage(file=str(path))
    remember(cache, key, image, max_items=max_items, max_bytes=max_bytes)
    return image
