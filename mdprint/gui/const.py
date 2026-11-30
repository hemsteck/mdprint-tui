"""Timing, sizing and test-mode constants for the main window.

They live here rather than in `app.py` because the window is now split into mixins
(`layout.py`, `swatch_ctl.py`, `presets_ui.py`) and every one of them needs a few of these.
A constants module is the cheapest way to keep one source of truth without the mixins
importing the module that imports them.

`TEST_MODE` is the interesting one: set by `tests/__init__.py`, it makes a window build widgets
and nothing else — no browser probe on construction, no debounced plan, no page count, no style
prewarm, no preview render.  Measured effect: a window constructs, updates and destroys in
1.4 s, where it used to sit past 240 s; the work it skips was never the code under test.
"""
from __future__ import annotations

import os

DEBOUNCE_MS = 150                # option edit → plan rebuild
POLL_MS = 80                     # worker results are drained this often
DEFAULT_AUTO_DELAY_MS = 500      # auto-preview settle time
COUNT_DELAY_MS = 900             # wait for the settings to settle before counting pages
COUNT_MAX_KB = 80                # GUI auto-count limit: above this keep the estimate
SAMPLE_CHARS = 3000              # the 1:1 "type sample" preview typesets only this much
AUTO_PREVIEW_CHARS = 9000        # the auto-preview render typesets this much
SPREAD_CHARS = 24000             # the verso/recto spread needs more before it has two pages
FILTER_DEBOUNCE_MS = 220         # the style list rebuilds the whole tree — debounce it



#: A sidebar pane should never be squeezed below this; the panes take their share by weight.
PANE_MIN_W = 240

#: `pipeline.count_logical_pages` codes, in words (the codes stay stable: presets refer to them).
HOW_TEXT = {"gezaehlt": "counted", "cache": "from the cache",
            "zu_gross": f"estimated – over {COUNT_MAX_KB} kB"}

#: Set by `tests/__init__.py`.  A widget test wants a window and nothing else: no warm-browser
#: probe, no debounced plan, no page count, no style prewarm, no 1:1 type sample.  Those are
#: exactly the things that made a suite of Tk windows in one process stall for two minutes in
#: `GuiTestCase.setUp` — the harness waiting on work that was never about the code under test.
TEST_MODE = bool(os.environ.get("MDPRINT_TEST_MODE"))
if TEST_MODE:                     # a widget test must never start a browser
    os.environ.setdefault("MDPRINT_WARM_BROWSER", "0")


#: style id → the day's swatch cache key, so a prewarm pass never re-renders what
#: it already has.  Module level on purpose: it is shared by every window in the
#: process, which is the point of a prewarm.
_PREWARMED: dict = {}
