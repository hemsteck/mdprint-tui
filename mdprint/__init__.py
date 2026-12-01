"""mdprint — Markdown → print-ready PDF printer (TUI + CLI).

Output modes
    pages      one logical page per sheet (DIN A4/A5/… with N content columns)
    nup        N logical pages per sheet (handout grids, duplex)
    booklet    saddle-stitch signature imposition (A7…A4 booklets on A4/A3)
    zine       one-sheet 8-page mini zine — also the PocketMod (one cut)
    pocketfold one-sheet 8-panel gate fold (A4 landscape, no cut)

All geometry is millimetres internally; print units are points (1pt = 1/72in).
"""

__version__ = "1.16.0"
__all__ = ["__version__"]
