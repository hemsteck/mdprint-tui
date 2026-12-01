"""Window themes for the Tk front end: *Light* (default) and *Dark*.

Both themes are drawn by the app (no dependence on the Windows theme engine), so
the GUI looks the same everywhere.  `apply(root, name)` re-themes the ttk
styles, the option database (for widgets created later), the named fonts and —
because the app paints several panes with literal colours — walks the widget
tree and swaps those literals between the two palettes.  Light is the baseline:
widgets are born with the light literals, and the dark walk remembers what each
widget looked like (``widget.__dict__["_mdp_native"]``) so switching back
restores the exact light values.

The choice is remembered in ``gui.json`` (``MDPRINT_GUI_SETTINGS`` overrides the
path, ``MDPRINT_THEME`` forces a theme).  The old Windows-native and
Windows-classic names resolve to Light, so an existing gui.json still opens.

The window's title bar belongs to the desktop (DWM) and cannot be themed from Tk.
"""
from __future__ import annotations

import json
import os
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

LIGHT = "light"
DARK = "dark"
#: id -> menu label
THEMES = {LIGHT: "Light", DARK: "Dark"}
DEFAULT = LIGHT

FONT_UI = "Segoe UI"           # single source for the chrome font family
FONT_MONO = "Consolas"         # single source for the monospace panes
#: chrome font size.  8, not ttk's 9: the options sidebar is 118 rows of label + control,
#: and the smaller size is what makes a tab fit a screenful instead of a scroll.
FONT_SIZE = 8

#: light chrome colours — the baseline every widget is born with.  A theme swap
#: retints these literals through the recolor walker.
WELL_BG = "#dcdce0"            # canvas/preview well (light grey)
CARD_BG = "#e8e8ec"            # style-gallery card
CARD_EDGE = "#c4c4ca"
LOG_BG = "#f4f4f6"             # log pane
LOG_FG = "#23262b"
TEXT_BG = "#ffffff"            # read-only text panes (geometry)
MAP_BG = "#ffffff"             # sheet map

#: light literal -> dark target (the reverse map is per-widget memory)
TO_DARK = {
    "#dcdce0": "#15181c",        # well
    "#e8e8ec": "#1f2329",        # card
    "#c4c4ca": "#393f47",        # card edge
    "#f4f4f6": "#101318",        # log bg
    "#23262b": "#d8dde4",        # log fg / caret
    "#ffffff": "#1b1e24",        # text panes / sheet map
    "#0a6fd4": "#3b8cff",        # chosen card border
    "#dce9f8": "#26314a",        # chosen card face
    "#134e8e": "#4d8fd6",        # CSS variable: setting
    "#a04a00": "#d98d5e",        # CSS variable: font missing
    "#111111": "#d8dde4",        # CSS variable: style
    "#8a8a8a": "#79828c",        # CSS variable: default
    "#ff7b72": "#ff8f88",        # log: error
    "#e3b341": "#e6c25a",        # log: warning
    "#7ee787": "#8be29b",        # log: ok
    "#6b6878": "#8b949e",
    # the readable light inks (the log tags, the font picker, the vars tree).  Their
    # dark counterparts stay bright: #ff7b72/#e3b341/#7ee787/#8b949e measured only
    # 1.4-2.8:1 on the light log background, i.e. invisible in the light theme.
    "#a4271c": "#ff8f88",
    "#8a5a00": "#e6c25a",
    "#1a7f37": "#8be29b",
    "#5a5f6a": "#8b949e",
    "#6b6f78": "#8b949e",        # log: dim
}
#: widget options that can hold one of those literals
COLOUR_OPTIONS = ("background", "foreground", "insertbackground", "highlightbackground",
                  "highlightcolor", "selectbackground", "selectforeground",
                  "activebackground", "activeforeground", "troughcolor")


# ------------------------------------------------------------------------- settings
def settings_path() -> Path:
    env = os.environ.get("MDPRINT_GUI_SETTINGS")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) / "mdprint" if base else Path.home() / ".mdprint"
    return root / "gui.json"


_SETTINGS_CACHE: dict | None = None
_SETTINGS_MTIME: float = -1.0


def load_settings() -> dict:
    """gui.json contents; re-parsed only when the file changed on disk.

    The GUI calls this on the startup path (sidebar restore, theme, variables
    sort) — a JSON file read there is measured against the startup budget, so
    the parsed result is cached and refreshed on an mtime change instead of
    parsing the same file several times during construction.
    """
    global _SETTINGS_CACHE, _SETTINGS_MTIME
    path = settings_path()
    try:
        mtime = path.stat().st_mtime
    except OSError:
        _SETTINGS_CACHE, _SETTINGS_MTIME = None, -1.0
        return {}
    if _SETTINGS_CACHE is not None and mtime == _SETTINGS_MTIME:
        return _SETTINGS_CACHE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        data = {}
    _SETTINGS_CACHE, _SETTINGS_MTIME = data, mtime
    return data


