# Plan — preview and render performance (six items)

Status: proposal, grounded in the 1.31.0 tree (`mdprint/gui/preview.py`,
`mdprint/gui/preview_ctl.py`, `mdprint/gui/plan_ctl.py`, `mdprint/pipeline.py`,
`mdprint/warmbrowser.py`, `mdprint/gui/const.py`).

Measure first. Every item below names the number to record before and after, with the
existing tools where possible (`tools/preview_speed.py`, `tools/count_trace.py`) plus a small
new probe that times one auto-preview end to end. Do not change a cache key or a render path
without a before/after measurement on the same machine and document.

## Measured first — `tools/preview_probe.py`

Run: `./.venv/Scripts/python.exe tools/preview_probe.py --runs 3` (Windows, project `.venv`,
Python 3.14.9, warm browser, best of 3, milliseconds).  Fixtures: `small.md` (765 bytes,
1 page) and `pages40.md` (23.4 kB, 40 pages forced with pagebreak fences), style
`09-swiss-minimal`, A4.

| Step | small | pages40 |
|---|---:|---:|
| CSS build (`build_css`) | 1.3 | 1.3 |
| Markdown → HTML (`mdrender.build_html`) | 1.3 | 18.0 |
| typeset at 9 000 chars (`_typeset_html`) | 2.9 | 10.1 |
| typeset whole document | 2.7 | 18.3 |
| **sheet render, cold cache (warm browser)** | **347** | **324** |
| **page render, cold cache** | **269** | **279** |
| **count render, cold cache** | **324** | **346** |
| sheet / page / count cache hit | 7.0 / 5.6 / 11.7 | 12.6 / 7.3 / 33.0 |
| page 1 extracted from an existing logical PDF | 3.3 | 13.5 |
| `get_pixmap` 1 page @96 dpi | 2.1 | 1.7 |
| `get_pixmap` 1 page @300 dpi | 7.8 | 7.6 |
| PNG save @96 dpi | 29.1 | 26.5 |
| **PNG save @300 dpi** | **246.5** | **196.1** |
| PPM bytes (`tobytes("ppm")`) @96 / @300 dpi | 3.3 / 28.9 | 1.9 / 23.5 |
| Tk `PhotoImage` decode PNG / PPM @96 dpi | 22.0 / 12.8 | 21.6 / 13.3 |
| `get_pixmap` all 40 pages @96 dpi (no encode) | — | 62.7 (1.6/page) |

What the numbers say:

* **Browser renders dominate**: 269–347 ms per render, every time.  Everything else
  (typeset, CSS, PDF page extraction) is 1–25 ms.
* **The count render costs a full preview render** (324–346 ms).  Folding it is real.
* **Candidate A is the largest single win**: page 1 out of an already-rendered logical PDF
  costs 3–14 ms vs 269–279 ms for the second render.  Item 5 (concurrent renders) would be
  solving a problem A removes.
* **The raster bottleneck is PNG, not rasterising**: `get_pixmap` is 2–8 ms; PNG save is
  27–29 ms at 96 dpi and 196–247 ms at 300 dpi; PNG decode is another 22 ms.  About 89 % of
  a 300-dpi repaint is PNG encoding.  Raw PPM bytes cut encode to 2–29 ms and decode to
  ~13 ms, at the price of a 26 MB 300-dpi buffer (keep only the visible pages/prefetch).
* CSS caching (item 6) buys ~1 ms; it is not a priority on its own.
* Sharing one typeset (candidate B) saves 10–18 ms per extra typeset — small but free.
* A full logical-document render (count-style, 324–346 ms) replacing sheet + count
  (324 + 346 ms) for documents above the 9 000-char budget is a net ~300 ms win per edit at
  the cost of a slightly slower first paint — option (b) of item 1 now looks better than
  keeping the separate count render.

## Priority and order (revised by the measurements)

