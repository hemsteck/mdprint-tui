# Sheet folds and saddle-stitch signatures

`mdprint/folds.py` produces the verified sheet-fold templates and signature maps that
the imposition module consumes. This document records, for each map, the sources it was
checked against, the fold it models, and the checks the fold simulator performs.

## Conventions

* A template's grid is an **equal division of the printed face**:
  `cell width = face width / cols`, `cell height = face height / rows`.
* **The logical page size equals the cell size.** `rows`/`cols` are chosen so the cell
  matches the intended finished panel shape. Both templates below are therefore stated
  on the **A4 landscape** face with **2 rows × 4 cols**, which is what makes the cells
  come out A7-portrait (`74.25 × 105 mm`).
* `offset` is the 0-based index of the logical page inside its chunk of `n` slots.
  Chunk *k* carries document pages `k*n+1 … k*n+n`; slot `offset=o` receives page
  `k*n+o+1`, blank past the end. A 20-page document therefore prints `ceil(20/8) = 3`
  zine/pocketfold sheets, the last one carrying pages 17–20 and four blanks.
* `rotate` is the number of degrees **clockwise** the page is turned when placed;
  every panel on these single-sided patterns is `0` or `180`.
* Positions in `fold_guides` are fractions of the printed sheet:
  for `orientation='v'` `at` is an x-fraction and `start`/`end` are y-fractions; for
  `orientation='h'` `at` is a y-fraction and `start`/`end` are x-fractions.

## The fold simulator

`folds._fold` / `folds._simulate` model the flat sheet as a grid of cells, each holding
a stack of surfaces. A fold reflects one half of the grid onto the other, **reverses the
moving stack's layer order**, and flips every surface in it (the paper turns over), so
opposite faces end up adjacent. A surface is `(offset, u, n)`: `u` is the direction of
the printed content's "up", `n` which way it faces. A vertical crease leaves `u`
unchanged, a horizontal crease flips it. After the folds the packet is read top to
bottom; a surface reads upright when `u == +1`.

The simulator's **primary self-test is the published zine map**: fed only the zine fold
and the 4×2 grid, it rebuilds `4/180 3/180 2/180 1/180` over `5/0 6/0 7/0 0/0` exactly
(`tests/test_folds.py::TestSimulatorReproducesZine`).

**Scope — which templates are fold-verified.** Only a fold that collapses the sheet into
one flat stack can be verified this way, and only the zine is such a fold. The
pocketfold is a **gate** fold: it is read by opening its arms one after the other (the
"long interior spread"), so there is no flat packet whose top-to-bottom order is the
page sequence. An exhaustive search over its crease set (all orders and directions of
3–5 half-folds on the 2×4 grid) found no sequence that reads `0…7`, so the pocketfold
map is **not** claimed to be fold-verified: it is verified against two independent
published sources plus the structural checks, and
`template_reading_order(pocketfold_template())` deliberately raises.

---

## 1. `zine_template()` — one-sheet 8-page mini zine (= the PocketMod)

* Sheet: **A4 landscape**, **2 rows × 4 cols** → cells `74.25 × 105 mm` (A7 portrait).
* Single-sided, **one cut**. Fold 3× along the columns with a slit across the middle two.

Literal grid (row 0 = top), `offset/rotate`:

```
 4/180   3/180   2/180   1/180      (pages 5, 4, 3, 2 rotated 180)
 5/  0   6/  0   7/  0   0/  0      (pages 6, 7, 8, 1 upright)
```

Fold sequence (equivalent half-folds of the collapse): fold column 0 in (on top); fold
the left half under the right half; mountain-fold the top row behind; fold column 3
under. The centre cut separates the sheet but does not by itself reorder the panels.

