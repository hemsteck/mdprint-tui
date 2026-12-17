"""Imposition tests: page maps, the classic nesting invariants and the
compatibility of the A7 booklet layout with the original droplet formula."""
from __future__ import annotations

import unittest
from pathlib import Path

import pymupdf as fitz

from mdprint.geometry import resolve
from mdprint.impose import build_plan, pad_to, plan_text
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
from mdprint.styles import get_style

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "styles"


def make_job(mode="booklet", **sheet_kw):
    style = get_style("t-plain", FIXTURES)
    job = Job(mode=mode, style_id=style.id,
              css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)),
              sheet=SheetSpec(**sheet_kw))
    return job, style


def plan_for(pages, mode="booklet", **sheet_kw):
    job, style = make_job(mode, **sheet_kw)
    geom = resolve(job, style)
    return build_plan(pages, geom, job), geom, job


def original_a7_grid(padded: int, sheet_index: int, leaves_per_sheet: int = 4,
                     cols: int = 4, rows: int = 2):
    """Re-implementation of the placement the original Markdown_DROPLET used.

    The original numbered every leaf of the whole booklet (global nesting), so the
    first printed sheet carries page 1 and the highest page number.
    """
    front = [[None] * cols for _ in range(rows)]
    back = [[None] * cols for _ in range(rows)]
    for leaf in range(leaves_per_sheet):
        k = sheet_index * leaves_per_sheet + leaf
        col, row = leaf % 2, leaf // 2
        front[row][col * 2] = padded - 2 * k
        front[row][col * 2 + 1] = 1 + 2 * k
        back[row][(1 - col) * 2] = 2 + 2 * k
        back[row][(1 - col) * 2 + 1] = padded - 1 - 2 * k
    return front, back


def clip(grid, page_count):
    return [[(p if p and p <= page_count else None) for p in row] for row in grid]


class TestBookletImposition(unittest.TestCase):
    def test_matches_original_a7_layout(self):
        plan, geom, _ = plan_for(32, mode="booklet", paper="A4", pages_per_sheet=16)
        self.assertEqual(plan.sheet_count, 2)
        self.assertEqual((geom.cols, geom.rows), (4, 2))
        for sheet_index in range(2):
            front, back = original_a7_grid(32, sheet_index)
            self.assertEqual(plan.sheets[sheet_index].faces[0], front)
            self.assertEqual(plan.sheets[sheet_index].faces[1], back)

    def test_matches_original_a7_layout_with_padding(self):
        """20 pages on 2 sheets: the original's placement, blanks where > 20."""
        plan, _, _ = plan_for(20, mode="booklet", paper="A4", pages_per_sheet=16)
        self.assertEqual((plan.page_count, plan.padded, plan.sheet_count), (20, 32, 2))
        for sheet_index in range(2):
            front, back = original_a7_grid(32, sheet_index)
            self.assertEqual(plan.sheets[sheet_index].faces[0], clip(front, 20))
            self.assertEqual(plan.sheets[sheet_index].faces[1], clip(back, 20))

    def test_first_sheet_is_outermost(self):
        plan, _, _ = plan_for(20, mode="booklet", paper="A4", pages_per_sheet=16)
        self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 9)))
        self.assertEqual(sorted(plan.sheets[1].page_numbers()), list(range(9, 21)))

    def test_every_page_appears_exactly_once_in_the_booklet(self):
        for size in (4, 8, 16, 32):
            pages = size * 2
            plan, geom, _ = plan_for(pages, mode="booklet", paper="A4",
                                     pages_per_sheet=size)
            seen = [p for sheet in plan.sheets for p in sheet.page_numbers()]
            self.assertEqual(sorted(seen), list(range(1, pages + 1)),
                             f"pages_per_sheet={size}")

    def test_nesting_invariant_consecutive_faces(self):
        """A leaf's two faces are consecutive pages: |front - mirrored back| == 1."""
        for per_sheet in (4, 8, 16):
            plan, geom, _ = plan_for(per_sheet * 2, mode="booklet", paper="A4",
                                     pages_per_sheet=per_sheet)
            cols = geom.cols
            for sheet in plan.sheets:
                front = sheet.faces[0]
                back = sheet.faces[1]
                for row in range(len(front)):
                    for col in range(cols):
                        a, b = front[row][col], back[row][cols - 1 - col]
                        if a and b:
                            self.assertEqual(abs(a - b), 1, f"S={per_sheet} cell {row},{col}")

    def test_nesting_invariant_leaf_pairs_sum_to_S_plus_1(self):
        """Nested signatures: the leaf carrying page p carries S+1-p (S = padded)."""
        for per_sheet in (4, 8, 16):
            plan, geom, _ = plan_for(per_sheet * 2, mode="booklet", paper="A4",
                                     pages_per_sheet=per_sheet)
            S = plan.padded
            cols = geom.cols
            leaf_cols = cols // 2
            for sheet_index, sheet in enumerate(plan.sheets):
                front, back = sheet.faces[0], sheet.faces[1]
                for leaf in range(geom.pages_per_face // 2):
                    k = sheet_index * (geom.pages_per_face // 2) + leaf
                    lr, lc = divmod(leaf, leaf_cols)
                    fl, fr = front[lr][2 * lc], front[lr][2 * lc + 1]
                    bl, br = back[lr][cols - 2 - 2 * lc], back[lr][cols - 1 - 2 * lc]
                    self.assertEqual({fl, bl}, {S - 2 * k, 2 + 2 * k})
                    self.assertEqual({fr, br}, {1 + 2 * k, S - 1 - 2 * k})
                    self.assertEqual(fl + bl + fr + br, 2 * (S + 1))

    def test_cut_and_fold_guides_a7(self):
        plan, geom, _ = plan_for(32, mode="booklet", paper="A4", pages_per_sheet=16)
        folds = sorted(round(f["at"], 4) for f in plan.fold_lines if f["orientation"] == "v")
        cuts_v = sorted(round(c["at"], 4) for c in plan.cut_lines if c["orientation"] == "v")
        cuts_h = sorted(round(c["at"], 4) for c in plan.cut_lines if c["orientation"] == "h")
        self.assertEqual(folds, [0.25, 0.75])
        self.assertEqual(cuts_v, [0.5])
        self.assertEqual(cuts_h, [0.5])

    def test_single_sided_plan_has_one_face(self):
        plan, geom, _ = plan_for(8, mode="booklet", paper="A4", pages_per_sheet=8,
                                 duplex=False)
        self.assertEqual(len(plan.sheets[0].faces), 1)
        self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 9)))