def save_settings(update: dict) -> None:
    data = load_settings()
    data.update(update)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def normalise(name: str | None) -> str:
    """Accept ids and labels; anything unknown falls back to the light theme.

    The removed Windows-native (`native`, `vista`) and Windows-classic
    (`classic`, `win2000`, …) themes resolve to Light so an old gui.json still
    opens.
    """
    key = (name or "").strip().lower()
    if key in THEMES:
        return key
    for theme_id, label in THEMES.items():
        if key == label.lower():
            return theme_id
    return {"native": LIGHT, "windows (native)": LIGHT, "vista": LIGHT,
            "classic": LIGHT, "windows-classic": LIGHT, "win2000": LIGHT,
            "win98": LIGHT, "default": LIGHT}.get(key, DEFAULT)


def saved_theme() -> str:
    """Environment beats the saved choice, which beats the default."""
    return normalise(os.environ.get("MDPRINT_THEME") or load_settings().get("theme"))


def remember(name: str) -> None:
    save_settings({"theme": normalise(name)})


# ------------------------------------------------------------------------- applying
def _named_fonts(family: str, size: int) -> None:
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(name).configure(family=family, size=size)
        except tk.TclError:
            pass                     # this Tk build does not provide every named font


def _theme_engine(style: ttk.Style) -> str:
    """A ttk engine that honours background colours (clam/alt on Windows)."""
    for candidate in ("clam", "alt"):
        if candidate in style.theme_names():
            return candidate
    return style.theme_use()


def _style_light(root: tk.Misc, style: ttk.Style) -> None:
    style.theme_use(_theme_engine(style))
    _named_fonts(FONT_UI, FONT_SIZE)
    ui = (FONT_UI, FONT_SIZE)
    bg = "#e6e6ea"              # chrome face (between the lit panes)
    panel = "#f0f0f4"           # buttons, notebook tabs
    field = "#ffffff"           # entry/list fields
    fg = "#202329"
    accent = "#0a58c8"          # selection / focus
    root.option_add("*Font", ui)
    root.option_add("*Background", bg)
    root.option_add("*Foreground", fg)
    root.option_add("*selectBackground", accent)
    root.option_add("*selectForeground", "#ffffff")
    root.option_add("*activeBackground", accent)
    root.option_add("*activeForeground", "#ffffff")
    root.option_add("*Entry.background", field)
    root.option_add("*Listbox.background", field)
    root.option_add("*Text.background", TEXT_BG)
    root.option_add("*Menu.background", "#f0f0f4")
    root.option_add("*Menu.foreground", fg)
    root.option_add("*Menu.activeBackground", accent)
    root.option_add("*Menu.activeForeground", "#ffffff")
    style.configure(".", background=bg, foreground=fg, font=ui,
                    bordercolor="#b8b8c0", darkcolor="#c6c6cc", lightcolor="#f8f8fc",
                    troughcolor="#d4d4da", focuscolor=accent, selectbackground=accent,
                    selectforeground="#ffffff", fieldbackground=field)
    style.map(".", foreground=[("disabled", "#9a9aa2")],
              background=[("disabled", bg)])
    style.configure("TButton", background=panel, relief="raised", padding=(8, 2))
    style.map("TButton", relief=[("pressed", "sunken"), ("!pressed", "raised")],
              background=[("active", "#e2e2e8")])
    style.configure("Accent.TButton", font=(FONT_UI, 10, "bold"))
    style.configure("TCheckbutton", background=bg, foreground=fg)
    style.configure("TRadiobutton", background=bg, foreground=fg)
    style.configure("TLabel", background=bg, foreground=fg)
    style.configure("TFrame", background=bg)
    style.configure("TLabelframe", background=bg, relief="groove")
    style.configure("TLabelframe.Label", background=bg, foreground=fg)
    # the *element* value of the ttk theme wins over `configure` for these two options
    # (lookup returned the theme's #9e9a91 while configure said the accent), so the
    # selection pair goes in a map: maps beat element defaults, and selected text has
    # to be legible.  Verified by reading it back with `lookup`.
    for _style in ("TEntry", "TCombobox", "Treeview"):
        style.map(_style, selectbackground=[("!disabled", accent)],
                  selectforeground=[("!disabled", "#ffffff")])
    style.configure("TEntry", fieldbackground=field, foreground=fg, relief="sunken",
                    selectbackground=accent, selectforeground="#ffffff")
    style.configure("TCombobox", fieldbackground=field, background=panel, foreground=fg,
                    selectbackground=accent, selectforeground="#ffffff",
                    arrowcolor=fg)
    style.map("TCombobox", fieldbackground=[("readonly", field)],
              foreground=[("readonly", fg)])
    style.configure("TNotebook", background=bg, tabmargins=(2, 3, 2, 0))
    style.configure("TNotebook.Tab", background=panel, padding=(8, 2))
    style.map("TNotebook.Tab", background=[("selected", bg)])
    style.configure("TPanedwindow", background=bg)
    style.configure("TScrollbar", background=panel, troughcolor="#d4d4da", arrowcolor=fg)
    style.configure("Vertical.TScrollbar", arrowsize=14, background=panel,
                    troughcolor="#dcdce2", bordercolor="#b8b8c0", arrowcolor=fg)
    style.configure("Horizontal.TScrollbar", arrowsize=14, background=panel,
                    troughcolor="#dcdce2", arrowcolor=fg)
    style.configure("TProgressbar", background=accent, troughcolor="#d4d4da")
    style.configure("Treeview", background=field, fieldbackground=field,
                    selectbackground=accent, selectforeground="#ffffff",
                    foreground=fg, relief="sunken", rowheight=17)
    style.map("Treeview", background=[("selected", accent)],
              foreground=[("selected", "#ffffff")])
    style.configure("Treeview.Heading", background="#dcdce2", relief="raised", padding=2)
    style.configure("Status.TLabel", foreground=fg, relief="sunken", padding=(4, 1))
    style.configure("Hint.TLabel", foreground="#5a5768")
    style.configure("Section.TLabel", font=(FONT_UI, 10, "bold"),
                    foreground="#0a58c8", padding=(0, 4, 0, 2))


