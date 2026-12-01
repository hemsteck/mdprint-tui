"""Font browser: search the installed fonts, star favourites, apply to body or code.

One dialog serves both font fields of the *Body text* section.  It is deliberately
non-modal (the preview behind it keeps updating while you try faces) and there is only
ever one instance per window.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .. import fonts

SHOW_CHOICES = ("All fonts", "★ Favourites", "Monospace", "Serif", "Sans-serif",
                "Script / display", "Font folder")
STAR = "★"
SAMPLES = (("Aa Bb Cc  0123456789", 20),
           ("The quick brown fox jumps over the lazy dog.", 11),
           ("Größe äöüß · € § ¶ → ✓ · {code} [ ] ( ) <>", 10))


class FontPicker(tk.Toplevel):
    """`on_apply(role, stack)` is called with role ``"body"`` or ``"code"``."""

    def __init__(self, master, *, on_apply, font_dir: str = "", role: str = "body"):
        super().__init__(master)
        self.title("Fonts — search, installed, favourites")
        self.transient(master)
        self.geometry("720x560")
        self.minsize(560, 420)
        self.on_apply = on_apply
        self.font_dir = font_dir
        self._timer: str | None = None
        self._rows: list[fonts.Family] = []
        self._preview_font = tkfont.Font(root=self, family="TkDefaultFont", size=20)

        self.var_query = tk.StringVar()
        self.var_show = tk.StringVar(value=SHOW_CHOICES[0])
        self.var_role = tk.StringVar(value=role if role in ("body", "code") else "body")
        self.var_count = tk.StringVar()
        self.var_status = tk.StringVar()
        self._build()
        self.populate()
        self.entry.focus_set()
        self.bind("<Escape>", lambda _e: self.destroy())

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        top = ttk.Frame(self, padding=(8, 8, 8, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Search").pack(side="left")
        self.entry = ttk.Entry(top, textvariable=self.var_query, width=28)
        self.entry.pack(side="left", padx=(6, 10))
        ttk.Label(top, text="Show").pack(side="left")
        combo = ttk.Combobox(top, textvariable=self.var_show, state="readonly",
                             values=SHOW_CHOICES, width=16)
        combo.pack(side="left", padx=(6, 10))
        ttk.Button(top, text="Rescan", width=8, command=self.rescan).pack(side="left")
        ttk.Label(top, textvariable=self.var_count, style="Hint.TLabel").pack(side="right")
        self.var_query.trace_add("write", lambda *_: self._debounce())
        combo.bind("<<ComboboxSelected>>", lambda _e: self._on_show())
        self.bind("<Control-f>", lambda _e: (self.entry.focus_set(),
                                             self.entry.select_range(0, "end")))
        self.bind("<Control-d>", lambda _e: self.toggle_favourite())

        body = ttk.Frame(self, padding=(8, 0, 8, 0))
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("star", "family", "kind"),
                                 show="headings", selectmode="browse", height=12)
        self.tree.heading("star", text=STAR)
        self.tree.heading("family", text="Family")
        self.tree.heading("kind", text="Type")
        self.tree.column("star", width=30, anchor="center", stretch=False)
        self.tree.column("family", width=380)
        self.tree.column("kind", width=120)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.tag_configure("missing", foreground="#8a5a00")   # was #999999: 2.6:1
        self.tree.tag_configure("folder", foreground="#134e8e")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Button-1>", self._on_click, add="+")
        self.tree.bind("<Return>", lambda _e: self.apply())
        self.tree.bind("<space>", lambda _e: (self.toggle_favourite(), "break")[1])
        self.entry.bind("<Down>", lambda _e: self._focus_list())
        self.entry.bind("<Return>", lambda _e: self._focus_list())

        preview = ttk.LabelFrame(self, text="Preview", padding=8)
        preview.pack(fill="x", padx=8, pady=(8, 0))
        self.sample_labels = []
        for text, size in SAMPLES:
            label = ttk.Label(preview, text=text, anchor="w")
            label.pack(fill="x")
            self.sample_labels.append((label, size))
        self.var_stack = tk.StringVar()
        ttk.Label(preview, textvariable=self.var_stack, style="Hint.TLabel").pack(
            fill="x", pady=(4, 0))

        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        self.btn_fav = ttk.Button(bar, text=f"{STAR} Add to favourites", width=22,
                                  command=self.toggle_favourite)
        self.btn_fav.pack(side="left")
        ttk.Label(bar, text="  Use for").pack(side="left")
        ttk.Radiobutton(bar, text="Body text", value="body",
                        variable=self.var_role).pack(side="left", padx=(6, 0))
        ttk.Radiobutton(bar, text="Code", value="code",
                        variable=self.var_role).pack(side="left", padx=(6, 6))
        ttk.Button(bar, text="Apply", width=10, command=self.apply).pack(side="left")
        ttk.Button(bar, text="Close", width=10, command=self.destroy).pack(side="right")
        ttk.Label(self, textvariable=self.var_status, style="Hint.TLabel",
                  padding=(8, 0, 8, 6)).pack(fill="x")

    # ------------------------------------------------------------------ content
    def _pool(self) -> list[fonts.Family]:
        show = self.var_show.get()
        installed = fonts.installed()
        if show == "Font folder":
            return fonts.folder_families(self.font_dir)
        if show == "★ Favourites":
            return fonts.favourite_families()
        folder = fonts.folder_families(self.font_dir)
        return installed + [f for f in folder
                            if f.name.lower() not in {i.name.lower() for i in installed}]

    def populate(self, keep: str | None = None) -> None:
        show = self.var_show.get()
        kinds = {"Serif": "serif", "Sans-serif": "sans-serif"}
        pool = self._pool()
        if show == "Monospace":
            rows = fonts.search(self.var_query.get(), families=pool, mono=True)
        elif show in kinds:
            rows = fonts.search(self.var_query.get(), families=pool, kind=kinds[show])
        elif show == "Script / display":
            rows = [f for f in fonts.search(self.var_query.get(), families=pool)
                    if f.kind in ("cursive", "fantasy")]
        else:
            rows = fonts.search(self.var_query.get(), families=pool)
        self._rows = rows
        stars = {n.lower() for n in fonts.favourite_names()}
        self.tree.delete(*self.tree.get_children())
        for index, fam in enumerate(rows):
            tags = {"missing": ("missing",), "folder": ("folder",)}.get(fam.source, ())
            kind = fam.kind + (" · mono" if fam.mono and fam.kind != "monospace" else "")
            if fam.source == "missing":
                kind = "not installed"
            elif fam.source == "folder":
                kind += " · font folder"
            self.tree.insert("", "end", iid=str(index), tags=tags, values=(
                STAR if fam.name.lower() in stars else "", fam.name, kind))
        total = len(pool)
        self.var_count.set(f"{len(rows)} of {total} fonts · {len(stars)} favourite"
                           f"{'' if len(stars) == 1 else 's'}")
        target = keep or ""
        for index, fam in enumerate(rows):
            if target and fam.name == target:
                self.tree.selection_set(str(index))
                self.tree.see(str(index))
                break
        else:
            if rows:
                self.tree.selection_set("0")
        if not rows:
            self.var_status.set("No font matches — clear the search or change 'Show'.")
        self._on_select()            # do not wait for Tk's asynchronous selection event

    def _debounce(self) -> None:
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(90, self.populate)

    def _on_show(self) -> None:
        if self.var_show.get() == "Monospace":
            self.var_role.set("code")           # browsing monospace fonts means code
        elif self.var_show.get() in ("Serif", "Sans-serif"):
            self.var_role.set("body")
        self.populate()

    def rescan(self) -> None:
        fonts.installed(refresh=True)
        self.populate(self.selected_name())
        self.var_status.set("Installed fonts re-read.")

    # ------------------------------------------------------------------ selection
    def selected(self) -> fonts.Family | None:
        picked = self.tree.selection()
        if not picked:
            return None
        try:
            return self._rows[int(picked[0])]
        except (ValueError, IndexError):
            return None

    def selected_name(self) -> str | None:
        fam = self.selected()
        return fam.name if fam else None

    def _on_select(self) -> None:
        fam = self.selected()
        starred = bool(fam and fonts.is_favourite(fam.name))
        self.btn_fav.configure(text=f"{STAR} Remove favourite" if starred
                               else f"{STAR} Add to favourites",
                               state="normal" if fam else "disabled")
        if not fam:
            self.var_stack.set("")
            return
        usable = fam.source != "missing"
        family = fam.name if usable else "TkDefaultFont"
        for label, size in self.sample_labels:
            try:
                label.configure(font=tkfont.Font(root=self, family=family, size=size))
            except tk.TclError:
                pass                     # Tk rejected the face; the sample keeps its default
        self.var_stack.set(f"CSS: {fam.stack}" + ("" if usable
                                                   else "   —   not installed on this PC"))

    def _on_click(self, event) -> None:
        """A click on the star column toggles the favourite."""
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) != "#1":
            return
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
            self.after_idle(self.toggle_favourite)

    def _on_double(self, event) -> None:
        if self.tree.identify_column(event.x) != "#1":
            self.apply()

    def _focus_list(self) -> str:
        self.tree.focus_set()
        if not self.tree.selection() and self._rows:
            self.tree.selection_set("0")
        return "break"

    # ------------------------------------------------------------------ actions
    def toggle_favourite(self) -> None:
        fam = self.selected()
        if not fam:
            return
        now = fonts.toggle_favourite(fam.name)
        self.var_status.set(f"{fam.name} {'added to' if now else 'removed from'} favourites.")
        self.populate(fam.name)

    def apply(self) -> None:
        fam = self.selected()
        if not fam:
            return
        if fam.source == "missing":
            self.var_status.set(f"{fam.name} is not installed — it would fall back to the "
                                "generic family.")
        role = self.var_role.get()
        self.on_apply(role, fam.stack)
        self.var_status.set(f"{fam.name} → {'body text' if role == 'body' else 'code'}.")
