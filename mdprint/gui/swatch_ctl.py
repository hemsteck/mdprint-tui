"""Swatch cluster for the main window: style thumbnails, the prewarm pass and
the listeners that want to know when one is ready.

Part of `MdprintGui`, split out because it is a coherent cluster (see the class
docstring in `app.py`).  The methods use `self.*` exactly as they did inside the
one class, so this is a move, not a rewrite.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from .. import presets
from .. import swatch as swatchlib
from ..spec import Job
from ..styles import get_style
from .const import _PREWARMED


class SwatchMixin:
    def _swatch_note(self, style, job: Job) -> str:
        columns = job.content.columns
        return (f"{style.id} · {str(job.sheet.paper).upper()}"
                f" · {presets.columns_text(columns)}")

    def _show_cached_swatch(self) -> None:
        """Startup: display an already rendered swatch, never start a render.

        Rendering at startup made the window slow to open and fought with the first
        plan; a sample is one browser run each, so the pane fills itself only on
        request („Neu“, the gallery, „alle vorbereiten“, or „automatisch“).
        """
        style_id = self.current_style_id()
        if not style_id:
            return
        cached = self.swatch_path_for(style_id)
        if cached is not None:
            try:
                style = get_style(style_id, self.job.css.style_dir or None)
                self.swatch.show(cached, self._swatch_note(style, self.job))
                return
            except Exception as exc:
                self.log.write(f"Style sample could not be shown: {exc}", "warn")
        self.swatch.set_status(f"Style sample “{style_id}” not drawn — “New” renders it.")

    def swatch_path_for(self, style_id: str, *, tier: str = "exact") -> Path | None:
        """Cached swatch PNG for a style at the current settings, or None."""
        if not style_id:
            return None
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
            job = presets.capture(self.job)
            _, png = swatchlib.swatch_paths(job, style, self._swatch_dir, style_id,
                                            tier=tier)
        except Exception:
            return None
        return png if png.is_file() else None

    def request_swatch(self, style_id: str, listener=None, *,
                       tier: str = "exact") -> Path | None:
        """The cached PNG, or queue a render and call `listener(id, png)` when done.

        One worker renders one swatch at a time, so the pane, the style gallery and the
        background pre-warm all share a single line instead of launching Edge in parallel.
        ``tier`` picks the cache family: exact samples for the pane, cheaper catalogue
        cards for the gallery.
        """
        cached = self.swatch_path_for(style_id, tier=tier)
        if cached is not None:
            if listener is not None:
                listener(style_id, cached)
            return cached
        if listener is not None:
            self._swatch_listeners.append((style_id, listener))
        try:
            job = presets.capture(self.job)
            key = swatchlib.swatch_key(job, style_id, tier=tier)
        except Exception as exc:
            self.log.write(f"Style sample not possible: {exc}", "warn")
            return None
        if not any(style_id == sid and tier == t
                   for sid, _key, _job, t in self._swatch_pending):
            self._swatch_pending.append((style_id, key, job, tier))
        self._start_swatch_worker()
        return None

    def _start_swatch_worker(self) -> None:
        if self._swatch_thread is not None and self._swatch_thread.is_alive():
            return
        if not self._swatch_pending:
            return
        self._swatch_thread = threading.Thread(target=self._swatch_worker, daemon=True)
        self._swatch_thread.start()

    def _swatch_worker(self) -> None:
        while self._swatch_pending:
            style_id, key, job, tier = self._swatch_pending.pop(0)
            started = time.perf_counter()
            try:
                style = get_style(style_id, job.css.style_dir or None)
                png = swatchlib.swatch_png(job, style, self._swatch_dir,
                                           style_id=style_id, tier=tier)
                self._queue.put(("swatch_img", (style_id, key, str(png),
                                                time.perf_counter() - started)))
            except Exception as exc:
                self._queue.put(("swatch_error", f"{style_id}: {exc}"))
        self._swatch_thread = None
        self._queue.put(("swatch_idle", None))

    def _swatch_img(self, style_id: str, key: str, png: str, seconds: float) -> None:
        want = self._swatch_want
        if want is not None and want[0] == style_id:
            try:
                style = get_style(style_id, self.job.css.style_dir or None)
                self.swatch.show(png, self._swatch_note(style, self.job))
                self.var_status.set(f"Style sample in {seconds * 1000:.0f} ms")
            except Exception as exc:
                self.log.write(f"Style sample not displayable: {exc}", "warn")
        elif want is not None and self._swatch_thread is None:
            self._refresh_swatch(want[0])       # a newer request was waiting
        self._notify_swatch_listeners(style_id, png)
        if self._prewarm_batch > 0:
            self._prewarm_batch -= 1
            if self._prewarm_batch == 0:
                self.log.write(f"Style samples ready ({len(self.style_list)} styles) — "
                               f"compare styles visually now.", "ok")

    def _notify_swatch_listeners(self, style_id: str, png) -> None:
        keep: list = []
        for sid, listener in self._swatch_listeners:
            if sid != style_id:
                keep.append((sid, listener))
                continue
            try:
                listener(style_id, png)
            except Exception as exc:
                self.log.write(f"Style sample display failed: {exc}", "warn")
        self._swatch_listeners = keep

    def _maybe_refresh_swatch(self, style_id: str, force: bool = False) -> None:
        """Follow-the-style path: show a cached sample, render only when opted in.

        Every style sample is a separate browser render, so nothing renders by itself
        unless „automatisch" is ticked (default off).  With it off the pane shows a
        cached sample if there is one and otherwise a hint pointing at „Neu".
        """
        if not style_id:
            return
        if force or self.var_swatch_auto.get():
            self._refresh_swatch(style_id, force=force)
            return
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
            cached = self.swatch_path_for(style_id)
        except Exception as exc:
            self.swatch.set_status(f"Style sample not possible: {exc}")
            return
        if cached:
            self.swatch.show(cached, self._swatch_note(style, presets.capture(self.job)))
        else:
            self.swatch.set_status(f"Style sample “{style_id}” off — “New” renders it.")

    def _refresh_swatch(self, style_id: str, force: bool = False) -> None:
        """Show the rendered style sample, rendering it off-thread if needed."""
        if not style_id:
            return
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
            job = presets.capture(self.job)
            _, png = swatchlib.swatch_paths(job, style, self._swatch_dir, style_id)
        except Exception as exc:
            self.swatch.set_status(f"Style sample not possible: {exc}")
            return
        if self._swatch_thread is not None and not self._swatch_thread.is_alive():
            self._swatch_thread = None
        note = self._swatch_note(style, job)
        if png.is_file() and not force:
            self.swatch.show(png, note)
            return
        if force:
            try:
                png.unlink(missing_ok=True)
            except OSError:
                pass                     # a locked cache file is not worth failing a re-render
        self.swatch.set_status(f"Style sample “{style_id}” is being rendered …")
        self._swatch_want = (style_id, swatchlib.swatch_key(job, style_id))
        self.request_swatch(style_id)

    def _prewarm_now(self, force: bool = False) -> None:
        """Amortise the cold renderer start: print one blank page in the background.

        The first real build/preview then rides the already-running warm browser
        (≈0.6 s instead of 3.5–5 s).  Runs at most once per process, only once
        the window has been idle long enough not to disturb the startup budget, is
        skipped once a build has already warmed the browser, and is off in the test
        harness (MDPRINT_PREWARM=0).
        """
        if _PREWARMED.get("done") or (self._busy or self.last_results):
            return
        if not force and time.time() - self._created < 1.5:
            self._prewarm_timer = self.after(200, self._prewarm_now)   # re-arm: gate
            return
        env = os.environ.get("MDPRINT_PREWARM", "1").lower()
        if env in ("0", "off", "false", "no", ""):
            _PREWARMED["done"] = True
            return
        _PREWARMED["done"] = True
        threading.Thread(target=self._prewarm_thread, daemon=True).start()

    def _prewarm_thread(self) -> None:
        # importing render is the point: it starts the shared warm browser, and the first
        # real build then finds it already running (this used to `del render` and then call
        # it, so the NameError was swallowed and nothing was ever pre-warmed)
        from .. import render
        try:
            probe = Path(self.scratch) / "prewarm.html"
            probe.write_text(
                "<html><head><style>@page{size:105mm 148mm;margin:0}"
                "body{font:1px sans-serif}</style></head><body>.</body></html>",
                encoding="utf-8")
            render.render_html_to_pdf(probe, probe.with_suffix(".pdf"))
            probe.unlink(missing_ok=True)
            probe.with_suffix(".pdf").unlink(missing_ok=True)
        except Exception as exc:
            self.log.write(f"Pre-warm skipped: {exc}", "dim")   # the cold path is the fallback

