"""Font fallback warnings and informational substitutions."""
from __future__ import annotations

import unittest
from unittest import mock


class FontWarningTest(unittest.TestCase):
    def test_check_stacks_warns_only_when_no_face_in_the_stack_is_installed(self):
        """A missing first choice is a substitution, not a defect.

        Every catalogue style names a downloadable face first and an installed one second
        ('Inter', 'Segoe UI', sans-serif): warning about the miss fired on nearly every
        style while the page printed exactly the fallback the style intended.  What is a
        defect is a stack whose *every* face is absent — the generic family then decides
        and the print is not the one that was designed.  `stack_notes` keeps the
        substitution visible without calling it a warning.
        """
        from mdprint import fonts
        with mock.patch.object(fonts, "installed",
                               return_value=[fonts.Family("Segoe UI")]):
            self.assertEqual(fonts.check_stacks(
                {"body text": '"Inter", "Segoe UI", sans-serif'}), [])
            self.assertEqual(fonts.check_stacks({"body text": '"Segoe UI", sans-serif'}), [])
            self.assertEqual(fonts.check_stacks(None), [])
            self.assertEqual(
                fonts.check_stacks({"body text": '"Inter", "NoSuchFace", sans-serif'}),
                ["none of 'Inter', 'NoSuchFace' is installed — the body text will "
                 "render in a generic family instead"])
            # the missing first choice is still reported, as an informational note
            self.assertEqual(
                fonts.stack_notes({"body text": '"Inter", "Segoe UI", sans-serif'}),
                ["body text: 'Inter' is not installed, using 'Segoe UI'"])


if __name__ == "__main__":
    unittest.main()
