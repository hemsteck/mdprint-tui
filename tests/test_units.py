"""One unit table for the whole program.

``paper.parse_mm``, ``geometry._length_var`` and ``cssbuild.parse_len`` were three
near-identical parsers that disagreed on what a bare number means (mm in a style variable,
pt in CSS).  They now delegate to ``mdprint.units`` — these tests pin the semantics *and*
that the duplicated tables do not come back.
"""
from __future__ import annotations

import inspect
import unittest

from mdprint import cssbuild, geometry, paper, units


class ParseMmTest(unittest.TestCase):
    def test_bare_number_is_millimetres(self):
        self.assertEqual(units.parse_mm("5"), 5.0)
        self.assertEqual(units.parse_mm(5), 5.0)

    def test_units(self):
        self.assertAlmostEqual(units.parse_mm("0.2in"), 5.08, places=6)
        self.assertAlmostEqual(units.parse_mm("1,5cm"), 15.0, places=6)
        self.assertAlmostEqual(units.parse_mm("72pt"), 25.4, places=6)

    def test_default_and_errors(self):
        self.assertEqual(units.parse_mm(None, 7.0), 7.0)
        self.assertEqual(units.parse_mm("", 7.0), 7.0)
        with self.assertRaises(ValueError):
            units.parse_mm("wide")
        with self.assertRaises(ValueError):
            units.parse_mm(None)

    def test_paper_reexports_the_same_function(self):
        self.assertIs(paper.parse_mm, units.parse_mm)
        self.assertEqual(paper.PT_PER_MM, units.PT_PER_MM)
        self.assertEqual(paper.MM_PER_IN, units.MM_PER_IN)


class LengthVarTest(unittest.TestCase):
    def test_unitless_means_mm_and_bad_input_falls_back(self):
        self.assertEqual(units.length_var_mm("2", 1.0), 2.0)
        self.assertEqual(units.length_var_mm("2mm", 1.0), 2.0)
        self.assertEqual(units.length_var_mm("0.5cm", 1.0), 5.0)
        self.assertEqual(units.length_var_mm("wide", 1.0), 1.0)
        self.assertEqual(units.length_var_mm(None, 1.0), 1.0)
        self.assertEqual(units.length_var_mm("", 1.0), 1.0)

    def test_geometry_keeps_its_private_name(self):
        self.assertEqual(geometry._length_var("3mm", 1.0), 3.0)
        self.assertEqual(geometry._length_var("junk", 2.0), 2.0)


class CssLenTest(unittest.TestCase):
    def test_bare_number_is_points(self):
        self.assertEqual(units.css_len("3"), (3.0, "pt"))

    def test_absolute_units_pass_through(self):
        self.assertEqual(units.css_len("12pt"), (12.0, "pt"))
        self.assertEqual(units.css_len("1.5mm"), (1.5, "mm"))

    def test_relative_and_empty_are_none(self):
        for value in ("1.5em", "2rem", "3ch", "", None):
            self.assertIsNone(units.css_len(value))

    def test_garbage_is_none_not_an_error(self):
        self.assertIsNone(units.css_len("var(--mdp-body-size)"))

    def test_relative_values(self):
        self.assertEqual(units.css_relative("0.88em"), (0.88, "em"))
        self.assertEqual(units.css_relative("84%"), (84.0, "%"))
        self.assertEqual(units.css_relative("1.2"), (1.2, ""))
        self.assertIsNone(units.css_relative("#fff"))

    def test_cssbuild_aliases_point_at_units(self):
        self.assertIs(cssbuild.parse_len, units.css_len)
        self.assertIs(cssbuild.parse_relative, units.css_relative)

class NoDuplicateTablesTest(unittest.TestCase):
    """The mm/pt tables must live in exactly one module."""

    def test_no_other_module_declares_the_table(self):
        for module in (geometry, paper, cssbuild):
            source = inspect.getsource(module)
            with self.subTest(module=module.__name__):
                self.assertNotIn('"pt": 25.4 / 72', source,
                                 f"{module.__name__} duplicates the unit table")


if __name__ == "__main__":
    unittest.main()