| # | Item | Measured win | Risk | Status |
|---|---|---|---|---|
| A | Page 1 from the sheet render's raw PDF (keep raw; no second render) | 269–279 ms → 3.1–3.6 ms | medium: prove pixel identity first | **done in 1.32.0** (pixel-identity test) |
| 1 | Fold page count into auto-preview; for long docs use one full render (option b) | 300–350 ms per edit | medium | 2nd |
| F | PPM bytes → `tk.PhotoImage(data=…)` instead of PNG file save + decode | @96 41 → 17 ms; @300 232 → 146 ms; cached 0.5 ms | low–medium (memory, 26 MB @300) | **done in 1.32.0** (photo LRU bounded by 96 MB) |
| B | Share one typeset per edit across sheet/page/sample/count | 10–18 ms per extra call | low | with 1 |
| C | One settle path instead of staggered timers | avoids obsolete renders blocking the warm browser | medium | with 1 |
| 2 | Content-stamped rasters | 30–250 ms per revisited unchanged page (falls further once F lands) | medium | after F |
| 3 | Progressive painting | first paint sooner; with F the sharp pass is ~30 ms, so this may be unnecessary | medium | re-measure after F |
| 4 | Screenshot instead of PDF for the 1:1 sample | up to ~270 ms (a third of a page render) but forks the render path | high | last, opt-in |
| 5 | Concurrent sample + sheet renders | ~0 once A lands | high | drop unless A is rejected |
| 6 | CSS cache per (style, geometry) | ~1 ms | low | drop as a standalone item |

---

## 1 — Fold the page count into the auto-preview

**Today.** `_maybe_count_pages` (`plan_ctl.py`) schedules `_count_pages_now` 900 ms after
the settings settle; `_count_pages_worker` calls `pipeline.count_logical_pages(job, source)`,
which typesets the **whole** document and renders it once in the browser (cached by HTML
digest, so repeated identical edits already hit the cache).  Separately `_auto_preview_worker`
(`preview_ctl.py`) renders `render_first_sheet` and, when the live pane is on,
`render_first_page`.  So one edit can cause: one truncated sheet render (9 000 chars), one
truncated page render, and one full count render.

**Premise check — the caveat that decides the design.** The auto-preview typesets
`AUTO_PREVIEW_CHARS = 9000` characters (`const.py`), not the whole document.
`render_first_sheet` already reads `doc.page_count` of its *truncated* raw PDF to build the
plan; that count is the count of the 9 000-character excerpt.  It equals the real page count
only when the source fits inside the limit.  `COUNT_MAX_KB = 80` means the current "estimated"
state appears only above 80 kB; between 9 kB and 80 kB the real count render is what makes the
plan exact.

**Design.**
1. `pipeline.render_first_sheet` returns a small result (e.g. a dataclass or dict
   `{path, pages, truncated}`) — `truncated = md.stat().st_size > char_limit`; same for
   `render_first_page`.  Callers keep the old behaviour by using `.path`.
2. `_auto_preview_worker` puts the count on the queue with the existing
   `auto`/`auto_sample` payload (`("auto", (pdf, seconds, pages, truncated))`).
3. A new `PreviewMixin` handler marks the session count as exact (`pages_source =
   "counted from the preview"`) **only when `not truncated`** and the fingerprint still matches.
   When truncated, leave the existing count path untouched (no regression, no fake exactness).
4. "Removing the estimated state": only the ≤ `AUTO_PREVIEW_CHARS` case can drop the count
   render this way.  Two honest options for larger documents, pick after measuring:
   * **(a) keep the count render** (current behaviour, exact, cached by digest) — item 1 then
     saves one render only for documents up to 9 000 chars;
   * **(b) when the auto-preview is enabled, render the full document once** into the sheet
     cache, use page 1 for the sheet pane and its `page_count` for the plan.  One render
     replaces sheet + count (and the page render can be derived from the same PDF by
     `_trim_pdf`).  Cost: preview latency grows with document length; gate it on a size
     threshold and keep the truncated preview above it.  Measure both on a 20-page and a
     100-page fixture before choosing.
5. `_pages_fingerprint` already covers the inputs; add the preview-specific fields only if the
   measurement shows the count keyed too tightly.

**Tests.** `tests/test_preview_tools.py` / new `tests/test_preview_count.py`:
* a short document (≤ 9 000 chars): after `_auto_preview_worker` and the queue drain, the
  session holds the exact count, `pages_source` says so, and `pipeline.count_logical_pages`
  is **not called** (mock it and assert call_count 0);
* a long document: the preview reports `truncated=True` and the count still comes from
  `count_logical_pages`;
* a failed preview leaves the previous count untouched.

**Done when.** A probe times one edit on a 2-page and a 40-page fixture with and without the
change, the plan's page count matches `mdprint plan --pages auto`, and no test lost coverage
of the estimated state.

