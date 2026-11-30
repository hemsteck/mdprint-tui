"""Tests for mdprint.folds — verified fold templates and saddle signatures.

Run:  cd <project root> && .venv/Scripts/python.exe -m unittest tests.test_folds -v
"""
import unittest

from mdprint import folds
from mdprint.folds import (
    Slot,
    fold_guides,
    pocketfold_template,
    published_map,
    saddle_signature,
    template_matches_published,
    template_reading_order,
    verify_signature,
    verify_template,
    zine_template,
)

# Published maps (see docs/folding.md for the source URLs).  Each entry is the
# (offset, rotate) grid, row 0 = top of the printed face.
ZINE_PUBLISHED = [
    [(4, 180), (3, 180), (2, 180), (1, 180)],   # pages 5,4,3,2 rotated 180
    [(5, 0), (6, 0), (7, 0), (0, 0)],           # pages 6,7,8,1 upright
]
# The published PocketMod card, on the same A4 landscape face: bottom row pages
# 6,7,8,1 upright, top row 5,4,3,2 rotated — i.e. exactly ZINE_PUBLISHED with the two
# rows swapped.  That is why mdprint has no separate pocketmod mode: the PocketMod is
# this zine fold (one sheet, one cut, 8 pages), folded the other way round.
POCKETMOD_PUBLISHED = [
    [(5, 0), (6, 0), (7, 0), (0, 0)],
    [(4, 180), (3, 180), (2, 180), (1, 180)],
]
# Pocketfold (3 Skulls Pub) on its A4 LANDSCAPE face, 2 rows x 4 cols: the top row is
# the inside spread (inside pages 4,3,2,1 = document pages 7,6,5,4, rotated 180) and
# the bottom row is "Right Flap, Back Cover, Front Cover, Left Flap" = pages 3,8,1,2
# upright.  Two independent sources agree; see docs/folding.md.
POCKETFOLD_PUBLISHED = [
    [(6, 180), (5, 180), (4, 180), (3, 180)],
    [(2, 0), (7, 0), (0, 0), (1, 0)],
]


def _grid(template):
    rows = max(s.row for s in template) + 1
    cols = max(s.col for s in template) + 1
    g = [[None] * cols for _ in range(rows)]
    for s in template:
        g[s.row][s.col] = (s.offset, s.rotate)
    return g


class TestSlotGrid(unittest.TestCase):
    def test_dataclass_fields(self):
        s = Slot(side=0, row=1, col=2, rotate=180, offset=3)
        self.assertEqual((s.side, s.row, s.col, s.rotate, s.offset), (0, 1, 2, 180, 3))
        with self.assertRaises(Exception):
            s.offset = 9  # frozen

    def _check_common(self, template, rows, cols):
        n = rows * cols
        self.assertEqual(len(template), n, "slot count")
        self.assertEqual(sorted(s.offset for s in template), list(range(n)),
                         "offsets must be a permutation of 0..n-1")
        for s in template:
            self.assertIn(s.rotate, (0, 180), "rotate must be 0 or 180")
            self.assertEqual(s.side, 0, "single-sided patterns use side 0 only")
            self.assertTrue(0 <= s.row < rows)
            self.assertTrue(0 <= s.col < cols)
        # exactly one slot per grid cell
        cells = {(s.row, s.col) for s in template}
        self.assertEqual(len(cells), n, "one slot per grid cell")

    def test_zine_shape(self):
        self._check_common(zine_template(), 2, 4)

    def test_pocketfold_shape(self):
        self._check_common(pocketfold_template(), 2, 4)


class TestReadingOrder(unittest.TestCase):
    def test_zine_reads_0_to_n(self):
        self.assertEqual(template_reading_order(zine_template()), list(range(8)))

    def test_pocketfold_has_no_linear_fold_model(self):
        # a gate fold is read by opening its arms, so there is no stack order to test;
        # this must fail loudly rather than pretend to verify the map
        with self.assertRaises(AssertionError):
            template_reading_order(pocketfold_template())

    def test_verify_template_passes(self):
        for t in (zine_template(), pocketfold_template()):
            verify_template(t)  # must not raise

    def test_verify_template_detects_bad_placement(self):
        bad = list(zine_template())
        # swap the offsets of two slots so the fold no longer reads 0..n-1
        a = next(i for i, s in enumerate(bad) if s.offset == 0)
        b = next(i for i, s in enumerate(bad) if s.offset == 5)
        bad[a] = Slot(bad[a].side, bad[a].row, bad[a].col, bad[a].rotate, 5)
        bad[b] = Slot(bad[b].side, bad[b].row, bad[b].col, bad[b].rotate, 0)
        with self.assertRaises(AssertionError):
            verify_template(bad)

    def test_verify_template_detects_wrong_rotation(self):
        bad = [Slot(s.side, s.row, s.col, 90 if s.offset == 3 else s.rotate, s.offset)
               for s in zine_template()]
        with self.assertRaises(AssertionError):
            verify_template(bad)


