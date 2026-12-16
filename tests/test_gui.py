"""GUI tests (Tkinter): option surface, debounce, sheet map, threaded build.

The window is created hidden (`withdraw`) and realised with `update()` instead of
`mainloop()`, so the whole GUI code path runs in the test process.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from mdprint import fields as F
from mdprint import geometry, overlay, presets, render
from mdprint.gui import app as gui_app
from mdprint.gui import presets_ui
from mdprint.gui.app import MdprintGui
from tests.speed import needs_idle

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIXTURES / "sample.md"

#: The start-path budget in seconds, and the reference time of each probe it is scaled with.
#: The 1.5 s was set on a box where the CPU loop below took 0.043 s and the window probe
#: 0.140 s (the probe runs before any window of the run exists, so it pays the process's
#: first `tk.Tk()`; that is the state it is measured in every time); both are timed again
#: on every run, and the slower ratio scales the budget.
STARTUP_BUDGET_S = 1.5
CALIBRATION_REFERENCE_S = 0.043
WINDOW_REFERENCE_S = 0.140


def _cpu_probe() -> float:
    """The CPU half of the start path, as a fixed arithmetic loop (the table, the plan)."""
    started = time.perf_counter()
    total = 0
    for i in range(200_000):
        total += i * i
    elapsed = time.perf_counter() - started
    if total == 0:                      # keep the loop from being optimised away
        raise AssertionError("calibration loop did not run")
    return elapsed


def _window_probe() -> float:
    """The window half: a dozen ttk rows in a fresh root, built and flushed through idle.

    This is a probe of the *machine*, not of the app: it builds nothing from `mdprint.gui`,
    so a regression in `_build_layout` cannot inflate the budget that is meant to catch it.
    It is also the right shape, because widget construction is where the start path really
    spends its time — measured: `_build_layout` 0.40 s and the Tk root, window realisation
    and first plan 0.67 s, against 4 ms for the style catalogue and 17 ms for every preset.
    A CPU loop does not see that half: on a box at 82 % CPU the window build doubled while
    the loop still read 1.00.
    """
    import tkinter as tk
    from tkinter import ttk

    started = time.perf_counter()
    root = tk.Tk()
    try:
        root.withdraw()
        frame = ttk.Frame(root)
        frame.pack(fill="both", expand=True)
        for row in range(12):
            line = ttk.Frame(frame)
            line.pack(fill="x")
            ttk.Label(line, text=f"row {row}", width=14).pack(side="left")
            ttk.Entry(line).pack(side="left", fill="x", expand=True)
            ttk.Button(line, text="ok").pack(side="left")
        root.update_idletasks()
        root.update()
    finally:
        root.destroy()
    return time.perf_counter() - started


def _fastest(probe, runs: int = 4) -> float:
    """The fastest of `runs` calls, dropping the first one.

    The first `tk.Tk()` of a process loads Tk's font machinery; that cost is the same on
    every machine and is not a machine-speed signal, so it is paid and then left out.
    """
    times = [probe() for _ in range(runs)]
    return min(times[1:])


def _probes() -> tuple[float, float, float]:
    """(factor, cpu seconds, window seconds) for the box as it is right now."""
    cpu = _fastest(_cpu_probe)
    window = _fastest(_window_probe, runs=3)
    factor = max(1.0, cpu / CALIBRATION_REFERENCE_S, window / WINDOW_REFERENCE_S)
    return factor, cpu, window


def _machine_factor() -> float:
    """How much slower is this machine (or this moment) than the one the budget assumes?

    Two probes, because the start path is two kinds of work: the CPU loop covers the field
    table, geometry and the plan; the window probe builds ttk rows and flushes idle, which
    is `_build_layout` in miniature.  Whichever ratio is worse is the factor — a box whose
    CPU or whose window manager is the bottleneck may not fail this test for being slow.
    """
    return _probes()[0]



def fake_pdf(directory: Path | str, pages: int = 3, width: float = 595,
             height: float = 842) -> Path:
    """A tiny multi-page PDF built directly with PyMuPDF (no browser, instant)."""
    import pymupdf as fitz
    path = Path(directory) / f"fake-{pages}.pdf"
    doc = fitz.open()
    for number in range(pages):
        page = doc.new_page(width=width, height=height)
        page.insert_text((72, 72), f"Seite {number + 1}")
    doc.save(path)
    doc.close()
    return path


def have_display() -> bool:
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except Exception:
        return False


def have_renderer() -> bool:
    return render.find_browser() is not None


class GuiTestCase(unittest.TestCase):
    """Shared setup: hidden window, widgets realised, always destroyed.

    A hung test is named and stopped by the suite-level watchdog in `tests/__init__.py`
    (`MDPRINT_TEST_TIMEOUT`), which also dumps every thread's stack — a stall here is almost
    always a blocked Tk or browser call, and that dump is the only way to see where.
    """

    @classmethod
    def setUpClass(cls):
        if not have_display():
            raise unittest.SkipTest("no display for Tk")

    def setUp(self):
        # never write to the real user preset/lock files during tests
        self._preset_dir = tempfile.TemporaryDirectory()
        self._old_presets = os.environ.get("MDPRINT_PRESETS")
        self._old_locks = os.environ.get("MDPRINT_LOCKS")
        os.environ["MDPRINT_PRESETS"] = str(Path(self._preset_dir.name) / "presets.json")
        os.environ["MDPRINT_LOCKS"] = str(Path(self._preset_dir.name) / "locks.json")
        self.addCleanup(self._restore_presets)

    def _restore_presets(self):
        for key, old in (("MDPRINT_PRESETS", self._old_presets),
                         ("MDPRINT_LOCKS", self._old_locks)):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        self._preset_dir.cleanup()

    def make_app(self, *args, auto: bool | None = None, **kw) -> MdprintGui:
        app = MdprintGui(*args, **kw)
        # auto-update is ON by default in the product, but a full GUI run must not
        # pay for a real browser render in every test that happens to feed inputs —
        # tests that exercise the auto preview opt back in with auto=True
        if auto is None:
            app.var_auto.set(False)
        app.withdraw()
        app.update()                 # realise widgets without entering mainloop
        app.update_idletasks()

        def cleanup():
            try:
                if app.winfo_exists():
                    app.destroy()
            except Exception:            # the test may have destroyed it already
                pass

        self.addCleanup(cleanup)
        return app


class TestGuiBasics(GuiTestCase):
    @needs_idle()
    def test_startup_and_first_plan_are_fast(self):
        """Best of three against a budget that scales with the machine.

        The budget is 1.5 s — but wall-clock seconds mean different things on different
        machines and under different load, and this test failed by 2 ms in one full-suite run
        while measuring 1.13 s on its own.  `_machine_factor()` times the *work the budget
        covers*: the CPU loop for the table, the geometry and the plan, and a miniature
        window build for the ttk half.  A CPU-only factor read 1.00 on a box where the
        window build doubled, which is how a busy machine failed a fast app.  The *ratio* is
        the assertion; the seconds are just its unit.

        The probes run first, before any window of this test exists, so they time the box
        and not the test's own work.
        """
        factor, cpu_s, window_s = _probes()
        times, app = [], None
        for _ in range(3):
            started = time.perf_counter()
            app = self.make_app()
            app.refresh_plan()
            times.append(time.perf_counter() - started)
        best = min(times)
        budget = STARTUP_BUDGET_S * factor
        self.assertLess(best, budget,
                        f"GUI start took {best:.2f}s (all runs: "
                        f"{', '.join(f'{t:.2f}' for t in times)}; budget {budget:.2f}s "
                        f"= {STARTUP_BUDGET_S}s x machine factor {factor:.2f} — "
                        f"cpu probe {cpu_s * 1000:.0f} ms vs {CALIBRATION_REFERENCE_S * 1000:.0f} ms, "
                        f"window probe {window_s * 1000:.0f} ms vs {WINDOW_REFERENCE_S * 1000:.0f} ms)")
        self.assertIsNotNone(app.plan)
        self.assertIn("Logical page", app.text_info.get("1.0", "end"))

    def test_form_covers_every_field(self):
        app = self.make_app()
        missing = [f.key for f in F.FIELDS
                   if f.key not in app.forms[f.tab].widgets]
        self.assertEqual(missing, [])

    def test_a_form_is_built_when_it_is_looked_up(self):
        """A section in a tab nobody opened must answer a lookup — and build it once.

        The look sidebar builds a tab's rows when that tab is first opened.  The forms used
        to be a plain dict, so a late-bound caller — a style picked from the tree, a font,
        a preset, a test — got a `KeyError` for a tab that had not been opened.  The
        mapping builds the owning tab on lookup; a second lookup returns the same form.
        """
        app = self.make_app()
        self.assertIn("Layout", app.forms, "in means a lookup would work, built or not")
        self.assertNotIn("Not a section", app.forms)
        self.assertFalse(app.forms.is_built("Layout"), "the Page tab starts unbuilt")
        self.assertIn("Page", app.pending_tabs)
        started = time.perf_counter()
        form = app.forms["Layout"]
        built = time.perf_counter() - started
        # a real form: its rows, its controls, and the field the callers reach for
        self.assertIn("content.columns", form.vars)
        self.assertIn("content.columns", form.labels)
        self.assertTrue(form.scales, "the Layout rows have sliders")
        self.assertTrue(app.forms.is_built("Layout"))
        self.assertNotIn("Page", app.pending_tabs, "the lookup built the tab it owns")
        self.assertIs(app.forms["Layout"], form, "a second lookup must not build again")
        self.assertEqual([key for key in app.forms if key == "Layout"],
                         ["Layout"], "the form appears once")
        form.vars["content.columns"].set("3")
        form.read()
        self.assertEqual(app.job.content.columns, 3, "the form writes the current job")
        self.assertLess(built, 3.0, f"building the Layout tab took {built:.2f}s")
        # the tab's own idle work (the slider fit) must settle — and this is the shape of
        # the idle loop docs/TK-IDLE-LOOP.md was written about, so time it
        started = time.perf_counter()
        app.update_idletasks()
        idle = time.perf_counter() - started
        self.assertLess(idle, 1.0, f"update_idletasks() took {idle:.2f}s after a lookup")

    def test_style_tree_is_grouped_and_selectable(self):
        app = self.make_app()
        # a previous test may have saved a sidebar filter into the shared scratch
        # gui.json — this test asserts on the full, unfiltered tree
        app.var_filter.set("")
        app._load_styles("")
        app.update()
        families = app.tree_styles.get_children("")
        self.assertGreaterEqual(len(families), 4)
        total = sum(len(app.tree_styles.get_children(f)) for f in families)
        self.assertEqual(total, len(app.style_list))
        # select a different style and check it lands in the job + forms
        target = next(s for s in app.style_list if s.id != app.job.css.style_id)
        # a style row's item id *is* the style id (the tree shows names, not ids)
        ids = [item for family in families
               for item in app.tree_styles.get_children(family)]
        self.assertIn(target.id, ids)
        app.tree_styles.selection_set(target.id)
        app.update()
        app.on_style_select()
        self.assertEqual(app.job.css.style_id, target.id)
        self.assertEqual(app.forms["Style"].vars["css.style_id"].get(), target.id)

    def test_style_filter(self):
        app = self.make_app()
        app.var_filter.set("Editorial")
        app._load_styles("Editorial")
        shown = sum(len(app.tree_styles.get_children(f))
                    for f in app.tree_styles.get_children(""))
        self.assertGreater(shown, 0)
        self.assertLess(shown, len(app.style_list))

    def test_default_output_is_a4_single_page(self):
        app = self.make_app()
        self.assertEqual(app.job.mode, "pages")
        self.assertEqual(app.var_mode.get(), "pages")
        self.assertEqual(app.job.sheet.paper, "A4")
        self.assertEqual(app.job.sheet.pages_per_sheet, 1)
        self.assertFalse(app.job.sheet.duplex)
        info = app.text_info.get("1.0", "end")
        self.assertIn("A4", info)
        self.assertIn("210.0", info)

    def test_preview_pane_is_square_and_bigger_than_the_map(self):
        app = self.make_app()
        app.update()
        prev = app.preview.canvas
        self.assertGreaterEqual(prev.winfo_reqheight(), 400, "preview pane too small")
        self.assertGreaterEqual(prev.winfo_reqwidth(), 400)
        # structural layout check: the live 1:1 sidebar is its OWN leftmost pane; the imposed
        # print-sheet preview is second; the CSS sidebar (tabs) and the output sidebar follow.
        prevbox = app.preview.master                # Print sheet preview LabelFrame
        mapbox = app.map.master                     # Imposition plan LabelFrame
        centre_col = prevbox.master                 # vertical: preview + geometry
        centre = centre_col.master                  # the centre column frame
        main_split = centre.master                  # horizontal: live | centre | css | output
        self.assertIn("aned", main_split.winfo_class(), main_split)  # .Panedwindow
        panes = list(main_split.panes())
        self.assertEqual(len(panes), 4, "live sidebar + preview + two sidebars")
        self.assertEqual(panes.index(str(centre)), 1, "preview sits right of live type")
        self.assertEqual(str(panes[0]), str(app.live_pane),
                         "the live 1:1 type is the leftmost sidebar")
        self.assertIs(mapbox.master.master, app.main_split,
                      "the output sidebar is a pane of the main row")
        self.assertIs(app.live_pane.master, app.main_split,
                      "the live pane is a pane of the main row, not inside output")
        # ... the CSS and output sidebars to its right, and the map inside the
        # output sidebar (not a sibling of the preview)
        rest = panes[2:]
        self.assertEqual(len(rest), 2, "two sidebars to the right of the preview")
        self.assertEqual(str(mapbox.master), rest[1],
                         "the imposition plan lives at the top of the output sidebar")
        # and the left column holds the presets/styles, not the preview
        self.assertGreater(main_split.winfo_reqwidth(),
                           app.list_presets.winfo_reqwidth())

    def test_edit_updates_job_and_plan(self):
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("4")
        app.forms["Sheet"].vars["sheet.paper"].set("A5")
        app.refresh_plan()
        self.assertEqual(app.job.content.columns, 4)
        self.assertEqual(app.job.sheet.paper, "A5")
        self.assertIn("A5", app.text_info.get("1.0", "end"))

    def test_sheet_map_draws_cells_and_guides(self):
        app = self.make_app()
        app.var_mode.set("booklet")
        app.on_mode_change()
        app.refresh_plan()
        self.assertGreater(len(app.map.find_all()), 20)
        app.var_mode.set("zine")
        app.on_mode_change()
        app.refresh_plan()
        self.assertGreater(len(app.map.find_all()), 10)

    def test_single_plan_per_burst(self):
        """A burst of edits must trigger exactly one recompute (debounce).

        The debounce is part of the product, and `const.TEST_MODE` switches it off for widget
        tests (see its docstring), so this test switches it back on for its own window: the
        thing under test is the debounce, not a widget.
        """
        with mock.patch("mdprint.gui.plan_ctl.TEST_MODE", False):
            app = self.make_app()
            calls = []
            original = app.refresh_plan

            def counting():
                calls.append(1)
                original()

            app.refresh_plan = counting
            for value in ("1", "2", "3", "4", "5"):
                app.forms["Layout"].vars["content.columns"].set(value)
                app.update_idletasks()
            self.assertEqual(len(calls), 0, "debounce fired during the burst")
            deadline = time.time() + 2.0
            while not calls and time.time() < deadline:
                app.update()
                time.sleep(0.02)
            app.update()
            self.assertEqual(len(calls), 1, f"expected one debounced plan, got {len(calls)}")
            self.assertEqual(app.job.content.columns, 5)

    def test_one_edit_latency(self):
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("3")
        app.refresh_plan()          # warm caches
        started = time.perf_counter()
        app.forms["Layout"].vars["content.columns"].set("2")
        app.refresh_plan()
        elapsed = (time.perf_counter() - started) * 1000
        self.assertLess(elapsed, 60, f"edit → plan took {elapsed:.1f} ms")

    def test_partial_and_preset_apply(self):
        app = self.make_app()
        app.preset_apply("zine-a4")
        self.assertEqual(app.job.mode, "zine")
        self.assertEqual(app.var_mode.get(), "zine")
        app.preset_apply("nup-4-handout")
        self.assertEqual(app.job.mode, "nup")
        self.assertFalse(app.job.sheet.duplex)

    def test_imposition_keeps_format(self):
        """Imposition leaves the current columns and page decorations intact."""
        app = self.make_app()
        store = presets.get_preset("a7-booklet-a4")
        app.preset_apply("a7-booklet-a4")
        for key in ("mode",):
            self.assertEqual(getattr(app.job, key), getattr(store, key))
        self.assertEqual(app.job.sheet.paper, store.sheet.paper)
        self.assertEqual(app.job.sheet.orientation, store.sheet.orientation)
        self.assertEqual(app.job.sheet.page_numbers, store.sheet.page_numbers)
        # an output/print set-up preset never carries the look: the 4-column default stays
        self.assertEqual(store.content.columns, 0)
        self.assertEqual(app.job.content.columns, 4)
        # the form shows the loaded values, so they can be edited further
        self.assertEqual(app.forms["Sheet"].vars["sheet.paper"].get(),
                         store.sheet.paper)
        self.assertEqual(app.forms["Layout"].vars["content.columns"].get(),
                         "4")

    def test_preset_manager_crud(self):
        """Save as, update, rename and delete through the GUI handlers."""
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("3")
        app.forms["Sheet"].vars["sheet.paper"].set("A5")
        app.refresh_plan()
        with mock.patch.object(presets_ui.simpledialog, "askstring", return_value="mein-preset"):
            app.preset_save_as()
        self.assertIn("mein-preset", app.preset_names)
        self.assertIn("mein-preset", presets.user_presets())
        self.assertEqual(presets.get_preset("mein-preset").content.columns, 0)
        self.assertEqual(presets.get_preset("mein-preset").sheet.paper, "A5")

        # change values, then write them back into the same preset
        app.forms["Layout"].vars["content.columns"].set("1")
        app.forms["Sheet"].vars["sheet.paper"].set("A6")
        app.refresh_plan()
        app.preset_update("mein-preset")
        updated = presets.get_preset("mein-preset")
        self.assertEqual(updated.content.columns, 0)
        self.assertEqual(updated.sheet.paper, "A6")
        self.assertIn("Preset saved", app.var_status.get())

        with mock.patch.object(presets_ui.simpledialog, "askstring", return_value="umbenannt"):
            app.preset_rename()
        self.assertIn("umbenannt", app.preset_names)
        self.assertNotIn("mein-preset", presets.user_presets())

        with mock.patch.object(gui_app.messagebox, "askyesno", return_value=True):
            app.preset_delete()
        self.assertNotIn("umbenannt", presets.user_presets())

    def test_preset_update_on_builtin_shadows_it(self):
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("4")
        app.refresh_plan()
        with mock.patch.object(gui_app.messagebox, "askyesno", return_value=True):
            app.preset_update("zine-a4")
        self.assertTrue(presets.is_builtin("zine-a4"))
        self.assertIn("zine-a4", presets.user_presets())
        self.assertEqual(presets.get_preset("zine-a4").content.columns, 0)

    def test_preset_update_on_builtin_can_be_cancelled(self):
        app = self.make_app()
        with mock.patch.object(gui_app.messagebox, "askyesno", return_value=False):
            app.preset_update("zine-a4")
        self.assertNotIn("zine-a4", presets.user_presets())

    def test_preset_import_export(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as tmp:
            app._on_preset_select("format")
            share = Path(tmp) / "presets.json"
            app.forms["Layout"].vars["content.columns"].set("2")
            app.refresh_plan()
            with mock.patch.object(presets_ui.simpledialog, "askstring", return_value="teilbar"):
                app.preset_save_as()
            with mock.patch.object(gui_app.filedialog, "asksaveasfilename",
                                   return_value=str(share)):
                app.preset_export()
            self.assertTrue(share.is_file())
            presets.delete_preset("teilbar")
            self.assertNotIn("teilbar", presets.user_presets())
            with mock.patch.object(gui_app.filedialog, "askopenfilename",
                                   return_value=str(share)):
                app.preset_import()
            self.assertEqual(presets.get_preset("teilbar").content.columns, 2)

    def test_mode_change_loads_matching_preset(self):
        app = self.make_app()
        app.var_mode.set("booklet")
        app.on_mode_change()
        self.assertEqual(app.job.sheet.paper, "A4")
        self.assertEqual(app.job.sheet.pages_per_sheet, 16)
        self.assertEqual(app.var_mode.get(), "booklet")
        app.var_mode.set("pages")
        app.on_mode_change()
        self.assertEqual(app.job.sheet.paper, "A4")
        self.assertEqual(app.job.sheet.pages_per_sheet, 1)
        self.assertFalse(app.job.sheet.duplex)

    # ------------------------------------------------------------------ auto preview
    def test_auto_preview_on_by_default(self):
        # the product ships with auto-update on; post-launch the fixed delay keeps
        # the scheduling assertion cheap, while make_app() (without auto=True) is
        # the off-by-default harness used by every other GUI test
        app = self.make_app(inputs=[str(SAMPLE)], auto=True)
        self.assertTrue(app.var_auto.get(), "auto-update is the default")
        app._auto_fingerprint = None
        app.var_auto_delay.set(5000)             # long delay: assert scheduling only
        app.refresh_plan()
        self.assertIsNotNone(app._auto_timer, "the first plan schedules a preview")
        app._cancel_auto_timer()

    def test_auto_preview_schedules_on_change_only(self):
        app = self.make_app(inputs=[str(SAMPLE)])
        app.var_auto.set(True)
        app.var_auto_delay.set(5000)          # long delay: assert scheduling, not a render
        app._auto_fingerprint = None
        app.refresh_plan()                     # first pass schedules a render
        self.assertIsNotNone(app._auto_timer)
        app._cancel_auto_timer()
        # unchanged values must not schedule another render
        app._auto_fingerprint = app._fingerprint(
            app.job, geometry.resolve(app.job, app.style))
        app.refresh_plan()
        self.assertIsNone(app._auto_timer)
        # a real change does (the default job already carries 2 columns)
        app.forms["Layout"].vars["content.columns"].set("3")
        app.refresh_plan()
        self.assertIsNotNone(app._auto_timer)
        app._cancel_auto_timer()

    def test_auto_preview_needs_an_input_file(self):
        app = self.make_app()
        app.var_auto.set(True)
        app.refresh_plan()
        self.assertIsNone(app._auto_timer)

    def test_turning_auto_preview_off_cancels_pending(self):
        app = self.make_app(inputs=[str(SAMPLE)])
        app.var_auto.set(True)
        app.var_auto_delay.set(5000)
        app._auto_fingerprint = None
        app.refresh_plan()
        self.assertIsNotNone(app._auto_timer)
        app.var_auto.set(False)
        app._auto_toggled()
        self.assertIsNone(app._auto_timer)

    # ------------------------------------------------------------------ locks
    def test_lock_store_is_loaded_and_shown(self):
        presets.save_locks({"content.columns"})
        app = self.make_app()
        self.assertEqual(app.locks, {"content.columns"})
        self.assertIn("content.columns", app.var_locks.get())
        self.assertTrue(app.forms["Layout"].lock_vars["content.columns"].get())
        self.assertEqual(app.forms["Layout"].locks, {"content.columns"})

    def test_locked_value_survives_a_preset_load(self):
        """The whole point of a lock: a preset may not overwrite it."""
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("5")
        app.forms["Sheet"].vars["sheet.paper"].set("A5")
        app.refresh_plan()
        app.set_lock("content.columns")
        app.preset_apply("a7-booklet-a4")
        app.preset_apply("a4-3column")
        # preset won for everything else …
        self.assertEqual(app.job.mode, "booklet")
        self.assertEqual(app.job.sheet.paper, "A4")
        self.assertEqual(app.job.sheet.pages_per_sheet, 16)
        # … but not for the pinned field
        self.assertEqual(app.job.content.columns, 5)
        self.assertEqual(app.forms["Layout"].vars["content.columns"].get(), "5")
        self.assertIn("kept pinned", app.log.text.get("1.0", "end"))

    def test_unlocking_lets_the_preset_through_again(self):
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("5")
        app.refresh_plan()
        app.set_lock("content.columns")
        app.unlock_all()
        self.assertEqual(app.locks, set())
        # a print set-up preset never carries the look, so prove the pin's release
        # with a look preset (the only kind that would overwrite the columns)
        app.preset_apply("a4-3column")
        self.assertEqual(app.job.content.columns,
                         presets.get_preset("a4-3column").content.columns)

    def test_locks_are_persisted_and_survive_a_restart(self):
        app = self.make_app()
        app.set_lock("sheet.paper")
        self.assertTrue(app.forms["Sheet"].lock_vars["sheet.paper"].get())
        app.destroy()
        app2 = self.make_app()
        self.assertIn("sheet.paper", app2.locks)
        self.assertEqual(presets.load_locks(), {"sheet.paper"})

    def test_locked_value_survives_a_mode_change(self):
        app = self.make_app()
        app.forms["Layout"].vars["content.columns"].set("4")
        app.refresh_plan()
        app.set_lock("content.columns")
        app.var_mode.set("booklet")
        app.on_mode_change()
        self.assertEqual(app.job.mode, "booklet")
        self.assertEqual(app.job.content.columns, 4)

    def test_lock_can_be_released_from_the_checkbox(self):
        app = self.make_app()
        form = app.forms["Layout"]
        form.lock_vars["content.columns"].set(True)
        form._toggle_lock("content.columns")      # checkbox handler
        self.assertIn("content.columns", app.locks)
        form.lock_vars["content.columns"].set(False)
        form._toggle_lock("content.columns")
        self.assertNotIn("content.columns", app.locks)

    # ------------------------------------------------------------------ helpers
    def _settle(self, app, seconds: float = 0.7) -> None:
        """Pump Tk until pending `after` work (resize debounce, queue) has run."""
        deadline = time.time() + seconds
        while time.time() < deadline:
            app.update()
            time.sleep(0.05)

    def _map(self, app, seconds: float = 0.5) -> None:
        """Realise the window so widgets get real sizes and Configure events."""
        app.deiconify()
        self._settle(app, seconds)

    # ------------------------------------------------------------------ swatch
    def _wait_swatch(self, app, timeout: float = 120.0) -> None:
        """Pump Tk until the swatch pane has a path (or the deadline passes)."""
        deadline = time.time() + timeout
        while app.swatch._path is None and time.time() < deadline:
            app.update()
            time.sleep(0.05)
        app.update()

    def test_swatch_pane_exists_and_follows_the_style(self):
        app = self.make_app()
        self.assertTrue(hasattr(app, "swatch"))
        self.assertIn("Style sample", app.swatch.label.cget("text"))
        # force: the cache may already hold this sample (the cache outlives a test run),
        # and this test is about the worker being started for a sample that must render
        app._refresh_swatch("09-swiss-minimal", force=True)
        self.assertIsNotNone(app._swatch_thread, "no swatch worker started")
        self._wait_swatch(app)
        self.assertIsNotNone(app.swatch._path,
                             f"no swatch after render; log: {app.log.text.get('1.0', 'end')}")
        self.assertTrue(Path(app.swatch._path).is_file())
        self.assertIn("09-swiss-minimal", app.swatch._note)

    def test_no_style_sample_renders_by_itself(self):
        """A style sample costs a browser run: nothing may queue one automatically."""
        app = self.make_app()
        self.assertFalse(app.var_swatch_auto.get(), "automatic samples must default off")
        self.assertFalse(app.var_swatch_prewarm.get(), "pre-warm must default off")
        app.update()
        # the idle pre-warm timer may be armed (that is a tracked, cancellable
        # timer now), but the warm-browser *thread* must never start by itself
        self.assertIsNone(app._swatch_thread, "a style sample render started by itself")
        self.assertEqual(app._swatch_pending, [], "a style sample render was queued")
        asked: list[str] = []
        with mock.patch.object(type(app), "_refresh_swatch",
                               lambda self, sid, force=False: asked.append(sid)):
            app.refresh_plan()
            app.preset_apply("a7-booklet-a4")
            # a style other than the current one, so apply_style really runs
            app.apply_style("12-tabular-report", from_tree=True)
        self.assertEqual(asked, [], "a style sample render was requested by itself")
        self.assertIsNone(app._swatch_thread, "a style sample render started by itself")
        self.assertEqual(app._swatch_pending, [], "a style sample render was queued")

    def test_style_sample_renders_when_automatic_is_ticked(self):
        app = self.make_app()
        app.var_swatch_auto.set(True)
        asked: list[str] = []
        with mock.patch.object(type(app), "_refresh_swatch",
                               lambda self, sid, force=False: asked.append(sid)):
            app.apply_style("12-tabular-report", from_tree=True)
        self.assertEqual(asked, ["12-tabular-report"],
                         "„automatisch“ must render the selected sample again")

    def test_prewarm_stays_off_until_ticked(self):
        app = self.make_app()
        app.var_swatch_prewarm.set(False)
        app._maybe_prewarm()                       # the menu item / checkbox handler
        self.assertEqual(app._swatch_pending, [], "pre-warm must not queue while unticked")

    # ------------------------------------------------------------------ page count
    def test_counted_page_count_survives_the_form(self):
        """The count must not be clobbered by the form field that carries it.

        `sheet.pages_per_sheet_preview` writes the session count back on every `_collect()`,
        so a counted value has to reach the widget as well — otherwise the next plan
        silently restores the field's old default.
        """
        app = self.make_app()
        app.add_input(str(SAMPLE))
        app._pages_counted(7, "gezaehlt", app._pages_fingerprint())
        app.refresh_plan()
        self.assertNotIn("_preview_pages", vars(app.job))
        self.assertEqual(app.session.preview_pages, 7)
        self.assertIn("Plan with 7 pages (counted)", app.text_info.get("1.0", "end"))
        self.assertEqual(app.session.pages_source, "counted")

    def test_a_manual_page_count_is_not_overwritten(self):
        app = self.make_app()
        app.add_input(str(SAMPLE))
        app._pages_counted(7, "gezaehlt", app._pages_fingerprint())
        app.refresh_plan()
        app.forms["Sheet"].vars["sheet.pages_per_sheet_preview"].set("21")
        app.refresh_plan()
        app._count_pages_now()                        # the automatic path again
        self.assertFalse(app._counting, "a manual value must stop the auto count")
        app.refresh_plan()
        self.assertEqual(app.session.preview_pages, 21,
                         "a hand-typed page count must win")
        self.assertEqual(app.session.pages_source, "typed by hand")
        self.assertIn("Plan with 21 pages (typed by hand)", app.text_info.get("1.0", "end"))

    def test_the_count_is_only_started_once_per_settings(self):
        app = self.make_app()
        app.add_input(str(SAMPLE))
        with mock.patch.object(type(app), "_count_pages_worker",
                               new_callable=mock.MagicMock) as worker:
            app._count_pages_now()
            self.assertEqual(worker.call_count, 1)
            app._count_pages_now()                    # same fingerprint: no second count
            self.assertEqual(worker.call_count, 1)

    def test_swatch_render_is_cached_and_reused(self):
        app = self.make_app()
        app._refresh_swatch("09-swiss-minimal")
        self._wait_swatch(app)
        first = Path(app.swatch._path)
        mtime = first.stat().st_mtime
        app._refresh_swatch("09-swiss-minimal")     # second call: cache hit
        self.assertIsNone(app._swatch_thread)
        self.assertEqual(Path(app.swatch._path), first)
        self.assertEqual(first.stat().st_mtime, mtime)

    def test_swatch_shows_what_the_current_settings_produce(self):
        """The swatch must follow paper/columns, not a fixed sample size."""
        app = self.make_app()
        app._refresh_swatch("09-swiss-minimal")
        self._wait_swatch(app)
        a4 = Path(app.swatch._path)
        app.forms["Sheet"].vars["sheet.paper"].set("A5")
        app.forms["Layout"].vars["content.columns"].set("2")
        app.refresh_plan()
        app._refresh_swatch("09-swiss-minimal")
        self._wait_swatch(app)
        self.assertNotEqual(Path(app.swatch._path), a4,
                            "a different page setup must not reuse the A4 swatch")
        self.assertIn("A5", app.swatch._note)

    # ------------------------------------------------------------------ preview zoom
    def test_preview_starts_fitted(self):
        app = self.make_app()
        self.assertIsNone(app.preview.zoom_factor())
        self.assertEqual(app.preview.var_zoom.get(), "Fit")
        self.assertFalse(app.preview.scrollable())

    def test_zoom_steps_and_limits(self):
        app = self.make_app()
        app.preview.set_zoom("100 %")
        self.assertEqual(app.preview.zoom_factor(), 1.0)
        app.preview.zoom_in()
        self.assertEqual(app.preview.zoom_factor(), 1.25)
        app.preview.zoom_out()
        app.preview.zoom_out()
        self.assertEqual(app.preview.zoom_factor(), 0.75)
        for _ in range(12):
            app.preview.zoom_in()
        self.assertEqual(app.preview.var_zoom.get(), app.preview.ZOOM_CHOICES[-1])
        for _ in range(12):
            app.preview.zoom_out()
        self.assertEqual(app.preview.var_zoom.get(), app.preview.ZOOM_CHOICES[0])
        self.assertIsNone(app.preview.zoom_factor())

    def test_real_size_zoom_matches_a_4k_27_inch_panel(self):
        """'Real' renders at ~163 DPI — the physical size on a 4K 27″ TV."""
        app = self.make_app()
        app.preview.set_zoom("Real (4K 27″)")
        self.assertEqual(app.preview.zoom_mode(), "zoom")
        factor = app.preview.zoom_factor()
        self.assertIsNotNone(factor)
        self.assertAlmostEqual(factor, 163.0 / 96.0, places=3)
        # a 210 mm DIN-A4 page at 163 DPI is ~1348 px wide on the canvas
        with tempfile.TemporaryDirectory() as tmp:
            app.preview.set_sources(fake_pdf(tmp, pages=1), None)
            app.preview.set_zoom("Real (4K 27″)")
            app.update()
            box = app.preview.canvas.bbox("all")
            self.assertIsNotNone(box, "the real-size render drew nothing")
            self.assertGreater(box[2], 1200, "real size must be the printed width")
            self.assertIn("Real (4K 27″)", app.preview.label_info.cget("text"))

    def test_arrow_keys_step_pages_and_home_end_jump(self):
        app = self.make_app()
        with tempfile.TemporaryDirectory() as tmp:
            app.preview.set_sources(fake_pdf(tmp, pages=5), None)
            app.preview.var_all_pages.set(True)      # page through, not page-in-view
            app.preview._pages_scope_changed()
            # the keys are bound on the canvas and call step/_go_to
            for seq in ("<Left>", "<Right>", "<Home>", "<End>"):
                self.assertTrue(app.preview.canvas.bind(seq), f"{seq} not bound")
            app.preview.index = 2
            app.preview.step(1)
            self.assertEqual(app.preview.index, 3)
            app.preview.step(-1)
            self.assertEqual(app.preview.index, 2)
            app.preview._go_to(0)
            self.assertEqual(app.preview.index, 0)
            app.preview._go_to(99)
            self.assertEqual(app.preview.index, 4, "End clamps, it does not wrap")
            self.assertEqual(app.preview._go_to(-5), "break")

    def test_zoom_changes_the_raster_and_the_drawing(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app(inputs=[str(SAMPLE)])
            app.forms["Output"].vars["output_dir"].set(tmp)
            app.forms["Output"].vars["css.style_dir"].set(str(FIXTURES / "styles"))
            app.forms["Style"].vars["css.style_id"].set("t-plain")
            app.var_mode.set("pages")
            app.on_mode_change()
            app.refresh_plan()
            app.action_build()
            deadline = time.time() + 120
            while app._busy and time.time() < deadline:
                app.update()
                time.sleep(0.05)
            app.update()
            # a small window, so a 100 % A4 page is *guaranteed* wider than the pane —
            # on a wide window it would fit and the pan/scroll assertions below would
            # silently test nothing
            app.geometry("1000x760")
            self._map(app, 0.4)
            app.action_render_preview()
            fit_items = {app.preview.canvas.type(i) for i in app.preview.canvas.find_all()}
            self.assertEqual(fit_items, {"rectangle", "image"})
            app.preview.set_zoom("100 %")
            items = app.preview.canvas.find_all()
            kinds = {app.preview.canvas.type(i) for i in items}
            self.assertEqual(kinds, {"image"}, "zoomed view drops the fit frame")
            box = app.preview.canvas.bbox("all")
            self.assertGreater(box[2], app.preview.canvas.winfo_width(),
                               "zoomed page must be larger than the pane")
            self.assertIn("100 %", app.preview.label_info.cget("text"))
            # panning moves the view and remembers the position
            app.preview.canvas.configure(scrollregion=box)
            app.update_idletasks()
            before = app.preview.canvas.yview()[0]
            # grab the page and pull it down: the view must move up the document
            app.preview._on_press(mock.Mock(x=100, y=10))
            app.preview._on_drag(mock.Mock(x=100, y=110))
            app.preview._end_drag()
            app.update_idletasks()
            self.assertNotEqual(app.preview._view, (0.5, 0.5))
            self.assertLess(app.preview.canvas.yview()[0], before,
                            "the canvas did not actually scroll while panning")
            # wheel scrolling works when zoomed, and the position survives a re-render
            view = app.preview.canvas.xview()[0], app.preview.canvas.yview()[0]
            app.preview._on_wheel(mock.Mock(delta=120, state=0))        # wheel up
            self.assertLess(app.preview.canvas.yview()[0], view[1])
            app.preview._on_wheel(mock.Mock(delta=-120, state=0))       # wheel down
            self.assertGreater(app.preview.canvas.yview()[0], 0.0)
            app.preview._render_current()
            app.update_idletasks()
            self.assertAlmostEqual(app.preview.canvas.yview()[0],
                                   app.preview._view[1], places=1,
                                   msg="the view jumped back after a re-render")
            # wheel scrolling is a no-op while fitted, and never raises
            app.preview.set_zoom("Fit")
            self.assertEqual(app.preview._on_wheel(mock.Mock(delta=-120, state=0)), "break")
            # Ctrl+wheel walks the ladder: Fit → Width → 50 % …
            self.assertEqual(app.preview._on_ctrl_wheel(mock.Mock(delta=120)), "break")
            self.assertEqual(app.preview.var_zoom.get(), "Width")
            self.assertEqual(app.preview._on_ctrl_wheel(mock.Mock(delta=120)), "break")
            self.assertEqual(app.preview.zoom_factor(), 0.5)

    # ------------------------------------------------------------------ preview: width/spread/guides
    def test_fit_to_width_fills_the_pane(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            self._map(app)                         # real sizes for a width-fit test
            app.preview.set_sources(fake_pdf(tmp, pages=3), None)
            app.preview.set_zoom("Width")
            self._settle(app)                      # let the resize debounce re-render
            self.assertEqual(app.preview.zoom_mode(), "width")
            self.assertTrue(app.preview.scrollable())
            pane_w = app.preview.canvas.winfo_width()
            box = app.preview.canvas.bbox("all")
            self.assertLessEqual(abs(box[2] - (pane_w - 12)), 4,
                                 f"width fit off: image {box[2]} px vs pane {pane_w} px")
            self.assertIn("Width", app.preview.label_info.cget("text"))
            # a taller-than-pane page must be scrollable vertically
            self.assertGreater(box[3], app.preview.canvas.winfo_height())

    def test_spread_shows_two_pages_and_steps_by_a_spread(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.preview.set_sources(fake_pdf(tmp, pages=4), None)
            app.preview.var_all_pages.set(True)       # a spread needs more than one page
            app.preview._pages_scope_changed()
            app.preview.var_spread.set(True)
            app.preview.set_zoom("Fit")
            app.update()
            self.assertEqual(app.preview.spread_indices(), [0, 1])
            kinds = [app.preview.canvas.type(i) for i in app.preview.canvas.find_all()]
            self.assertEqual(kinds.count("image"), 2, "spread must draw two pages")
            self.assertIn("Page 1, 2", app.preview.label_info.cget("text"))
            app.preview.step(1)
            self.assertEqual(app.preview.index, 2)
            self.assertEqual(app.preview.spread_indices(), [2, 3])
            app.preview.step(1)
            self.assertEqual(app.preview.index, 0, "spread stepping wraps")
            # switching the spread off goes back to single pages
            app.preview.var_spread.set(False)
            app.preview.set_zoom("Fit")
            app.update()
            kinds = [app.preview.canvas.type(i) for i in app.preview.canvas.find_all()]
            self.assertEqual(kinds.count("image"), 1)

    def test_single_page_fit_uses_a_square_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            self._map(app)                             # real canvas width for centring
            app.preview.set_sources(fake_pdf(tmp, pages=1), None)
            app.preview.set_zoom("Fit")
            self._settle(app, 0.4)
            frames = [i for i in app.preview.canvas.find_all()
                      if app.preview.canvas.type(i) == "rectangle"]
            self.assertEqual(len(frames), 1, "expected exactly the fit frame")
            x0, y0, x1, y1 = app.preview.canvas.coords(frames[0])
            self.assertLessEqual(abs((x1 - x0) - (y1 - y0)), 1.5,
                                 "the fit frame must be square")
            canvas_w = app.preview.canvas.winfo_width()
            self.assertLessEqual(abs(x0 - (canvas_w - x1)), 2.0, "frame not centred")

    def test_guides_draw_type_area_and_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            pdf = fake_pdf(tmp, pages=2)
            app.preview.set_sources(pdf, pdf)          # reader view: exact type area
            app.forms["Layout"].vars["content.columns"].set("3")
            app.refresh_plan()                          # geometry for the overlay
            app.preview.set_zoom("Fit")
            app.update()
            before = len(app.preview.canvas.find_all())
            app.preview.var_guides.set(True)
            app.preview._render_current()
            items = app.preview.canvas.find_all()
            kinds = [app.preview.canvas.type(i) for i in items]
            self.assertGreater(len(items), before)
            self.assertIn("line", kinds, "no column rules drawn")
            self.assertEqual(kinds.count("line"), 2, "3 columns need 2 rules")
            note = app.preview.label_guides.cget("text")
            self.assertIn("Margins", note)
            self.assertIn("3 columns", note)
            self.assertIn("sheet (exact)", note,
                          "the print sheet is the default preview source")
            # the reader copy is exact too — the wording follows the shown source
            app.preview.var_source.set("reader")
            app.preview._source_changed()
            self.assertIn("reading page (exact)", app.preview.label_guides.cget("text"))
            app.preview.var_source.set("print")
            app.preview._source_changed()
            # switching the overlay off removes it again
            app.preview.var_guides.set(False)
            app.preview._render_current()
            self.assertEqual(len(app.preview.canvas.find_all()), before)

    def test_guides_on_a_multi_cell_print_sheet(self):
        app = self.make_app()
        app.preset_apply("a7-booklet-a4")
        app.refresh_plan()
        geom = app.plan.geom
        self.assertEqual((geom.cols, geom.rows), (4, 2))
        app.preview.set_geometry(geom, gap_mm=0.0)
        app.preview.var_guides.set(True)
        app.preview.canvas.delete("all")
        app.preview._draw_guides(0, 0, 800, 566, reader=False)
        kinds = [app.preview.canvas.type(i) for i in app.preview.canvas.find_all()]
        # per cell: the cell outline plus the type area inside it
        self.assertEqual(kinds.count("rectangle"), geom.cols * geom.rows * 2)
        rules = max(1, app.job.content.columns - 1)      # column rules inside each cell
        self.assertEqual(kinds.count("line"), geom.cols * geom.rows * rules)
        note = app.preview.label_guides.cget("text")
        self.assertIn("4×2 cells", note)
        self.assertIn("sheet", note)

    # ------------------------------------------------------------------ style gallery
    def test_style_picker_gallery_lists_and_applies(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.var_swatch_prewarm.set(False)          # no background renders in tests
            app._swatch_dir = Path(tmp) / "sw"
            self._map(app)                             # gallery needs real widths
            app.open_style_picker()
            picker = app._picker
            self.assertIsNotNone(picker)
            self._settle(app, 0.5)
            self.assertEqual(set(picker.grid_view.cells), {s.id for s in app.style_list})
            self.assertGreaterEqual(picker.grid_view.visible_columns(), 3,
                                    "the gallery must show several styles side by side")
            total = len(picker.grid_view.cells)
            picker.var_filter.set("zine")
            self.assertLess(len(picker.grid_view.cells), total)
            self.assertEqual(set(picker.grid_view.cells),
                             {s.id for s in picker.shown_styles()})
            picker.var_filter.set("")
            self.assertEqual(len(picker.grid_view.cells), total)
            picker.var_family.set("Editorial")
            self.assertTrue(all(s.family == "Editorial" for s in picker.shown_styles()))
            picker.var_family.set("all")
            picker.grid_view.pick("13-zine-punk")
            self.assertIn("zine", picker.var_choice.get().lower())
            picker._apply_and_close()
            self.assertEqual(app.job.css.style_id, "13-zine-punk")
            self.assertFalse(picker.winfo_exists())

    def test_style_picker_asks_only_for_missing_swatches(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            png = Path(tmp) / "one.png"
            from PIL import Image
            Image.new("RGB", (120, 160), "white").save(png)
            cached_ids = {app.style_list[0].id: png}
            asked: list[str] = []

            def cached(style_id):
                return cached_ids.get(style_id)

            def request(style_id, listener=None):
                asked.append(style_id)
                return None

            picker = gui_app.StylePicker(app, app.style_list, cached=cached,
                                        request=request,
                                        current=app.style_list[0].id)
            self.addCleanup(lambda: picker.winfo_exists() and picker.destroy())
            app.update()
            cell = picker.grid_view.cells[app.style_list[0].id]
            self.assertTrue(cell["shown"], "a cached swatch must be drawn immediately")
            picker.render_missing()
            self.assertEqual(sorted(asked),
                             sorted(s.id for s in app.style_list[1:]))
            self.assertNotIn(app.style_list[0].id, asked)
            # an arriving render fills its card
            picker._arrived(app.style_list[1].id, png)
            self.assertTrue(picker.grid_view.cells[app.style_list[1].id]["shown"])

    def test_pdf_guides_dropdown_writes_the_job_field(self):
        """The dropdown is a view of `sheet.guides_overlay`, and levels really differ."""
        app = self.make_app()
        self.assertEqual(app.job.sheet.guides_overlay, "off")
        self.assertEqual(app.preview.pdf_guides_level(), "off")
        self.assertEqual(app.preview.var_pdf_guides.get(), "off")
        app.preview.var_pdf_guides.set("everything + mm rulers")
        app.preview._pdf_guides_toggled()
        self.assertEqual(app.job.sheet.guides_overlay, "all")
        self.assertEqual(app.forms["Sheet"].vars["sheet.guides_overlay"].get(), "all")
        self.assertIn("into the PDF (all)", app.log.text.get("1.0", "end"))
        self.assertIn("sheet.guides_overlay", F.FIELDS_BY_KEY)
        # a preset that carries a level syncs the dropdown back
        job = presets.default_job()
        job.sheet.guides_overlay = "area+columns"
        presets.save_preset("mit-hilfslinien", job, "output")
        app.preset_apply("mit-hilfslinien")
        self.assertEqual(app.preview.pdf_guides_level(), "area+columns")
        self.assertEqual(app.forms["Sheet"].vars["sheet.guides_overlay"].get(), "area+columns")
        app.preview.var_pdf_guides.set("off")
        app.preview._pdf_guides_toggled()
        self.assertEqual(app.job.sheet.guides_overlay, "off")
        self.assertIn("not printed into the PDF", app.log.text.get("1.0", "end"))

    def test_pdf_guides_dropdown_shows_every_level_in_full(self):
        """No label may be clipped — the longest is 'everything + mm rulers' plus padding."""
        from tkinter import font as tkfont

        from mdprint.gui.widgets import LEVEL_TEXT
        app = self.make_app()
        app.update_idletasks()
        widget = app.preview.cmb_pdf_guides
        measure = tkfont.Font(root=widget, font=widget.cget("font")).measure
        room = widget.winfo_reqwidth()
        width_chars = int(widget.cget("width"))
        for level in overlay.OVERLAY_CHOICES:
            label = LEVEL_TEXT[level]
            self.assertLessEqual(len(label), width_chars,
                                 f"{level}: {label!r} needs more characters than the width")
            self.assertLessEqual(measure(label), room,
                                 f"{level}: label {label!r} is wider than the dropdown")
        self.assertEqual(len(widget.cget("values")), len(overlay.OVERLAY_CHOICES))

    def test_preview_draws_only_the_selected_level(self):
        """Level 'area' must not paint cell outlines; 'all' adds the mm ruler."""
        app = self.make_app()
        app.preset_apply("a7-booklet-a4")
        app.refresh_plan()
        geom = app.plan.geom
        preview = app.preview
        preview.var_guides.set(True)
        for level, expect_cells, expect_ruler in (("area", False, False),
                                                  ("area+columns+cells", True, False),
                                                  ("all", True, True)):
            preview.set_pdf_guides(level)
            preview.canvas.delete("all")
            preview._draw_guides(0, 0, 800, 566, reader=False)
            outlines = [preview.canvas.itemcget(i, "outline")
                        for i in preview.canvas.find_all()
                        if preview.canvas.type(i) == "rectangle"]
            lines = [preview.canvas.itemcget(i, "fill")
                     for i in preview.canvas.find_all()
                     if preview.canvas.type(i) == "line"]
            ruler = overlay.hex_colour(overlay.RULER_COLOUR)
            self.assertEqual(any(o == overlay.hex_colour(overlay.CELL_COLOUR)
                                 for o in outlines), expect_cells, level)
            self.assertEqual(any(f == ruler for f in lines), expect_ruler, level)
            self.assertGreaterEqual(len(outlines), geom.cols * geom.rows, level)
            self.assertIn(f"PDF: {level}", preview.label_guides.cget("text"))

    # ------------------------------------------------------------------ control sheet
    def test_control_sheet_row_is_present_and_offers_every_level(self):
        from mdprint.gui.widgets import LEVEL_TEXT
        app = self.make_app()
        self.assertEqual(app.var_check_level.get(), "as in the job")
        self.assertTrue(app.var_check_open.get())
        values = list(app.cmb_check_level.cget("values"))
        self.assertIn("as in the job", values)
        for level in overlay.OVERLAY_CHOICES:
            self.assertIn(LEVEL_TEXT[level], values)

    def test_check_level_maps_labels_to_tokens(self):
        from mdprint.gui.widgets import LEVEL_TEXT
        app = self.make_app()
        self.assertIsNone(app._check_level(), "the default follows the job")
        app.var_check_level.set(LEVEL_TEXT["all"])
        self.assertEqual(app._check_level(), "all")
        app.var_check_level.set(LEVEL_TEXT["area"])
        self.assertEqual(app._check_level(), "area")
        app.var_check_level.set("as in the job")
        self.assertIsNone(app._check_level())

    def test_check_done_reports_pass_and_fail_without_opening_files(self):
        from mdprint import check as checkmod
        app = self.make_app()
        app.var_check_open.set(False)              # never launch a viewer from a test
        app._busy = True
        good = checkmod.CheckReport(source="a.md", overlay="all")
        good.cells = [checkmod.CellCheck(1, 0, 0, 0, 1, "match", "match")]
        app._check_done([good])
        self.assertFalse(app._busy)
        self.assertIn("PASS", app.var_status.get())
        bad = checkmod.CheckReport(source="b.md", overlay="all")
        bad.cells = [checkmod.CellCheck(1, 0, 0, 0, 1, "irgendwas", "FAIL")]
        with mock.patch.object(gui_app.messagebox, "showwarning") as warn:
            app._check_done([bad])
        self.assertTrue(warn.called, "a failing control sheet must say so")
        self.assertIn("FAIL", app.var_status.get())
        app._check_done([])
        self.assertIn("Control sheet failed", app.var_status.get())

    def test_icon_and_scaling_setup_do_not_raise(self):
        app = self.make_app()
        app._tune_scaling()
        app._set_icon()
        self.assertTrue(getattr(app, "_icons", []), "the shipped icon PNG must load")
        from mdprint.gui.app import _enable_hidpi
        _enable_hidpi()                            # must be a no-op on redundant calls

    def test_check_button_runs_a_real_control_sheet(self):
        """End to end through thread → queue → pump: the status turns PASS."""
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app(inputs=[str(SAMPLE)])
            app.var_check_open.set(False)
            # output_dir/style are owned by the forms, so set them there (a direct
            # job attribute would be overwritten by the next _collect())
            app.forms["Output"].vars["output_dir"].set(tmp)
            app.forms["Layout"].vars["content.columns"].set("1")
            app.forms["Output"].vars["css.style_dir"].set(str(FIXTURES / "styles"))
            app.forms["Style"].vars["css.style_id"].set("t-plain")
            app.style = None                 # let check.run resolve the fixture style
            app._collect()
            app.action_check()
            deadline = time.time() + 120
            while app._busy and time.time() < deadline:
                app.update()
                time.sleep(0.05)
            self.assertFalse(app._busy, "the control sheet never finished")
            self.assertIn("PASS", app.var_status.get())
            report = list(Path(tmp).glob("mdprint-check/*_Kontrolle.txt"))
            self.assertEqual(len(report), 1, "the report must be written")
            self.assertIn("PASS", report[0].read_text(encoding="utf-8"))
            self.assertIn("Imposition:", report[0].read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ layout guards
    def test_bottom_rows_stay_visible_at_every_window_size(self):
        """Action bar, control row and log must fit even at the app's minimum size.

        The window was reported "clipped" once; this pins the real invariant so a new
        toolbar row cannot silently push the bottom stack off the screen.
        """
        for width, height in ((1000, 640), (1280, 800), (1500, 950)):
            app = self.make_app()
            app.state("normal")
            app.deiconify()
            app.geometry(f"{width}x{height}")
            for _ in range(12):
                app.update()
            win_bottom = app.winfo_rooty() + app.winfo_height()
            for name, widget in (("action bar", app.progress.master),
                                 ("check row", app.cmb_check_level.master),
                                 ("log", app.log.text)):
                bottom = widget.winfo_rooty() + widget.winfo_height()
                self.assertTrue(widget.winfo_ismapped(), (name, width))
                self.assertLessEqual(bottom, win_bottom + 1,
                                     f"{name} is clipped at {width}x{height}")
            app.destroy()

    def test_inputs_add_and_remove(self):
        app = self.make_app(inputs=[str(SAMPLE)])
        self.assertEqual(app.job.inputs, [str(SAMPLE)])
        self.assertEqual(app.list_inputs.size(), 1)
        app.list_inputs.selection_set(0)
        app.remove_inputs()
        self.assertEqual(app.job.inputs, [])

    def test_invalid_input_is_reported(self):
        app = self.make_app()
        app.add_input("C:/does/not/exist.md")
        self.assertEqual(app.job.inputs, [])
        self.assertIn("File not found", app.log.text.get("1.0", "end"))

    def test_save_and_load_job_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app(inputs=[str(SAMPLE)])
            app.forms["Layout"].vars["content.columns"].set("3")
            app.forms["Sheet"].vars["sheet.paper"].set("A3")
            app.refresh_plan()
            job_file = Path(tmp) / "job.json"
            app.job.save(job_file)
            # move every widget away from the saved values first, so the reload has to
            # push the saved job back through the forms (guards against stale form jobs)
            app.forms["Layout"].vars["content.columns"].set("1")
            app.forms["Sheet"].vars["sheet.paper"].set("A6")
            app.refresh_plan()
            app.load_job_path(str(job_file))
            app.update()
            self.assertEqual(app.job.content.columns, 3)
            self.assertEqual(app.forms["Layout"].vars["content.columns"].get(), "3")
            self.assertEqual(app.forms["Sheet"].vars["sheet.paper"].get(), "A3")
            # and editing after the reload must land in the *new* job object
            app.forms["Layout"].vars["content.columns"].set("2")
            app.refresh_plan()
            self.assertEqual(app.job.content.columns, 2)

    def test_css_written_to_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app()
            app.forms["Output"].vars["output_dir"].set(tmp)
            app.forms["CSS"].widgets["css.extra_css"].insert("1.0", "h1 { color: teal; }")
            app.action_show_css()
            css = (Path(tmp) / "mdprint-preview.css").read_text("utf-8")
            self.assertIn("color: teal", css)
            self.assertEqual(css.count("@page"), 1)


@unittest.skipUnless(have_renderer(), "no Chromium/Edge for PDF rendering")
class TestGuiBuild(GuiTestCase):
    @needs_idle()
    def test_threaded_build_then_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.make_app(inputs=[str(SAMPLE)])
            app.forms["Output"].vars["output_dir"].set(tmp)
            app.forms["Output"].vars["css.style_dir"].set(str(FIXTURES / "styles"))
            app.forms["Style"].vars["css.style_id"].set("t-plain")
            app.var_mode.set("pages")
            app.on_mode_change()
            app.refresh_plan()
            app.action_build()
            deadline = time.time() + 120
            while app._busy and time.time() < deadline:
                app.update()
                time.sleep(0.05)
            app.update()
            self.assertFalse(app._busy, "build did not finish in time")
            self.assertTrue(app.last_results, f"no results, log: {app.log.text.get('1.0','end')}")
            self.assertIn(app.var_status.get(), ("done", "Preview ready"),
                          "build finished but left an unexpected status")
            pdf = Path(app.last_results[-1].print_pdf)
            self.assertTrue(pdf.is_file())
            self.assertEqual(pdf.parent, Path(tmp))
            app.action_render_preview()
            self.assertEqual(app.preview.page_count, 1)
            self.assertEqual(app.preview.index, 0)
            self.assertTrue(app.preview.canvas.find_all(), "no image item on the canvas")
            self.assertTrue(any(str(app.preview.pdf) in key for key in app.preview._images),
                            "the decoded page must be in the pane's in-memory image cache")
            app.preview.step(1)                  # single-page document wraps around
            self.assertEqual(app.preview.index, 0)
            self.assertRegex(app.preview.label_info.cget("text"), r"^Page \d+ / \d+")
            # the page is drawn inside a square frame (big square preview)
            items = app.preview.canvas.find_all()
            self.assertGreaterEqual(len(items), 2, "expected square frame + page image")
            kinds = {app.preview.canvas.type(i) for i in items}
            self.assertIn("rectangle", kinds)
            self.assertIn("image", kinds)

    def test_auto_preview_renders_first_page(self):
        """Auto update: an edit re-typesets page 1 and repaints the preview.

        `const.TEST_MODE` keeps a widget test off the browser (see its docstring), and this
        test is about the render, so it switches the auto-preview worker back on for its own
        window — the same way `test_threaded_build_then_preview` renders for real.
        """
        with mock.patch("mdprint.gui.preview_ctl.TEST_MODE", False), \
                tempfile.TemporaryDirectory() as tmp:
            app = self.make_app(inputs=[str(SAMPLE)])
            app.forms["Output"].vars["output_dir"].set(tmp)
            app.forms["Output"].vars["css.style_dir"].set(str(FIXTURES / "styles"))
            app.forms["Style"].vars["css.style_id"].set("t-plain")
            app._collect()          # the edits are job values now — the worker captures the job
            app.var_auto.set(True)
            app.var_auto_delay.set(300)
            app._auto_fingerprint = None
            app._auto_toggled()
            deadline = time.time() + 120
            while app._auto_running and time.time() < deadline:
                app.update()
                time.sleep(0.05)
            while not app.preview.pdf and time.time() < deadline:
                app.update()
                time.sleep(0.05)
            app.update()
            self.assertFalse(app._auto_running, "auto preview did not finish")
            self.assertIsNotNone(app.preview.pdf, "auto preview produced no PDF")
            self.assertGreaterEqual(app.preview.page_count, 1)
            self.assertIn("Auto-preview", app.preview.label_info.cget("text"))
            self.assertEqual(app.job.inputs, [str(SAMPLE)], "inputs must survive")
            self.assertFalse(list(Path(tmp).glob("*.pdf")),
                             "auto preview must not write into the output folder")


class BuildWorkerSnapshotTest(GuiTestCase):
    """The build worker must run on a snapshot that still carries the session fields.

    ``presets.capture()`` drops inputs/output_dir by design, so a worker that iterates
    ``job.inputs`` needs a deepcopy.  This is browser-free on purpose: the property under
    test is which job the worker sees, not what the renderer does with it.
    """

    def test_combine_uses_the_inputs_at_the_time_of_the_click(self):
        app = self.make_app(inputs=[str(SAMPLE)])
        app.forms["Output"].vars["combine"].set(True)
        with tempfile.TemporaryDirectory() as tmp:
            second = Path(tmp) / "second.md"
            second.write_text("# Second", encoding="utf-8")
            app.add_input(str(second))
            with mock.patch("mdprint.gui.build_ctl.threading.Thread") as thread:
                app.action_build()
            app.job.inputs.clear()
            worker = thread.call_args.kwargs
            with mock.patch.object(gui_app.pipeline, "build_file") as build:
                worker["target"](*worker["args"])
                build.assert_called_once()
                self.assertEqual(build.call_args.args[0].inputs, [str(SAMPLE), str(second)])
                self.assertIn("_gesamt_", build.call_args.kwargs["base"])

    def test_build_worker_keeps_inputs_and_output_dir(self):
        from mdprint import pipeline
        seen: dict = {}

        def fake_build(job, md, **kwargs):
            seen["inputs"] = list(job.inputs)
            seen["output"] = job.output_dir
            seen["md"] = str(md)
            return pipeline.BuildResult(source=str(md), mode=job.mode,
                                        style=job.style_id, style_name="",
                                        print_pdf=str(Path(job.output_dir) / "x.pdf"))

        app = self.make_app(inputs=[str(SAMPLE)])
        app.forms["Output"].vars["output_dir"].set(str(FIXTURES))
        app._collect()
        with mock.patch.object(gui_app.pipeline, "build_file", fake_build):
            with mock.patch("mdprint.gui.build_ctl.threading.Thread") as thread:
                app.action_build()
                worker = thread.call_args.kwargs
                worker["target"](*worker["args"])
        self.assertEqual(seen.get("inputs"), [str(SAMPLE)],
                         "the worker lost the input list")
        self.assertEqual(seen.get("output"), str(FIXTURES),
                         "the worker lost the output folder")
        self.assertEqual(seen.get("md"), str(SAMPLE))

    def test_worker_does_not_run_on_the_live_job_object(self):
        """Editing the job while a build runs must not change what is being built."""
        from mdprint import pipeline
        seen: dict = {}

        def fake_build(job, md, **kwargs):
            seen["same_object"] = job is app.job
            return pipeline.BuildResult(source=str(md), mode=job.mode,
                                        style=job.style_id, style_name="",
                                        print_pdf="")

        app = self.make_app(inputs=[str(SAMPLE)])
        app._collect()
        with mock.patch.object(gui_app.pipeline, "build_file", fake_build):
            with mock.patch("mdprint.gui.build_ctl.threading.Thread") as thread:
                app.action_build()
                worker = thread.call_args.kwargs
                worker["target"](*worker["args"])
        self.assertIs(seen.get("same_object"), False,
                      "the build worker ran on the live job the UI keeps editing")


class TestGuiThemeRepaint(GuiTestCase):
    """Canvas *items* are not widget options, so a theme switch must repaint them.

    The sheet map draws into a canvas, so the option swap in `theme.apply` never reached
    its captions: on a dark window the sheet captions and cut lines stayed dark grey on a
    near-black canvas and became unreadable.
    """

    def _fills(self, app) -> list[str]:
        return [str(app.map.itemcget(item, "fill")) for item in app.map.find_all()]

    def test_the_sheet_map_repaints_in_the_new_palette(self):
        from mdprint.gui import theme, widgets

        app = self.make_app()
        app.var_mode.set("booklet")
        app.on_mode_change()
        app.refresh_plan()
        self.assertIsNotNone(app.map.plan, "the map must have drawn something")

        with mock.patch.object(theme, "remember"):   # never write the real preference
            app.set_theme("light")
            app.update()
            light = self._fills(app)
            app.set_theme("dark")
            app.update()
            dark = self._fills(app)
            app.set_theme("light")                   # leave the window as we found it
            app.update()

        self.assertIn(widgets.SheetMap.COLORS["label"], light)
        self.assertNotIn(widgets.SheetMap.COLORS["label"], dark,
                         "the light caption colour must be gone after switching")
        self.assertIn(widgets.SheetMap.DARK_COLORS["label"], dark)
        self.assertIn(widgets.SheetMap.DARK_COLORS["cut"], dark,
                      "fold/cut guides have to stay visible on a dark canvas")

    def test_the_palette_follows_the_theme_id(self):
        from mdprint.gui import theme, widgets

        app = self.make_app()
        expected = (widgets.SheetMap.DARK_COLORS if theme.current(app) == theme.DARK
                    else widgets.SheetMap.COLORS)
        self.assertEqual(app.map.colors(), expected)

    def test_the_map_stays_drawable_without_a_plan(self):
        from mdprint.gui import theme

        app = self.make_app()
        app.map.plan = None
        with mock.patch.object(theme, "remember"):
            app.set_theme("dark")                    # a repaint with nothing to draw
            app.set_theme("light")


if __name__ == "__main__":
    unittest.main()