---

## 2 — Key rasters by page content, not by PDF mtime

**Today.** `PdfPreview._raster` writes `scratch/preview_<pdf stem>_<index>_<dpi>.png` and
regenerates it when `out.stat().st_mtime < self.pdf.stat().st_mtime`.  A rebuild rewrites the
PDF, so **every** page's raster is invalidated even when only page 1 changed; with *all pages*
ticked on a 40-page reader PDF that is ~40 × 40 ms of wasted work.  The PDF is opened fresh
per paint by design (no open handle on Windows).

**Design.**
1. A page stamp: `sha1(page.read_contents())[:12]` plus `rect.width/height`, `rotation`,
   and the per-page image digest set (`doc.extract_image(xref)` xrefs from `page.get_images`;
   digest each image's `image` bytes once per doc, memoised) — so a replaced picture with an
   unchanged text layer and content stream still misses.  Note: hashing text alone
   (`get_text()`) misses image swaps and vector colour changes; use content stream + image
   digests.
2. Raster filename carries the stamp: `preview_{stem}_{stamp}_{index}_{dpi}.png`.  The stamp
   is computed from the open document in `_render_current` (one pass over the pages in scope,
   not per paint) and passed to `_raster`.  `_prefetch_neighbour` computes it for its page.
3. Keep mtime as a cheap fast path only when the PDF file did not change; never as the
   invalidation rule.  `_image_for` stays keyed on the raster path + mtime (the PNG itself).
4. Pruning: `mdprint/cache.py` prunes the scratch tree by age/budget already; confirm the new
   names are covered (they live in the same scratch dir).  Rasters for previous stamps remain
   until pruned — cap per-document stamps if measurement shows growth.
5. `drop_cache()` should not need changes; the decoded-image LRU is keyed by raster path.

**Tests.** New `tests/test_preview_rasters.py` with synthetic 3-page PDFs made by PyMuPDF:
* build A, paint, record PNG mtimes; rewrite the PDF with only page 2's text changed, paint
  all pages again → pages 1 and 3 raster files are the **same files** (mtime unchanged),
  page 2 is regenerated;
* replace a page's image only → that page invalidates;
* same text, different page size → invalidates;
* `_image_for` returns the cached PhotoImage when an unchanged raster is reused.

**Done when.** A probe on a 40-page, all-pages preview shows reuse of unchanged rasters after
a one-page edit, and the on-disk raster count stays inside the cache budget.

---

## 6 — Cache the generated CSS per (style, geometry)

**Today.** `pipeline._typeset_html` calls `cssbuild.build_css(job, style, geom)` on every
preview/commit typeset; `_auto_preview_worker` and the live pane each typeset separately.

**Design.**
1. `cssbuild.build_css_cached(job, style, geom)` (or a small `functools.lru_cache` wrapper in
   `cssbuild` with a plain key): key = `stable_digest` of the serialised job (`job.to_json()`
   minus session fields) plus style id, style file mtime/size (cheap invalidation when a
   style file is edited), and the geometry's page/column numbers.  Cap the LRU at ~16.
2. `_typeset_html` uses it; `build_file` may keep the uncached call (one build, not hot).
3. Returned string is immutable; no shared mutation.

**Tests.** `tests/test_css_render.py` (existing) plus one assertion: two calls with an
unchanged job return the identical string and the builder runs once (patch
`cssbuild.build_css`); changing `content.columns` or the style id misses.

**Done when.** A hot loop of 100 `_typeset_html` calls shows the CSS step below 1 ms
per call and output is byte-identical to the uncached builder.

---

## 3 — Progressive painting (low dpi now, sharp when idle)

**Today.** `_render_current` picks the final dpi and rasters synchronously before any image
is drawn; on a large page or a spread that blocks the paint for the raster time.

**Design.**
1. Split paint into `_paint(rasters, dpi, final=False)`; `_render_current` first rasters at a
   low dpi (`max(36, final // 2)`, quantised to the existing `DPI_STEP` so the filenames stay
   bounded), paints immediately with `final=False`, then schedules `after_idle`/a short timer
   to raster the final dpi and repaint once.  The label shows the dpi actually drawn.
2. Cancel: keep a generation counter; a new `_render_current` or `load_pdf` increments it and
   any pending sharp pass for an older generation no-ops.  `destroy()` cancels the timer
   (same pattern as `_prefetch_job`).
3. The low-dpi PNG is a normal cache entry; the sharp pass can reuse it as the first paint of
   the next identical request.
4. Overlays (changed ring, search, guides) are drawn at both passes; hit-testing/link rects
   use the final `page_w/page_h` of each pass.

**Tests.** `tests/test_preview_handling.py` or a new module, with `_raster` patched to return
two distinct PNGs: first paint uses the low-dpi image, then the idle callback swaps in the
sharp one; a second `_render_current` before the idle pass leaves only the newest request; a
destroyed widget runs no callback.

**Done when.** A stopwatch in a manual probe shows first paint at least ~2× sooner on a
300-dpi page and the final image is identical to today's raster (same dpi, same pixels).

---

## 5 — Render the sample and the sheet concurrently

**Today.** `WarmBrowser._print_once` holds `self._lock` for the whole target create →
navigate → print → close sequence, and the CDP client (`CdpConnection`) reads/writes one
websocket with a single reader; two worker threads calling `render.render_html_to_pdf`
therefore serialise inside the lock.  The auto-preview worker itself does sheet then page
sequentially on one thread.

**Spike first.** Measure whether the second render waits on the lock (instrument
`_print_once` wait time).  If it does:
1. Make `WarmBrowser` safe for **two concurrent target sessions** on its one websocket:
   `call`/`recv_text` need a send lock around writes and per-session response routing
   (`id` already exists; `wait_event` already filters by session).  This is the real work, and
   it must not break the existing retry/restart path.
2. Alternative if that is too invasive: a second `WarmBrowser` instance on its own profile
   for the live pane.  Cost: one more browser process (memory, CPU), and two cold starts on
   the first edit.  Only worth it if measurements justify it.
3. In `preview_ctl._auto_preview_worker`, submit the sheet render and the page render to two
   threads (or a tiny executor) and queue results in either order; `_auto_running` and the
   queue handlers must tolerate the `auto` arriving before `auto_sample`.

**Tests.** Unit: two threads calling `print_pdf` on a fake connection never overlap inside
`Page.printToPDF` (timestamps), both outputs written correctly.  Integration: a bounded
real-browser test with two threads asserting both PDFs exist and total time < sum of the two
individual times (mark `@slow()` like the existing real-renderer spread test).

**Done when.** A probe on a real edit with both panes live shows a measurable wall-clock
drop and the warm renderer's start count is unchanged.

---

## 4 — Skip the PDF for the 1:1 sample (screenshot path)

**Today.** The 1:1 pane calls `render_first_page` → writes HTML, browser `Page.printToPDF`,
`_trim_pdf`, then PyMuPDF opens the PDF and rasters page 1.  First paint costs the PDF write
+ parse + raster round trip (~100 ms by the earlier estimate).

**Why this is last / possibly never.** `Page.captureScreenshot` renders the **screen**
layout, not print pagination: `@page` size/margins, print-only CSS and break rules are not
applied the same way, and the CSS here is built for print (see
`references/chromium-print-limits.md` in the skill).  A screenshot with
`Emulation.setDeviceMetricsOverride` at the page's CSS-pixel size can be made to look right,
but it is a second render path whose output must be proven identical to the printed page for
every style and every zoom.  The 1:1 pane is a proofing view ("would this read at this
size?"); a screenshot that disagrees with print is worse than 100 ms.

**If attempted:** a separate `pipeline.sample_screenshot(job, md, …)` that renders the same
HTML via a screen-mode capture clipped to the page box, only for `sample_mode=True`, behind a
config switch defaulting to the PDF path; a pixel-comparison test against the PDF raster at
96 dpi on a fixture set; and no change to `render_first_page` used anywhere else.  Revisit
only if items 1–3 and 6 are done and the remaining preview latency is still a complaint.

---

## Cross-cutting gates

* `ruff check mdprint tests`, `mdprint audit` (module-size ceiling: `preview.py` is at
  890 lines of 900 — new raster code needs a new module, e.g.
  `mdprint/gui/raster_cache.py`, rather than growing `preview.py`).
* Browser-free test subset first, then the Tk modules one suite at a time (never two
  suites at once — the warm renderer serialises).
* Each item lands as its own commit with the measured before/after numbers in
  `CHANGELOG.md`, per the project's rule that a rendering claim is proved by measurement.