class TestZinePublishedMap(unittest.TestCase):
    def test_literal_grid(self):
        self.assertEqual(_grid(zine_template()), ZINE_PUBLISHED)

    def test_pages_match_narrative(self):
        g = _grid(zine_template())
        bottom_pages = [off + 1 for off, rot in g[1]]
        top_pages = [off + 1 for off, rot in g[0]]
        self.assertEqual(bottom_pages, [6, 7, 8, 1], "bottom row left->right")
        self.assertEqual(top_pages, [5, 4, 3, 2], "top row left->right")
        self.assertTrue(all(rot == 180 for off, rot in g[0]), "top row rotated 180")
        self.assertTrue(all(rot == 0 for off, rot in g[1]), "bottom row upright")


class TestSimulatorReproducesZine(unittest.TestCase):
    """The simulator, driven only by the fold and the grid shape (not the table),
    must rebuild the published zine map."""

    def test_simulator_rebuilds_published_grid(self):
        rows, cols = 2, 4
        # label each cell by its own coordinates, fold, read.
        state = {}
        for r in range(rows):
            for c in range(cols):
                state[(r, c)] = [((r, c), +1, +1), (None, +1, -1)]
        for op in folds._ZINE_FOLD:
            state = folds._fold(state, *op)
        order = []
        for cel in sorted(state.keys()):
            for (tok, u, n) in state[cel]:
                if tok is not None:
                    order.append((tok, u))
        # reading position -> offset, and upright (u == +1) -> rotate 0 else 180
        rebuilt = [[None] * cols for _ in range(rows)]
        for idx, (tok, u) in enumerate(order):
            rebuilt[tok[0]][tok[1]] = (idx, 0 if u == +1 else 180)
        self.assertEqual(rebuilt, ZINE_PUBLISHED)

    def test_folded_pages_are_all_upright(self):
        # place the published map, fold, every printed surface must end upright.
        state = {}
        for r in range(2):
            for c in range(4):
                off, rot = ZINE_PUBLISHED[r][c]
                u0 = +1 if rot == 0 else -1
                state[(r, c)] = [(off, u0, +1), (None, u0, -1)]
        for op in folds._ZINE_FOLD:
            state = folds._fold(state, *op)
        ups = [u for cel in sorted(state) for (o, u, n) in state[cel] if o is not None]
        self.assertTrue(all(u == +1 for u in ups), "all pages must fold upright")


class TestPocketModIsTheZine(unittest.TestCase):
    """The PocketMod is not a mode of its own: it is the zine fold, one cut, 8 pages."""

    def test_no_pocketmod_template(self):
        self.assertFalse(hasattr(folds, "pocketmod_template"),
                         "pocketmod_template was merged into the zine template")

    def test_published_pocketmod_is_zine_with_rows_swapped(self):
        self.assertEqual(POCKETMOD_PUBLISHED, [ZINE_PUBLISHED[1], ZINE_PUBLISHED[0]])

    def test_published_map_knows_only_the_two_folds(self):
        self.assertEqual(published_map("zine"), ZINE_PUBLISHED)
        self.assertEqual(published_map("pocketfold"), POCKETFOLD_PUBLISHED)
        with self.assertRaises(ValueError):
            published_map("pocketmod")

    def test_mode_alias_maps_pocketmod_to_zine(self):
        from mdprint.spec import MODE_ALIASES, MODES
        self.assertNotIn("pocketmod", MODES)
        self.assertEqual(MODE_ALIASES.get("pocketmod"), "zine")

    def test_old_job_loads_as_zine_on_landscape(self):
        from mdprint.spec import Job
        job = Job.from_dict({"mode": "pocketmod",
                             "sheet": {"paper": "A4", "orientation": "portrait"},
                             "content": {}, "css": {}})
        self.assertEqual(job.mode, "zine")
        self.assertEqual(job.sheet.orientation, "landscape")
        self.assertTrue(any("pocketmod" in w for w in job.validate()),
                        "loading a removed mode must say so")


