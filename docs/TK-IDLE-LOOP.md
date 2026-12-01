# The idle/geometry loop that hangs window construction

Status: **cause found and fixed** — a one-pixel-per-pass *ratchet* in the slider rows of
`FormGrid` (a widget sizing itself from its own requested width).  It is not a light-vs-dark,
settings, or Tk-internal problem; the theme only decides whether the app's own layout
interrupts the ratchet before `update_idletasks()` runs.

## Symptom

Building `MdprintGui` with `MDPRINT_GUI_SETTINGS`/`MDPRINT_FONTS` redirected to a scratch path
(as `tests/__init__.py` does) makes `update_idletasks()` never return; unset, it returns in ~0.1 s.

## Cause

`mdprint/gui/widgets.py`, a slider row of `FormGrid._make`:

```python
holder.bind("<Configure>",
            lambda e, s=scale: s.configure(length=max(60, e.width - self.SLIDER_CHROME)))
```

`holder`'s width is the sum of its children's widths (scale + entry + button + readout), so
deriving the scale's `length` from the holder's own width is a feedback loop:
`length := (length + chrome) − 118`.  The real chrome is **119 px** (36+34+40+9) but
`SLIDER_CHROME = 118`, so `length` grows **+1 px per idle pass**, forever.  The ratchet needs
the holder to be *content-sized*, which it is inside a `ScrollFrame` — the canvas-window inner
frame takes its natural width during the first idle storm, before `_on_canvas` pins it.

### Evidence

* Only the **redirect** hangs.  `MDPRINT_GUI_SETTINGS` = `{"theme":"dark"}` returns,
  `{"theme":"light"}` hangs, and `MDPRINT_THEME` overrides the file — so the saved theme alone
  decided it.  The redirect → empty gui.json → default **light**; the real gui.json says dark.
* A self-capping `after_idle` probe snapshotting every widget's `winfo_reqwidth()` each idle
  round: the only widgets that keep changing are the `FormGrid` frames and their `ttk.Scale`
  rows.  A width trace shows the ratchet:

  ```
  round:   2   3   …  15 ;  innerW: 199 199 … 203 ;  holderW: 199 199 … 203 ;  scaleLen: 80 … 85
  ```

* `SLIDER_CHROME` neutralised (constant length) → returns.
* **Theme-independent**: the repro below loops under *both* themes.  The full dark app survives
  only because the end-of-init re-theme walk (`app.py:204-206`, run only when dark) re-lays the
  tree first; skipping that walk makes dark hang too.  Light early-returns and never gets it.
* With the patch the full window returns in ~0.3 s and sliders still fill: `holder=225, scale=106`.

## Minimal reproduction

`pack(fill="x", expand=True)` already stretches the scale to the row, so the bind is not needed
— comment out the last three lines and it returns.  Run with the repo on `sys.path`:

```python
import tkinter as tk
from tkinter import ttk
from mdprint.gui import theme
from mdprint.gui.widgets import ScrollFrame

root = tk.Tk(); root.geometry("1500x950")
theme.apply(root, "light")                        # the mdprint style tips it over the edge
scroll = ScrollFrame(root, width=240); scroll.pack(fill="both", expand=True)
holder = ttk.Frame(scroll.inner); holder.pack(fill="x")
scale = ttk.Scale(holder, from_=0, to=100, orient="horizontal", length=80)
scale.pack(side="left", fill="x", expand=True)
ttk.Entry(holder, width=5).pack(side="left", padx=(3, 0))
ttk.Button(holder, text="\u21ba", width=2).pack(side="left", padx=(2, 0))
ttk.Label(holder, text="", width=6, anchor="e").pack(side="left", padx=(4, 0))
holder.bind("<Configure>",                        # the bug: holder sizes the scale,
            lambda e, s=scale: s.configure(        # and the scale sizes the holder
                length=max(60, e.width - 118)))     # 119 real chrome vs 118 -> +1/pass
root.update_idletasks()                           # never returns
```

## The patch

```diff
--- a/mdprint/gui/widgets.py
+++ b/mdprint/gui/widgets.py
@@ -245,6 +245,2 @@
 
-    #: px a slider row spends on the box, the reset button and the readout — the scale gets
-    #: the rest of the row, because a ttk.Scale cannot be told to fill, only a length
-    SLIDER_CHROME = 118
-
     #: text fields that get an "Aa…" button opening the font browser
@@ -538,7 +534,7 @@
             readout.pack(side="left", padx=(4, 0))
-            # a ttk.Scale keeps whatever length it was born with: bind it to the space the
-            # row actually has, or it stays 80 px wide in a 700 px sidebar
-            holder.bind("<Configure>",
-                        lambda e, s=scale: s.configure(
-                            length=max(60, e.width - self.SLIDER_CHROME)))
+            # No length feedback: pack(fill="x", expand=True) already stretches the scale to the
+            # row.  Sizing it from the holder's own width is a feedback loop (the holder is
+            # content-sized inside a ScrollFrame) and the row grows 1 px per idle pass — the real
+            # chrome is 119 px, not SLIDER_CHROME's 118 — so update_idletasks() never returns.
+            # See docs/TK-IDLE-LOOP.md.
             self.values[key] = readout
```

## How to verify

1. Paste the reproduction and run it — it hangs; delete its `holder.bind(...)` lines — it returns.
2. Apply the patch, then run `python -m unittest tests.test_gui.PickerTest tests.test_settings`
   with `MDPRINT_GUI_SETTINGS`/`MDPRINT_FONTS` *left redirected* (do not pop them): both construct.
3. Sliders still fill their row (no visual regression); the slider assertions in `test_gui.py` pass.

## Eliminated hypotheses

* **The redirect changes which settings load** — no; it only changes the theme, and
  `MDPRINT_THEME` alone reproduces either outcome.
* **`ScrollFrame` idle re-arms** — neutering `_on_inner`/`_on_canvas`/`_sync_scrollregion`
  changes nothing, and `after(30)` timers never run under `update_idletasks()`; it is idle-driven.
* **Tk-internal geometry, not our callbacks** — no; it is a plain `ttk.Scale`/`ttk.Frame`
  `<Configure>` feedback in `FormGrid`.
* **Option database / named fonts / ttk theme engine** — neutering `option_add`, `_named_fonts`
  and `theme_use()` each still hangs.
* **One-window-per-process** — no; the loop starts in the first window.
* **`PanedWindow` weights / `pack_propagate`** — not required; the repro has no `PanedWindow`.