class TestOtherModes(unittest.TestCase):
    def test_pages_mode_pads_to_even(self):
        plan, geom, _ = plan_for(5, mode="pages", paper="A4", duplex=True)
        self.assertEqual((plan.padded, plan.sheet_count), (6, 3))
        self.assertEqual(plan.sheets[2].faces[1][0][0], None)

    def test_pages_mode_single_sided(self):
        plan, geom, _ = plan_for(3, mode="pages", paper="A4", duplex=False)
        self.assertEqual((plan.padded, plan.sheet_count), (3, 3))
        self.assertEqual(len(plan.sheets[0].faces), 1)

    def test_nup_reading_order_and_mirroring(self):
        plan, geom, _ = plan_for(8, mode="nup", paper="A4", pages_per_sheet=8,
                                 orientation="portrait", duplex=True, flip="short")
        self.assertEqual((geom.cols, geom.rows), (2, 2))
        front, back = plan.sheets[0].faces
        self.assertEqual(front, [[1, 2], [3, 4]])
        self.assertEqual(back, [[6, 5], [8, 7]])
        plan2, geom2, _ = plan_for(8, mode="nup", paper="A4", pages_per_sheet=8,
                                   orientation="portrait", duplex=True, flip="long")
        front2, back2 = plan2.sheets[0].faces
        self.assertEqual(front2, [[1, 2], [3, 4]])
        self.assertEqual(back2, [[8, 7], [6, 5]])

    def test_nup_four_per_sheet_duplex_is_two_per_face(self):
        plan, geom, _ = plan_for(8, mode="nup", paper="A4", pages_per_sheet=4,
                                 orientation="auto", duplex=True, flip="short")
        self.assertEqual(geom.pages_per_face, 2)
        self.assertEqual(len(plan.sheets[0].faces), 2)
        numbers = [p for sheet in plan.sheets for p in sheet.page_numbers()]
        self.assertEqual(sorted(numbers), list(range(1, 9)))

    def test_nup_nine_up(self):
        plan, geom, _ = plan_for(9, mode="nup", paper="A4", pages_per_sheet=9,
                                 duplex=False)
        self.assertEqual((geom.cols, geom.rows), (3, 3))
        self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 10)))

    def test_pad_to(self):
        self.assertEqual(pad_to(0, 8), 8)
        self.assertEqual(pad_to(1, 8), 8)
        self.assertEqual(pad_to(8, 8), 8)
        self.assertEqual(pad_to(9, 8), 16)

    def test_plan_text_renders_map(self):
        plan, _, _ = plan_for(16, mode="booklet", paper="A4", pages_per_sheet=16)
        text = plan_text(plan)
        self.assertIn("Sheet 1", text)
        self.assertIn("16", text)


