"""Facade and import smoke tests for the split impose package."""
from __future__ import annotations

import unittest
from pathlib import Path


class ImposeSplitTest(unittest.TestCase):
    def test_facade_re_exports_plan_api_and_models(self):
        from mdprint import impose
        from mdprint.impose import common, models, planning, rendering, verification

        self.assertEqual(impose.FACE_NAMES, ("Front", "Back"))
        self.assertIn("zine", impose.STYLE_CUT_MODES)
        for name in ("build_plan", "pad_to", "plan_text", "render_plan", "placed_rect",
                     "_cell_rect", "slot_rotations", "face_index_for_page",
                     "printed_index_for_page", "sheet_outline", "face_text",
                     "assembly_instructions", "can_copy_logical_pdf", "calibration_shift"):
            self.assertTrue(callable(getattr(impose, name)), name)
        self.assertTrue(isinstance(impose.Plan, type))
        self.assertTrue(isinstance(impose.SheetPlan, type))
        self.assertEqual(impose.pad_to(10, 4), 12)
        self.assertTrue(planning.__doc__ and rendering.__doc__ and verification.__doc__)
        self.assertTrue(models.__doc__ and common.__doc__)

    def test_split_replaces_monolith_with_focused_modules(self):
        root = Path(__file__).resolve().parent.parent / "mdprint"
        self.assertFalse((root / "impose.py").exists())
        package = root / "impose"
        for name in ("common", "models", "planning", "rendering", "verification"):
            path = package / f"{name}.py"
            self.assertTrue(path.is_file(), name)
            self.assertLess(len(path.read_text(encoding="utf-8").splitlines()), 350, name)
        self.assertTrue((package / "__init__.py").is_file())


if __name__ == "__main__":
    unittest.main()
