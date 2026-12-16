"""Preview handling: the live budget, the detached type sample, and the raster caches.

The auto-preview's delay and character budget are a product decision, not an implementation
detail: they decide whether the pane feels live and whether the first sheet looks as full as
the printed one.  The type sample is now its own window (and live), and the rasters have a
decoded-image cache and a neighbour prefetch.
"""
from __future__ import annotations

import os
import queue
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pymupdf as fitz

from mdprint import pipeline, presets
from mdprint.gui import app as gui_app
from mdprint.gui import preview_ctl, widgets
from tests.test_gui import SAMPLE, GuiTestCase, fake_pdf

ROOT = Path(__file__).resolve().parent.parent


def radio_texts(widget) -> list[str]:
    """The labels of every radio button under `widget`, in creation order."""
    found: list[str] = []
    for child in widget.winfo_children():
        if isinstance(child, widgets.ttk.Radiobutton):
            found.append(str(child.cget("text")))
        found += radio_texts(child)
    return found


class _WorkerStub:
    """Just enough app for the worker bodies, which only touch the queue."""

    def __init__(self):
        self._queue = queue.Queue()
        self.sent: list[tuple] = []
        self._queue.put = self.sent.append       # capture instead of a real queue


class PreviewBudgetTest(unittest.TestCase):
    def test_the_auto_preview_delay_is_half_a_second(self):
        self.assertEqual(gui_app.DEFAULT_AUTO_DELAY_MS, 500)

    def test_the_auto_preview_typesets_a_fuller_sheet(self):
        self.assertEqual(gui_app.AUTO_PREVIEW_CHARS, 9000)
        self.assertGreater(gui_app.AUTO_PREVIEW_CHARS, 4200,
                           "a 4 200-character slice left the first sheet half empty")

    def test_the_auto_worker_shows_the_full_combined_print_sheet(self):
        """The main preview is the FULL print sheet of ALL inputs: a full preview build,
        cached by content + settings — not a truncated render of the first file."""
        from mdprint import preview_build

        stub = _WorkerStub()
        seen: dict = {}
        captured = presets.capture(presets.default_job())
        captured.inputs = ["a.md", "b.md"]

        def fake_full(job, **kwargs):
            seen["job"] = job
            seen.update(kwargs)
            return preview_build.FullPreview(Path("preview.pdf"), None, 3, 1, False, Path("."))

        with mock.patch.object(gui_app, "get_style", lambda *a, **k: object()), \
                mock.patch.object(preview_build, "render_full_preview", fake_full), \
                mock.patch.object(preview_ctl, "TEST_MODE", False):
            gui_app.MdprintGui._auto_preview_worker(stub, captured, "a.md", "")
        self.assertEqual(len(seen["job"].inputs), 2, "all inputs go into the preview")
        kind, payload = stub.sent[0]
        self.assertEqual(kind, "auto")
        self.assertEqual(payload[0], "preview.pdf")

    def test_the_sample_keeps_its_own_smaller_budget(self):
        """A 1:1 type sample is *one* page of type; 9 000 characters would not fit it."""
        stub = _WorkerStub()
        seen: dict = {}

        def fake_page(job, source, **kwargs):
            seen.update(kwargs)
            return Path("sample.pdf")

        with mock.patch.object(gui_app, "get_style", lambda *a, **k: object()), \
                mock.patch.object(pipeline, "render_first_page", fake_page):
            gui_app.MdprintGui._sample_worker(stub, presets.default_job(), "a.md", "")
        self.assertEqual(seen.get("char_limit"), gui_app.SAMPLE_CHARS)
        self.assertEqual(seen.get("pages"), 1)
        kind, payload = stub.sent[0]
        self.assertEqual(kind, "sample")
        self.assertEqual(payload[0], "sample.pdf")
        self.assertIsInstance(payload[1], float)      # the elapsed time travels with it


class PreviewSourceTest(GuiTestCase):
    def test_sheet_is_the_default_and_the_first_choice(self):
        app = self.make_app()
        self.assertEqual(app.preview.var_source.get(), "print")
        labels = radio_texts(app.preview)
        self.assertEqual(labels, ["Sheet", "Reading pages"],
                         "Sheet must lead, and the type sample is no longer a source")

    def test_a_missing_reading_copy_falls_back_to_the_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(fake_pdf(tmp, pages=2), None)
            app.preview.var_source.set("reader")
            app.preview._source_changed()
            self.assertEqual(app.preview.var_source.get(), "print")