Sources (the published map, quoted verbatim): pdfimpose *zine maker* wiki — "the actual
one-sided sheet has pages 5, 4, 3, 2 across the top row, rotated 180°, and pages 6, 7, 8,
1 across the bottom row upright"
<https://pdfimpose.com/learn/workspace-zine-maker>; corroborated by the Harvard/Chandra
folding handout <https://www.chandra.cfa.harvard.edu/make/images/Zine_folding.pdf> and
Quillfold Studio's step list <https://quillfold.studio/blog/how-to-make-a-mini-zine>.

## 2. There is no `pocketmod_template()` — the PocketMod *is* the zine

The published PocketMod card is a **landscape** sheet with **4 columns × 2 rows**: top
row pages **6, 7, 8, 1** (upright), bottom row pages **5, 4, 3, 2** (rotated 180).
Confirmed against two independent sources — the archived *PocketMod Template Numbered.pdf*
(landscape 792×612 pt; panels labelled `5 6 B F / 4 3 2 1` with `F`=front cover=1 and
`B`=back cover=8, i.e. top `6 7 8 1`, bottom `5 4 3 2`)
<https://web.archive.org/web/20070628172642/http://creativetechs.com/tips/tip_resources/PocketMod/PocketMod_Template-Numbered.pdf>,
and Uwe Ziegenhagen's `pgfpages` layout (page 1 at centre `.875/.75`, page 6 at `.125/.75`,
pages 2–5 rotated 180 along the bottom) <https://www.uweziegenhagen.de/?p=909> (also in
the DANTE DTK article <https://archiv.dante.de/DTK/PDF/komoedie_2010_3.pdf>). The
`pocketverter` implementation agrees up to a 180° sheet rotation
(`src/Layouts.tsx`, <https://github.com/Laur401/pocketverter>).

Compare that with §1 — it is the **same map with the two rows swapped**:

```
zine (A4 landscape)              PocketMod card (A4 landscape)
 5/180  4/180  3/180  2/180       6/  0  7/  0  8/  0  1/  0
 6/  0  7/  0  8/  0  1/  0       5/180  4/180  3/180  2/180
```

Same sheet, same single cut, same eight pages; the difference is only which way you fold
first, which is why the PocketMod is printed with the `zine` preset and why mdprint has
no `pocketmod` mode. (The relation is asserted literally in
`tests/test_folds.py::TestPocketModIsTheZine`; it is a statement about the two published
maps, not a fold simulation.)

**Migration.** `spec.MODE_ALIASES = {"pocketmod": "zine"}`. Loading a job or preset that
still says `pocketmod` yields `zine`, rotates a portrait sheet to landscape (the fold
needs the 4-column face, otherwise the cells come out A6, not A7), and reports both in
`Job.validate()`:

> mode 'pocketmod' no longer exists – loaded as 'zine' (the PocketMod is the zine fold: one
> sheet, one cut, 8 pages). the sheet was turned to landscape (the fold needs 4 columns x 2
> rows).

## 3. `pocketfold_template()` — Pocketfold (gate fold)

* Sheet: **A4 landscape**, **2 rows × 4 cols** → cells `74.25 × 105 mm` (A7 portrait).
* Single-sided, **no cut** — so there are **no `side=1` slots**.

Literal grid:

```
 6/180   5/180   4/180   3/180      (inside spread: pages 7, 6, 5, 4 = inside pages 4, 3, 2, 1)
 2/  0   7/  0   0/  0   1/  0      (Right Flap 3, Back Cover 8, Front Cover 1, Left Flap 2)
```

Fold: **gate fold, no cut.** Half fold lengthwise (x = .50), half fold widthwise
(y = .50), then the two outer arms (x = .25 and x = .75) come inward. The finished
booklet shows page 1 as the front cover and page 8 as the back; opening it gives the
"long interior spread (half the length of A4)" carrying pages 4–7.

Sources, which agree panel for panel:

* 3 Skulls Pub's official `PocketfoldTemplate-A4.png` (3508 × 2481 px = 297 × 210 mm,
  i.e. A4 landscape) — top row `Inside Page 4, 3, 2, 1` rotated 180, bottom row
  `Right Flap, Back Cover, Front Cover, Left Flap` upright; "No cutting required"
  <https://3skulls.itch.io/pocketfold>.
