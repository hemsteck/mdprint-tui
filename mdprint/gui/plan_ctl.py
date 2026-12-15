"""The plan summary, page counting and the sidebar variable refresh.

Part of `MdprintGui` (see `app.py`), split out whole: the debounced plan
rebuild and its summary/warnings, the auto page count, and the pass that
rewrites the sidebar CSS-variable rows.  The methods use `self.*` exactly
as they did inside the one class (a move, not a rewrite).
"""
from __future__ import annotations

import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from .. import cssbuild, geometry, impose, pipeline, planinfo, presets
from ..planview import geometry_lines
from ..spec import Job
from ..styles import get_style
from ..tui import fields as F
from ._state import GuiState
from .const import COUNT_DELAY_MS, COUNT_MAX_KB, DEBOUNCE_MS, HOW_TEXT, TEST_MODE


class PlanMixin(GuiState):

    """PlanMixin — see docs; part of `MdprintGui`.

    The methods use `self.*` exactly as they did inside the one
    class, so behaviour is unchanged by the move.
    """

    def _pages_fingerprint(self) -> tuple:
        """Everything the logical page count depends on (so it is counted once)."""
        job = self.job
        source = Path(job.inputs[0]) if job.inputs else None
        try:
            stat = source.stat() if source else None
            stamp = (stat.st_size, int(stat.st_mtime)) if stat is not None else None
        except OSError:
            stamp = None
        return (str(source) if source else "", stamp, job.css.style_id,
                job.css.style_dir, job.sheet.paper, job.sheet.orientation,
                job.content.columns, job.content.body_size_pt, job.content.leading,
                job.content.heading_decoration, job.content.auto_scale,
                repr(sorted(job.content.variables.items())))

    def _maybe_count_pages(self) -> None:
        """Schedule a page count once the settings have settled.

        The plan needs the real length (sheets, blanks, "leere Zellen"); guessing 8 is why
        the sheet map could disagree with a build.  A count is a full render, so it waits
        for the debounce to settle, runs in a worker, and only for a changed fingerprint.
        """
        if TEST_MODE or self._closing or not self.job.inputs:
            return
        if self._count_timer is not None:
            try:
                self.after_cancel(self._count_timer)
            except tk.TclError:
                pass                      # the debounce already fired
        self._count_timer = self.after(COUNT_DELAY_MS, self._count_pages_now)

    def _count_pages_now(self) -> None:
        self._count_timer = None
        if (self._closing or self._counting or self._busy or not self.job.inputs):
            return
        current = self.session.preview_pages
        if self._counted_value is not None and current != self._counted_value:
            self.session.pages_source = "typed by hand"        # the user typed a page count by hand
            return
        fingerprint = self._pages_fingerprint()
        if fingerprint == self.session.pages_fingerprint:
            return
        self.session.pages_fingerprint = fingerprint
        job = presets.capture(self.job)
        source, style_dir = self.job.inputs[0], self.job.css.style_dir
        self._counting = True
        threading.Thread(target=self._count_pages_worker,
                         args=(job, source, style_dir, fingerprint), daemon=True).start()

    def _count_pages_worker(self, job: Job, source: str, style_dir: str,
                            fingerprint: tuple) -> None:
        try:
            style = get_style(job.css.style_id or None, style_dir or None)
            page_count = pipeline.count_logical_pages(job, source, style=style,
                                                      max_chars=COUNT_MAX_KB * 1000)
        except Exception as exc:
            self._queue.put(("pages_error", str(exc)))
            return
        self._queue.put(("pages_counted", (*page_count, fingerprint)))

    def _pages_counted(self, pages: int, how: str, fingerprint: tuple) -> None:
        self._counting = False
        if how == "zu_gross":
            self.session.pages_source = f"estimated – over {COUNT_MAX_KB} kB"
            self.log.write(f"Page count: file over {COUNT_MAX_KB} kB – the plan stays "
                           f"estimated (“Build” knows the real number).", "dim")
            return
        if not pages or fingerprint != self._pages_fingerprint():
            return                               # settings moved on; a new count follows
        self.session.preview_pages = pages
        self._counted_value = pages
        self.session.pages_source = ("counted" if how == "gezaehlt"
                              else "counted from cache")
        # the field `sheet.pages_per_sheet_preview` writes the session's page count back, so
        # _collect(), so the widget has to show the counted value too — otherwise the next
        # plan would overwrite the count with the widget's old default
        self.forms_refresh()
        self.log.write(f"Page count: {pages} logical pages "
                       f"({HOW_TEXT.get(how, how)}).", "dim")
        self.refresh_plan()

    def _schedule_plan(self, key: str = "", immediate: bool = False) -> None:
        """Debounce the expensive path so typing never waits for the preview.
        A non-empty key means an option edit — snapshot the pre-edit state first."""
        if TEST_MODE:
            return
        if key:
            self._capture_state()
        if self._closing:
            return
        if immediate:
            self._cancel_plan_timer()
            self.refresh_plan()
            return
        self._cancel_plan_timer()
        self._plan_timer = self.after(DEBOUNCE_MS, self.refresh_plan)

    def _cancel_plan_timer(self) -> None:
        if self._plan_timer is not None:
            try:
                self.after_cancel(self._plan_timer)
            except tk.TclError:
                pass                      # the debounce already fired
            self._plan_timer = None

    def refresh_plan(self) -> None:
        self._plan_timer = None
        started = time.perf_counter()
        try:
            self._collect()
            self.style = get_style(self.job.css.style_id or None,
                                   self.job.css.style_dir or None)
            if not self.job.css.style_id:
                self.job.css.style_id = self.style.id
            geom = geometry.resolve(self.job, self.style)
            pages = int(self.session.preview_pages or 8)
            if self._counted_value is not None and pages != self._counted_value:
                self.session.pages_source = "typed by hand"   # typed by hand, not counted
            plan = impose.build_plan(pages, geom, self.job)
            self.preview.set_geometry(geom, gap_mm=self.job.sheet.gap_mm or 0.0,
                                      rotations=impose.slot_rotations(plan, self.job),
                                      plan=plan)
            self.plan = plan
            self._sync_pdf_guides()
            self.text_info.configure(state="normal")
            self.text_info.delete("1.0", "end")
            self.text_info.insert("1.0", "\n".join(geometry_lines(geom, self.style))
                                  + f"\n\n{len(self.job.inputs)} input(s) · "
                                    f"Plan with {pages} pages ({self.session.pages_source})")
            self.map.set_plan(plan)
            self._refresh_plan_summary(plan, geom, pages)
            self.var_status.set(f"Plan in {(time.perf_counter() - started) * 1000:.1f} ms")
            for note in plan.notes:
                self.log.write(note, "warn")
            self._refresh_vars()
            self._maybe_auto_preview(geom)
            self._maybe_sample_refresh(geom)
            self._maybe_count_pages()
        except Exception as exc:
            self.var_status.set("Plan failed")
            self.log.write(f"Plan error: {exc}", "err")

    def _refresh_plan_summary(self, plan, geom, pages: int) -> None:
        """One line under the sheet map: sheets · pages · blanks · warnings, no render.

        The numbers and the warnings come from `planinfo` — the same shape `serve`'s
        `/plan.json` and `plan --json` return — so the whole window agrees with the other
        front ends on what a setting does to the sheet.

        The line is a *diff* against the last settled plan (`self._plan_baseline`): an edit
        that moves the sheet shows only the figures that moved (`since last build: sheets
        4 → 2`), and an edit that changes nothing shows the plain summary.  It is geometry
        only — computing it never renders, which is the whole point of showing it live.
        """
        try:
            info = planinfo.plan_dict(self.job, self.style, geom, pages,
                                      pages_source=self.session.pages_source or "estimated",
                                      plan=plan)
            if self._plan_baseline is None:
                # nothing built or settled yet: the plan the window opened with is the
                # reference, so the *first* change already reads as a change (not a wall of
                # arrows on a fresh window that has shown nothing else)
                self._plan_baseline = info
            self._plan_info = info
            self.var_plan_summary.set(
                planinfo.summary_with_diff(info, self._plan_baseline))
            self._set_plan_warnings(info["warnings"])
        except Exception as exc:            # a summary must never break the plan it describes
            self.var_plan_summary.set("")
            self._set_plan_warnings([f"plan summary failed: {exc}"])

    def accept_plan(self) -> None:
        """Settle the baseline to the plan now in force — a build just made it real.

        Called when a build finishes (see `_build_done`).  The figures that were just printed
        become the reference, so the next setting change reads as a change *since that build*
        and the diff clears the moment it settles.  No render: it adopts the plan dict the
        last refresh already built.
        """
        info = self._plan_info
        if not info:
            return
        self._plan_baseline = info
        self.var_plan_summary.set(planinfo.summary_line(info))

    def _set_plan_warnings(self, warnings: list[str]) -> None:
        """Rebuild the short warning list under the summary (capped; click for the rest)."""
        self._plan_warnings = list(warnings)
        for child in self.frm_plan_warnings.winfo_children():
            child.destroy()
        if not self._plan_warnings:
            return
        shown = self._plan_warnings[:4]
        for warning in shown:
            ttk.Label(self.frm_plan_warnings, text="⚠ " + warning,
                      style="PlanWarn.TLabel", wraplength=250, anchor="w",
                      justify="left").pack(fill="x")
        extra = len(self._plan_warnings) - len(shown)
        if extra > 0:
            ttk.Label(self.frm_plan_warnings, text=f"… {extra} more warning(s)",
                      style="Hint.TLabel", anchor="w").pack(fill="x")

    def _show_plan_warnings(self) -> None:
        """Clicking the summary shows every warning in full (the list below is capped)."""
        if not self._plan_warnings:
            return
        messagebox.showinfo("Plan warnings", "\n\n".join(self._plan_warnings), parent=self)

    def _refresh_vars(self, force: bool = False) -> None:
        """Fill the variable table: every value plus where it comes from.

        The table sits in the format sidebar and is always visible, so it is refreshed
        from the plan (debounced) rather than a tab switch.  A cheap fingerprint keeps
        the CSS rebuild out of the way when nothing changed.
        """
        try:
            fingerprint = self._pages_fingerprint()
        except Exception:
            fingerprint = None
        if not force and fingerprint is not None and fingerprint == self._vars_fingerprint:
            return
        self._vars_fingerprint = fingerprint
        try:
            geom_now = geometry.resolve(self.job, self.style)
            rows = cssbuild.css_variables(self.job, self.style, geom_now)
        except Exception:
            geom_now = None
            rows = []
        if geom_now is not None:
            # tell the forms what each slider is *in force* to be: the box stays empty
            # ("the style decides"), the slider and the hint show the real value
            try:
                effective = F.effective_values(self.job, self.style, geom_now)
            except Exception:
                effective = {}
            for form in getattr(self, "forms", {}).values():
                form.set_effective(effective)
        order = {"setting": 0, "style": 1, "default": 2}
        if getattr(self, "var_varsort", None) and self.var_varsort.get() == "Source":
            rows = sorted(rows, key=lambda r: (order.get(r[2], 3), r[0]))
        else:
            rows = sorted(rows, key=lambda r: r[0])
        self.tree_vars.delete(*self.tree_vars.get_children())
        counts = {"setting": 0, "style": 0, "default": 0}
        # font rows whose first choice is not installed are flagged, so a style that
        # would silently fall back (Inter here → Segoe UI) shows the real face
        from .. import fonts as fontlib
        field_by_var = {f.var: f for f in F.FIELDS if f.var}
        for name, value, source in rows:
            counts[source] = counts.get(source, 0) + 1
            tags = source
            missing = (name in ("--mdp-body-font", "--mdp-heading-font", "--mdp-mono-font")
                       and fontlib.missing_installed(
                           value,
                           label=name.removeprefix("--mdp-").removesuffix("-font")
                           .replace("-", " ")))
            if missing:
                tags = (source, "font-missing")
            field = field_by_var.get(name)
            setting = field.label if field is not None else ""
            self.tree_vars.insert("", "end", text=name,
                                  values=(name, setting, value, source),
                                  tags=(tags,))
        if rows:
            self.label_vars.configure(text=(
                f"{len(rows)} variables — {counts.get('style', 0)} set by the style, "
                f"{counts.get('setting', 0)} from your settings, "
                f"{counts.get('default', 0)} on the base default "
                "(neither the style nor a setting fills them, shown in grey)."))
        else:
            self.label_vars.configure(text="")

    def _notebook(self):
        for child in self.winfo_children():
            found = self._find_notebook(child)
            if found is not None:
                return found
        return None

    def _find_notebook(self, widget):
        if isinstance(widget, ttk.Notebook):
            return widget
        for child in widget.winfo_children():
            found = self._find_notebook(child)
            if found is not None:
                return found
        return None

