"""The input files, the output mode, the form, locks and the cache.

Part of `MdprintGui` (see `app.py`), split out whole: adding/removing
inputs, the mode defaults, refreshing the option forms, the lock state
and the cache actions.  The methods use `self.*` exactly as they did
inside the one class (a move, not a rewrite).
"""
from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox

from .. import cache as cachelib
from .. import presets
from ..spec import Job
from ._state import GuiState


class InputsMixin(GuiState):

    """InputsMixin — see docs; part of `MdprintGui`.

    The methods use `self.*` exactly as they did inside the one
    class, so behaviour is unchanged by the move.
    """

    # ------------------------------------------------------------------ inputs
    def browse_input(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Choose Markdown",
            filetypes=[("Markdown", "*.md *.markdown *.mdown *.mkd"), ("All", "*.*")])
        for path in paths:
            self.add_input(path)

    def scan_folder(self) -> None:
        folder = filedialog.askdirectory(title="Scan folder")
        if not folder:
            return
        found = sorted(Path(folder).glob("*.md")) + sorted(Path(folder).glob("*.markdown"))
        for path in found:
            self.add_input(str(path))
        self.log.write(f"found {len(found)} Markdown files in {folder}")

    def add_input(self, path: str) -> None:
        p = Path(str(path).strip().strip('"'))
        if not p.is_file():
            self.log.write(f"File not found: {p}", "err")
            return
        if str(p) not in self.job.inputs:
            self.job.inputs.append(str(p))
            self._note_recent(str(p))
            self.list_inputs.insert("end", p.name)
            self.log.write(f"added: {p.name}")
            self._schedule_plan(immediate=True)

    def remove_inputs(self) -> None:
        selected = self.list_inputs.curselection()
        for index in reversed(selected):
            del self.job.inputs[index]
            self.list_inputs.delete(index)
        if selected:
            self._schedule_plan(immediate=True)

    # ------------------------------------------------------------------ modes
    def on_mode_change(self) -> None:
        if not self._valid():
            self.var_mode.set(self.job.mode)
            return
        self._collect()
        self.job.mode = self.var_mode.get()
        self.apply_mode_defaults()

    def apply_mode_defaults(self) -> None:
        """Mode changes replace only the physical layout."""
        preset_name = {
            "pages": "a4-1sheet", "booklet": "a7-booklet-a4", "nup": "nup-4-handout",
            "zine": "zine-a4", "pocketfold": "pocketfold-a4",
        }.get(self.job.mode)
        if not preset_name:
            self._schedule_plan(immediate=True)
            return
        self.preset_apply(preset_name, "output")

    def _valid(self):
        for form in self.forms.values():
            if form.errors:
                key, error = next(iter(form.errors.items()))
                self.var_status.set(f"{key} · {error}")
                return False
        return True

    def explain_setting(self, key):
        from ..fields import FIELDS_BY_KEY
        from ..setting_info import explain
        if not self._valid():
            return
        field = FIELDS_BY_KEY[key]
        name = self._applied.get(field.group, "") if key not in self.locks else ""
        try:
            value, layer, _ = explain(self._collect(), key, name, self.session)
        except Exception as exc:
            messagebox.showerror(field.label, str(exc), parent=self.winfo_toplevel())
            return
        messagebox.showinfo(field.label, f"{key}\n\nValue in force   {value}\n"
                            f"Decided by   {layer}\n\n{field.help}", parent=self.winfo_toplevel())

    def _collect(self) -> Job:
        if not self._valid():
            return self.job
        for form in self.forms.values():
            form.read()
        self.job.mode = self.var_mode.get()
        self.job.style_id = self.job.css.style_id
        return self.job

    def forms_refresh(self) -> None:
        for form in self.forms.values():
            form.refresh()
        self._sync_pdf_guides()

    def _sync_pdf_guides(self) -> None:
        """Keep the preview dropdown in step with the job field (presets, jobs)."""
        self.preview.set_pdf_guides(self.job.sheet.guides_overlay)

    def _pdf_guides_changed(self, level: str) -> None:
        """Write the dropdown back into the job (one source of truth)."""
        self.job.sheet.guides_overlay = level
        var = self.forms["Sheet"].vars.get("sheet.guides_overlay")
        if var is not None:
            var.set(level)
        if level == "off":
            self.log.write("Guides are not printed into the PDF.")
        else:
            self.log.write(f"Type-area guides go into the PDF ({level}) – for checking, "
                           f"not for the final print", "warn")

    def _bind_job(self, job: Job) -> Job:
        """Make `job` the one object every form reads and writes."""
        self.job = job
        for form in self.forms.values():
            form.job = job
        return job

    # ------------------------------------------------------------------ locks
    def _on_lock_changed(self, key: str, locked: bool) -> None:
        """A field was pinned/released: sync every tab, persist, report."""
        if locked:
            self.locks.add(key)
        else:
            self.locks.discard(key)
        for form in self.forms.values():
            form.set_locks(self.locks)
        self._update_comparison()
        presets.save_locks(self.locks)
        self._refresh_lock_label()
        self.log.write(("[pin] " if locked else "[released] ") + key +
                       (" — presets keep this value" if locked else ""))

    def _refresh_lock_label(self) -> None:
        count = len(self.locks)
        if not count:
            self.var_locks.set("no values pinned")
            return
        names = ", ".join(sorted(self.locks)[:3])
        more = "" if count <= 3 else f" +{count - 3}"
        self.var_locks.set(f"{count} pinned: {names}{more}")

    def set_lock(self, key: str, locked: bool = True) -> None:
        """Pin or release a single field (also used by tests and the menu)."""
        for form in self.forms.values():
            if key in form.lock_vars:
                form.lock_vars[key].set(locked)
                form.locks.add(key) if locked else form.locks.discard(key)
                form._paint_lock(key)
        self._on_lock_changed(key, locked)

    def unlock_all(self) -> None:
        """Release every lock, so presets overwrite all values again."""
        self.locks = set()
        for form in self.forms.values():
            form.set_locks(self.locks)
        self._update_comparison()
        presets.save_locks(self.locks)
        self._refresh_lock_label()
        self.log.write("All locks released — presets overwrite every value again.",
                       "warn")

    # ------------------------------------------------------------------ cache
    def _cache_prune_quiet(self) -> None:
        """Startup housekeeping: shrink the cache to the budget, silently."""
        try:
            report = cachelib.prune(self.scratch)
            if report.get("deleted"):
                self._queue.put(("cache_pruned", cachelib.describe(report)))
        except Exception as exc:
            self.log_exception("Cache prune", exc)

    def action_cache_prune(self) -> None:
        """Show the cache size and delete the oldest entries to fit the budget."""
        info = cachelib.stats(self.scratch)
        lines = [f"{info['mb']:.1f} MB in {info['files']} files", ""]
        for kind, bucket in sorted(info["kinds"].items()):
            lines.append(f"{kind}: {bucket['mb']:.1f} MB ({bucket['files']} files)")
        lines += ["", f"Delete the oldest entries until under "
                      f"{cachelib.DEFAULT_BUDGET_MB:.0f} MB?"]
        if not messagebox.askyesno("mdprint – prune cache", "\n".join(lines)):
            return
        report = cachelib.prune(self.scratch)
        self.log.write(cachelib.describe(report), "ok" if report["deleted"] else "dim")
        self._show_cached_swatch()

    def action_cache_clear(self) -> None:
        """Delete everything in the cache (samples, previews, rasters)."""
        info = cachelib.stats(self.scratch)
        if not messagebox.askyesno(
                "mdprint – Clear cache",
                f"Really delete all {info['mb']:.1f} MB ({info['files']} files)?\n\n"
                f"{self.scratch}\n\n"
                "Style samples and previews are re-rendered on demand."):
            return
        report = cachelib.clear(self.scratch)
        self.log.write(cachelib.describe(report), "ok")
        self.swatch.set_status("Cache cleared — “New” redraws the style sample.")
        self._show_cached_swatch()

