"""Fonts: installed list, search, favourites, the CLI and the browser dialog."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from mdprint import cli, fonts
from mdprint.fonts import Family

FAKE = [Family("Alpha Serif", "serif"), Family("Beta Sans"),
        Family("Gamma Mono", "monospace", True), Family("Segoe UI"),
        Family("Segoe UI Light"), Family("Zeta Script", "cursive")]


class Isolated(unittest.TestCase):
    """Every test gets its own favourites file."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = Path(self._tmp.name) / "fonts.json"
        env = mock.patch.dict(os.environ, {"MDPRINT_FONTS": str(self.store)})
        env.start()
        self.addCleanup(env.stop)


class FavouritesTest(Isolated):
    def test_add_remove_toggle_and_persist(self):
        self.assertEqual(fonts.favourite_names(), [])
        self.assertTrue(fonts.add_favourite("Segoe UI"))
        self.assertFalse(fonts.add_favourite("segoe ui"), "case-insensitive duplicate")
        self.assertTrue(fonts.is_favourite("SEGOE UI"))
        self.assertTrue(fonts.toggle_favourite("Tahoma"))
        self.assertFalse(fonts.toggle_favourite("Tahoma"))
        self.assertEqual(fonts.favourite_names(), ["Segoe UI"])
        data = json.loads(self.store.read_text(encoding="utf-8"))
        self.assertEqual(data, {"version": 1, "favourites": ["Segoe UI"]})
        self.assertTrue(fonts.remove_favourite('"Segoe UI"'))
        self.assertFalse(fonts.remove_favourite("Segoe UI"))

    def test_a_corrupt_store_reads_as_empty_and_can_be_rewritten(self):
        self.store.write_text("{broken", encoding="utf-8")
        self.assertEqual(fonts.favourite_names(), [])
        fonts.add_favourite("Georgia")
        self.assertEqual(fonts.favourite_names(), ["Georgia"])

    def test_an_uninstalled_favourite_stays_and_is_flagged_missing(self):
        fonts.add_favourite("Ghost Font")
        fonts.add_favourite("Beta Sans")
        with mock.patch.object(fonts, "installed", return_value=FAKE):
            rows = {f.name: f for f in fonts.favourite_families()}
        self.assertEqual(rows["Ghost Font"].source, "missing")
        self.assertEqual(rows["Beta Sans"].source, "installed")


class SearchTest(Isolated):
    def search(self, query="", **kw):
        return [f.name for f in fonts.search(query, families=FAKE, **kw)]

    def test_every_token_must_match_in_any_order(self):
        self.assertEqual(self.search("seg ui"), ["Segoe UI", "Segoe UI Light"])
        self.assertEqual(self.search("ui seg"), ["Segoe UI", "Segoe UI Light"])
        self.assertEqual(self.search("nothing here"), [])

    def test_prefix_beats_word_start_beats_substring(self):
        pool = [Family("Xalpha"), Family("Alpha"), Family("Big Alpha")]
        self.assertEqual([f.name for f in fonts.search("alpha", families=pool)],
                         ["Alpha", "Big Alpha", "Xalpha"])

    def test_filters(self):
        self.assertEqual(self.search(mono=True), ["Gamma Mono"])
        self.assertEqual(self.search(kind="serif"), ["Alpha Serif"])
        self.assertEqual(self.search(kind="cursive"), ["Zeta Script"])
        fonts.add_favourite("Beta Sans")
        self.assertEqual(self.search(favourites_only=True), ["Beta Sans"])

    def test_an_empty_query_lists_everything_alphabetically(self):
        names = self.search()
        self.assertEqual(names, sorted(names, key=str.lower))
        self.assertEqual(len(names), len(FAKE))


class StackTest(unittest.TestCase):
    def test_css_stack_quotes_and_falls_back(self):
        self.assertEqual(fonts.css_stack("Segoe UI"), '"Segoe UI", sans-serif')
        self.assertEqual(fonts.css_stack("Consolas", "monospace"), '"Consolas", monospace')
        self.assertEqual(fonts.css_stack('Bad"Name', "nonsense"), '"BadName", sans-serif')
        self.assertEqual(Family("Georgia", "serif").stack, '"Georgia", serif')

    def test_folder_families_group_weights_into_one_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Inter-Regular.ttf", "Inter-Bold.ttf", "Go_Mono.otf", "notes.txt"):
                (Path(tmp) / name).write_bytes(b"x")
            got = fonts.folder_families(tmp)
        self.assertEqual([f.name for f in got], ["Go Mono", "Inter"])
        self.assertTrue(all(f.source == "folder" for f in got))
        self.assertTrue(got[0].mono, "'Go Mono' reads as monospace from its name")
        self.assertEqual(fonts.folder_families(Path(tmp) / "gone"), [])


@unittest.skipUnless(sys.platform == "win32", "GDI font enumeration is Windows-only")
class InstalledWindowsTest(unittest.TestCase):
    def test_the_system_fonts_are_listed_with_real_flags(self):
        by_name = {f.name: f for f in fonts.installed()}
        self.assertGreater(len(by_name), 50)
        self.assertEqual(by_name["Segoe UI"].kind, "sans-serif")
        self.assertTrue(by_name["Consolas"].mono)
        self.assertEqual(by_name["Times New Roman"].kind, "serif")

    def test_unprintable_faces_are_not_offered(self):
        names = {f.name for f in fonts.installed()}
        self.assertFalse({"8514oem", "Fixedsys", "Modern", "Roman", "Script"} & names,
                         "bitmap and stroke fonts cannot be printed by a browser")
        self.assertFalse([n for n in names if n.startswith("@")], "vertical variants")

    def test_the_list_is_sorted_and_unique(self):
        names = [f.name.lower() for f in fonts.installed()]
        self.assertEqual(names, sorted(names))
        self.assertEqual(len(names), len(set(names)))


