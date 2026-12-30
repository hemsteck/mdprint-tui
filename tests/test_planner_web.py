"""Planner & web-import v14 tests: 220 calendar/planner, 235 project GTD, website/README importer."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mdprint import planner_calendar as pc
from mdprint import planner_project as pp
from mdprint import presets, web_import


class CalendarPlannerTest(unittest.TestCase):
    def test_holidays_easter_and_calendar_grid(self):
        self.assertEqual(pc.easter_sunday(2026).isoformat(), "2026-04-05")
        holidays = pc.holiday_map(2026, "DE", {"2026-06-01": "Custom Day"})
        self.assertIn("Custom Day", holidays.values())
        weeks = pc.calendar_weeks(2026, 2)
        self.assertTrue(all(len(week) == 7 for week in weeks))
        self.assertIn("New Year", str(pc.calendar_weeks(2026, 1, holidays)))

    def test_generators_all_kinds_pagination_holidays_binding(self):
        for kind in ("year", "month", "week", "habit", "appointments", "notebook"):
            result = pc.generate_planner(
                kind,
                year=2026,
                month=3,
                weeks=2,
                region="DE",
                habits=["Walk", "Read"],
                count=2,
                pages=2,
                binding=pc.Binding(edge="right", duplex=False),
            )
            self.assertIn("#", result["markdown"])
            self.assertGreaterEqual(result["metadata"]["pages"], 1)
            self.assertEqual(result["metadata"]["binding"]["binding_edge"], "right")
            self.assertFalse(result["metadata"]["binding"]["duplex"])
            self.assertIn("2026-04-05", result["holidays"])
        month = pc.generate_planner(
            "month", year=2026, month=3, custom_holidays={"2026-03-15": "Team Day"}
        )["markdown"]
        self.assertIn("Team Day", month)
        self.assertIn("Habit tracker", month)
        self.assertIn("Appointment sheets", month)
        self.assertEqual(
            pc.generate_planner("week", start_date="2026-03-04", weeks=3)["markdown"].count(
                "## Week of"
            ),
            3,
        )
        self.assertIn("```pagebreak", pc.generate_planner("year", year=2026)["markdown"])
        binding = pc.binding_metadata(pc.Binding(edge="left", duplex=True))
        self.assertEqual(binding["odd_pages_inner"], "left")
        self.assertEqual(binding["even_pages_inner"], "right")

    def test_write_planner(self):
        with tempfile.TemporaryDirectory() as folder:
            result = pc.generate_planner("week", year=2026, month=5, weeks=1)
            written = pc.write_planner(result, Path(folder) / "planner.md")
            self.assertTrue(Path(written["markdown"]).is_file())
            self.assertTrue(Path(written["job"]).is_file())
            self.assertEqual(written["pages"], result["metadata"]["pages"])


class ProjectPlannerTest(unittest.TestCase):
    def test_project_gtd_sections_tasks_kanban_milestones(self):
        tasks = [
            {
                "title": "Draft plan",
                "status": "doing",
                "priority": "high",
                "due": "2026-04-10",
                "owner": "AN",
            },
            {"title": "Review", "status": "todo"},
            "Capture idea",
        ]
        milestones = [
            {"name": "Kick-off", "date": "2026-04-01", "status": "done"},
            {"name": "Launch", "date": "2026-06-01"},
        ]
        result = pp.generate_project_planner(
            "Care rollout",
            owner="AN",
            start_date="2026-04-01",
            due_date="2026-06-01",
            goals=["Train staff"],
            tasks=tasks,
            milestones=milestones,
            weeks=2,
            meeting_count=2,
            review_count=2,
            binding={"edge": "left", "duplex": True},
        )
        md = result["markdown"]
        meta = result["metadata"]
        for token in (
            "Project brief",
            "Inbox capture",
            "Task list",
            "Kanban board",
            "Milestones & timeline",
            "Meeting notes · 2",
            "Weekly review · week 2",
            "Section dividers",
        ):
            self.assertIn(token, md)
        self.assertIn("High", md)
        self.assertIn("Draft plan", md)
        self.assertIn("Launch", md)
        self.assertGreaterEqual(md.count("```pagebreak"), 6)
        self.assertEqual(meta["tasks"], 3)
        self.assertEqual(meta["milestones"], 2)
        self.assertEqual(meta["binding"]["binding_edge"], "left")
        empty = pp.generate_project_planner(
            "Empty",
            include_brief=False,
            include_inbox=False,
            include_index=False,
            dividers=False,
            meeting_count=0,
            review_count=0,
        )
        self.assertIn("Task list", empty["markdown"])
        self.assertIn("Kanban board", empty["markdown"])

    def test_write_project_planner(self):
        with tempfile.TemporaryDirectory() as folder:
            written = pp.write_project_planner(
                pp.generate_project_planner("X"), Path(folder) / "p.md"
            )
            self.assertTrue(Path(written["markdown"]).is_file())
            self.assertTrue(Path(written["job"]).is_file())


class WebImportTest(unittest.TestCase):
    def _site(self):
        pages = {
            "https://docs.example.org/": (
                '<html><head><title>Docs Home</title></head><body><nav><a href="/guide">Guide</a> <a href="https://other.example/x">External</a> <a href="/missing">Broken</a></nav><main><h1>Welcome</h1><p>Intro text.</p><a href="/guide">Read guide</a></main></body></html>'
            ),
            "https://docs.example.org/guide": (
                '<html><head><title>Guide</title></head><body><article><h1>Guide</h1><p>Step one.</p><a href="/deep">Deep</a></article></body></html>'
            ),
            "https://docs.example.org/deep": "<html><head><title>Deep</title></head><body><main><p>Too deep for depth 1.</p></main></body></html>",
            "https://raw.githubusercontent.com/acme/demo/main/README.md": "# Demo README\n\nHello *world*.\n",
        }
        calls = []

        def opener(url):
            calls.append(url)
            if url not in pages:
                raise OSError("404")
            return pages[url].encode("utf-8")

        return pages, calls, opener

    def test_crawl_combines_pages_toc_provenance_depth_and_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "site.md"
            pages, calls, opener = self._site()
            result = web_import.import_site(
                "https://docs.example.org/",
                target,
                opener=opener,
                max_pages=5,
                max_depth=1,
                delay=0,
            )
            text = target.read_text(encoding="utf-8")
            self.assertEqual(result["pages"], 2)
            self.assertIn("# Docs Home", text)
            self.assertIn("## Contents", text)
            self.assertIn("[Guide](#guide)", text)
            self.assertIn("Source: <https://docs.example.org/>", text)
            self.assertIn("Intro text.", text)
            self.assertIn("Step one.", text)
            self.assertNotIn("Too deep for depth 1", text)
            self.assertTrue(result["errors"])
            self.assertTrue(any("404" in e["error"] for e in result["errors"]))
            self.assertNotIn("https://other.example/x", result["visited"])

    def test_single_readme_and_github_repo_readme(self):
        with tempfile.TemporaryDirectory() as folder:
            pages, calls, opener = self._site()
            target = Path(folder) / "readme.md"
            result = web_import.import_online_readme(
                "https://github.com/acme/demo", target, opener=opener
            )
            text = target.read_text(encoding="utf-8")
            self.assertEqual(result["pages"], 1)
            self.assertIn("# Demo README", text)
            self.assertIn("Hello *world*.", text)
            self.assertIn("raw.githubusercontent.com/acme/demo/main/README.md", text)
            self.assertTrue(any("raw.githubusercontent.com" in call for call in calls))
            raw = Path(folder) / "plain.md"
            result2 = web_import.import_online_readme(
                "https://docs.example.org/guide", raw, opener=opener
            )
            self.assertIn("Step one.", raw.read_text(encoding="utf-8"))
            self.assertEqual(result2["pages"], 1)

    def test_robots_rules(self):
        rules = web_import.parse_robots('User-agent: *\nDisallow: /private\nAllow: /private/public\n', 'mdprint-web-import')
        self.assertTrue(web_import.robots_allowed('https://example.org/docs', rules))
        self.assertFalse(web_import.robots_allowed('https://example.org/private/x', rules))
        self.assertTrue(web_import.robots_allowed('https://example.org/private/public/x', rules))

    def test_link_discovery_only_same_origin(self):
        html = '<a href="/a">A</a><a href="mailto:x@y">m</a><a href="/pic.png">i</a><a href="https://other.org/b">b</a><a href="/a#frag">A2</a>'
        links = web_import.discover_links(html, "https://example.org/start")
        self.assertEqual(links, ["https://example.org/a"])


class PlannerWebCliAndGuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def _main(self, argv):
        import io
        from contextlib import redirect_stdout

        from mdprint.cli import main

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_cli_planner_project_and_web_import(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            code, out = self._main(
                [
                    "planner",
                    "--kind",
                    "month",
                    "--year",
                    "2026",
                    "--month",
                    "3",
                    "--out",
                    str(root / "cal.md"),
                    "--json",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue((root / "cal.md").is_file())
            self.assertIn("planner_kind", out)
            spec = root / "spec.json"
            spec.write_text(
                json.dumps(
                    {
                        "project": "Demo",
                        "tasks": [{"title": "Do it", "status": "doing"}],
                        "milestones": [{"name": "M1"}],
                    }
                ),
                encoding="utf-8",
            )
            code, out = self._main(
                ["project-planner", "--spec", str(spec), "--out", str(root / "proj.md"), "--json"]
            )
            self.assertEqual(code, 0)
            self.assertTrue((root / "proj.md").is_file())
            self.assertIn('"tasks": 1', out)
            pages, calls, opener = WebImportTest()._site()
            from unittest import mock

            with mock.patch.object(web_import, "default_opener", opener):
                code, out = self._main(
                    [
                        "web-import",
                        "https://docs.example.org/",
                        "--out",
                        str(root / "site.md"),
                        "--max-depth",
                        "1",
                        "--json",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertTrue((root / "site.md").is_file())
            self.assertIn("Docs Home", out)

    def test_gui_panel_generates_and_imports(self):
        from PySide6.QtWidgets import QApplication

        from mdprint.qt_gui.window import MainWindow

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            window = MainWindow(presets.default_job())
            self.addCleanup(window.close)
            window.resize(1600, 900)
            window.show()
            QApplication.processEvents()
            window.planner_web_action.trigger()
            QApplication.processEvents()
            panel = window.planner_web_panel
            self.assertTrue(window.planner_web_dock.isVisible())
            self.assertEqual(panel.tabs.count(), 3)
            panel.kind.setCurrentText("week")
            panel.year.setValue(2026)
            panel.month.setValue(3)
            panel.out_path.setText(str(root / "p.md"))
            result = panel.generate_planner()
            self.assertIn("## Week of", result["markdown"])
            self.assertTrue((root / "p.md").is_file())
            panel.project_name.setText("Test")
            panel.project_tasks.setText("One, Two")
            panel.project_out.setText(str(root / "pr.md"))
            project = panel.generate_project()
            self.assertIn("Kanban board", project["markdown"])
            self.assertTrue((root / "pr.md").is_file())
            pages, calls, opener = WebImportTest()._site()
            result = panel.import_web(
                "https://docs.example.org/", str(root / "w.md"), opener=opener
            )
            self.assertEqual(result["pages"], 3)
            self.assertIn("Imported 3 page(s)", panel.web_output.toPlainText())


if __name__ == "__main__":
    unittest.main()
