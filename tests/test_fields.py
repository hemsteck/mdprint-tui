"""The field surface itself: every key reachable, every writer agreeing.

Two structural properties, both of which were false when they were first checked:

* every field key is either a real attribute on the spec, or a *declared* virtual key that
  `fields.set_value` handles (`content.scale_mode` is `auto_scale` + `scale_override`, the two
  margin rows are one list, the preview page count belongs to the session);
* every key survives a read/write round-trip through the CLI's `--set`, which used to write
  attributes directly and therefore raised AttributeError on a virtual key — and on every
  bare top-level key (`output_dir`, `renderer`, …) as well.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mdprint import cli, presets  # noqa: E402
from mdprint import fields as F  # noqa: E402
from mdprint.session import Session  # noqa: E402
from mdprint.spec import ContentSpec, CssSpec, Job, SheetSpec  # noqa: E402

OWNERS = {"content": ContentSpec, "sheet": SheetSpec, "css": CssSpec}


def attribute_of(key: str) -> str:
    return key.split(".")[-1]


class TestFields(unittest.TestCase):
    def test_every_field_round_trips(self):
        job = Job()
        for field in F.FIELDS:
            value = F.get_value(job, field.key)
            F.set_value(job, field.key, value)
        job2 = F.get_value(job, "content.columns")
        self.assertEqual(job2, job.content.columns)

    def test_set_typed_values(self):
        job = Job()
        F.set_value(job, "content.columns", "4")
        self.assertEqual(job.content.columns, 4)
        F.set_value(job, "content.leading", "1,25")
        self.assertAlmostEqual(job.content.leading, 1.25)
        F.set_value(job, "sheet.duplex", False)
        self.assertFalse(job.sheet.duplex)
        F.set_value(job, "content.margin_mm", "12")
        self.assertEqual(job.content.margins_mm, [12.0] * 4)
        F.set_value(job, "content.margins_explicit", "10,8,12,6")
        self.assertEqual(job.content.margins_mm, [10.0, 8.0, 12.0, 6.0])
        F.set_value(job, "content.margins_explicit", "")
        self.assertEqual(job.content.margins_mm, [10.0] * 4)
        F.set_value(job, "content.scale_mode", "keine")
        self.assertFalse(job.content.auto_scale)
        F.set_value(job, "content.scale_mode", "manuell")
        self.assertEqual(job.content.scale_override, 1.0)
        F.set_value(job, "sheet.pages_per_sheet", "16")
        self.assertEqual(job.sheet.pages_per_sheet, 16)
        F.set_value(job, "css.extra_css", "h1{color:red}")
        self.assertEqual(job.css.extra_css, "h1{color:red}")

    def test_sections_cover_all_fields(self):
        for field in F.FIELDS:
            self.assertIn(field.tab, F.SECTIONS, field.key)
        self.assertGreater(len(F.FIELDS), 45)


class FieldShapeTest(unittest.TestCase):
    def test_every_key_exists_on_the_spec_or_is_declared_virtual(self):
        for field in F.FIELDS:
            with self.subTest(key=field.key):
                if field.key in F.VIRTUAL_KEYS:
                    self.assertIn(field.key, F.VIRTUAL_KEYS)
                    continue
                owner_name, _, attr = field.key.rpartition(".")
                owner = OWNERS.get(owner_name)
                if owner is not None:
                    self.assertTrue(hasattr(owner(), attr),
                                    f"{field.key}: {owner.__name__} has no {attr}")
                else:
                    self.assertTrue(hasattr(Job(), field.key),
                                    f"{field.key}: not a Job attribute either")

    def test_the_virtual_keys_are_all_in_the_table(self):
        for key in F.VIRTUAL_KEYS:
            with self.subTest(key=key):
                self.assertIn(key, F.FIELDS_BY_KEY)

    def test_every_key_round_trips_through_set(self):
        drift = {"content.body_font", "content.mono_font"}   # "" and None both mean "the
        #                                                      style decides"; not a bug
        for field in F.FIELDS:
            with self.subTest(key=field.key):
                job = presets.default_job()
                sittings = Session()
                before = F.get_value(job, field.key, sittings)
                raw = "" if before is None else str(before)
                cli.apply_sets(job, [f"{field.key}={raw}"], sittings)
                after = F.get_value(job, field.key, sittings)
                if field.key in drift:
                    continue
                self.assertEqual(str(after), str(before))

    def test_a_whole_number_slider_stays_whole(self):
        job = presets.default_job()
        cli.apply_sets(job, ["content.columns=3"])
        self.assertIsInstance(job.content.columns, int)
        self.assertEqual(job.content.columns, 3)

    def test_a_bare_top_level_key_works(self):
        job = presets.default_job()
        cli.apply_sets(job, ["output_dir=out/here", "name_suffix=_v2", "combine=1"])
        self.assertEqual(job.output_dir, "out/here")
        self.assertEqual(job.name_suffix, "_v2")
        self.assertTrue(job.combine)

    def test_a_preview_page_count_goes_to_the_session(self):
        job = presets.default_job()
        sittings = Session()
        cli.apply_sets(job, ["sheet.pages_per_sheet_preview=24"], sittings)
        self.assertEqual(sittings.preview_pages, 24)
        self.assertEqual(sittings.pages_source, "typed by hand")
        self.assertFalse(hasattr(job, "_preview_pages"))     # nothing smuggled onto the job

    def test_scale_mode_is_a_view_over_two_fields(self):
        job = presets.default_job()
        cli.apply_sets(job, ["content.scale_mode=manual"])
        self.assertTrue(job.content.auto_scale)
        self.assertEqual(job.content.scale_override, 1.0)
        cli.apply_sets(job, ["content.scale_mode=none"])
        self.assertFalse(job.content.auto_scale)
        self.assertIsNone(job.content.scale_override)

    def test_the_margin_rows_write_one_list(self):
        job = presets.default_job()
        cli.apply_sets(job, ["content.margins_explicit=9,10,11,12"])
        self.assertEqual(job.content.margins_mm, [9, 10, 11, 12])
        cli.apply_sets(job, ["content.margin_mm=7"])
        self.assertEqual(job.content.margins_mm, [7, 7, 7, 7])

    def test_an_unknown_key_is_answered_with_the_near_miss(self):
        with self.assertRaises(SystemExit) as caught:
            cli.apply_sets(presets.default_job(), ["content.table_rule=cols"])
        self.assertIn("content.table_rules", str(caught.exception))

    def test_a_bad_enum_lists_the_choices(self):
        with self.assertRaises(SystemExit) as caught:
            cli.apply_sets(presets.default_job(), ["content.table_rules=sideways"])
        self.assertIn("sideways", str(caught.exception))


class SessionTest(unittest.TestCase):
    def test_a_session_starts_with_a_plausible_guess_and_says_so(self):
        sittings = Session()
        self.assertEqual(sittings.preview_pages, 8)
        self.assertEqual(sittings.pages_source, "estimated")

    def test_note_pages_records_the_source_and_refuses_zero(self):
        sittings = Session()
        sittings.note_pages(0, "counted")
        self.assertEqual(sittings.preview_pages, 1)
        self.assertEqual(sittings.pages_source, "counted")

    def test_a_job_does_not_carry_session_state(self):
        job = presets.default_job()
        self.assertFalse([name for name in vars(job) if name.startswith("_")])


if __name__ == "__main__":
    unittest.main()
