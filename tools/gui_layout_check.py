"""Layout + auto-preview verification for the Tk GUI (no screen grab: PrintWindow).

Runs the real window off-screen, exercises the preset panel and the auto-update
preview, captures the window's own rendering and prints objective measurements so
the layout can be checked without trusting a screenshot.

    .venv/Scripts/python.exe tools/gui_layout_check.py out/gui-layout.png examples/demo.md
"""
from __future__ import annotations

import sys
import time
import tkinter as tk
from tkinter import ttk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mdprint import presets                      # noqa: E402
from mdprint.gui.app import MdprintGui          # noqa: E402
from tools.win_capture import capture, pump     # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    out = Path(args[0]) if args else Path("out/gui-layout.png")
    inputs = args[1:] or ["examples/demo.md"]
    out.parent.mkdir(parents=True, exist_ok=True)

    app = MdprintGui(inputs=inputs)
    app.deiconify()
    pump(app, 1.0)

    print("== layout ==")
    win_w, win_h = app.winfo_width(), app.winfo_height()
    print(f"window                {win_w}x{win_h}")
    for name, widget in (("preview pane", app.preview.master),
                         ("preview canvas", app.preview.canvas),
                         ("sheet map", app.map),
                         ("geometry text", app.text_info),
                         ("log", app.log.text),
                         ("preset list", app.list_presets),
                         ("style tree", app.tree_styles),
                         ("swatch pane", app.swatch),
                         ("swatch canvas", app.swatch.canvas),
                         ("check level box", app.cmb_check_level),
                         ("check row", app.cmb_check_level.master),
                         ("action bar", app.progress.master),
                         ("zoom box", app.preview.var_zoom)):
        if isinstance(widget, tk.Variable):
            print(f"{name:21} {widget.get()}")
            continue
        print(f"{name:21} {widget.winfo_width():5}x{widget.winfo_height():<5} "
              f"at ({widget.winfo_rootx()},{widget.winfo_rooty()}) "
              f"mapped={widget.winfo_ismapped()}")
    print(f"locks                 {sorted(app.locks) or '—'}")

    # the control-sheet controls must sit inside the window, not clipped by its edge
    print("== control row ==")
    win_bottom = app.winfo_rooty() + app.winfo_height()
    for name, widget in (("Control sheet button", [b for b in app.progress.master.winfo_children()
                                                   if getattr(b, "cget", None)
                                                   and str(b.cget("text")).startswith("Control")
                                                   ][:1]),
                         ("level dropdown", [app.cmb_check_level]),
                         ("Open report box", [w for w in app.cmb_check_level.master.winfo_children()
                                                 if isinstance(w, ttk.Checkbutton)][:1]),
                         ("hint label", [w for w in app.cmb_check_level.master.winfo_children()
                                         if isinstance(w, ttk.Label)][-1:])):
        for w in widget:
            bottom = w.winfo_rooty() + w.winfo_height()
            right = w.winfo_rootx() + w.winfo_width()
            win_right = app.winfo_rootx() + app.winfo_width()
            print(f"{name:21} {w.winfo_width():4}x{w.winfo_height():<4} "
                  f"mapped={w.winfo_ismapped()} inside={bottom <= win_bottom + 2} "
                  f"fits={right <= win_right + 2} text={str(w.cget('text'))[:38]!r}"
                  if hasattr(w, "cget") and "text" in w.keys() else
                  f"{name:21} {w.winfo_width():4}x{w.winfo_height():<4} "
                  f"mapped={w.winfo_ismapped()} inside={bottom <= win_bottom + 2} "
                  f"fits={right <= win_right + 2} value={app.var_check_level.get()!r}")
    print(f"check open default    {app.var_check_open.get()}")
    print(f"check level           {app.var_check_level.get()!r} -> {app._check_level()!r}")

    side = min(app.preview.canvas.winfo_width(), app.preview.canvas.winfo_height())
    print(f"square preview side   {side} px")

    print("== presets ==")
    print(f"store                 {presets.store_path()}")
    print(f"entries               {app.preset_names}")
    print(f"selected              {app._selected_preset()}")

    # pick a booklet preset through the public path and see the form follow
    app.preset_apply("a7-booklet-a4")
    pump(app, 0.8)
    print(f"after preset          mode={app.job.mode} paper={app.job.sheet.paper} "
          f"orient={app.job.sheet.orientation} pps={app.job.sheet.pages_per_sheet} "
          f"form={app.forms['Sheet'].vars['sheet.paper'].get()}")

    # pin a value, then load another preset: it must survive
    app.forms["Columns"].vars["content.columns"].set("2")
    app.refresh_plan()
    app.set_lock("content.columns")
    app.preset_apply("zine-a4")
    pump(app, 0.6)
    print(f"after locked preset   mode={app.job.mode} columns={app.job.content.columns} "
          f"(locked: content.columns) form={app.forms['Columns'].vars['content.columns'].get()}")
    print(f"lock label            {app.var_locks.get()}")
    app.unlock_all()

    # swatch of the selected style
    app._refresh_swatch(app.current_style_id())
    deadline = time.time() + 90
    while app.swatch._path is None and time.time() < deadline:
        pump(app, 0.2)
    print("== swatch ==")
    print(f"note                  {app.swatch._note}")
    print(f"file                  {app.swatch._path}")

    # auto-update preview: an edit must re-typeset page 1 by itself
    app.var_auto.set(True)
    app.var_auto_delay.set(400)
    app._auto_fingerprint = None
    app._auto_toggled()
    deadline = time.time() + 90
    while app.preview.pdf is None and time.time() < deadline:
        pump(app, 0.2)
    print("== auto preview ==")
    print(f"source pdf            {app.preview.pdf}")
    print(f"pages                 {app.preview.page_count}")
    print(f"label                 {app.preview.label_info.cget('text')}")
    print(f"status                {app.var_status.get()}")
    canvas_types = {app.preview.canvas.type(i) for i in app.preview.canvas.find_all()}
    print(f"canvas items          {sorted(canvas_types)}")
    frame = [i for i in app.preview.canvas.find_all()
             if app.preview.canvas.type(i) == "rectangle"]
    if frame:
        x0, y0, x1, y1 = app.preview.canvas.coords(frame[0])
        print(f"square frame          {x1 - x0:.0f}x{y1 - y0:.0f} px at "
              f"({x0:.0f},{y0:.0f})  square={abs((x1 - x0) - (y1 - y0)) < 1.5}  "
              f"centred={abs(x0 - (app.preview.canvas.winfo_width() - x1)) < 2}")
    # zoom in and report the drawing again (300 % so panning is actually possible)
    app.preview.set_zoom("300 %")
    pump(app, 0.4)
    box = app.preview.canvas.bbox("all")
    print(f"zoomed               {app.preview.var_zoom.get()} "
          f"factor={app.preview.zoom_factor()} raster={box[2]}x{box[3]} px "
          f"pane={app.preview.canvas.winfo_width()}x{app.preview.canvas.winfo_height()} "
          f"items={sorted({app.preview.canvas.type(i) for i in app.preview.canvas.find_all()})}")
    app.preview._on_press(type("E", (), {"x": 200, "y": 200})())
    app.preview._on_drag(type("E", (), {"x": 120, "y": 140})())
    app.preview._end_drag()
    print(f"after pan            xview={app.preview.canvas.xview()[0]:.3f} "
          f"yview={app.preview.canvas.yview()[0]:.3f}")
    zoom_out = out.with_name(out.stem + "-zoom" + out.suffix)
    zw, zh, zok = capture(int(app.wm_frame(), 16), zoom_out)
    print(f"PrintWindow zoom ok={zok} {zw}x{zh} -> {zoom_out}")
    app.preview.set_zoom("Fit")
    pump(app, 0.3)

    app.update_idletasks()
    pump(app, 0.3)
    hwnd = int(app.wm_frame(), 16)
    width, height, ok = capture(hwnd, out)
    print(f"PrintWindow ok={ok}   {width}x{height} -> {out}")

    # ------------------------------------------------------------ guides + width
    app.preview.var_guides.set(True)
    app.preview.set_zoom("Fit")
    pump(app, 0.6)
    kinds = [app.preview.canvas.type(i) for i in app.preview.canvas.find_all()]
    print("== guides ==")
    print(f"items                {sorted(set(kinds))} "
          f"(rect={kinds.count('rectangle')} line={kinds.count('line')})")
    print(f"note                 {app.preview.label_guides.cget('text')}")
    app.preview.var_all_pages.set(True)       # a spread needs more than the page in view
    app.preview._pages_scope_changed()
    app.preview.var_spread.set(True)
    app.preview.set_zoom("Width")
    pump(app, 0.8)
    box = app.preview.canvas.bbox("all")
    print("== Width + spread ==")
    print(f"label                {app.preview.label_info.cget('text')}")
    print(f"indices              {app.preview.spread_indices()} "
          f"image={box[2]}x{box[3]} px pane={app.preview.canvas.winfo_width()}"
          f"x{app.preview.canvas.winfo_height()}")
    guide_out = out.with_name(out.stem + "-guides" + out.suffix)
    gw, gh, gok = capture(int(app.wm_frame(), 16), guide_out)
    print(f"PrintWindow guides ok={gok} {gw}x{gh} -> {guide_out}")
    app.preview.var_spread.set(False)
    app.preview.var_all_pages.set(False)
    app.preview._pages_scope_changed()
    app.preview.var_guides.set(False)
    app.preview.set_zoom("Fit")

    # ------------------------------------------------------------ style gallery
    app.var_swatch_prewarm.set(False)
    app.open_style_picker()
    picker = app._picker
    picker.deiconify()
    picker.render_missing()
    deadline = time.time() + 120
    while time.time() < deadline:
        pump(app, 0.4)
        if not app._swatch_pending:
            break
    ready = sum(1 for s in app.style_list if app.swatch_path_for(s.id) is not None)
    print("== Style picker ==")
    print(f"styles               {len(picker.grid_view.cells)}")
    print(f"columns              {picker.grid_view.visible_columns()}")
    print(f"swatches ready       {ready} of {len(app.style_list)}")
    print(f"status               {picker.var_status.get()}")
    picker.grid_view.pick("09-swiss-minimal")
    picker.update()
    print(f"choice               {picker.var_choice.get()}")
    gallery_out = out.with_name(out.stem + "-gallery" + out.suffix)
    gw, gh, gok = capture(int(picker.wm_frame(), 16), gallery_out)
    print(f"PrintWindow gallery ok={gok} {gw}x{gh} -> {gallery_out}")
    picker.destroy()

    log_text = app.log.text.get("1.0", "end")
    print("== log tail ==")
    print("\n".join(line for line in log_text.strip().splitlines()[-8:]))
    app.destroy()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