class CliTest(Isolated):
    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), \
                mock.patch.object(fonts, "installed", return_value=FAKE):
            code = cli.main(["fonts", *argv])
        return code, out.getvalue()

    def test_search_prints_matches_and_a_count(self):
        code, text = self.run_cli("seg", "ui")
        self.assertEqual(code, 0)
        self.assertIn("Segoe UI Light", text)
        self.assertNotIn("Beta Sans", text)
        self.assertIn("2 font(s) matching 'seg ui'", text)

    def test_fav_and_unfav_update_the_store_and_the_stars(self):
        _code, text = self.run_cli("--fav", "Beta Sans", "--fav", "Gamma Mono")
        self.assertIn("added to favourites: Beta Sans", text)
        self.assertEqual(fonts.favourite_names(), ["Beta Sans", "Gamma Mono"])
        _code, text = self.run_cli("--favourites")
        self.assertIn("* Beta Sans", text)
        self.assertNotIn("Alpha Serif", text)
        _code, text = self.run_cli("--unfav", "Beta Sans")
        self.assertIn("removed from favourites: Beta Sans", text)

    def test_json_carries_css_and_flags(self):
        _code, text = self.run_cli("--mono", "--json")
        self.assertEqual(json.loads(text), [{
            "family": "Gamma Mono", "kind": "monospace", "monospace": True,
            "source": "installed", "favourite": False, "css": '"Gamma Mono", monospace'}])

    def test_the_favourites_view_keeps_an_uninstalled_font(self):
        fonts.add_favourite("Ghost Font")
        _code, text = self.run_cli("--favourites")
        self.assertIn("Ghost Font", text)
        self.assertIn("(not installed)", text)


class FontStackTest(unittest.TestCase):
    """A stack is *supposed* to fall through; only "nothing here can render" is a warning."""

    def setUp(self):
        from mdprint import presets
        from mdprint.styles import get_style
        self.job = presets.default_job()
        self.style = get_style(None)

    def test_a_bogus_face_alone_is_a_warning(self):
        from mdprint import fonts
        warnings = fonts.check_stacks({"body text": '"No Such Face", serif'})
        self.assertEqual(len(warnings), 1)
        self.assertIn("No Such Face", warnings[0])
        self.assertIn("generic family", warnings[0])

    def test_a_missing_first_face_with_an_installed_fallback_is_only_a_note(self):
        from mdprint import fonts
        stack = '"No Such Face","Arial",sans-serif'
        self.assertEqual(fonts.check_stacks({"body text": stack}), [])
        notes = fonts.stack_notes({"body text": stack})
        self.assertEqual(len(notes), 1)
        self.assertIn("using 'Arial'", notes[0])

    def test_an_installed_face_is_silent(self):
        from mdprint import fonts
        self.assertEqual(fonts.check_stacks({"body text": "Arial, sans-serif"}), [])
        self.assertEqual(fonts.stack_notes({"body text": "Arial, sans-serif"}), [])

    def test_the_effective_table_is_what_the_style_declares(self):
        # the bug that made `check`'s font warning dead: the effective table answers "what
        # will be used?", `override_vars` only answers "what did this job state?"
        from mdprint import cssbuild, geometry
        table = cssbuild.effective_vars(self.job, self.style, geometry.resolve(self.job,
                                                                              self.style))
        self.assertTrue(table.get("--mdp-body-font"), "a style declares a body font")
        override = cssbuild.override_vars(self.job, self.style,
                                          geometry.resolve(self.job, self.style))
        self.assertNotIn("--mdp-body-font", override, "…and the job overrides none of it")

    def test_the_build_reports_how_the_stacks_resolve(self):
        from mdprint import pipeline
        self.job.content.body_font = '"No Such Face", Arial, sans-serif'
        lines = pipeline.font_warnings(self.job, self.style)
        joined = " | ".join(lines)
        # the catalogue styles lead with a download and fall through to an installed face, so
        # the honest answer here is a substitution note, never a warning
        self.assertTrue(all("generic family" not in line for line in lines), joined)
        self.assertIn("not installed, using", joined)

    def test_every_catalogue_style_ends_at_an_installed_face(self):
        from mdprint import cssbuild, fonts, geometry
        from mdprint.styles import load_styles
        generics = set(fonts.GENERIC_FAMILIES)
        for style in load_styles():
            with self.subTest(style=style.id):
                table = cssbuild.effective_vars(self.job, style,
                                                geometry.resolve(self.job, style))
                stack = table.get("--mdp-body-font", "")
                named = [f.strip().strip("\"'") for f in stack.split(",")
                         if f.strip() and f.strip().strip("\"'").lower() not in generics]
                known = {f.name.lower() for f in fonts.installed()}
                self.assertTrue(any(f.lower() in known for f in named),
                                f"{style.id}: no installed face in {stack!r}")


if __name__ == "__main__":
    unittest.main()
