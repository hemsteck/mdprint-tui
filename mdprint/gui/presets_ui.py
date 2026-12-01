"""Preset cluster for the main window: save, load, import, export, and the
recent-jobs list.

Part of `MdprintGui`, split out because it is a coherent cluster (see the class
docstring in `app.py`).  The methods use `self.*` exactly as they did inside the
one class, so this is a move, not a rewrite.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from .. import presets, render
from . import theme


class PresetsMixin:
    def _restore_sidebar_state(self) -> None:
        """Bring back the style filter and the active print-set-up tab."""
        saved = theme.load_settings()
        try:
            # the style list has its own filter (see `_build_left`): restore and replay *that*,
            # never the look-settings box — a settings search replayed here emptied the list.
            style_filter = saved.get("style_filter", "")
            self.var_style_filter.set(style_filter)
            self._load_styles(self.var_style_filter.get())
        except Exception as exc:
            self._startup_warnings.append(f"style filter not restored: {exc}")
        tab = saved.get("pane_tab")
        if tab is not None and getattr(self.notebook, "select", None) is not None:
            try:
                self.notebook.select(tab)
            except (tk.TclError, AttributeError) as exc:
                self._startup_warnings.append(f"tab not restored: {exc}")

    def _refresh_presets(self, select: str | None = None) -> None:
        """Rebuild the preset list (built-ins and user presets, sorted by name)."""
        presets.LAST_SKIPPED.clear()          # reported below, so a bad preset is not a mystery
        store = presets.all_presets()
        if presets.LAST_SKIPPED:
            names = ", ".join(name for name, _why in presets.LAST_SKIPPED[:3])
            more = "" if len(presets.LAST_SKIPPED) <= 3 else f" (+{len(presets.LAST_SKIPPED) - 3})"
            self.log.write(f"Presets skipped, could not be read: {names}{more} — "
                           f"{presets.LAST_SKIPPED[0][1]}", "warn")
        self.preset_names = list(store)
        self.list_presets.delete(0, "end")
        for name in self.preset_names:
            mark = "" if presets.is_builtin(name) else "  *"
            self.list_presets.insert("end", f"{name}{mark}")
        target = select or self._last_preset
        if target in self.preset_names:
            index = self.preset_names.index(target)
            self.list_presets.selection_clear(0, "end")
            self.list_presets.selection_set(index)
            self.list_presets.see(index)
            self._show_preset(target)

    def _show_preset(self, name: str) -> None:
        try:
            preset = presets.get_preset(name)
        except KeyError:
            return
        kind = ("built-in (read-only — changes are saved as your own preset "
                "with the same name)" if presets.is_builtin(name)
                else "your own preset")
        self.label_preset.configure(
            text=f"{name} — {kind}\n{presets.describe(name, preset)}\n"
                 f"style {preset.css.style_id or 'catalogue default'}")

    def _selected_preset(self) -> str | None:
        selection = self.list_presets.curselection()
        if not selection:
            return None
        index = selection[0]
        return self.preset_names[index] if index < len(self.preset_names) else None

    def _sync_preset_strips(self, applied: str | None = None) -> None:
        """List the print set-up presets on each tab; `applied` clears '· modified'."""
        names = presets.all_presets()          # includes custom and built-ins
        for strip in self.preset_strips.values():
            strip.set_presets(names)
            strip.mark(applied)

    def preset_apply(self, name: str | None = None) -> None:
        """Load *every* value of a preset into the form (inputs and folder stay)."""
        name = name or self._selected_preset()
        if not name:
            return
        try:
            chosen = presets.get_preset(name)
        except KeyError:
            return
        self._collect()
        locked = self._locked_text()
        self.job = self._bind_job(presets.apply_to_job(self.job, chosen))
        self._last_preset = name
        self.var_mode.set(self.job.mode)
        self._load_styles(self.var_style_filter.get())      # style_dir/font_dir may differ
        self.forms_refresh()
        kept = self._apply_locks(locked)
        # a tab picker (or the sidebar list) applied the preset: clear the badges
        self._applying_preset = True
        try:
            for tab, strip in self.preset_strips.items():
                form = self.forms[tab]
                self._output_snapshot[tab] = {
                    k: str(v.get()) for k, v in form.vars.items()}
                strip.mark(name)
        finally:
            self._applying_preset = False
        self._select_current_style()
        self._maybe_refresh_swatch(self.current_style_id())
        self._show_preset(name)
        self.log.write(f"Preset loaded: {name} ({presets.describe(name, chosen)})")
        if kept:
            self.log.write(f"kept pinned: {', '.join(kept)}", "warn")
        self._schedule_plan(immediate=True)

    def preset_update(self, name: str | None = None) -> None:
        """Write the current form values back into the selected preset."""
        name = name or self._selected_preset()
        if not name:
            messagebox.showinfo("mdprint",
                                "Pick a preset on the left first.")
            return
        self._collect()
        if presets.is_builtin(name) and not messagebox.askyesno(
                "mdprint",
                f"„{name}” is a built-in preset.\n\nYour values are saved as your own "
                f"preset with the same name and shadow the "
                f"built-in preset. Continue?"):
            return
        path = presets.save_preset(name, self.job)
        self._last_preset = name
        self._refresh_presets(select=name)
        self.log.write(f"Preset updated: {name} → {path}", "ok")
        self.var_status.set(f"Preset saved: {name}")

    def preset_save_as(self) -> None:
        self._collect()
        name = simpledialog.askstring(
            "Save preset", "Preset name:",
            initialvalue=f"{self.job.mode}-{self.job.sheet.paper.lower()}")
        if not name or not name.strip():
            return
        path = presets.save_preset(name.strip(), self.job)
        self._last_preset = name.strip()
        self._refresh_presets(select=self._last_preset)
        self.log.write(f"Preset saved: {self._last_preset} → {path}", "ok")

    def preset_rename(self) -> None:
        name = self._selected_preset()
        if not name:
            return
        if presets.is_builtin(name) and name not in presets.user_presets():
            messagebox.showinfo("mdprint", "Built-in presets cannot be renamed — "
                                           "use “Save as…”.")
            return
        new = simpledialog.askstring("Rename", "New name:", initialvalue=name)
        if not new or not new.strip() or new.strip() == name:
            return
        try:
            presets.rename_preset(name, new.strip())
        except Exception as exc:
            messagebox.showerror("mdprint", str(exc))
            return
        self._refresh_presets(select=new.strip())
        self.log.write(f"Preset renamed: {name} → {new.strip()}", "ok")

    def preset_delete(self) -> None:
        name = self._selected_preset()
        if not name:
            return
        if not messagebox.askyesno("mdprint", f"Delete preset “{name}”?"):
            return
        if presets.delete_preset(name):
            self.log.write(f"Preset deleted: {name}", "ok")
        else:
            self.log.write(f"„{name}” is a built-in preset and stays.", "warn")
        self._refresh_presets()

    def preset_import(self) -> None:
        path = filedialog.askopenfilename(title="Import presets",
                                          filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            touched = presets.import_presets(path)
        except Exception as exc:
            messagebox.showerror("mdprint", f"Import failed: {exc}")
            return
        self._refresh_presets(select=touched[0] if touched else None)
        self.log.write(f"{len(touched)} preset(s) imported: "
                       f"{', '.join(touched) or '—'}", "ok")

    def preset_export(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Export presets", defaultextension=".json",
            initialfile="mdprint-presets.json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            out = presets.export_presets(path)
        except Exception as exc:
            messagebox.showerror("mdprint", f"Export failed: {exc}")
            return
        self.log.write(f"Presets exported: {out}", "ok")

    def preset_open_folder(self) -> None:
        path = presets.store_path().parent
        path.mkdir(parents=True, exist_ok=True)
        try:
            render.open_with_default_app(path)
        except Exception as exc:
            self.log.write(f"Folder not opened: {exc}", "warn")

    def _note_recent(self, path: str) -> None:
        """Remember up to 8 recently opened Markdown files (newest first)."""
        try:
            recent = theme.load_settings().get("recent", [])
            recent = [r for r in recent if r != path and Path(r).is_file()][:7]
            theme.save_settings({"recent": [path, *recent]})
            self._rebuild_recent()
        except Exception as exc:
            self.log.write(f"Recent list not updated: {exc}", "warn")

    def _rebuild_recent(self) -> None:
        recent = [r for r in theme.load_settings().get("recent", []) if Path(r).is_file()]
        menu = getattr(self, "_recent_menu", None)
        if menu is None:
            return
        menu.delete(0, "end")
        if not recent:
            menu.add_command(label="(none yet)", state="disabled")
        for path in recent:
            menu.add_command(label=Path(path).name, command=lambda p=path: self.add_input(p))

    def _recent_pdf(self) -> Path | None:
        """Newest print PDF belonging to the current inputs (fallback: last build)."""
        if self.last_results and Path(self.last_results[-1].print_pdf).is_file():
            return Path(self.last_results[-1].print_pdf)
        candidates: list[Path] = []
        for src in self.job.inputs:
            folder = Path(self.job.output_dir) if self.job.output_dir else Path(src).parent
            if folder.is_dir():
                # the reading copy (_Leseseiten.pdf, historically "Reading pages") is
                # written *after* the imposed sheet, so without this it would win the
                # mtime race and Ctrl+O/the preview would open the reading copy
                candidates += [p for p in folder.glob(f"{Path(src).stem}*.pdf")
                               if not p.stem.endswith("_Leseseiten")
                               and not p.stem.endswith("Reading pages")]
        if not candidates:
            return None
        return max(candidates, key=lambda p: p.stat().st_mtime)

