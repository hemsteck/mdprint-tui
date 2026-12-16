"""Preset cluster for the main window: save, load, import, export, and the
recent-jobs list.

Part of `MdprintGui`, split out because it is a coherent cluster (see the class
docstring in `app.py`).  The methods use `self.*` exactly as they did inside the
one class, so this is a move, not a rewrite.
"""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .. import presets, render
from ..preset_scope import compose
from . import theme
from ._state import GuiState


class PresetsMixin(GuiState):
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
            skipped = ", ".join(name for name, _why in presets.LAST_SKIPPED[:3])
            more = "" if len(presets.LAST_SKIPPED) <= 3 else f" (+{len(presets.LAST_SKIPPED) - 3})"
            self.log.write(f"Presets skipped, could not be read: {skipped}{more} — "
                           f"{presets.LAST_SKIPPED[0][1]}", "warn")
        self._catalog = store
        self.preset_names = list(store)
        for group, listing in self.preset_lists.items():
            previous = self._selected_preset(group)
            names = [name for name, recipe in store.items()
                     if presets.kind_of(job=recipe) in (group, "both")]
            self.preset_names_by_kind[group] = names
            listing.delete(0, "end")
            for name in names:
                listing.insert("end", name + ("" if presets.is_builtin(name) else "  *"))
            if previous in names:
                listing.selection_set(names.index(previous))
        self._sync_preset_strips()
        if select in store:
            self._choose_preset(self._kind(select), select)
        else:
            self._update_comparison()

    def _kind(self, name):
        kind = presets.kind_of(job=self._catalog.get(name))
        return self._preset_group if kind == "both" else kind

    def _preset_tab_changed(self, event):
        self._on_preset_select(("output", "format")[self.preset_tabs.index("current")])

    def _on_preset_select(self, group):
        self._preset_group = group
        self._update_comparison()

    def _choose_preset(self, group, name):
        names = self.preset_names_by_kind[group]
        if name not in names:
            return
        self.preset_tabs.select(("output", "format").index(group))
        listing = self.preset_lists[group]
        listing.selection_clear(0, "end")
        listing.selection_set(names.index(name))
        listing.see(names.index(name))
        self._on_preset_select(group)

    def _selected_preset(self, group=None):
        group = group or self._preset_group
        selection = self.preset_lists[group].curselection()
        names = self.preset_names_by_kind.get(group, ())
        return names[selection[0]] if selection and selection[0] < len(names) else None

    def _update_comparison(self, *, collected=False):
        name = self._selected_preset()
        if not name:
            self.label_preset.configure(text="Select a preset")
            return []
        if not self._valid():
            self.label_preset.configure(text="Correct highlighted fields")
            return []
        if not collected:
            self._collect()
        _, changes = compose(self.job, self._catalog[name], self._preset_group, self.locks)
        blocked = sum(c.pinned for c in changes)
        self.label_preset.configure(text=f"{len(changes) - blocked} changes · {blocked} pinned")
        return changes

    def preset_details(self):
        name = self._selected_preset()
        if not name or not self._valid():
            return
        changes = self._update_comparison()
        dialog = tk.Toplevel(self.winfo_toplevel())
        dialog.title(f"Compare current settings with {name}")
        dialog.transient(self.winfo_toplevel())
        table = ttk.Treeview(dialog, columns=("Setting", "Current", "Preset", "Action"),
                             show="headings", height=min(16, max(3, len(changes))))
        for heading, width in zip(table["columns"], (230, 160, 160, 100)):
            table.heading(heading, text=heading)
            table.column(heading, width=width)
        for change in changes:
            table.insert("", "end", values=(change.key, str(change.before), str(change.after),
                                            "Keep pinned" if change.pinned else "Replace"))
        scroll = ttk.Scrollbar(dialog, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(fill="both", expand=True)
        ttk.Button(dialog, text="Close", command=dialog.destroy).pack(pady=5)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()

    def _sync_preset_strips(self):
        for strip in self.preset_strips.values():
            strip.set_presets(self.preset_names_by_kind["output"])
            strip.mark(self._applied.get("output"))

    def preset_apply(self, name=None, group=None):
        name = name or self._selected_preset()
        if not name or not self._valid():
            return
        if name not in self._catalog:
            self._refresh_presets()
        group = group or self._kind(name)
        if name not in self.preset_names_by_kind[group]:
            return
        job, changes = compose(self._collect(), self._catalog[name], group, self.locks)
        self._applying_preset = True
        try:
            if group == "format":
                from ..styles import get_style
                style = get_style(job.effective_style_id(), job.css.style_dir or None)
                job.css.style_id = job.style_id = style.id
            self._bind_job(job)
            self._last_preset = self._applied[group] = name
            self.var_mode.set(job.mode)
            self.forms_refresh()
            if group == "format":
                self._select_current_style()
                self._maybe_refresh_swatch(self.current_style_id())
            else:
                for tab, strip in self.preset_strips.items():
                    self._output_snapshot[tab] = {
                        k: str(v.get()) for k, v in self.forms[tab].vars.items()}
                    strip.mark(name)
            self._choose_preset(group, name)
        finally:
            self._applying_preset = False
        self.log.write(f"Preset loaded: {name}")
        kept = [change.key for change in changes if change.pinned]
        if kept:
            self.log.write(f"kept pinned: {', '.join(kept)}", "warn")
        self._schedule_plan(immediate=True)

    def _write_preset(self, name, group):
        try:
            path = presets.save_preset(name, self.job, group)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Save preset", str(exc), parent=self.winfo_toplevel())
            return
        self._last_preset = name
        self._refresh_presets(select=name)
        self.log.write(f"Preset saved: {name} → {path}", "ok")
        self.var_status.set(f"Preset saved: {name}")

    def preset_update(self, name: str | None = None) -> None:
        """Write the current form values back into the selected preset."""
        name = name or self._selected_preset()
        if not name:
            messagebox.showinfo("mdprint",
                                "Pick a preset on the left first.")
            return
        if not self._valid():
            return
        self._collect()
        if presets.is_builtin(name) and not messagebox.askyesno(
                "mdprint",
                f"„{name}” is a built-in preset.\n\nYour values are saved as your own "
                f"preset with the same name and shadow the "
                f"built-in preset. Continue?"):
            return
        self._write_preset(name, self._kind(name))

    def preset_save_as(self) -> None:
        if not self._valid():
            return
        self._collect()
        layout = self._preset_group == "output"
        name = simpledialog.askstring(
            "Save imposition" if layout else "Save style preset", "Preset name:",
            initialvalue=f"{self.job.mode}-{self.job.sheet.paper.lower()}" if layout else
            f"{self.job.content.columns}-column")
        if name and name.strip():
            self._write_preset(name.strip(), self._preset_group)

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

