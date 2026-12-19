"""Candidate one-click gap fixes: classification mapping, applying and flow-preview UI."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mdprint import gaptrials, presets
from mdprint.gaptrials import GapFix


def finding(reason: str, *, page=2, column=3, area=18.5):
    return SimpleNamespace(page=page, column=column, area_mm2=area, reason=reason)


class GapTrialCoreTest(unittest.TestCase):
    def test_keep_rule_offers_relevant_fixes_and_applies_to_a_clone(self):
        job = presets.default_job()
        job.content.keep_tables_together = True
        job.content.keep_figures_together = True
        job.content.keep_quotes_together = True
        job.content.keep_headings_with_next = True
        job.content.table_row_break = "avoid"
        job.content.balance_columns = True
        fixes = gaptrials.candidate_fixes(finding("keep rule"), job)
        labels = [fix.label for fix in fixes]
        self.assertIn("Allow tables to split", labels)
        self.assertIn("Allow figures to split", labels)
        self.assertIn("Allow quotes to split", labels)
        self.assertIn("Release headings", labels)
        self.assertIn("Allow table rows to split", labels)
        self.assertIn("Stop balancing columns", labels)
        split = next(fix for fix in fixes if fix.label == "Allow tables to split")
        self.assertEqual(split.changes, {"content.keep_tables_together": False})
        updated = split.apply(job)
        self.assertFalse(updated.content.keep_tables_together)
        self.assertTrue(job.content.keep_tables_together)
        self.assertIn("content.keep_tables_together = off", split.change_text())
        text = gaptrials.describe_gap_fix(finding("keep rule"), split)
        self.assertIn("18.5 mm²", text)
        self.assertIn("page 2, column 3", text)

    def test_oversized_block_offers_scale_wrap_span_and_row_split(self):
        job = presets.default_job()
        job.content.span_wide_tables = False
        job.content.table_scale = 1.0
        job.content.code_wrap = False
        job.content.table_row_break = "avoid"
        fixes = gaptrials.candidate_fixes(finding("oversized block"), job)
        by_label = {fix.label: fix for fix in fixes}
        self.assertEqual(by_label["Widen tables across columns"].changes,
                         {"content.span_wide_tables": True})
        self.assertEqual(by_label["Shrink tables 10%"].changes,
                         {"content.table_scale": 0.9})
        self.assertEqual(by_label["Wrap long code"].changes, {"content.code_wrap": True})
        self.assertEqual(by_label["Allow table rows to split"].changes,
                         {"content.table_row_break": "auto"})
        updated = by_label["Shrink tables 10%"].apply(job)
        self.assertEqual(updated.content.table_scale, 0.9)
        self.assertEqual(job.content.table_scale, 1.0)

    def test_settings_already_at_target_are_omitted_and_noop_gaps_can_be_empty(self):
        job = presets.default_job()
        job.content.span_wide_tables = True
        job.content.table_scale = 0.4
        job.content.code_wrap = True
        job.content.table_row_break = "auto"
        job.content.keep_tables_together = False
        fixes = gaptrials.candidate_fixes(finding("oversized block"), job)
        self.assertEqual(fixes, [])
        job2 = presets.default_job()
        job2.content.balance_columns = False
        job2.content.chapter_breaks = False
        self.assertEqual(gaptrials.candidate_fixes(finding("hard break"), job2), [])
        # duplicate effective changes within one finding list are removed
        job.content.keep_tables_together = True
        fixes = gaptrials.candidate_fixes(finding("keep rule"), job)
        self.assertEqual(len({tuple(sorted(f.changes.items())) for f in fixes}), len(fixes))
        manual = GapFix("Test", "desc", {"content.balance_columns": False})
        self.assertFalse(manual.apply(presets.default_job()).content.balance_columns)


def _have_qt():
    import importlib.util
    try:
        return importlib.util.find_spec("PySide6.QtWidgets") is not None
    except ModuleNotFoundError:
        return False


@unittest.skipUnless(_have_qt(), "install mdprint[qt] for the flow-preview gap trial tests")
class GapTrialFlowPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = QApplication.instance() or QApplication(["mdprint-gap-test"])

    def test_selecting_a_gap_shows_fix_buttons_and_one_click_applies(self):
        import pymupdf as fitz
        from PySide6.QtWidgets import QPushButton

        from mdprint.qt_gui.flow_preview import FlowPreview
        from mdprint.qt_gui.work import geometry_for
        from mdprint.units import PT_PER_MM

        job = presets.default_job()
        geometry = geometry_for(job)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gap.pdf"
            with fitz.open() as pdf:
                page = pdf.new_page(width=geometry.page_w_mm * PT_PER_MM,
                                    height=geometry.page_h_mm * PT_PER_MM)
                left = geometry.margins[3] * PT_PER_MM
                top = geometry.margins[0] * PT_PER_MM
                page.insert_text((left + 4, top + 40), "A short line of text")
                pdf.save(path)
            with fitz.open(path) as pdf:
                applied = []

                def apply_fix(fix, gap):
                    applied.append((fix, gap))
                    return f"Applied {fix.label}"

                dialog = FlowPreview(None, pdf, geometry, 0, "Gaps", job=job,
                                     apply_fix=apply_fix)
                self.addCleanup(dialog.deleteLater)
                self.assertGreater(len(dialog.gap_findings), 0)
                item = next(iter(dialog.gap_list.item(i)
                                 for i in range(dialog.gap_list.count())
                                 if dialog.gap_list.item(i).data(0x0100) not in (None, -1)),
                            None)
                # Qt.ItemDataRole.UserRole == 0x0100
                self.assertIsNotNone(item)
                dialog._gap_clicked(item)
                self.assertFalse(dialog.fix_bar.isHidden())
                buttons = dialog.fix_bar.findChildren(QPushButton)
                self.assertGreater(len(buttons), 0)
                self.assertTrue(any("split" in button.text().lower()
                                    or "balanc" in button.text().lower()
                                    or "widen" in button.text().lower()
                                    for button in buttons))
                buttons[0].click()
                self.assertEqual(len(applied), 1)
                self.assertEqual(applied[0][1].page, dialog.gap_findings[0].page)
                self.assertEqual(dialog.result(), dialog.DialogCode.Accepted)