class TestFoldModes(unittest.TestCase):
    def setUp(self):
        try:
            from mdprint import folds
            folds.zine_template()
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"fold templates unavailable: {exc}")

    def test_zine_template_matches_published_map(self):
        from mdprint import folds
        slots = {(s.row, s.col): s for s in folds.zine_template()}
        self.assertEqual(len(slots), 8)
        bottom = [slots[(1, c)].offset for c in range(4)]
        top = [slots[(0, c)].offset for c in range(4)]
        self.assertEqual(bottom, [5, 6, 7, 0])
        self.assertEqual(top, [4, 3, 2, 1])
        for c in range(4):
            self.assertEqual(slots[(0, c)].rotate, 180)

    def test_zine_plan_pages(self):
        plan, geom, _ = plan_for(8, mode="zine", paper="A4")
        self.assertEqual(plan.sheet_count, 1)
        self.assertEqual(len(plan.sheets[0].faces), 1)
        self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 9)))
        self.assertTrue(plan.cut_lines, "zine needs a cut line")

    def test_fold_modes_pad_to_template(self):
        plan, geom, _ = plan_for(10, mode="zine", paper="A4")
        self.assertEqual((plan.padded, plan.sheet_count), (16, 2))
        self.assertEqual(plan.blank_slots, 6)

    def test_reading_order_is_sequential(self):
        from mdprint import folds
        for tpl in (folds.zine_template(), folds.pocketfold_template()):
            self.assertEqual(sorted(s.offset for s in tpl), list(range(len(tpl))))


