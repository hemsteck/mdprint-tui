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
from .. import pipeline, presets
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
        for index in sorted(self.list_inputs.curselection(), reverse=True):
            del self.job.inputs[index]
            self.list_inputs.delete(index)

    # ------------------------------------------------------------------ modes
    def on_mode_change(self) -> None:
        self._collect()
        self.job.mode = self.var_mode.get()
        self.apply_mode_defaults()

    def apply_mode_defaults(self) -> None:
        """Switching the mode loads the matching preset completely."""
        preset_name = {
            "pages": "a4-1sheet", "booklet": "a7-booklet-a4", "nup": "nup-4-handout",
            "zine": "zine-a4", "pocketfold": "pocketfold-a4",
        }.get(self.job.mode)
        if not preset_name:
            return
        chosen = presets.get_preset(preset_name)
        locked = self._locked_text()
        self.job = self._bind_job(presets.apply_to_job(self.job, chosen))
        self.job.mode = self.var_mode.get()
        self.job.sheet.pages_per_sheet = pipeline.default_pages_per_sheet(self.job)
        self.forms_refresh()
        kept = self._apply_locks(locked)
        self._last_preset = preset_name
        self._refresh_presets(select=preset_name)
        self._maybe_refresh_swatch(self.current_style_id())
        if kept:
            self.log.write(f"kept pinned: {', '.join(kept)}", "warn")
        self._schedule_plan(immediate=True)

    # ------------------------------------------------------------------ form
    def _collect(self) -> Job:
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
        merged: set[str] = set()
        for form in self.forms.values():
            merged |= form.locks
        self.locks = merged
        for form in self.forms.values():
            form.set_locks(self.locks)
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
        presets.save_locks(self.locks)
        self._refresh_lock_label()
        self.log.write("All locks released — presets overwrite every value again.",
                       "warn")

    def _locked_text(self) -> dict[str, str]:
        """Raw text of all pinned fields, taken from the widgets as shown."""
        text: dict[str, str] = {}
        for form in self.forms.values():
            text.update(form.lock_text())
        return text

    def _apply_locks(self, text: dict[str, str]) -> list[str]:
        """Put pinned values back after a preset was applied. Returns the keys."""
        if not text:
            return []
        for form in self.forms.values():
            form.set_text(text)
        self._collect()
        return sorted(text)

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