* `pocketverter`'s pocketfold layout, which places the eight pages as
  `7r, 6r, 5r, 4r, 3, 8, 1, 2` on the same 4×2 landscape canvas
  <https://github.com/Laur401/pocketverter/blob/master/src/Layouts.tsx>.

**Status.** Verified by machine: one slot per grid cell, offsets a permutation of
`0…7`, rotations only `0/180`, single-sided, the literal grid equals both cited sources,
and the guide creases are exactly the creases the fold prose names. **Taken from the
sources, not fold-verified:** the panel→page assignment, because a gate fold has no
linear collapse to simulate (see *Scope*). When you fold a proof sheet, check that
page 1 lands on the front cover, page 8 on the back, and pages 4–7 on the inside spread.
One printing note from the source: the back of the sheet is *not* a print face here, so
the fold is printed single-sided; 3 Skulls' "usable full-page interior on the reverse"
only applies if you duplex the same content.

*(Earlier revisions stated the pocketfold on the A4 portrait face as a 4 rows × 2 cols
grid. That was an unverified guess — it was the discrepancy this document used to flag —
and is replaced by the sourced landscape map above.)*

## 4. `saddle_signature(N)` — nested saddle-stitch signature

Leaf *k* (0-based, outermost first) carries front `(N-2k, 1+2k)` and back
`(2+2k, N-1-2k)`, i.e. `(front_left, front_right, back_left, back_right)`. For `N = 8`:

```
(8, 1, 2, 7)      # outer sheet:  [8 | 1] front, [2 | 7] back
(6, 3, 4, 5)      # inner sheet:  [6 | 3] front, [4 | 5] back
```

`verify_signature(N)` checks two things: every page `1…N` appears exactly once, and the
nested reading (in through the leaves — front cover, then each sheet's back-left and the
next sheet's front-right — then back out through the reversed leaves) yields
`1, 2, …, N`. Verified for `N = 4, 8, 16, 32` (`4/8/16/32` pages, `1/2/4/8` leaves). The
formula is the standard nested saddle-stitch imposition, e.g. the classic page-map
reference in idmillington's *Layout* imposition helpers
<http://idmillington.github.io/layout/reference/pages_imposition.html> and any bookstore
"booklet" imposition guide.

## 5. `fold_guides(kind)`

| kind | folds | cut | notes |
|------|-------|-----|-------|
| `zine` | 3 column creases (x = .25/.5/.75) + 1 row crease (y = .5) | 1, along y=.5 from x=.25 to x=.75 | the slit crosses the middle two columns only |
| `pocketfold` | 3 column creases (x = .25/.5/.75) + 1 row crease (y = .5) | none | same crease set as the zine (arms at .25/.75, lengthwise half at .5, widthwise half at y = .5) but the gate fold holds the sheet together, so there is no slit |

Any other `kind` raises `ValueError` — including `pocketmod`, which is no longer a fold
kind.

## Checks run

`tests/test_folds.py` (33 tests, `python -m unittest tests.test_folds`) asserts: slot
counts and one-slot-per-cell; offsets are a permutation of `0…n-1`; rotations only
`0/180`; every slot inside the grid; `template_reading_order == range(8)` for the zine
and **`AssertionError` for the pocketfold** (no linear model, on purpose); the zine grid
equals the published map literally; the simulator (fold only, no table) rebuilds that
grid; the pocketfold grid equals its two documented maps; the published PocketMod card
equals the zine map with the rows swapped; `pocketmod_template` is gone and
`MODE_ALIASES` loads an old `pocketmod` job as a landscape zine with a warning;
`saddle_signature` passes `verify_signature` for `4/8/16/32` with each page once; guide
fractions are sane with the expected counts (and the pocketfold has no cut); and the
page-chunking semantics.
