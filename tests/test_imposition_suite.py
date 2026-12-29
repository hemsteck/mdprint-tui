"""Consolidated behaviour suite: imposition (8 original module(s)).
Sources: test_impose.py, test_impose_split.py, test_folds.py, test_signature.py, test_creep.py, test_cover.py, test_auto_rotate.py, test_guides.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    from pathlib import Path

    import pymupdf as fitz

    from mdprint.geometry import resolve
    from mdprint.impose import build_plan, pad_to, plan_text
    from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'styles'
    def make_job(mode='booklet', **sheet_kw):
        style = get_style('t-plain', FIXTURES); job = Job(mode=mode, style_id=style.id, css=CssSpec(style_id=style.id, style_dir=str(FIXTURES)), sheet=SheetSpec(**sheet_kw))
        return (job, style)
    def plan_for(pages, mode='booklet', **sheet_kw):
        job, style = make_job(mode, **sheet_kw); geom = resolve(job, style)
        return (build_plan(pages, geom, job), geom, job)
    def original_a7_grid(padded: int, sheet_index: int, leaves_per_sheet: int=4, cols: int=4, rows: int=2):
        front = [[None] * cols for _ in range(rows)]; back = [[None] * cols for _ in range(rows)]
        for leaf in range(leaves_per_sheet):
            k = sheet_index * leaves_per_sheet + leaf; col, row = (leaf % 2, leaf // 2)
            front[row][col * 2] = padded - 2 * k; front[row][col * 2 + 1] = 1 + 2 * k
            back[row][(1 - col) * 2] = 2 + 2 * k; back[row][(1 - col) * 2 + 1] = padded - 1 - 2 * k
        return (front, back)
    def clip(grid, page_count):
        return [[p if p and p <= page_count else None for p in row] for row in grid]
    class TestBookletImposition(unittest.TestCase):
        def test_matches_original_a7_layout(self):
            plan, geom, _ = plan_for(32, mode='booklet', paper='A4', pages_per_sheet=16); self.assertEqual(plan.sheet_count, 2)
            self.assertEqual((geom.cols, geom.rows), (4, 2))
            for sheet_index in range(2):
                front, back = original_a7_grid(32, sheet_index); self.assertEqual(plan.sheets[sheet_index].faces[0], front)
                self.assertEqual(plan.sheets[sheet_index].faces[1], back)
        def test_matches_original_a7_layout_with_padding(self):
            plan, _, _ = plan_for(20, mode='booklet', paper='A4', pages_per_sheet=16); self.assertEqual((plan.page_count, plan.padded, plan.sheet_count), (20, 32, 2))
            for sheet_index in range(2):
                front, back = original_a7_grid(32, sheet_index); self.assertEqual(plan.sheets[sheet_index].faces[0], clip(front, 20))
                self.assertEqual(plan.sheets[sheet_index].faces[1], clip(back, 20))
        def test_first_sheet_is_outermost(self):
            plan, _, _ = plan_for(20, mode='booklet', paper='A4', pages_per_sheet=16); self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 9)))
            self.assertEqual(sorted(plan.sheets[1].page_numbers()), list(range(9, 21)))
        def test_every_page_appears_exactly_once_in_the_booklet(self):
            for size in (4, 8, 16, 32):
                pages = size * 2; plan, geom, _ = plan_for(pages, mode='booklet', paper='A4', pages_per_sheet=size)
                seen = [p for sheet in plan.sheets for p in sheet.page_numbers()]; self.assertEqual(sorted(seen), list(range(1, pages + 1)), f'pages_per_sheet={size}')
        def test_nesting_invariant_consecutive_faces(self):
            for per_sheet in (4, 8, 16):
                plan, geom, _ = plan_for(per_sheet * 2, mode='booklet', paper='A4', pages_per_sheet=per_sheet); cols = geom.cols
                for sheet in plan.sheets:
                    front = sheet.faces[0]; back = sheet.faces[1]
                    for row in range(len(front)):
                        for col in range(cols):
                            a, b = (front[row][col], back[row][cols - 1 - col])
                            if a and b:
                                self.assertEqual(abs(a - b), 1, f'S={per_sheet} cell {row},{col}')
        def test_nesting_invariant_leaf_pairs_sum_to_S_plus_1(self):
            for per_sheet in (4, 8, 16):
                plan, geom, _ = plan_for(per_sheet * 2, mode='booklet', paper='A4', pages_per_sheet=per_sheet); S = plan.padded
                cols = geom.cols; leaf_cols = cols // 2
                for sheet_index, sheet in enumerate(plan.sheets):
                    front, back = (sheet.faces[0], sheet.faces[1])
                    for leaf in range(geom.pages_per_face // 2):
                        k = sheet_index * (geom.pages_per_face // 2) + leaf; lr, lc = divmod(leaf, leaf_cols)
                        fl, fr = (front[lr][2 * lc], front[lr][2 * lc + 1]); bl, br = (back[lr][cols - 2 - 2 * lc], back[lr][cols - 1 - 2 * lc])
                        self.assertEqual({fl, bl}, {S - 2 * k, 2 + 2 * k}); self.assertEqual({fr, br}, {1 + 2 * k, S - 1 - 2 * k})
                        self.assertEqual(fl + bl + fr + br, 2 * (S + 1))
        def test_cut_and_fold_guides_a7(self):
            plan, geom, _ = plan_for(32, mode='booklet', paper='A4', pages_per_sheet=16); folds = sorted((round(f['at'], 4) for f in plan.fold_lines if f['orientation'] == 'v'))
            cuts_v = sorted((round(c['at'], 4) for c in plan.cut_lines if c['orientation'] == 'v')); cuts_h = sorted((round(c['at'], 4) for c in plan.cut_lines if c['orientation'] == 'h'))
            self.assertEqual(folds, [0.25, 0.75]); self.assertEqual(cuts_v, [0.5])
            self.assertEqual(cuts_h, [0.5])
        def test_single_sided_plan_has_one_face(self):
            plan, geom, _ = plan_for(8, mode='booklet', paper='A4', pages_per_sheet=8, duplex=False); self.assertEqual(len(plan.sheets[0].faces), 1)
            self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 9)))
    class TestOtherModes(unittest.TestCase):
        def test_pages_mode_pads_to_even(self):
            plan, geom, _ = plan_for(5, mode='pages', paper='A4', duplex=True); self.assertEqual((plan.padded, plan.sheet_count), (6, 3))
            self.assertEqual(plan.sheets[2].faces[1][0][0], None)
        def test_pages_mode_single_sided(self):
            plan, geom, _ = plan_for(3, mode='pages', paper='A4', duplex=False); self.assertEqual((plan.padded, plan.sheet_count), (3, 3))
            self.assertEqual(len(plan.sheets[0].faces), 1)
        def test_nup_reading_order_and_mirroring(self):
            plan, geom, _ = plan_for(8, mode='nup', paper='A4', pages_per_sheet=8, orientation='portrait', duplex=True, flip='short'); self.assertEqual((geom.cols, geom.rows), (2, 2))
            front, back = plan.sheets[0].faces; self.assertEqual(front, [[1, 2], [3, 4]])
            self.assertEqual(back, [[6, 5], [8, 7]]); plan2, geom2, _ = plan_for(8, mode='nup', paper='A4', pages_per_sheet=8, orientation='portrait', duplex=True, flip='long')
            front2, back2 = plan2.sheets[0].faces; self.assertEqual(front2, [[1, 2], [3, 4]])
            self.assertEqual(back2, [[8, 7], [6, 5]])
        def test_nup_four_per_sheet_duplex_is_two_per_face(self):
            plan, geom, _ = plan_for(8, mode='nup', paper='A4', pages_per_sheet=4, orientation='auto', duplex=True, flip='short'); self.assertEqual(geom.pages_per_face, 2)
            self.assertEqual(len(plan.sheets[0].faces), 2); numbers = [p for sheet in plan.sheets for p in sheet.page_numbers()]
            self.assertEqual(sorted(numbers), list(range(1, 9)))
        def test_nup_nine_up(self):
            plan, geom, _ = plan_for(9, mode='nup', paper='A4', pages_per_sheet=9, duplex=False); self.assertEqual((geom.cols, geom.rows), (3, 3))
            self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 10)))
        def test_pad_to(self):
            self.assertEqual(pad_to(0, 8), 8); self.assertEqual(pad_to(1, 8), 8)
            self.assertEqual(pad_to(8, 8), 8); self.assertEqual(pad_to(9, 8), 16)
        def test_plan_text_renders_map(self):
            plan, _, _ = plan_for(16, mode='booklet', paper='A4', pages_per_sheet=16); text = plan_text(plan)
            self.assertIn('Sheet 1', text); self.assertIn('16', text)
    class TestFoldModes(unittest.TestCase):
        def setUp(self):
            try:
                from mdprint import folds
                folds.zine_template()
            except Exception as exc:
                self.skipTest(f'fold templates unavailable: {exc}')
        def test_zine_template_matches_published_map(self):
            from mdprint import folds
            slots = {(s.row, s.col): s for s in folds.zine_template()}; self.assertEqual(len(slots), 8)
            bottom = [slots[1, c].offset for c in range(4)]; top = [slots[0, c].offset for c in range(4)]
            self.assertEqual(bottom, [5, 6, 7, 0]); self.assertEqual(top, [4, 3, 2, 1])
            for c in range(4):
                self.assertEqual(slots[0, c].rotate, 180)
        def test_zine_plan_pages(self):
            plan, geom, _ = plan_for(8, mode='zine', paper='A4'); self.assertEqual(plan.sheet_count, 1)
            self.assertEqual(len(plan.sheets[0].faces), 1); self.assertEqual(sorted(plan.sheets[0].page_numbers()), list(range(1, 9)))
            self.assertTrue(plan.cut_lines, 'zine needs a cut line')
        def test_fold_modes_pad_to_template(self):
            plan, geom, _ = plan_for(10, mode='zine', paper='A4'); self.assertEqual((plan.padded, plan.sheet_count), (16, 2))
            self.assertEqual(plan.blank_slots, 6)
        def test_reading_order_is_sequential(self):
            from mdprint import folds
            for tpl in (folds.zine_template(), folds.pocketfold_template()):
                self.assertEqual(sorted((s.offset for s in tpl)), list(range(len(tpl))))
    class TestFlipRenderPath(unittest.TestCase):
        @staticmethod
        def _src(pages: int=8):
            doc = fitz.open()
            for n in range(1, pages + 1):
                page = doc.new_page(width=595, height=842); page.insert_text((70, 120), f'PAGE{n}', fontsize=48, fontname='helv')
                page.insert_link({'kind': fitz.LINK_URI, 'uri': f'https://x/{n}', 'from': fitz.Rect(70, 130, 220, 150)})
            return doc
        def _render(self, flip: str, offsets=(0, 0)):
            import tempfile

            from mdprint import impose
            job, style = make_job('nup', paper='A4', orientation='portrait', duplex=True, flip=flip, pages_per_sheet=8); job.calibration_printer = 'Test printer'
            job.calibration_x_mm, job.calibration_y_mm = offsets; geom = resolve(job, style)
            plan = build_plan(8, geom, job); src = self._src()
            with tempfile.TemporaryDirectory(prefix='mdprint-flip-', ignore_cleanup_errors=True) as tmp:
                src_path = Path(tmp) / 'src.pdf'; out_path = Path(tmp) / 'out.pdf'
                src.save(str(src_path)); impose.render_plan(plan, src_path, out_path, job)
                return fitz.open(str(out_path))
        def test_long_edge_rotates_back_faces_and_keeps_links(self):
            doc = self._render('long'); self.assertEqual(doc.page_count, 2)
            front, back = (doc[0], doc[1]); self.assertEqual(front.rotation, 0, 'front stays upright')
            self.assertEqual(back.rotation, 180, 'back is half-turned for the pack flip'); W, H = (back.rect.width, back.rect.height)
            words = {w[4]: ((w[0] + w[2]) / 2, (w[1] + w[3]) / 2) for w in back.get_text('words')}; cw, ch = (W / 2, H / 2)
            for label, (x, y) in words.items():
                cell = (int(y // ch), int(x // cw)); vis = (int((H - y) // ch), int((W - x) // cw))
                if label == 'PAGE8':
                    self.assertEqual(cell, (0, 0), 'plan cell (0,0) holds page 8'); self.assertEqual(vis, (1, 1), 'reader sees it bottom-right')
                if label == 'PAGE5':
                    self.assertEqual(cell, (1, 1)); self.assertEqual(vis, (0, 0), "reader's top-left is page 5")
            links = [link for link in back.get_links() if link.get('uri')]; self.assertEqual(len(links), 4)
            doc.close()
        def test_short_edge_keeps_back_upright_with_no_rotation(self):
            doc = self._render('short'); self.assertEqual(doc[1].rotation, 0, 'short-edge back is not turned')
            self.assertEqual(doc.page_count, 2); doc.close()
        def test_registration_moves_only_the_back_in_visible_coordinates(self):
            from mdprint.paper import PT_PER_MM
            for flip in ('short', 'long'):
                with self.subTest(flip=flip), self._render(flip) as before, self._render(flip, (2, 1)) as adjusted:
                    self.assertEqual(before[0].search_for('PAGE1'), adjusted[0].search_for('PAGE1')); old, new = (doc[1].search_for('PAGE8')[0] * doc[1].rotation_matrix for doc in (before, adjusted))
                    self.assertAlmostEqual(new.x0 - old.x0, 2 * PT_PER_MM, places=2); self.assertAlmostEqual(new.y0 - old.y0, PT_PER_MM, places=2)
    class PagesPlacementTest(unittest.TestCase):
        def test_padding_off_omits_the_unused_back_face(self):
            job, style = make_job('pages', duplex=True, pad_to_even=False); plan = build_plan(3, resolve(job, style), job)
            self.assertEqual([len(sheet.faces) for sheet in plan.sheets], [2, 1]); self.assertEqual(plan.faces_by_page, {1: [0], 2: [1], 3: [2]})
        def test_geometry_controls_prevent_the_copy_path(self):
            from mdprint import impose
            job, style = make_job('pages', guides='none'); self.assertTrue(impose.can_copy_logical_pdf(build_plan(2, resolve(job, style), job), job))
            for key, value in (('marks', 'corners'), ('gap_mm', 8), ('sheet_margin_mm', 4), ('bleed_mm', 1), ('guides', 'frame')):
                with self.subTest(key=key):
                    job, style = make_job('pages', **{key: value}); plan = build_plan(2, resolve(job, style), job)
                    self.assertFalse(impose.can_copy_logical_pdf(plan, job))
        def test_requested_trim_fits_at_actual_size(self):
            from mdprint import impose
            from mdprint.paper import PT_PER_MM
            job, style = make_job('nup', duplex=False, pages_per_sheet=2, trim_width_mm=95, trim_height_mm=105, fit='actual-size', gap_mm=4); geom = resolve(job, style)
            plan = build_plan(2, geom, job); rect = impose.placed_rect(plan, job, 0, 0, 0, 0)
            self.assertAlmostEqual(rect.width / PT_PER_MM, 95); self.assertAlmostEqual(rect.height / PT_PER_MM, 105)
        def test_gap_cannot_consume_the_cell(self):
            from mdprint.geometry import LayoutError
            job, style = make_job('nup', paper='A7', duplex=False, cols=4, rows=4, gap_mm=20)
            with self.assertRaises(LayoutError) as caught:
                resolve(job, style)
            self.assertEqual(caught.exception.field, 'sheet.gap_mm')
    return [TestBookletImposition, TestOtherModes, TestFoldModes, TestFlipRenderPath, PagesPlacementTest]
expose(globals(), _load_1())
def _load_2():
    from pathlib import Path
    class ImposeSplitTest(unittest.TestCase):
        def test_facade_re_exports_plan_api_and_models(self):
            from mdprint import impose
            from mdprint.impose import common, models, planning, rendering, verification
            self.assertEqual(impose.FACE_NAMES, ('Front', 'Back')); self.assertIn('zine', impose.STYLE_CUT_MODES)
            for name in ('build_plan', 'pad_to', 'plan_text', 'render_plan', 'placed_rect', '_cell_rect', 'slot_rotations', 'face_index_for_page', 'printed_index_for_page', 'sheet_outline', 'face_text', 'assembly_instructions', 'can_copy_logical_pdf', 'calibration_shift'):
                self.assertTrue(callable(getattr(impose, name)), name)
            self.assertTrue(isinstance(impose.Plan, type)); self.assertTrue(isinstance(impose.SheetPlan, type))
            self.assertEqual(impose.pad_to(10, 4), 12); self.assertTrue(planning.__doc__ and rendering.__doc__ and verification.__doc__)
            self.assertTrue(models.__doc__ and common.__doc__)
        def test_split_replaces_monolith_with_focused_modules(self):
            root = Path(__file__).resolve().parent.parent / 'mdprint'; self.assertFalse((root / 'impose.py').exists())
            package = root / 'impose'
            for name in ('common', 'models', 'planning', 'rendering', 'verification'):
                path = package / f'{name}.py'; self.assertTrue(path.is_file(), name)
                self.assertLess(len(path.read_text(encoding='utf-8').splitlines()), 350, name)
            self.assertTrue((package / '__init__.py').is_file())
    return [ImposeSplitTest]
expose(globals(), _load_2())
def _load_3():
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
    ZINE_PUBLISHED = [[(4, 180), (3, 180), (2, 180), (1, 180)], [(5, 0), (6, 0), (7, 0), (0, 0)]]; POCKETMOD_PUBLISHED = [[(5, 0), (6, 0), (7, 0), (0, 0)], [(4, 180), (3, 180), (2, 180), (1, 180)]]
    POCKETFOLD_PUBLISHED = [[(6, 180), (5, 180), (4, 180), (3, 180)], [(2, 0), (7, 0), (0, 0), (1, 0)]]
    def _grid(template):
        rows = max((s.row for s in template)) + 1; cols = max((s.col for s in template)) + 1
        g = [[None] * cols for _ in range(rows)]
        for s in template:
            g[s.row][s.col] = (s.offset, s.rotate)
        return g
    class TestSlotGrid(unittest.TestCase):
        def test_dataclass_fields(self):
            s = Slot(side=0, row=1, col=2, rotate=180, offset=3); self.assertEqual((s.side, s.row, s.col, s.rotate, s.offset), (0, 1, 2, 180, 3))
            with self.assertRaises(Exception):
                s.offset = 9
        def _check_common(self, template, rows, cols):
            n = rows * cols; self.assertEqual(len(template), n, 'slot count')
            self.assertEqual(sorted((s.offset for s in template)), list(range(n)), 'offsets must be a permutation of 0..n-1')
            for s in template:
                self.assertIn(s.rotate, (0, 180), 'rotate must be 0 or 180'); self.assertEqual(s.side, 0, 'single-sided patterns use side 0 only')
                self.assertTrue(0 <= s.row < rows); self.assertTrue(0 <= s.col < cols)
            cells = {(s.row, s.col) for s in template}; self.assertEqual(len(cells), n, 'one slot per grid cell')
        def test_zine_shape(self):
            self._check_common(zine_template(), 2, 4)
        def test_pocketfold_shape(self):
            self._check_common(pocketfold_template(), 2, 4)
    class TestReadingOrder(unittest.TestCase):
        def test_zine_reads_0_to_n(self):
            self.assertEqual(template_reading_order(zine_template()), list(range(8)))
        def test_pocketfold_has_no_linear_fold_model(self):
            with self.assertRaises(AssertionError):
                template_reading_order(pocketfold_template())
        def test_verify_template_passes(self):
            for t in (zine_template(), pocketfold_template()):
                verify_template(t)
        def test_verify_template_detects_bad_placement(self):
            bad = list(zine_template()); a = next((i for i, s in enumerate(bad) if s.offset == 0))
            b = next((i for i, s in enumerate(bad) if s.offset == 5)); bad[a] = Slot(bad[a].side, bad[a].row, bad[a].col, bad[a].rotate, 5)
            bad[b] = Slot(bad[b].side, bad[b].row, bad[b].col, bad[b].rotate, 0)
            with self.assertRaises(AssertionError):
                verify_template(bad)
        def test_verify_template_detects_wrong_rotation(self):
            bad = [Slot(s.side, s.row, s.col, 90 if s.offset == 3 else s.rotate, s.offset) for s in zine_template()]
            with self.assertRaises(AssertionError):
                verify_template(bad)
    class TestZinePublishedMap(unittest.TestCase):
        def test_literal_grid(self):
            self.assertEqual(_grid(zine_template()), ZINE_PUBLISHED)
        def test_pages_match_narrative(self):
            g = _grid(zine_template()); bottom_pages = [off + 1 for off, rot in g[1]]
            top_pages = [off + 1 for off, rot in g[0]]; self.assertEqual(bottom_pages, [6, 7, 8, 1], 'bottom row left->right')
            self.assertEqual(top_pages, [5, 4, 3, 2], 'top row left->right'); self.assertTrue(all((rot == 180 for off, rot in g[0])), 'top row rotated 180')
            self.assertTrue(all((rot == 0 for off, rot in g[1])), 'bottom row upright')
    class TestSimulatorReproducesZine(unittest.TestCase):
        def test_simulator_rebuilds_published_grid(self):
            rows, cols = (2, 4); state = {}
            for r in range(rows):
                for c in range(cols):
                    state[r, c] = [((r, c), +1, +1), (None, +1, -1)]
            for op in folds._ZINE_FOLD:
                state = folds._fold(state, *op)
            order = []
            for cel in sorted(state.keys()):
                for tok, u, n in state[cel]:
                    if tok is not None:
                        order.append((tok, u))
            rebuilt = [[None] * cols for _ in range(rows)]
            for idx, (tok, u) in enumerate(order):
                rebuilt[tok[0]][tok[1]] = (idx, 0 if u == +1 else 180)
            self.assertEqual(rebuilt, ZINE_PUBLISHED)
        def test_folded_pages_are_all_upright(self):
            state = {}
            for r in range(2):
                for c in range(4):
                    off, rot = ZINE_PUBLISHED[r][c]; u0 = +1 if rot == 0 else -1
                    state[r, c] = [(off, u0, +1), (None, u0, -1)]
            for op in folds._ZINE_FOLD:
                state = folds._fold(state, *op)
            ups = [u for cel in sorted(state) for o, u, n in state[cel] if o is not None]; self.assertTrue(all((u == +1 for u in ups)), 'all pages must fold upright')
    class TestPocketModIsTheZine(unittest.TestCase):
        def test_no_pocketmod_template(self):
            self.assertFalse(hasattr(folds, 'pocketmod_template'), 'pocketmod_template was merged into the zine template')
        def test_published_pocketmod_is_zine_with_rows_swapped(self):
            self.assertEqual(POCKETMOD_PUBLISHED, [ZINE_PUBLISHED[1], ZINE_PUBLISHED[0]])
        def test_published_map_knows_only_the_two_folds(self):
            self.assertEqual(published_map('zine'), ZINE_PUBLISHED); self.assertEqual(published_map('pocketfold'), POCKETFOLD_PUBLISHED)
            with self.assertRaises(ValueError):
                published_map('pocketmod')
        def test_mode_alias_maps_pocketmod_to_zine(self):
            from mdprint.spec import MODE_ALIASES, MODES
            self.assertNotIn('pocketmod', MODES); self.assertEqual(MODE_ALIASES.get('pocketmod'), 'zine')
        def test_old_job_loads_as_zine_on_landscape(self):
            from mdprint.spec import Job
            job = Job.from_dict({'mode': 'pocketmod', 'sheet': {'paper': 'A4', 'orientation': 'portrait'}, 'content': {}, 'css': {}}); self.assertEqual(job.mode, 'zine')
            self.assertEqual(job.sheet.orientation, 'landscape'); self.assertTrue(any(('pocketmod' in w for w in job.validate())), 'loading a removed mode must say so')
    class TestPocketfold(unittest.TestCase):
        def test_matches_published_map(self):
            self.assertEqual(_grid(pocketfold_template()), POCKETFOLD_PUBLISHED); self.assertTrue(template_matches_published(pocketfold_template(), 'pocketfold'))
        def test_landscape_2_rows_4_cols(self):
            t = pocketfold_template(); self.assertEqual(len(t), 8)
            self.assertEqual(max((s.row for s in t)) + 1, 2); self.assertEqual(max((s.col for s in t)) + 1, 4)
        def test_pages_match_narrative(self):
            g = _grid(pocketfold_template()); bottom_pages = [off + 1 for off, rot in g[1]]
            top_pages = [off + 1 for off, rot in g[0]]; self.assertEqual(bottom_pages, [3, 8, 1, 2], 'Right Flap, Back Cover, Front Cover, Left Flap')
            self.assertEqual(top_pages, [7, 6, 5, 4], 'inside spread, right to left'); self.assertTrue(all((rot == 180 for off, rot in g[0])))
            self.assertTrue(all((rot == 0 for off, rot in g[1])))
        def test_front_and_back_cover_are_outside(self):
            g = _grid(pocketfold_template()); self.assertEqual(g[1][2][0] + 1, 1)
            self.assertEqual(g[1][1][0] + 1, 8)
        def test_single_sided(self):
            self.assertTrue(all((s.side == 0 for s in pocketfold_template())))
    class TestSaddleSignature(unittest.TestCase):
        def test_known_maps(self):
            self.assertEqual(saddle_signature(4), [(4, 1, 2, 3)]); self.assertEqual(saddle_signature(8), [(8, 1, 2, 7), (6, 3, 4, 5)])
            self.assertEqual(saddle_signature(16), [(16, 1, 2, 15), (14, 3, 4, 13), (12, 5, 6, 11), (10, 7, 8, 9)])
        def test_verify_signature(self):
            for n in (4, 8, 16, 32):
                verify_signature(n)
        def test_each_page_once(self):
            for n in (4, 8, 16, 32):
                pages = [p for leaf in saddle_signature(n) for p in leaf]; self.assertEqual(len(pages), n)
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
                self.assertIn(g['kind'], ('fold', 'cut')); self.assertIn(g['orientation'], ('h', 'v'))
                self.assertEqual(g['side'], 0); self.assertTrue(0.0 < g['at'] < 1.0, f'at out of range: {g}')
                self.assertTrue(0.0 <= g['start'] < g['end'] <= 1.0, f'extent: {g}')
        def test_zine(self):
            g = fold_guides('zine'); self._sane(g)
            self.assertEqual(sum((1 for x in g if x['kind'] == 'cut')), 1); self.assertEqual(len(g), 5)
            cut = next((x for x in g if x['kind'] == 'cut')); self.assertEqual((cut['orientation'], cut['at']), ('h', 0.5))
            self.assertEqual((cut['start'], cut['end']), (0.25, 0.75))
        def test_pocketfold_has_no_cut(self):
            g = fold_guides('pocketfold'); self._sane(g)
            self.assertEqual(len(g), 4); self.assertEqual(sum((1 for x in g if x['kind'] == 'cut')), 0, 'the gate fold needs no cut')
        def test_pocketfold_creases_match_the_stated_fold(self):
            g = fold_guides('pocketfold'); vertical = sorted((x['at'] for x in g if x['orientation'] == 'v'))
            horizontal = [x['at'] for x in g if x['orientation'] == 'h']; self.assertEqual(vertical, [0.25, 0.5, 0.75], 'arms + lengthwise half')
            self.assertEqual(horizontal, [0.5], 'widthwise half')
        def test_removed_kind_raises(self):
            with self.assertRaises(ValueError):
                fold_guides('pocketmod')
        def test_unknown_kind(self):
            with self.assertRaises(ValueError):
                fold_guides('nope')
    class TestPageChunking(unittest.TestCase):
        def test_offset_to_page_number(self):
            n = 8; pages = 20
            sheets = (pages + n - 1) // n; self.assertEqual(sheets, 3)
            last = [k * n + o + 1 for k in (2,) for o in range(n)]; self.assertEqual(last, [17, 18, 19, 20, 21, 22, 23, 24])
            self.assertTrue(all((p > pages for p in last[4:])), 'tail slots are blank')
    return [TestSlotGrid, TestReadingOrder, TestZinePublishedMap, TestSimulatorReproducesZine, TestPocketModIsTheZine, TestPocketfold, TestSaddleSignature, TestFoldGuides, TestPageChunking]
expose(globals(), _load_3())
def _load_4():
    from mdprint import geometry, impose, presets
    from mdprint.styles import get_style
    def _plan(pages: int, preset: str='a7-booklet-a4', **sheet):
        job = presets.get_preset(preset); job.inputs = []
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        geom = geometry.resolve(job, get_style(job.css.style_id or None)); return impose.build_plan(pages, geom, job)
    def _face(plan, sheet_index: int, face_index: int) -> list[list[int | None]]:
        return [list(row) for row in plan.sheets[sheet_index].faces[face_index]]
    class SingleSignatureRegressionTest(unittest.TestCase):
        def test_the_default_is_still_one_nested_signature(self):
            plan = _plan(16); self.assertEqual(plan.sheet_count, 1)
            self.assertEqual(plan.signature_pages, 0); self.assertEqual(_face(plan, 0, 0)[0][:2], [16, 1])
        def test_a_thirty_two_page_document_is_one_signature_of_two_sheets(self):
            plan = _plan(32); self.assertEqual(plan.sheet_count, 2)
            self.assertEqual(plan.signature_pages, 0); self.assertEqual(_face(plan, 1, 0)[0][:2], [24, 9])
        def test_an_option_hint_is_recorded_only_when_splitting(self):
            self.assertFalse([n for n in _plan(32).notes if 'signature' in n])
    class SignatureSplitTest(unittest.TestCase):
        def setUp(self):
            self.plan = _plan(32, signature_pages=16)
        def test_the_document_is_cut_into_signatures(self):
            self.assertEqual(self.plan.signature_pages, 16); self.assertEqual(self.plan.sheet_count, 2)
            self.assertTrue([n for n in self.plan.notes if 'signatures' in n])
        def test_every_signature_numbers_its_own_pages(self):
            first = _face(self.plan, 0, 0); second = _face(self.plan, 1, 0)
            self.assertEqual([[None if n is None else n + 16 for n in row] for row in first], second); self.assertEqual(first[0][:2], [16, 1])
            self.assertEqual(second[0][:2], [32, 17])
        def test_backs_follow_the_same_rule(self):
            first = _face(self.plan, 0, 1); second = _face(self.plan, 1, 1)
            self.assertEqual([[None if n is None else n + 16 for n in row] for row in first], second)
        def test_a_signature_is_rounded_up_to_whole_sheets(self):
            plan = _plan(20, signature_pages=12); self.assertEqual(plan.signature_pages, 16)
        def test_the_last_signature_is_padded_with_blanks(self):
            plan = _plan(20, signature_pages=16); self.assertEqual(plan.padded, 32)
            self.assertEqual(plan.sheet_count, 2); front = _face(plan, 1, 0)
            back = _face(plan, 1, 1); self.assertEqual(sorted((n for row in front for n in row if n)), [17, 19])
            self.assertEqual(sorted((n for row in back for n in row if n)), [18, 20]); self.assertEqual(sorted((n for row in front + back for n in row if n)), [17, 18, 19, 20], 'the second signature holds exactly the rest')
            self.assertEqual(sum((1 for row in front + back for n in row if n is None)), 12, 'every unused cell stays blank — no invented pages')
        def test_settings_larger_than_the_document_keep_one_signature(self):
            plan = _plan(16, signature_pages=64); self.assertEqual(plan.sheet_count, 1)
            self.assertEqual(plan.signature_pages, 0)
        def test_partial_signature_keeps_every_page_and_can_pad_to_equal_size(self):
            for pages in (20, 33):
                with self.subTest(pages=pages):
                    settings = dict(pages_per_sheet=4, signature_pages=8); plan = _plan(pages, **settings)
                    equal = _plan(pages, equal_signatures=True, **settings)
                    for proof in (plan, equal):
                        placed = sorted((number for sheet in proof.sheets for number in sheet.page_numbers())); self.assertEqual(placed, list(range(1, pages + 1)))
                    self.assertEqual(plan.signature_sizes[-1], 4); self.assertEqual(equal.signature_sizes[-1], 8)
                    self.assertEqual(equal.sheet_count, plan.sheet_count + 1)
        def test_a_sixty_four_page_book_is_four_signatures(self):
            plan = _plan(64, signature_pages=16); self.assertEqual(plan.sheet_count, 4)
            self.assertEqual(plan.signature_pages, 16); self.assertEqual(_face(plan, 3, 0)[0][:2], [64, 49])
        def test_the_mode_is_left_alone_in_other_modes(self):
            plan = _plan(8, preset='nup-4-handout', signature_pages=16); self.assertEqual(plan.mode, 'nup')
            self.assertEqual(plan.signature_pages, 0)
    class SignatureCreepTest(unittest.TestCase):
        def test_each_cut_leaf_shifts_toward_its_own_fold(self):
            plan = _plan(40, creep_mm=0.4)
            for side in (0, 1):
                shifts = [plan.creep[1, side, 0, col] for col in range(4)]; self.assertGreater(shifts[0], 0)
                self.assertLess(shifts[1], 0); self.assertGreater(shifts[2], 0)
                self.assertLess(shifts[3], 0)
        def test_every_signature_compensates_from_its_own_outermost_sheet(self):
            plan = _plan(32, signature_pages=16, creep_mm=2.0); first_sheet = {k: v for k, v in plan.creep.items() if k[0] == 0}
            second_sheet = {k: v for k, v in plan.creep.items() if k[0] == 1}; self.assertEqual({k[1:]: v for k, v in first_sheet.items()}, {k[1:]: v for k, v in second_sheet.items()}, 'a signature must not inherit the creep depth of the one before')
        def test_the_spine_is_reported_for_the_signature_and_the_book(self):
            plan = _plan(32, signature_pages=16, paper_thickness_mm=0.13); self.assertAlmostEqual(plan.signature_spine_mm, 4 * 0.13, places=6)
            self.assertAlmostEqual(plan.spine_mm, 8 * 0.13, places=6)
    class SignatureInstructionsTest(unittest.TestCase):
        def test_the_instructions_explain_the_split(self):
            plan = _plan(32, signature_pages=16, paper_thickness_mm=0.13); text = impose.assembly_instructions(plan, presets.get_preset('a7-booklet-a4'))
            self.assertIn('signatures', text); self.assertIn('16 pages', text)
    return [SingleSignatureRegressionTest, SignatureSplitTest, SignatureCreepTest, SignatureInstructionsTest]
expose(globals(), _load_4())
def _load_5():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import geometry, impose, presets
    from mdprint.paper import PT_PER_MM
    from mdprint.styles import get_style
    def _job(preset: str, **sheet) -> 'object':
        job = presets.get_preset(preset); job.inputs = []
        for key, value in sheet.items():
            setattr(job.sheet, key, value)
        return job
    def _plan(job, pages: int):
        style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
        return (impose.build_plan(pages, geom, job), geom)
    def _source(path: Path, geom, pages: int) -> Path:
        doc = fitz.open()
        for number in range(1, pages + 1):
            page = doc.new_page(width=geom.page_w_mm * PT_PER_MM, height=geom.page_h_mm * PT_PER_MM); page.insert_text((10 * PT_PER_MM, 10 * PT_PER_MM), f'PAGE{number}', fontsize=6)
        doc.save(path); doc.close()
        return path
    class CreepValueTest(unittest.TestCase):
        def test_zero_disables_it(self):
            self.assertEqual(impose.booklet_creep_mm(_job('a7-booklet-a4'), 4), 0.0)
        def test_an_explicit_value_wins(self):
            job = _job('a7-booklet-a4', creep_mm=1.5, paper_thickness_mm=0.13); self.assertEqual(impose.booklet_creep_mm(job, 4), 1.5)
        def test_thickness_derives_it_from_the_leaf_count(self):
            job = _job('a7-booklet-a4', paper_thickness_mm=0.1); self.assertAlmostEqual(impose.booklet_creep_mm(job, 4), 0.3, places=6)
            self.assertAlmostEqual(impose.booklet_creep_mm(job, 1), 0.0, places=6)
    class CreepPlanTest(unittest.TestCase):
        def setUp(self):
            self.job = _job('a7-booklet-a4', creep_mm=2.0); self.plan, self.geom = _plan(self.job, 16)
        def test_the_outermost_leaf_does_not_move(self):
            self.assertNotIn((0, 0, 0, 0), self.plan.creep); self.assertNotIn((0, 0, 0, 1), self.plan.creep)
        def test_the_innermost_leaf_moves_the_full_amount(self):
            self.assertAlmostEqual(self.plan.creep[0, 0, 1, 2], 2.0, places=6); self.assertAlmostEqual(self.plan.creep[0, 0, 1, 3], -2.0, places=6)
        def test_the_shift_points_at_the_spine(self):
            for (sheet, face, row, col), dx in self.plan.creep.items():
                with self.subTest(cell=(face, row, col)):
                    self.assertEqual(dx > 0, col % 2 == 0)
        def test_the_back_face_is_compensated_too(self):
            self.assertAlmostEqual(self.plan.creep[0, 1, 1, 0], 2.0, places=6); self.assertAlmostEqual(self.plan.creep[0, 1, 1, 1], -2.0, places=6)
        def test_depth_grows_monotonically(self):
            self.assertEqual(self.plan.creep.get((0, 0, 0, 0), 0.0), 0.0); self.assertEqual(self.plan.creep.get((0, 0, 0, 1), 0.0), 0.0)
            self.assertAlmostEqual(abs(self.plan.creep[0, 0, 0, 2]), 2.0 / 3, places=6); self.assertAlmostEqual(abs(self.plan.creep[0, 0, 1, 0]), 4.0 / 3, places=6)
            self.assertAlmostEqual(abs(self.plan.creep[0, 0, 1, 2]), 2.0, places=6)
        def test_spine_estimate(self):
            job = _job('a7-booklet-a4', paper_thickness_mm=0.13); plan, _geom = _plan(job, 16)
            self.assertAlmostEqual(plan.spine_mm, 4 * 0.13, places=6)
    class CreepRenderTest(unittest.TestCase):
        def test_the_placed_page_moves_toward_the_spine(self):
            plain = _job('a7-booklet-a4'); creeped = _job('a7-booklet-a4', creep_mm=2.0)
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp); plan_a, geom = _plan(plain, 16)
                src = _source(tmp / 'src.pdf', geom, 16); out_a = tmp / 'plain.pdf'
                impose.render_plan(plan_a, src, out_a, plain); plan_b, _geom = _plan(creeped, 16)
                out_b = tmp / 'creep.pdf'; impose.render_plan(plan_b, src, out_b, creeped)
                x_plain = self._word_x(out_a, 'PAGE10'); x_creep = self._word_x(out_b, 'PAGE10')
                self.assertIsNotNone(x_plain); self.assertIsNotNone(x_creep)
                self.assertAlmostEqual(x_creep - x_plain, 2.0 * PT_PER_MM, delta=0.5)
        @staticmethod
        def _word_x(pdf: Path, needle: str) -> float | None:
            doc = fitz.open(pdf)
            try:
                for word in doc[0].get_text('words'):
                    if word[4] == needle:
                        return word[0]
            finally:
                doc.close()
            return None
    class CreepValidationTest(unittest.TestCase):
        def test_the_range_is_zero_to_five_millimetres(self):
            for value in (0.0, 0.5, 5.0):
                with self.subTest(value=value):
                    _job('a7-booklet-a4', creep_mm=value).validate()
        def test_a_value_outside_the_range_is_refused(self):
            for value in (-0.1, 5.5):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        _job('a7-booklet-a4', creep_mm=value).validate()
        def test_only_a_booklet_has_leaves_to_compensate(self):
            job = presets.default_job(); job.mode = 'nup'
            job.sheet.pages_per_sheet = 4; job.sheet.creep_mm = 2.0
            geom = geometry.resolve(job, get_style(job.css.style_id or None)); plan = impose.build_plan(8, geom, job)
            self.assertEqual(plan.creep, {}); self.assertTrue(any(('creep' in warning for warning in job.validate())))
    class CreepAccumulatesTest(unittest.TestCase):
        preset = 'a5-booklet-a4'; pages = 16
        creep = 2.0
        @classmethod
        def setUpClass(cls):
            cls.tmp = tempfile.TemporaryDirectory(); cls.plain_job = _job(cls.preset)
            cls.creep_job = _job(cls.preset, creep_mm=cls.creep); cls.plain_plan, cls.geom = _plan(cls.plain_job, cls.pages)
            creep_plan, _geom = _plan(cls.creep_job, cls.pages); cls.creep_plan = creep_plan
            cls.src = _source(Path(cls.tmp.name) / 'src.pdf', cls.geom, cls.pages); cls.plain_pdf = Path(cls.tmp.name) / 'plain.pdf'
            cls.creep_pdf = Path(cls.tmp.name) / 'creep.pdf'; impose.render_plan(cls.plain_plan, cls.src, cls.plain_pdf, cls.plain_job)
            impose.render_plan(cls.creep_plan, cls.src, cls.creep_pdf, cls.creep_job); cls.before = cls._positions(cls.plain_pdf)
            cls.after = cls._positions(cls.creep_pdf)
        @classmethod
        def tearDownClass(cls):
            cls.tmp.cleanup()
        @staticmethod
        def _positions(pdf) -> dict:
            found = {}; doc = fitz.open(str(pdf))
            try:
                for index, page in enumerate(doc):
                    for word in page.get_text('words'):
                        if word[4].startswith('PAGE') and word[4][4:].isdigit():
                            found[int(word[4][4:])] = (index, word[0], word[1])
            finally:
                doc.close()
            return found
        def sheet_offsets(self):
            out: dict[int, list] = {}
            for number, (index, _x, _y) in self.before.items():
                sheet, _face = impose.face_index_for_page(self.plain_plan, index); out.setdefault(sheet, []).append((self.after[number][1] - self.before[number][1], self.before[number][1]))
            return out
        def test_every_page_is_still_on_the_sheet(self):
            self.assertEqual(len(self.before), self.pages); self.assertEqual(len(self.after), self.pages)
        def test_the_outermost_sheet_does_not_move(self):
            offsets = self.sheet_offsets(); self.assertEqual(sorted(offsets), [0, 1, 2, 3])
            for delta, _x in offsets[0]:
                self.assertAlmostEqual(delta, 0.0, delta=1e-06, msg='the sheet on the outside of the signature is untouched')
        def test_the_offset_grows_sheet_by_sheet_towards_the_inside(self):
            offsets = self.sheet_offsets(); sheets = sorted(offsets)
            measured = [max((abs(delta) for delta, _x in offsets[sheet])) for sheet in sheets]; leaves = len(sheets)
            for position, sheet in enumerate(sheets):
                expected = self.creep * position / (leaves - 1) * PT_PER_MM
                with self.subTest(sheet=sheet):
                    self.assertAlmostEqual(measured[position], expected, delta=0.03, msg=f'sheet {sheet + 1} of {leaves}: measured {measured[position]:.2f} pt, expected {expected:.2f} pt')
            self.assertEqual(measured, sorted(measured), 'the shift must not jump backwards')
        def test_every_page_moves_towards_the_spine(self):
            middle = self.geom.sheet_w_mm * PT_PER_MM / 2
            for sheet, entries in self.sheet_offsets().items():
                for delta, x in entries:
                    with self.subTest(sheet=sheet, x=round(x, 1)):
                        if x + 1.0 < middle:
                            self.assertGreater(delta, -1e-06, 'a left-hand page moves right')
                        else:
                            self.assertLess(delta, 1e-06, 'a right-hand page moves left')
        def test_both_faces_of_a_sheet_carry_the_same_offset(self):
            for sheet in self.creep_plan.sheets:
                per_face = []
                for face in sheet.faces:
                    numbers = [n for row in face for n in row if n]; per_face.append(max((abs(self.after[n][1] - self.before[n][1]) for n in numbers)))
                with self.subTest(sheet=sheet.index):
                    self.assertEqual(len(per_face), len(sheet.faces)); self.assertAlmostEqual(max(per_face), min(per_face), delta=1e-06, msg=f'sheet {sheet.index + 1}: faces differ {per_face}')
                    if sheet.index == 0:
                        self.assertAlmostEqual(per_face[0], 0.0, delta=1e-06)
    return [CreepValueTest, CreepPlanTest, CreepRenderTest, CreepValidationTest, CreepAccumulatesTest]
expose(globals(), _load_5())
def _load_6():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import pdfops
    from mdprint.geometry import Geometry
    from mdprint.paper import PT_PER_MM
    def _geom() -> Geometry:
        return Geometry(mode='pages', page_w_mm=210.0, page_h_mm=297.0, sheet_w_mm=210.0, sheet_h_mm=297.0, orientation='portrait')
    def _two_page_pdf(path: Path, marked: bool=True) -> Path:
        doc = fitz.open()
        for number in range(1, 3):
            page = doc.new_page(width=210 * PT_PER_MM, height=297 * PT_PER_MM); page.insert_text((60, 80), '1' if marked and number == 1 else f'page {number}')
            page.insert_text((60, 100), f'body {number}')
        doc.save(path); doc.close()
        return path
    class BlankCoverTest(unittest.TestCase):
        def test_blank_page_is_inserted_first(self):
            with tempfile.TemporaryDirectory() as tmp:
                src = _two_page_pdf(Path(tmp) / 'in.pdf'); out = Path(tmp) / 'out.pdf'
                n = pdfops.add_blank_first(src, out, _geom()); self.assertEqual(n, 3)
                doc = fitz.open(out)
                try:
                    self.assertEqual(doc.page_count, 3); self.assertFalse(doc[0].get_text().strip(), 'the cover must be blank')
                    self.assertIn('body 1', doc[1].get_text()); self.assertIn('body 2', doc[2].get_text())
                finally:
                    doc.close()
        def test_cover_matches_the_page_size(self):
            with tempfile.TemporaryDirectory() as tmp:
                src = _two_page_pdf(Path(tmp) / 'in.pdf'); out = Path(tmp) / 'out.pdf'
                pdfops.add_blank_first(src, out, _geom()); doc = fitz.open(out)
                try:
                    w, h = (doc[0].rect.width / PT_PER_MM, doc[0].rect.height / PT_PER_MM); self.assertAlmostEqual(w, 210.0, delta=0.6)
                    self.assertAlmostEqual(h, 297.0, delta=0.6)
                finally:
                    doc.close()
        def test_geometry_is_optional(self):
            with tempfile.TemporaryDirectory() as tmp:
                src = _two_page_pdf(Path(tmp) / 'in.pdf'); out = Path(tmp) / 'out.pdf'
                self.assertEqual(pdfops.add_blank_first(src, out), 3)
    return [BlankCoverTest]
expose(globals(), _load_6())
def _load_7():
    import tempfile
    from pathlib import Path

    from mdprint import pipeline
    from mdprint.geometry import resolve
    from mdprint.spec import ContentSpec, Job, SheetSpec
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; SAMPLE = FIXTURES / 'sample.md'
    STYLE = '09-swiss-minimal'
    def have_renderer() -> bool:
        from mdprint import render
        try:
            return bool(render.find_browser())
        except Exception:
            return False
    def job(auto_rotate, **sheet):
        spec = dict(paper='A4', orientation='portrait', pages_per_sheet=2, duplex=False, cols=1, rows=2, auto_rotate=auto_rotate); spec.update(sheet)
        return Job(mode='nup', style_id=STYLE, content=ContentSpec(columns=1), sheet=SheetSpec(**spec))
    class GeometryTest(unittest.TestCase):
        def render(self, auto_rotate, **kw):
            return resolve(job(auto_rotate, **kw), get_style(STYLE, None))
        def test_a_forced_landscape_grid_rotates_only_when_asked(self):
            plain = self.render(False); self.assertFalse(plain.rotate_page)
            self.assertEqual((round(plain.page_w_mm), round(plain.page_h_mm)), (210, 148), 'without auto-rotate the page is shaped to the landscape cell'); self.assertEqual((round(plain.cell_w_mm), round(plain.cell_h_mm)), (210, 148))
            rotated = self.render(True); self.assertTrue(rotated.rotate_page)
            self.assertEqual((round(rotated.page_w_mm), round(rotated.page_h_mm)), (148, 210), 'auto-rotate keeps the logical page portrait'); self.assertEqual((round(rotated.cell_w_mm), round(rotated.cell_h_mm)), (210, 148))
        def test_other_modes_ignore_auto_rotate(self):
            style = get_style(STYLE, None)
            for mode, sheet in (('pages', {'auto_rotate': True}), ('booklet', {'auto_rotate': True, 'pages_per_sheet': 8, 'cols': None, 'rows': None}), ('zine', {'auto_rotate': True})):
                s = SheetSpec(**dict(paper='A4') | {k: v for k, v in sheet.items()})
                from mdprint.spec import ORIENTATIONS
                job_ = Job(mode=mode, style_id=STYLE, sheet=s); g = resolve(job_, style)
                self.assertFalse(g.rotate_page, mode); self.assertGreater(g.sheet_w_mm, 0)
        def test_an_explicit_grid_with_portrait_cells_needs_no_rotation(self):
            g = self.render(True, orientation='landscape', cols=2, rows=1); self.assertFalse(g.rotate_page, f'cell {g.cell_w_mm:.1f}x{g.cell_h_mm:.1f}')
        def test_natural_two_up_is_already_a_portrait_pair(self):
            style = get_style(STYLE, None); j = Job(mode='nup', style_id=STYLE, sheet=SheetSpec(paper='A4', pages_per_sheet=2, duplex=False))
            g = resolve(j, style); self.assertFalse(g.rotate_page)
            self.assertTrue(g.cell_h_mm > g.cell_w_mm, 'the search prefers portrait cells (landscape A4 sheet)')
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class RenderTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def measure(self, auto_rotate):
            import pymupdf
            job_ = job(auto_rotate); result = pipeline.build_file(job_, SAMPLE, style=get_style(STYLE, None))
            doc = pymupdf.open(result.print_pdf); sheet = doc[0].rect
            doc.close(); reader = pymupdf.open(result.reader_pdf)
            page = reader[0].rect; reader.close()
            return (sheet, page)
        def test_the_print_sheet_is_a4_and_the_reader_is_portrait(self):
            sheet, page = self.measure(True); self.assertAlmostEqual(sheet.width / 72 * 25.4, 210, delta=1)
            self.assertAlmostEqual(sheet.height / 72 * 25.4, 297, delta=1); self.assertAlmostEqual(page.width / 72 * 25.4, 148, delta=1)
            self.assertAlmostEqual(page.height / 72 * 25.4, 210, delta=1, msg='the reading page stays portrait while the cells are landscape')
    return [GeometryTest, RenderTest]
expose(globals(), _load_7())
def _load_8():
    import sys
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import geometry, impose, presets
    from mdprint.styles import get_style
    def plan_for(mode, pages=8, **sheet):
        job = presets.default_job(); job.mode = mode
        if sheet.get('pages_per_sheet'):
            job.sheet.pages_per_sheet = sheet['pages_per_sheet']
        style = get_style(None); geom = geometry.resolve(job, style)
        return (impose.build_plan(pages, geom, job), geom)
    class StyleGuidesTest(unittest.TestCase):
        def test_a_booklet_that_has_to_be_cut_draws_its_cuts(self):
            plan, geom = plan_for('booklet', pages=16, pages_per_sheet=4); self.assertTrue(plan.cut_lines, 'a 4-up booklet sheet is cut apart')
            self.assertEqual(impose.resolve_style_guides(plan, geom), 'fold+cut')
        def test_the_a7_on_a5_case_the_user_named(self):
            job = presets.default_job(); job.mode = 'booklet'
            job.sheet.pages_per_sheet = 8; style = get_style(None)
            geom = geometry.resolve(job, style); plan = impose.build_plan(8, geom, job)
            self.assertEqual(impose.resolve_style_guides(plan, geom), 'fold+cut'); vertical = [c for c in plan.cut_lines if c['orientation'] == 'v']
            horizontal = [c for c in plan.cut_lines if c['orientation'] == 'h']; self.assertTrue(vertical or horizontal, plan.cut_lines)
        def test_a_plan_with_nothing_to_cut_is_left_alone(self):
            plan, geom = plan_for('pages', pages=3); self.assertFalse(plan.cut_lines)
            self.assertEqual(impose.resolve_style_guides(plan, geom), 'none')
        def test_labels_still_draw_their_cut_grid(self):
            plan, geom = plan_for('labels', pages=1, pages_per_sheet=8); self.assertTrue(plan.cut_lines)
            self.assertEqual(impose.resolve_style_guides(plan, geom), 'fold+cut')
    return [StyleGuidesTest]
expose(globals(), _load_8())