def _style_dark(root: tk.Misc, style: ttk.Style) -> None:
    style.theme_use(_theme_engine(style))
    _named_fonts(FONT_UI, FONT_SIZE)
    ui = (FONT_UI, FONT_SIZE)
    opacity = "#20242a"
    panel = "#262b33"
    field = "#1b1e24"
    fg = "#d8dde4"
    accent = "#1f4e79"
    root.option_add("*Font", ui)
    root.option_add("*Background", opacity)
    root.option_add("*Foreground", fg)
    root.option_add("*selectBackground", accent)
    root.option_add("*selectForeground", "#ffffff")
    root.option_add("*activeBackground", accent)
    root.option_add("*activeForeground", "#ffffff")
    root.option_add("*Entry.background", field)
    root.option_add("*Listbox.background", field)
    root.option_add("*Text.background", "#101318")
    root.option_add("*Menu.background", "#20242a")
    root.option_add("*Menu.foreground", fg)
    root.option_add("*Menu.activeBackground", accent)
    root.option_add("*Menu.activeForeground", "#ffffff")
    style.configure(".", background=opacity, foreground=fg, font=ui,
                    bordercolor="#3a414d", darkcolor="#2a3038", lightcolor="#3a414d",
                    troughcolor="#2a3038", focuscolor=fg, selectbackground=accent,
                    selectforeground="#ffffff", fieldbackground=field)
    style.map(".", foreground=[("disabled", "#6b7280")],
              background=[("disabled", opacity)])
    style.configure("TButton", background=panel, relief="raised", padding=(8, 2))
    style.map("TButton", relief=[("pressed", "sunken"), ("!pressed", "raised")],
              background=[("active", "#2f3640")])
    style.configure("Accent.TButton", font=(FONT_UI, 10, "bold"))
    style.configure("TCheckbutton", background=opacity, foreground=fg)
    style.configure("TRadiobutton", background=opacity, foreground=fg)
    style.configure("TLabel", background=opacity, foreground=fg)
    style.configure("TFrame", background=opacity)
    style.configure("TLabelframe", background=opacity, relief="groove")
    style.configure("TLabelframe.Label", background=opacity, foreground=fg)
    # the *element* value of the ttk theme wins over `configure` for these two options
    # (lookup returned the theme's #9e9a91 while configure said the accent), so the
    # selection pair goes in a map: maps beat element defaults, and selected text has
    # to be legible.  Verified by reading it back with `lookup`.
    for _style in ("TEntry", "TCombobox", "Treeview"):
        style.map(_style, selectbackground=[("!disabled", accent)],
                  selectforeground=[("!disabled", "#ffffff")])
    style.configure("TEntry", fieldbackground=field, foreground=fg, relief="sunken",
                    selectbackground=accent, selectforeground="#ffffff")
    style.configure("TCombobox", fieldbackground=field, background=panel, foreground=fg,
                    selectbackground=accent, selectforeground="#ffffff",
                    arrowcolor=fg)
    style.map("TCombobox", fieldbackground=[("readonly", field)],
              foreground=[("readonly", fg)])
    style.configure("TNotebook", background=opacity, tabmargins=(2, 3, 2, 0))
    style.configure("TNotebook.Tab", background=panel, padding=(8, 2))
    style.map("TNotebook.Tab", background=[("selected", opacity)])
    style.configure("TPanedwindow", background=opacity)
    style.configure("TScrollbar", background=panel, troughcolor="#2a3038", arrowcolor=fg)
    style.configure("Vertical.TScrollbar", arrowsize=14, background=panel,
                    troughcolor="#2a3038", bordercolor="#3a414d", arrowcolor=fg)
    style.configure("Horizontal.TScrollbar", arrowsize=14, background=panel,
                    troughcolor="#2a3038", arrowcolor=fg)
    style.configure("TProgressbar", background="#1f4e79", troughcolor="#1b1e24")
    style.configure("Treeview", background=field, fieldbackground=field,
                    selectbackground=accent, selectforeground="#ffffff",
                    foreground=fg, relief="sunken", rowheight=17)
    style.map("Treeview", background=[("selected", accent)],
              foreground=[("selected", "#ffffff")])
    style.configure("Treeview.Heading", background=panel, relief="raised", padding=2)
    style.configure("Status.TLabel", foreground=fg, relief="sunken", padding=(4, 1))
    style.configure("Hint.TLabel", foreground="#93a0b0")
    style.configure("Section.TLabel", font=(FONT_UI, 10, "bold"),
                    foreground="#7fb0e0", padding=(0, 4, 0, 2))