class TestFlipRenderPath(unittest.TestCase):
    """Item 8: the 180-degree flip pass in `impose.render_plan`.

    The plan-level mirroring of a long-edge (side-bound) duplex pack is tested
    above; this class proves the *rendered* back face is actually half-turned:
    the flip is applied as a page /Rotate flag on the odd (back) pages, so the
    reader who turns the pack over the long edge sees 5,6,7,8 upright, and the
    injected URI links survive the turn.
    """

    @staticmethod
    def _src(pages: int = 8):
        doc = fitz.open()
        for n in range(1, pages + 1):
            page = doc.new_page(width=595, height=842)
            page.insert_text((70, 120), f"PAGE{n}", fontsize=48, fontname="helv")
            page.insert_link({"kind": fitz.LINK_URI, "uri": f"https://x/{n}",
                              "from": fitz.Rect(70, 130, 220, 150)})
        return doc

    def _render(self, flip: str, offsets=(0, 0)):
        import tempfile

        from mdprint import impose
        job, style = make_job("nup", paper="A4", orientation="portrait",
                              duplex=True, flip=flip, pages_per_sheet=8)
        job.calibration_printer = "Test printer"
        job.calibration_x_mm, job.calibration_y_mm = offsets
        geom = resolve(job, style)
        plan = build_plan(8, geom, job)
        src = self._src()
        with tempfile.TemporaryDirectory(prefix="mdprint-flip-",
                                         ignore_cleanup_errors=True) as tmp:
            src_path = Path(tmp) / "src.pdf"
            out_path = Path(tmp) / "out.pdf"
            src.save(str(src_path))
            impose.render_plan(plan, src_path, out_path, job)
            return fitz.open(str(out_path))

    def test_long_edge_rotates_back_faces_and_keeps_links(self):
        doc = self._render("long")
        self.assertEqual(doc.page_count, 2)
        front, back = doc[0], doc[1]
        self.assertEqual(front.rotation, 0, "front stays upright")
        self.assertEqual(back.rotation, 180, "back is half-turned for the pack flip")
        # the /Rotate flag turns the page: reader's visible top-left = PAGE5, and
        # the stored content space still maps to the plan [[8,7],[6,5]]
        W, H = back.rect.width, back.rect.height
        words = {w[4]: ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
                 for w in back.get_text("words")}
        # a word whose centre is at the plan's (0,0) cell content position sits
        # visually bottom-right after the 180 turn — i.e. PAGE8 moves there
        cw, ch = W / 2, H / 2
        for label, (x, y) in words.items():
            cell = (int(y // ch), int(x // cw))
            vis = (int((H - y) // ch), int((W - x) // cw))
            if label == "PAGE8":
                self.assertEqual(cell, (0, 0), "plan cell (0,0) holds page 8")
                self.assertEqual(vis, (1, 1), "reader sees it bottom-right")
            if label == "PAGE5":
                self.assertEqual(cell, (1, 1))
                self.assertEqual(vis, (0, 0), "reader's top-left is page 5")
        # the injected URI links survive the /Rotate turn (old copy loop dropped them);
        # the 2x2 back face carries pages 5-8 → exactly 4 links
        links = [link for link in back.get_links() if link.get("uri")]
        self.assertEqual(len(links), 4)
        doc.close()

    def test_short_edge_keeps_back_upright_with_no_rotation(self):
        doc = self._render("short")
        self.assertEqual(doc[1].rotation, 0, "short-edge back is not turned")
        self.assertEqual(doc.page_count, 2)
        doc.close()

    def test_registration_moves_only_the_back_in_visible_coordinates(self):
        from mdprint.paper import PT_PER_MM

        for flip in ("short", "long"):
            with self.subTest(flip=flip), self._render(flip) as before, self._render(flip, (2, 1)) as adjusted:
                self.assertEqual(before[0].search_for("PAGE1"), adjusted[0].search_for("PAGE1"))
                old, new = (
                    doc[1].search_for("PAGE8")[0] * doc[1].rotation_matrix for doc in (before, adjusted)
                )
                self.assertAlmostEqual(new.x0 - old.x0, 2 * PT_PER_MM, places=2)
                self.assertAlmostEqual(new.y0 - old.y0, PT_PER_MM, places=2)


class PagesPlacementTest(unittest.TestCase):
    def test_padding_off_omits_the_unused_back_face(self):
        job, style = make_job("pages", duplex=True, pad_to_even=False)
        plan = build_plan(3, resolve(job, style), job)
        self.assertEqual([len(sheet.faces) for sheet in plan.sheets], [2, 1])
        self.assertEqual(plan.faces_by_page, {1: [0], 2: [1], 3: [2]})

    def test_geometry_controls_prevent_the_copy_path(self):
        from mdprint import impose

        job, style = make_job("pages", guides="none")
        self.assertTrue(impose.can_copy_logical_pdf(build_plan(2, resolve(job, style), job), job))
        for key, value in (("marks", "corners"), ("gap_mm", 8), ("sheet_margin_mm", 4),
                           ("bleed_mm", 1), ("guides", "frame")):
            with self.subTest(key=key):
                job, style = make_job("pages", **{key: value})
                plan = build_plan(2, resolve(job, style), job)
                self.assertFalse(impose.can_copy_logical_pdf(plan, job))

    def test_requested_trim_fits_at_actual_size(self):
        from mdprint import impose
        from mdprint.paper import PT_PER_MM

        job, style = make_job("nup", duplex=False, pages_per_sheet=2, trim_width_mm=95,
                              trim_height_mm=105, fit="actual-size", gap_mm=4)
        geom = resolve(job, style)
        plan = build_plan(2, geom, job)
        rect = impose.placed_rect(plan, job, 0, 0, 0, 0)
        self.assertAlmostEqual(rect.width / PT_PER_MM, 95)
        self.assertAlmostEqual(rect.height / PT_PER_MM, 105)

    def test_gap_cannot_consume_the_cell(self):
        from mdprint.geometry import LayoutError

        job, style = make_job("nup", paper="A7", duplex=False, cols=4, rows=4, gap_mm=20)
        with self.assertRaises(LayoutError) as caught:
            resolve(job, style)
        self.assertEqual(caught.exception.field, "sheet.gap_mm")


if __name__ == "__main__":
    unittest.main()
