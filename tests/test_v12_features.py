"""Workbench v12 tests: item 45 live metrics, item 42 satellites, item 136 nesting, roadmap closes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mdprint import live_pdf_trials, nesting, table_trials, vivliostyle_corpus


class NestingOptimizerTest(unittest.TestCase):
    def test_batch_nesting_reduces_sheets_and_reports_waste(self):
        jobs = [
            {"job": "Booklet", "pages": 6, "width_mm": 148, "height_mm": 210},
            {"job": "Flyer", "pages": 4, "width_mm": 105, "height_mm": 148},
            {"job": "Cards", "pages": 8, "width_mm": 85, "height_mm": 55},
        ]
        report = nesting.nest_batch(
            jobs,
            sheet_width_mm=450,
            sheet_height_mm=640,
            margin_mm=8,
            gutter_mm=4,
            bleed_mm=3,
            duplex=True,
            cost_per_sheet=12,
        )
        self.assertEqual(report.pages, 18)
        self.assertEqual(report.sheets_after, len(report.sheets))
        self.assertLessEqual(report.sheets_after, report.sheets_before)
        self.assertEqual(report.sheets_saved, report.sheets_before - report.sheets_after)
        self.assertGreaterEqual(report.waste_percent, 0)
        self.assertAlmostEqual(report.cost_saved, report.sheets_saved * 12, places=2)
        for sheet in report.sheets:
            self.assertGreaterEqual(len(sheet.sides), 1)
            for side in sheet.sides:
                for p in side.placements:
                    self.assertGreaterEqual(p.width_mm, 85 + 6)
                    self.assertGreaterEqual(p.height_mm, 55 + 6)
                    self.assertLessEqual(p.x_mm + p.width_mm, 450 - 8 + 0.01)
                    self.assertLessEqual(p.y_mm + p.height_mm, 640 - 8 + 0.01)
        simplex = nesting.nest_batch(jobs, sheet_width_mm=450, sheet_height_mm=640, duplex=False)
        self.assertGreaterEqual(simplex.sheets_after, report.sheets_after)
        summary = nesting.nesting_summary(report)
        self.assertIn("sheet", summary)
        self.assertIn("waste", summary)
        self.assertEqual(nesting.report_dict(report)["summary"], summary)

    def test_rotation_and_empty_jobs(self):
        report = nesting.nest_batch(
            [{"job": "Wide", "pages": 2, "width_mm": 215, "height_mm": 100}],
            sheet_width_mm=220,
            sheet_height_mm=250,
            margin_mm=5,
            gutter_mm=2,
            bleed_mm=0,
        )
        self.assertEqual(report.sheets_after, 1)
        self.assertTrue(
            any(
                p.rotated
                for sheet in report.sheets
                for side in sheet.sides
                for p in side.placements
            )
        )
        empty = nesting.nest_batch([], sheet_width_mm=320, sheet_height_mm=450)
        self.assertEqual(empty.pages, 0)
        self.assertEqual(empty.sheets_after, 0)


class LivePdfTrialsTest(unittest.TestCase):
    def _make_pdf(self, path):
        import pymupdf as fitz

        pdf = fitz.open()
        page = pdf.new_page(width=420, height=595)
        x0, y0 = 40, 60
        col_widths = [80, 180, 70]
        row_h = 24
        # Ruled table with 4 rows
        xs = [x0]
        for width in col_widths:
            xs.append(xs[-1] + width)
        for r in range(4):
            y = y0 + r * row_h
            page.draw_line((x0, y), (xs[-1], y), width=0.8)
        page.draw_line((x0, y0 + 3 * row_h), (xs[-1], y0 + 3 * row_h), width=0.8)
        for x in xs:
            page.draw_line((x, y0), (x, y0 + 3 * row_h), width=0.8)
        for r in range(3):
            for c in range(3):
                page.insert_text((xs[c] + 4, y0 + r * row_h + 16), f"C{c + 1} R{r + 1}", fontsize=9)
        pdf.save(str(path))
        pdf.close()

    def test_extract_pdf_tables_and_live_gap_trials(self):
        with tempfile.TemporaryDirectory() as folder:
            pdf = Path(folder) / "table.pdf"
            self._make_pdf(pdf)
            tables = live_pdf_trials.extract_pdf_tables(pdf)
            self.assertEqual(len(tables), 1)
            table = tables[0]
            self.assertEqual(len(table["widths"]), 3)
            self.assertGreater(table["page_text_width"], 0)
            report = live_pdf_trials.live_gap_trials(pdf)
            self.assertGreaterEqual(len(report["trials"]), 3)
            self.assertIn("rendered table", report["summary"])
            self.assertTrue(any(item["accepted"] for item in report["trials"]))
            for rejected in report["rejected"]:
                self.assertIn("rejected", rejected["reason"])
                self.assertTrue(rejected["trace"])
            self.assertEqual(report["table"], tables[0])

    def test_no_tables_report(self):
        import pymupdf as fitz

        with tempfile.TemporaryDirectory() as folder:
            pdf = Path(folder) / "plain.pdf"
            doc = fitz.open()
            doc.new_page()
            doc.save(str(pdf))
            doc.close()
            report = live_pdf_trials.live_gap_trials(pdf)
            self.assertEqual(report["tables"], [])
            self.assertIn("No rendered PDF tables", report["summary"])


class BroaderCorporaTest(unittest.TestCase):
    def test_broader_corpus_cases(self):
        results = table_trials.run_broader_corpus()
        self.assertEqual(len(results), 8)
        self.assertEqual(
            {item["case"] for item in results},
            {case["name"] for case in table_trials.broader_corpus()},
        )
        for item in results:
            self.assertGreater(item["columns"], 0)
            self.assertGreaterEqual(item["score"], 0)
            self.assertGreaterEqual(item["whitespace_pt"], 0)


class VivliostyleCorpusTest(unittest.TestCase):
    def test_corpus_runs_or_skips_honestly(self):
        with tempfile.TemporaryDirectory() as folder:
            result = vivliostyle_corpus.run_corpus(folder, timeout=120)
            if not result["runtime"]:
                self.assertIn("skipped", result["summary"])
            else:
                self.assertEqual(len(result["cases"]), 2)
                self.assertTrue(all(case["passed"] for case in result["cases"]), result)
                self.assertIn("2/2", result["summary"])


class V12GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        cls.storage = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, cls.storage.name)

    def test_metric_dashboard_live_cards_jump_and_persist(self):
        from PySide6.QtWidgets import QApplication

        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow

        window = MainWindow(presets.default_job())
        self.addCleanup(window.close)
        window.resize(1600, 900)
        window.show()
        QApplication.processEvents()
        window.metrics_dashboard_dock.show()
        window.metric_dashboard.refresh_metrics()
        QApplication.processEvents()
        self.assertEqual(
            set(window.metric_dashboard.metrics),
            {"pages", "sheets", "ink_coverage", "build_time", "preflight_findings", "proof_diff"},
        )
        self.assertTrue(window.metric_dashboard.jump_to("preflight_findings"))
        self.assertTrue(window.metric_dashboard.move_card("proof_diff", 0))
        self.assertEqual(window.metric_dashboard.order[0], "proof_diff")
        self.assertEqual(
            str(window.preferences.value("metric_dashboard/order")).split(",")[0], "proof_diff"
        )
        self.assertTrue(window.metric_dashboard.cards["pages"].sparkline.values)

    def test_satellite_panel_and_proof_tear_off_save_placement_and_snap_back(self):
        from PySide6.QtWidgets import QApplication, QDockWidget

        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow

        window = MainWindow(presets.default_job())
        self.addCleanup(window.close)
        window.resize(1600, 900)
        window.show()
        QApplication.processEvents()
        window._v10_toggle_panel("batch_nesting", True)
        QApplication.processEvents()
        dock = window.batch_nesting_panel_dock
        self.assertIsInstance(dock, QDockWidget)
        original_widget = dock.widget()
        sat = window.tear_off_dock(dock)
        self.assertIsNotNone(sat)
        self.assertTrue(sat.isVisible())
        self.assertIs(dock.widget(), window._satellites[window._sat_key(dock)]["placeholder"])
        self.assertIs(sat.centralWidget(), original_widget)
        self.assertTrue(
            str(window.preferences.value("satellite/" + window._sat_key(dock) + "/screen") or "")
            is not None
        )
        self.assertTrue(window.snap_back(window._sat_key(dock)))
        self.assertIs(dock.widget(), original_widget)
        self.assertEqual(window.satellite_keys(), [])
        proof_sat = window.tear_off_proof()
        self.assertIsNotNone(proof_sat)
        self.assertIn("proof", window.satellite_keys())
        self.assertTrue(proof_sat.isVisible())
        self.assertTrue(window.snap_back("proof"))
        self.assertEqual(window.satellite_keys(), [])

    def test_batch_nesting_panel_optimizes(self):
        from PySide6.QtWidgets import QApplication

        from mdprint import presets
        from mdprint.qt_gui.window import MainWindow

        window = MainWindow(presets.default_job())
        self.addCleanup(window.close)
        window.resize(1600, 900)
        window.show()
        QApplication.processEvents()
        window._v10_toggle_panel("batch_nesting", True)
        QApplication.processEvents()
        panel = window.batch_nesting
        panel.sheet_w.setValue(450)
        panel.sheet_h.setValue(640)
        panel.jobs_edit.setPlainText("Booklet, 6, 148, 210\nFlyer, 4, 105, 148")
        report = panel.optimize()
        self.assertIsNotNone(report)
        self.assertEqual(report.pages, 10)
        self.assertIn("sheet", panel.result_view.toPlainText())
        self.assertIn("sheet", panel.status.text())


if __name__ == "__main__":
    unittest.main()
