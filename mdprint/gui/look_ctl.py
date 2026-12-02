"""The style catalogue, the pickers and the style-sample prewarm.

Part of `MdprintGui` (see `app.py`), split out whole: the style list and
filter, the style/font pickers, the look presets and the background
style-sample prewarm.  The methods use `self.*` exactly as they did inside
the one class (a move, not a rewrite).
"""
from __future__ import annotations

import tkinter as tk

from .. import presets
from .. import swatch as swatchlib
from ..styles import get_style, load_styles
from ..tui import fields as F
from ._state import GuiState
from .const import FILTER_DEBOUNCE_MS
from .fontpicker import FontPicker
from .widgets import StylePicker


class LookMixin(GuiState):

    """LookMixin — see docs; part of `MdprintGui`.

    The methods use `self.*` exactly as they did inside the one
    class, so behaviour is unchanged by the move.
    """

    # ------------------------------------------------------------------ styles
    def _schedule_style_filter(self) -> None:
        """Debounce the style-list rebuild (it rebuilds the whole tree, per keystroke)."""
        if self._filter_timer is not None:
            try:
                self.after_cancel(self._filter_timer)
            except tk.TclError:
                pass                      # the debounce already fired
        self._filter_timer = self.after(
            FILTER_DEBOUNCE_MS, lambda: self._load_styles(self.var_style_filter.get()))

    def _load_styles(self, needle: str = "") -> None:
        try:
            self.style_list = load_styles(self.job.css.style_dir or None)
        except Exception as exc:
            self.log.write(f"Styles could not be loaded: {exc}", "err")
            self.style_list = []
        self.tree_styles.delete(*self.tree_styles.get_children())
        needle = (needle or "").strip().lower()
        self._style_ids: list[str] = []
        families: dict[str, str] = {}
        for style in self.style_list:
            hay = f"{style.id} {style.name} {style.family} {' '.join(style.tags)}".lower()
            if needle and needle not in hay:
                continue
            parent = families.get(style.family)
            if parent is None:
                parent = self.tree_styles.insert("", "end", text=style.family or "—",
                                                 open=True)
                families[style.family] = parent
            self.tree_styles.insert(parent, "end", iid=style.id, text=style.name)
            self._style_ids.append(style.id)
        self._select_current_style()

    def _select_current_style(self) -> None:
        target = self.job.css.style_id
        for parent in self.tree_styles.get_children(""):
            if target in self.tree_styles.get_children(parent):
                self.tree_styles.selection_set(target)
                self.tree_styles.see(target)
                self._show_style(target)
                return

    def _show_style(self, style_id: str) -> None:
        try:
            style = get_style(style_id, self.job.css.style_dir or None)
        except Exception:
            return
        self.label_style.configure(
            text=f"{style.name} ({style.family})\n{style.description}\n"
                 f"{style.id} · base {style.base_pt():.2f} pt · reference {style.ref} · "
                 f"Use: {style.usage}")

    def on_style_select(self) -> None:
        selection = self.tree_styles.selection()
        if not selection:
            return
        self.apply_style(selection[0], from_tree=True)

    # ------------------------------------------------------------------ swatches
    def current_style_id(self) -> str:
        return self.job.css.style_id or (self.style.id if self.style else "")











    def open_font_picker(self, key: str | None = None) -> None:
        """Open the font browser (one per window); `key` says which field asked."""
        role = "code" if key == "content.mono_font" else "body"
        picker = getattr(self, "_font_picker", None)
        try:
            if picker is not None and picker.winfo_exists():
                picker.var_role.set(role)
                picker.lift()
                picker.entry.focus_set()
                return
        except tk.TclError:
            pass                          # the picker window is gone; a fresh one is opened below
        self._font_picker = FontPicker(self, on_apply=self.apply_font, role=role,
                                       font_dir=self.job.css.font_dir or "")

    def apply_font(self, role: str, stack: str) -> None:
        """Write a picked font stack into the body or monospace field (and replan)."""
        key = "content.mono_font" if role == "code" else "content.body_font"
        # ask the field table which block owns it — the section layout gets re-cut
        field = F.FIELDS_BY_KEY.get(key)
        form = self.forms.get(field.tab if field is not None else "Body text")
        if form is None or key not in form.vars:
            self.log.write(f"Font ({role}): {stack} — no {key} field in the sidebar", "warn")
            return
        form.vars[key].set(stack)              # the field's trace schedules the plan
        self.log.write(f"Font ({'code' if role == 'code' else 'body text'}): {stack}", "dim")

    def open_style_picker(self) -> None:
        """Open the swatch gallery so styles can be compared side by side."""
        picker = getattr(self, "_picker", None)
        try:
            if picker is not None and picker.winfo_exists():
                picker.lift()
                return
        except tk.TclError:
            pass                          # the gallery is gone; a fresh one is opened below
        self._picker = StylePicker(self, self.style_list,
                                   cached=lambda sid: self.swatch_path_for(sid, tier="catalogue"),
                                   request=lambda sid, listener=None: self.request_swatch(
                                       sid, listener, tier="catalogue"),
                                   current=self.current_style_id(),
                                   on_apply=self.apply_style)
        if self.var_swatch_prewarm.get():
            self._picker.render_missing()
        self.log.write("Style picker open — samples are drawn on demand.")

    def apply_style(self, style_id: str, *, from_tree: bool = False) -> None:
        """Make `style_id` the job's style (shared by the tree and the gallery)."""
        if not style_id or style_id == self.job.css.style_id and from_tree:
            return
        self.job.css.style_id = style_id
        self.style = get_style(style_id, self.job.css.style_dir or None)
        self.forms["Style"].vars["css.style_id"].set(style_id)
        self._show_style(style_id)
        if not from_tree:
            self._select_current_style()
        self._maybe_refresh_swatch(style_id)
        self._schedule_plan(immediate=True)

    def _maybe_prewarm(self) -> None:
        """Queue swatch renders for every style — explicit click only.

        Ticking “prepare all” (or the menu item) renders the missing samples once
        through the single swatch worker.  Nothing calls this automatically any more:
        16 browser runs in the background is exactly what made the app feel slow.
        """
        if not self.var_swatch_prewarm.get() or not self.style_list:
            return
        try:
            job = presets.capture(self.job)
            keys = tuple(swatchlib.swatch_key(job, s.id) for s in self.style_list)
            missing = [s for s in self.style_list if self.swatch_path_for(s.id) is None]
        except Exception as exc:
            self.log.write(f"Style samples not started: {exc}", "warn")
            return
        if not missing or self._prewarm_key == repr(keys):
            return
        self._prewarm_key = repr(keys)
        self._prewarm_batch = len(missing)
        for style in missing:
            self.request_swatch(style.id)
        self.log.write(f"Style samples: {len(missing)} of {len(self.style_list)} styles "
                       f"are being rendered in the background …", "dim")