class RasterCacheTest(GuiTestCase):
    def test_the_quantised_dpi_only_snaps_downwards(self):
        app = self.make_app()
        self.assertEqual(app.preview._quantise_dpi(121), 120)
        self.assertEqual(app.preview._quantise_dpi(12), 12)
        self.assertEqual(app.preview._quantise_dpi(5), 12)     # never zero
        self.assertLessEqual(app.preview._quantise_dpi(133), 133)

    def test_a_decoded_page_is_reused_and_the_cache_is_bounded(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            doc = fitz.open()
            page = doc.new_page(width=200, height=200)
            page.insert_text((20, 40), "x")
            png = tmp / "page.png"
            page.get_pixmap(dpi=40).save(png)
            doc.close()

            first = app.preview._image_for(png)
            self.assertIs(app.preview._image_for(png), first,
                          "the same raster must not be decoded twice")
            for index in range(app.preview.IMAGE_CACHE + 2):
                other = tmp / f"page{index}.png"
                other.write_bytes(png.read_bytes())
                app.preview._image_for(other)
            self.assertLessEqual(len(app.preview._images), app.preview.IMAGE_CACHE)

    def test_immediate_redraw_replaces_the_pending_resize(self):
        preview = self.make_app().preview
        preview._last_size = None
        preview._on_resize()
        pending = preview._resize_job
        self.assertIn(pending, preview.tk.call("after", "info"))
        preview._render_current()
        self.assertNotIn(pending, preview.tk.call("after", "info"))

    def test_the_neighbour_page_is_prefetched(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, MDPRINT_CACHE=tmp):
                app = self.make_app()
            pdf = fake_pdf(tmp, pages=3)
            app.preview.set_sources(pdf, None)
            app.preview.var_all_pages.set(True)
            app.preview._pages_scope_changed()
            app.preview.index = 0
            app.preview._prefetch_neighbour()
            dpi = app.preview._last_dpi
            keys = list(app.preview._images)
            self.assertTrue(any(key.endswith(f"|1|{dpi}") for key in keys),
                            f"paging forward should find the next page's photo ready: {keys}")
            self.assertFalse(list(app.scratch.glob(f"preview_{pdf.stem}_*.png")),
                             "rasters are kept in memory now, not as PNG files")

    def test_the_photo_cache_is_bounded_by_bytes_as_well_as_count(self):
        """A 300-dpi A4 page is ~35 MB as a Tk photo: six of them would be >200 MB."""
        import pymupdf as fitz

        app = self.make_app()
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "big.pdf"
            doc = fitz.open()
            page = doc.new_page(width=200, height=200)
            page.insert_text((20, 40), "x")
            doc.save(str(pdf))
            doc.close()
            app.preview.set_sources(pdf, None)
            doc = fitz.open(str(pdf))
            try:
                app.preview.IMAGE_CACHE_BYTES = 1          # every photo alone exceeds it
                app.preview._page_photo(doc, 0, 40)
                self.assertEqual(len(app.preview._images), 1,
                                 "the byte budget must still keep the page on screen")
                app.preview.IMAGE_CACHE_BYTES = 96 * 1024 * 1024
            finally:
                doc.close()

    def test_the_auto_worker_takes_page_one_from_the_reader_pdf(self):
        """The live pane must not pay a second render: the full preview already
        produced the logical reader PDF, so page 1 comes straight out of it."""
        import pymupdf as fitz

        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            folder = Path(tmp)
            sheet = folder / "printpreview.pdf"
            reader = folder / "printpreview_Leseseiten.pdf"
            doc = fitz.open()
            for number in range(1, 3):
                pg = doc.new_page(width=595.28, height=841.89)
                pg.insert_text((60, 90), f"logical {number}")
            doc.save(str(reader))
            doc.close()
            sheet.write_bytes(reader.read_bytes())          # only the path matters here
            calls: list[str] = []

            from mdprint import preview_build

            def fake_full(job, **kwargs):
                calls.append("full")
                return preview_build.FullPreview(sheet, reader, 2, 1, False, folder)

            def no_page_render(*args, **kwargs):
                calls.append("page")
                raise AssertionError("a second browser render must not run")

            app.job.inputs = [str(SAMPLE)]
            with mock.patch.object(preview_build, "render_full_preview", fake_full), \
                    mock.patch.object(pipeline, "render_first_page", no_page_render), \
                    mock.patch.object(preview_ctl, "TEST_MODE", False):
                app._auto_preview_worker(app.job, str(SAMPLE), "", live=True, spread=False)
            queued = []
            while not app._queue.empty():
                queued.append(app._queue.get_nowait())
            kinds = [item[0] for item in queued]
            self.assertIn("auto_sample", kinds, queued)
            self.assertEqual(calls, ["full"], "only the full preview may run")
            sample = next(payload for kind, payload, *_ in queued if kind == "auto_sample")
            shown = Path(sample[0])
            self.assertTrue(shown.is_file())
            derived = fitz.open(str(shown))
            try:
                self.assertEqual(derived.page_count, 1)
                self.assertIn("logical 1", derived[0].get_text())
            finally:
                derived.close()

    def test_the_pane_does_not_hold_the_pdf_open(self):
        """An open handle locks the file on Windows: rebuilds and deletes would fail."""
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            pdf = fake_pdf(tmp, pages=2)
            app.preview.set_sources(pdf, None)
            pdf.unlink()                     # WinError 32 if a handle were still held
            self.assertFalse(pdf.exists())
            app.preview._render_current()    # and a re-render degrades instead of raising
            self.assertIn("preview", app.preview.label_info.cget("text"))


class DetachedSampleTest(GuiTestCase):
    def setUp(self):
        super().setUp()
        # TEST_MODE short-circuits `_request_sample` so a widget test never starts a
        # browser; these tests stand in a fake PDF for the renderer and opt back in.
        patcher = mock.patch.object(preview_ctl, "TEST_MODE", False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _drain(self, app, seconds: float = 4.0) -> None:
        """Pump the app until the sample worker has delivered its result."""
        deadline = time.time() + seconds
        while time.time() < deadline:
            app.update()
            app._pump()
            if not app._sample_running:
                return
            time.sleep(0.02)
        self.fail("the sample worker never delivered")

    def _open(self, app, tmp, pages: int = 1):
        """Open the sample window with a real (fake) PDF standing in for the render.

        The patch stays active for the whole test: several tests ask for another render, and
        without it that would start a real browser run.
        """
        app.job.inputs = [str(SAMPLE)]
        pdf = fake_pdf(tmp, pages=pages)
        patcher = mock.patch.object(pipeline, "render_first_page", return_value=pdf)
        render = patcher.start()
        self.addCleanup(patcher.stop)
        mode = mock.patch("mdprint.gui.preview_ctl.TEST_MODE", False)
        mode.start()
        self.addCleanup(mode.stop)
        app.action_show_sample()
        self._drain(app)
        window = app.sample_window()
        self.addCleanup(lambda: window.destroy() if window is not None
                        and window.winfo_exists() else None)
        return window, render

    def test_the_window_is_its_own_preview_with_no_source_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            window, _render = self._open(app, tmp)
        self.assertIsNotNone(window)
        self.assertTrue(window.preview.sample_mode)
        self.assertEqual(radio_texts(window.preview), [],
                         "a type sample has exactly one source")
        self.assertFalse(hasattr(window.preview, "var_pdf_guides"))
        self.assertEqual(window.preview.var_zoom.get(), "100 %")
        self.assertEqual(window.preview.page_count, 1, "the rendered sample is displayed")

    def test_repeated_calls_reuse_the_same_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            first, render = self._open(app, tmp)
            app.action_show_sample()
            self._drain(app)
            self.assertIs(app.sample_window(), first, "a second call must raise, not rebuild")
            self.assertGreater(render.call_count, 1, "and it re-renders on request")

    def test_it_re_renders_live_when_the_look_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            _window, render = self._open(app, tmp)
            settled = render.call_count
            app.job.content.body_size_pt = float(app.job.content.body_size_pt) + 1.0
            app._maybe_sample_refresh(None)
            self._drain(app)
            self.assertGreater(render.call_count, settled,
                               "a look change must reach the live sample")

    def test_live_can_be_switched_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            window, render = self._open(app, tmp)
            window.var_live.set(False)
            settled = render.call_count
            app.job.content.body_size_pt = float(app.job.content.body_size_pt) + 1.0
            app._maybe_sample_refresh(None)
            self._drain(app)
            self.assertEqual(render.call_count, settled, "“live” off means no re-render")

    def test_closing_the_window_forgets_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            window, _render = self._open(app, tmp)
            app._close_sample_window()
            self.assertIsNone(app.sample_window())
            self.assertIsNone(app._sample_fp)
            app._maybe_sample_refresh(None)          # must be harmless with no window

    def test_the_shortcut_and_the_button_both_open_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            self.assertIn("<Control-Shift-Key-T>", app.bind_all(),
                          "Ctrl+Shift+T must be bound to the type sample")
            app.job.inputs = [str(SAMPLE)]
            pdf = fake_pdf(tmp, pages=1)
            button = self._button(app, "Type sample…")
            self.assertIsNotNone(button, "the action bar needs a Type sample… button")
            with mock.patch.object(pipeline, "render_first_page", return_value=pdf):
                self.assertIsNone(app.sample_window())
                button.invoke()
                self._drain(app)
            self.assertIsNotNone(app.sample_window(), "the button must open the window")

    @staticmethod
    def _button(widget, label: str):
        for child in widget.winfo_children():
            if isinstance(child, widgets.ttk.Button) and str(child.cget("text")) == label:
                return child
            found = DetachedSampleTest._button(child, label)
            if found is not None:
                return found
        return None


if __name__ == "__main__":
    unittest.main()
