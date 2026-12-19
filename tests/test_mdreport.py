"""Markdown feature report: statuses, locations and configured fallbacks."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from mdprint import mdreport, presets

SAMPLE = """# Heading

| A | B |
|---|---|
| 1 | 2 |

- [x] task

> [!note] Alert

[[Wiki]] and ==highlight== and #tag and :rocket:

%%
hidden comment
%%

A footnote[^1] and $x+1$.

![[missing-note]]

```mermaid
graph TD
```

```python
print(1)
```

<div>raw</div>
"""


class MarkdownReportTest(unittest.TestCase):
    def make_job(self, **content):
        job = presets.default_job()
        job.content.markdown_flavor = "obsidian"
        job.content.markdown_math = "report"
        job.content.markdown_mermaid = "report"
        for key, value in content.items():
            setattr(job.content, key, value)
        return job

    def rows(self, **content):
        return {row.feature: row for row in mdreport.scan(SAMPLE, self.make_job(**content))}

    def test_present_features_have_statuses_and_source_lines(self):
        rows = self.rows()
        self.assertEqual(rows["Heading"].status, mdreport.PARSED)
        self.assertEqual(rows["Heading"].lines, (1,))
        self.assertEqual(rows["Table"].status, mdreport.PARSED)
        self.assertEqual(rows["Table"].lines, (4,))
        self.assertEqual(rows["Task item"].status, mdreport.PARSED)
        self.assertEqual(rows["Alert / callout"].status, mdreport.PARSED)
        self.assertEqual(rows["Wikilink"].status, mdreport.PARSED)
        self.assertEqual(rows["Highlight"].status, mdreport.PARSED)
        self.assertEqual(rows["Tag"].status, mdreport.PARSED)
        self.assertEqual(rows["Comment"].status, mdreport.HIDDEN)
        self.assertEqual(rows["Math"].status, mdreport.REPORTED)
        self.assertEqual(rows["Mermaid diagram"].status, mdreport.REPORTED)
        self.assertEqual(rows["Code fence"].status, mdreport.PARSED)
        self.assertEqual(rows["Emoji shortcode"].status, mdreport.PARSED)
        self.assertEqual(rows["Raw HTML"].status, mdreport.PRESERVED)
        for row in rows.values():
            self.assertTrue(row.lines)

    def test_disabled_or_hidden_settings_change_statuses(self):
        rows = self.rows(markdown_tables=False, markdown_comments=False,
                         markdown_mermaid="hide", markdown_emoji=False)
        self.assertEqual(rows["Table"].status, mdreport.PRESERVED)
        self.assertEqual(rows["Comment"].status, mdreport.PRESERVED)
        self.assertEqual(rows["Mermaid diagram"].status, mdreport.HIDDEN)
        self.assertEqual(rows["Emoji shortcode"].status, mdreport.PRESERVED)

    def test_missing_embed_target_is_reported_as_unresolved(self):
        folder = Path(tempfile.mkdtemp(prefix="mdp-report-"))
        self.addCleanup(lambda: shutil.rmtree(folder, ignore_errors=True))
        rows = {row.feature: row for row in mdreport.scan(SAMPLE, self.make_job(), base_dir=folder)}
        self.assertIn("Unresolved embed", rows)
        self.assertEqual(rows["Unresolved embed"].status, mdreport.UNRESOLVED)
        self.assertIn("missing-note", rows["Unresolved embed"].note)

    def test_report_text_lists_feature_status_lines_and_notes(self):
        text = mdreport.report_text(SAMPLE, self.make_job(), path="sample.md")
        self.assertIn("sample.md", text)
        self.assertIn("Dialect: obsidian", text)
        self.assertIn("Mermaid diagram · reported", text)
        self.assertIn("lines:", text)
        self.assertIn("Math handling: report", text)


if __name__ == "__main__":
    unittest.main()