class TestPocketfold(unittest.TestCase):
    def test_matches_published_map(self):
        self.assertEqual(_grid(pocketfold_template()), POCKETFOLD_PUBLISHED)
        self.assertTrue(template_matches_published(pocketfold_template(), "pocketfold"))

    def test_landscape_2_rows_4_cols(self):
        t = pocketfold_template()
        self.assertEqual(len(t), 8)
        self.assertEqual(max(s.row for s in t) + 1, 2)
        self.assertEqual(max(s.col for s in t) + 1, 4)

    def test_pages_match_narrative(self):
        g = _grid(pocketfold_template())
        bottom_pages = [off + 1 for off, rot in g[1]]
        top_pages = [off + 1 for off, rot in g[0]]
        self.assertEqual(bottom_pages, [3, 8, 1, 2],
                         "Right Flap, Back Cover, Front Cover, Left Flap")
        self.assertEqual(top_pages, [7, 6, 5, 4], "inside spread, right to left")
        self.assertTrue(all(rot == 180 for off, rot in g[0]))
        self.assertTrue(all(rot == 0 for off, rot in g[1]))

    def test_front_and_back_cover_are_outside(self):
        # page 1 is the front cover and page 8 the back cover: in the published map
        # they are the two centre panels of the flap row, which is what the closed
        # gate fold shows
        g = _grid(pocketfold_template())
        self.assertEqual(g[1][2][0] + 1, 1)
        self.assertEqual(g[1][1][0] + 1, 8)

    def test_single_sided(self):
        self.assertTrue(all(s.side == 0 for s in pocketfold_template()))


class TestSaddleSignature(unittest.TestCase):
    def test_known_maps(self):
        self.assertEqual(saddle_signature(4), [(4, 1, 2, 3)])
        self.assertEqual(saddle_signature(8), [(8, 1, 2, 7), (6, 3, 4, 5)])
        self.assertEqual(saddle_signature(16),
                         [(16, 1, 2, 15), (14, 3, 4, 13), (12, 5, 6, 11), (10, 7, 8, 9)])

    def test_verify_signature(self):
        for n in (4, 8, 16, 32):
            verify_signature(n)  # must not raise

    def test_each_page_once(self):
        for n in (4, 8, 16, 32):
            pages = [p for leaf in saddle_signature(n) for p in leaf]
            self.assertEqual(len(pages), n)
            self.assertEqual(sorted(pages), list(range(1, n + 1)))

    def test_leaf_count(self):
        for n, leaves in ((4, 1), (8, 2), (16, 4), (32, 8)):
            self.assertEqual(len(saddle_signature(n)), leaves)

    def test_rejects_bad_page_counts(self):
        for n in (3, 5, 6, 0, -4):
            with self.assertRaises(ValueError):
                saddle_signature(n)


class TestFoldGuides(unittest.TestCase):
    def _sane(self, guides):
        self.assertTrue(guides)
        for g in guides:
            self.assertIn(g["kind"], ("fold", "cut"))
            self.assertIn(g["orientation"], ("h", "v"))
            self.assertEqual(g["side"], 0)
            self.assertTrue(0.0 < g["at"] < 1.0, f"at out of range: {g}")
            self.assertTrue(0.0 <= g["start"] < g["end"] <= 1.0, f"extent: {g}")

    def test_zine(self):
        g = fold_guides("zine")
        self._sane(g)
        self.assertEqual(sum(1 for x in g if x["kind"] == "cut"), 1)
        self.assertEqual(len(g), 5)   # 3 column folds + 1 row fold + 1 cut
        cut = next(x for x in g if x["kind"] == "cut")
        self.assertEqual((cut["orientation"], cut["at"]), ("h", 0.5))
        self.assertEqual((cut["start"], cut["end"]), (0.25, 0.75))

    def test_pocketfold_has_no_cut(self):
        g = fold_guides("pocketfold")
        self._sane(g)
        self.assertEqual(len(g), 4)   # lengthwise half + two arms + widthwise half
        self.assertEqual(sum(1 for x in g if x["kind"] == "cut"), 0,
                         "the gate fold needs no cut")

    def test_pocketfold_creases_match_the_stated_fold(self):
        g = fold_guides("pocketfold")
        vertical = sorted(x["at"] for x in g if x["orientation"] == "v")
        horizontal = [x["at"] for x in g if x["orientation"] == "h"]
        self.assertEqual(vertical, [0.25, 0.5, 0.75], "arms + lengthwise half")
        self.assertEqual(horizontal, [0.5], "widthwise half")

    def test_removed_kind_raises(self):
        with self.assertRaises(ValueError):
            fold_guides("pocketmod")

    def test_unknown_kind(self):
        with self.assertRaises(ValueError):
            fold_guides("nope")


class TestPageChunking(unittest.TestCase):
    def test_offset_to_page_number(self):
        # chunk k, slot offset o -> document page k*n + o + 1 (blank past the end)
        n = 8
        pages = 20
        sheets = (pages + n - 1) // n
        self.assertEqual(sheets, 3)
        last = [k * n + o + 1 for k in (2,) for o in range(n)]
        self.assertEqual(last, [17, 18, 19, 20, 21, 22, 23, 24])
        self.assertTrue(all(p > pages for p in last[4:]), "tail slots are blank")


if __name__ == "__main__":
    unittest.main()