def _memory(widget: tk.Misc) -> dict:
    """What the widget looked like in light — written once, before the first dark pass."""
    return widget.__dict__.setdefault("_mdp_native", {})


def _to_dark(widget: tk.Misc) -> None:
    """Swap the app's literal colours for the dark palette, remembering the originals."""
    if isinstance(widget, ttk.Widget):
        return                       # ttk widgets follow the style, not literals
    saved = _memory(widget)
    for option in COLOUR_OPTIONS:
        try:
            value = str(widget.cget(option))
        except (tk.TclError, AttributeError):
            continue
        if value.lower() in TO_DARK:
            saved.setdefault(option, value)
            widget.configure(**{option: TO_DARK[value.lower()]})
    if isinstance(widget, (tk.Canvas, tk.Text, tk.Listbox)):
        for option, wanted in (("relief", "sunken"), ("borderwidth", 1)):
            try:
                saved.setdefault(option, str(widget.cget(option)))
                widget.configure(**{option: wanted})
            except tk.TclError:
                pass                     # the widget does not carry this option
    if isinstance(widget, tk.Text):
        for tag in widget.tag_names():
            value = str(widget.tag_cget(tag, "foreground"))
            if value.lower() in TO_DARK:
                saved.setdefault("_tags", {}).setdefault(tag, value)
                widget.tag_configure(tag, foreground=TO_DARK[value.lower()])


def _to_light(widget: tk.Misc) -> None:
    saved = widget.__dict__.pop("_mdp_native", None)
    if not saved:
        return
    for option, value in saved.items():
        if option == "_tags":
            for tag, colour in value.items():
                widget.tag_configure(tag, foreground=colour)
        else:
            try:
                widget.configure(**{option: value})
            except tk.TclError:
                pass                     # the widget was destroyed before the theme came back


def _walk(widget: tk.Misc):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def apply(root: tk.Misc, name: str | None = None, *, persist: bool = False) -> str:
    """Switch `root` (and everything under it) to a theme; returns the theme id."""
    name = normalise(name or saved_theme())
    style = ttk.Style(root)
    previous = getattr(root, "_mdp_theme", None)
    if name == DARK:
        _style_dark(root, style)
    else:
        if previous == DARK:  # drop the themed option-database entries
            root.tk.call("option", "clear")
        _style_light(root, style)
    if previous is None and name == LIGHT:
        root._mdp_theme = name                  # type: ignore[attr-defined]
        return name                             # nothing to swap on a first light start
    # The theme id has to be current *before* anything repaints, or a canvas would redraw
    # itself in the palette it is leaving.
    root._mdp_theme = name                      # type: ignore[attr-defined]
    for widget in _walk(root):
        _to_light(widget)               # undo the previous theme (clears its memory)
        if name == DARK:
            _to_dark(widget)
        redraw = getattr(widget, "_mdp_redraw", None)
        if callable(redraw):
            # canvas items are not widget options: ask the widget to paint itself again
            try:
                redraw()
            except tk.TclError:
                pass                    # the widget is on its way out
    try:
        face = "#20242a" if name == DARK else "#e6e6ea"
        root.configure(background=face)
    except tk.TclError:
        pass                     # the root is on its way out; teardown must not raise
    if persist:
        remember(name)
    return name


def current(root: tk.Misc) -> str:
    return getattr(root, "_mdp_theme", DEFAULT)
