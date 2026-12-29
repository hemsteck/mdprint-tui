"""Consolidated behaviour suite: markdown_core (8 original module(s)).
Sources: test_document_foundation.py, test_dialects.py, test_transclusion.py, test_footnotes.py, test_inline_notes.py, test_sidenotes.py, test_captions.py, test_figure_lines.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import threading
    import time

    from mdprint import fields, job_ops, presets
    from mdprint.document import HISTORY_LIMIT, JobDocument
    class JobDocumentTest(unittest.TestCase):
        def test_history_transactions_and_dirty_state(self):
            doc = JobDocument(presets.default_job()); self.assertFalse(doc.dirty)
            self.assertTrue(doc.set_value('content.columns', 2)); self.assertTrue(doc.dirty)
            self.assertEqual(doc.job.content.columns, 2); self.assertEqual(doc.undo_count, 1)
            doc.undo(); self.assertEqual(doc.job.content.columns, 4)
            self.assertEqual(doc.redo_count, 1); doc.redo()
            self.assertEqual(doc.job.content.columns, 2); self.assertTrue(doc.can_undo())
            doc.mark_saved(); self.assertFalse(doc.dirty)
            doc.replace(presets.default_job(), record=False); doc.mark_saved()
            self.assertFalse(doc.dirty)
            with doc.transaction('spacing'):
                fields.set_value(doc.job, 'content.para_gap_mm', '1.5')
            self.assertEqual(doc.job.content.para_gap_mm, 1.5); doc.undo()
            self.assertEqual(doc.job.content.para_gap_mm, 0.8)
        def test_history_cap_is_64_and_reasons_fire_listeners(self):
            doc = JobDocument(presets.default_job()); seen = []
            unsubscribe = doc.subscribe(lambda _doc, reason, _extra: seen.append(reason))
            for index in range(HISTORY_LIMIT + 10):
                doc.set_value('content.columns', 1 + index % 4)
            self.assertLessEqual(doc.undo_count, HISTORY_LIMIT); self.assertEqual(doc.undo_count, HISTORY_LIMIT)
            self.assertIn('history', seen); self.assertIn('change', seen)
            unsubscribe(); before = len(seen)
            doc.set_value('content.columns', 3); self.assertEqual(len(seen), before)
        def test_clone_diff_merge_and_apply_patch(self):
            doc = JobDocument(presets.default_job()); other = doc.clone()
            fields.set_value(other, 'content.leading', 1.4); diff = doc.diff(other)
            self.assertEqual([change.path for change in diff.changes], ['content.leading']); merged = doc.merge(other)
            self.assertEqual(merged.content.leading, 1.4); before = doc.undo_count
            self.assertFalse(doc.apply_patch(job_ops.diff_jobs(merged, merged))); self.assertEqual(doc.undo_count, before)
        def test_settings_panel_capture_uses_document_signature(self):
            from PySide6.QtWidgets import QApplication

            from mdprint.qt_gui.settings import SettingsPanel
            app = QApplication.instance() or QApplication([]); panel = SettingsPanel(presets.default_job())
            state = panel._capture_state(); self.assertIn('job', state)
            self.assertIn('applied', state); self.assertIn('locks', state)
            self.assertIsInstance(panel._state_signature(state), str); self.assertIs(panel.document.job, panel.job)
            panel.deleteLater(); app.processEvents()
    class TaskAndNotificationTest(unittest.TestCase):
        @classmethod
        def setUpClass(cls):
            from PySide6.QtWidgets import QApplication
            cls.app = QApplication.instance() or QApplication([])
        def test_taskservice_reports_results_progress_and_drops_stale_results(self):
            from mdprint.qt_gui.tasks import TaskService
            results, progress, errors = ([], [], []); service = TaskService(max_workers=2, on_progress=lambda key, value: progress.append((key, value)), on_result=lambda key, value: results.append((key, value)), on_error=lambda key, error: errors.append((key, str(error))))
            token = service.submit(lambda t: (t.progress(0.5), 'ok')[1], key='render'); service.wait(2)
            self.assertEqual(results, [('render', 'ok')]); self.assertEqual(progress, [('render', 0.5)])
            self.assertFalse(token.cancelled); gate = threading.Event()
            service.submit(lambda t: (gate.wait(1), 'old')[1], key='same'); service.submit(lambda t: 'new', key='same')
            service.wait(2); gate.set()
            self.assertEqual(results[-1], ('same', 'new')); self.assertEqual(service.pending(), [])
            service.submit(lambda t: 1 / 0, key='bad'); service.wait(2)
            self.assertEqual(errors[0][0], 'bad')
        def test_cancel_prevents_result(self):
            from mdprint.qt_gui.tasks import TaskService
            results = []; service = TaskService(on_result=lambda key, value: results.append(value))
            gate = threading.Event(); service.submit(lambda t: (gate.wait(1), 'late')[1], key='long')
            service.cancel('long'); gate.set()
            service.wait(2); self.assertEqual(results, [])
            self.assertEqual(service.pending(), [])
        def test_notification_centre_and_controllers(self):
            from mdprint.qt_gui.controllers import AppController
            controller = AppController(presets.default_job()); seen = []
            controller.notifications.added.connect(lambda item: seen.append(item)); controller.notifications.notify('warning', 'style', 'Check contrast', actions=('Open diagnostics',))
            self.assertEqual(controller.notifications.latest.severity, 'warning'); self.assertEqual(controller.notifications.latest.actions, ('Open diagnostics',))
            self.assertEqual(len(seen), 1); self.assertTrue(controller.apply_override('--mdp-accent', '#112233'))
            self.assertEqual(controller.document.job.css.variables['--mdp-accent'], '#112233'); self.assertEqual(controller.preview.last_reason, '')
            self.assertTrue(controller.preview.pending_reason); generation = controller.preview.schedule('newer')
            self.assertIsNone(controller.preview.finish(generation - 1, 'stale')); self.assertEqual(controller.preview.finish(generation, 'fresh'), 'fresh')
            self.assertTrue(controller.undo()); self.assertNotIn('--mdp-accent', controller.document.job.css.variables)
            self.assertTrue(controller.redo()); self.assertEqual(controller.document.job.css.variables['--mdp-accent'], '#112233')
            self.assertEqual(controller.notifications.history[-1].source, 'style')
    return [JobDocumentTest, TaskAndNotificationTest]
expose(globals(), _load_1())
def _load_2():
    import base64
    import re
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import cssbuild, dialects, geometry, mdrender, presets
    from mdprint.styles import get_style
    PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=='); DOCUMENT = '---\ntitle: Dialects\n---\n\n> [!NOTE]\n> A GitHub alert.\n\n> [!warning] Custom title\n> Body of the warned callout.\n> > [!bug]\n> > A nested Obsidian callout.\n\nAn ==important phrase== with a #tag and a [[Inner]] and a\n[[Inner#Inner note|the section]] plus a reference^ref1 and a %%hidden comment%% tail.\n\nA bare URL https://example.com/x and ~~struck~~ text.\n\n- [ ] open\n- [x] done\n- [-] cancelled\n- [/] running\n- [?] question\n\n![[shot.png|A picture]]\n\nBefore.\n![[Inner]]\n\nMissing: ![[Nowhere]] and ![[Inner#No Such Section]].\n\n```\n==not a highlight== %%not a comment%% ![[not an embed]] #notatag\n```\n\n```python\nx = 1 == 1  # keep\n```\n'
    INNER = '# Inner note\n\nText inlined from the embedded note. %%drop this%%\n'
    class DialectTestBase(unittest.TestCase):
        def setUp(self):
            self.dir = Path(tempfile.mkdtemp(prefix='mdp-dialect-')); (self.dir / 'shot.png').write_bytes(PNG)
            (self.dir / 'Inner.md').write_text(INNER, encoding='utf-8'); self.src = self.dir / 'm.md'
            self.src.write_text(DOCUMENT, encoding='utf-8')
        def build(self, **content):
            job = presets.default_job(); job.inputs = [str(self.src)]
            job.output_dir = str(self.dir)
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            _markup, _body, stats = mdrender.build_html(self.src.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats()); markup = _markup
            return (job, stats, markup, cssbuild.build_css(job, style, geom))
    class DetectionTest(unittest.TestCase):
        def test_plain_prose_is_commonmark(self):
            self.assertEqual(dialects.detect_flavors('# Title\n\nProse.\n'), set())
        def test_obsidian_implies_github(self):
            self.assertEqual(dialects.detect_flavors('a ==b== c'), {'obsidian', 'gfm'})
        def test_github_markers_alone(self):
            self.assertEqual(dialects.detect_flavors('> [!note]\n> hi\n'), {'gfm'}); self.assertEqual(dialects.detect_flavors('- [ ] todo\n'), {'gfm'})
            self.assertEqual(dialects.detect_flavors('a ~~b~~ c\n'), {'gfm'})
        def test_a_fence_does_not_count(self):
            self.assertEqual(dialects.detect_flavors('```\n==x== %%y%%\n```\n'), set())
        def test_plan_honours_an_explicit_dialect(self):
            self.assertTrue(dialects.plan('obsidian', 'plain')['obsidian']); self.assertFalse(dialects.plan('commonmark', 'a ==b==')['gfm'])
            self.assertEqual(dialects.plan('auto', 'plain')['dialect'], 'commonmark'); self.assertEqual(dialects.plan('auto', 'a ==b==')['dialect'], 'obsidian')
    class CommentTest(unittest.TestCase):
        def test_inline_and_block_comments_go(self):
            stats = mdrender.RenderStats(); self.assertEqual(dialects.strip_comments('a %%x%% b', stats), 'a  b')
            self.assertEqual(dialects.strip_comments('%%\nwhole block\n%%\nafter', stats), '\n\n\nafter'); self.assertEqual(stats.comments, 2)
        def test_an_unclosed_comment_swallows_the_rest(self):
            self.assertEqual(dialects.strip_comments('keep %%gone\nmore\n'), 'keep \n\n')
        def test_a_fence_is_left_alone(self):
            text = '```\n%%not a comment%%\n```\n'; self.assertEqual(dialects.strip_comments(text), text)
    class EmbedTest(unittest.TestCase):
        def test_the_fence_is_left_alone(self):
            with tempfile.TemporaryDirectory() as tmp:
                stats = mdrender.RenderStats(); text = '```\n![[not an embed]]\n```\n'
                self.assertEqual(dialects.resolve_embeds(text, base=Path(tmp), vault=None, stats=stats), text)
        def test_a_missing_target_is_visible_and_reported(self):
            with tempfile.TemporaryDirectory() as tmp:
                stats = mdrender.RenderStats(); out = dialects.resolve_embeds('![[Nowhere]]', base=Path(tmp), vault=None, stats=stats)
                self.assertIn('[embed: Nowhere]', out); self.assertEqual(len(stats.embed_warnings), 1)
        def test_cycles_stop(self):
            with tempfile.TemporaryDirectory() as tmp:
                first, second = (Path(tmp) / 'A.md', Path(tmp) / 'B.md'); first.write_text('A text\n\n![[B]]\n', encoding='utf-8')
                second.write_text('B text\n\n![[A]]\n', encoding='utf-8'); stats = mdrender.RenderStats()
                out = dialects.resolve_embeds('![[A]]', base=Path(tmp), vault=None, stats=stats); self.assertIn('A text', out)
                self.assertIn('B text', out); self.assertIn('[embed: A]', out)
                self.assertEqual(stats.embeds, 2)
        def test_a_section_embed(self):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'N.md').write_text('# One\n\nfirst\n\n# Two\n\nsecond\n', encoding='utf-8'); stats = mdrender.RenderStats()
                out = dialects.resolve_embeds('![[N#Two]]', base=Path(tmp), vault=None, stats=stats); self.assertIn('second', out)
                self.assertNotIn('first', out)
        def test_a_failed_section_is_not_counted_as_an_embed(self):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / 'N.md').write_text('# One\n\nfirst\n', encoding='utf-8'); stats = mdrender.RenderStats()
                out = dialects.resolve_embeds('![[N#Missing]]', base=Path(tmp), vault=None, stats=stats); self.assertIn('[embed: N#Missing]', out)
                self.assertEqual(stats.embeds, 0)
    class DialectBuildTest(DialectTestBase):
        def test_auto_detects_obsidian(self):
            _j, stats, _m, _c = self.build(); self.assertEqual(stats['dialect'], 'obsidian')
        def test_callouts(self):
            _j, stats, markup, _c = self.build(); self.assertIn('<blockquote data-mdp-role="quote" class="mdp-callout mdp-callout-note">', markup)
            self.assertIn('<p data-mdp-role="paragraph" class="mdp-callout-title">Custom title</p>', markup); self.assertIn('Body of the warned callout.', markup)
            self.assertIn('mdp-callout-caution', markup); self.assertEqual(stats['callouts'], 3)
            self.assertEqual(stats['callout_kinds'], {'note': 1, 'warning': 1, 'caution': 1})
        def test_a_titleless_callout_keeps_its_body_out_of_the_title(self):
            _j, _s, markup, _c = self.build(); self.assertNotIn('<p data-mdp-role="paragraph" class="mdp-callout-title">A GitHub alert.</p>', markup)
            self.assertIn('<p data-mdp-role="paragraph">A GitHub alert.</p>', markup)
        def test_obsidian_inline_syntax(self):
            _j, stats, markup, _c = self.build(); self.assertIn('<mark class="mdp-highlight">important phrase</mark>', markup)
            self.assertIn('<span class="mdp-tag">#tag</span>', markup); self.assertIn('<span class="mdp-wikilink">Inner</span>', markup)
            self.assertIn('<span class="mdp-wikilink">the section</span>', markup); self.assertNotIn('ref1', markup)
            self.assertNotIn('hidden comment', markup); self.assertEqual((stats['highlights'], stats['tags'], stats['wikilinks']), (1, 1, 2))
        def test_github_bits(self):
            _j, _s, markup, _c = self.build(); self.assertIn('href="https://example.com/x"', markup)
            self.assertIn('<s>struck</s>', markup)
        def test_task_states(self):
            _j, stats, markup, _c = self.build()
            for cls in ('mdp-done-item', 'mdp-cancelled-item', 'mdp-progress-item', 'mdp-question-item'):
                self.assertIn(cls, markup)
            self.assertEqual(stats['tasks'], 5)
        def test_embeds(self):
            _j, stats, markup, _c = self.build(); self.assertIn('<img', markup)
            self.assertIn('Text inlined from the embedded note', markup); self.assertNotIn('drop this', markup)
            self.assertIn('[embed: Nowhere]', markup); self.assertIn('[embed: Inner#No Such Section]', markup)
            self.assertEqual(stats['embeds'], 2); self.assertEqual(len(stats['embed_warnings']), 2)
        def test_a_code_fence_keeps_every_construct(self):
            _j, _s, markup, _c = self.build(); fence = re.search('<pre[^>]*class="mdp-code[^"]*"[^>]*><code>(.*?)</code>', markup, re.S)
            self.assertIsNotNone(fence); body = fence.group(1)
            for literal in ('==not a highlight==', '%%not a comment%%', '![[not an embed]]', '#notatag'):
                with self.subTest(literal=literal):
                    self.assertIn(literal, body)
        def test_python_double_equals_survives(self):
            _j, _s, markup, _c = self.build(); plain = re.sub('<[^>]+>', '', markup)
            self.assertIn('1 == 1', plain)
        def test_typography_is_smart_only_for_obsidian(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 't.md'; path.write_text('A -- B said "this" ... done\n', encoding='utf-8')
                for flavor, expect_smart in (('obsidian', True), ('commonmark', False)):
                    job = presets.default_job(); job.inputs = [str(path)]
                    job.output_dir = tmp; job.content.markdown_flavor = flavor
                    style = get_style(None); geom = geometry.resolve(job, style)
                    markup, _b, _s = mdrender.build_html(path.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats())
                    with self.subTest(flavor=flavor):
                        self.assertEqual('“' in markup or '–' in markup or '…' in markup, expect_smart)
        def test_commonmark_switches_both_off(self):
            _j, stats, markup, _c = self.build(markdown_flavor='commonmark'); self.assertNotIn('mdp-callout', markup)
            self.assertNotIn('mdp-highlight', markup); self.assertNotIn('mdp-tag', markup)
            self.assertIn('hidden comment', markup); self.assertIn('![[Inner]]', markup)
            self.assertEqual(stats['dialect'], 'commonmark')
        def test_the_css_defines_every_look_it_uses(self):
            _j, _s, _m, css = self.build()
            for token in ('.mdp-callout', '.mdp-callout-note', '.mdp-callout-caution', '.mdp-callout-neutral', '.mdp-tag', '.mdp-wikilink', '.mdp-highlight', '.mdp-box.mdp-cancelled', '.mdp-box.mdp-progress'):
                with self.subTest(token=token):
                    self.assertIn(token, css)
            self.assertIn('color-mix(in srgb, var(--mdp-callout-ink', css)
        def test_every_callout_name_maps_to_a_defined_look(self):
            from mdprint.styles import base_css_text
            css = base_css_text()
            for name, look in dialects.CALLOUT_STYLES.items():
                with self.subTest(name=name):
                    self.assertIn(look, dialects.CALLOUT_LOOKS); self.assertIn(f'.mdp-callout-{look}', css)
    class CombinedDialectSampleTest(unittest.TestCase):
        def test_sample_exercises_paired_markdown_features(self):
            from mdprint.typesetting import Document
            source = ROOT / 'examples' / 'github-obsidian-markdown.md'; job = presets.default_job()
            job.inputs = [str(source)]; job.renderer = 'vivliostyle'
            job.content.markdown_flavor = 'both'; job.content.markdown_math = 'mathml'
            job.content.markdown_mermaid = 'image'; style = get_style(job.effective_style_id())
            html, stats = Document(job, source, style, geometry.resolve(job, style)).typeset(); self.assertEqual(stats['dialect'], 'both')
            for feature in ('tables', 'tasks', 'callouts', 'footnotes', 'highlights', 'wikilinks', 'embeds', 'comments', 'blockrefs', 'images'):
                with self.subTest(feature=feature):
                    self.assertGreaterEqual(stats[feature], 2)
            for fence in ('geojson', 'topojson', 'stl'):
                self.assertEqual(html.count(f'data-lang="{fence}"'), 2)
            self.assertGreaterEqual(html.count('<math '), 4); self.assertTrue(all((marker in html for marker in ('COMPANION-ONE', 'COMPANION-TWO'))))
            self.assertTrue(any(('missing-first.pdf' in warning for warning in stats['embed_warnings'])))
    class DialectPrintTest(DialectTestBase):
        def test_mathml_and_mermaid_image_use_static_print_markup(self):
            self.src.write_text('Area $x^2$.\n\n```mermaid image="shot.png" title="Flow"\ngraph TD\n```\n', encoding='utf-8'); _, stats, html, _ = self.build(markdown_math='mathml', markdown_mermaid='image')
            self.assertIn('<math ', html); self.assertIn('<msup>', html)
            self.assertIn(self.dir.resolve().joinpath('shot.png').as_uri(), html); self.assertIn('<figcaption>Flow</figcaption>', html)
            self.assertNotIn('graph TD', html); self.assertFalse(stats['markdown_warnings'])
        def test_feature_switches_and_code_policies(self):
            self.src.write_text('> [!TIP] An alert\n\n- [x] A task\n\n[[Note|Alias]]\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n\nInline $x+1$.\n\n```mermaid\ngraph TD\n```\n\n```ascii\n+---+   +---+\n```\n\n```\nprint(12)\n```\n', encoding='utf-8'); _, stats, html, css = self.build(markdown_flavor='both', markdown_alerts=False, markdown_tasks=False, markdown_wikilinks=False, markdown_tables=False, markdown_math='report', markdown_mermaid='hide', code_auto_language='python', code_block_pt=9, code_block_font='Courier, monospace')
            for absent in ('mdp-callout', 'mdp-wikilink', '<table', 'type="checkbox"', 'graph TD'):
                self.assertNotIn(absent, html)
            self.assertIn('$x+1$', html); self.assertEqual(stats['markdown_warnings'], ['Equation printed as source.'])
            self.assertRegex(html, '<pre[^>]*class="mdp-code mdp-(narrow|wide)" data-lang="ascii"'); self.assertIn('data-lang="python"', html)
            self.assertIn('--mdp-code-size: 9pt', css); self.assertIn('--mdp-code-block-font: Courier, monospace', css)
        def test_everything_prints(self):
            import pymupdf as fitz

            from mdprint import pipeline
            job, _stats, _markup, _css = self.build(); result = pipeline.build_job(job)[0]
            doc = fitz.open(result.print_pdf)
            try:
                text = ' '.join(' '.join((page.get_text() for page in doc)).split())
            finally:
                doc.close()
            for needle in ('A GitHub alert.', 'Custom title', 'important phrase', '#tag', 'Text inlined from the embedded note', 'struck', 'Missing:'):
                with self.subTest(needle=needle):
                    self.assertIn(needle, text)
            for absent in ('hidden comment', 'ref1', '%%not a comment%%'):
                with self.subTest(absent=absent):
                    if absent.startswith('%%'):
                        self.assertIn(absent, text)
                    else:
                        self.assertNotIn(absent, text)
    return [DialectTestBase, DetectionTest, CommentTest, EmbedTest, DialectBuildTest, CombinedDialectSampleTest, DialectPrintTest]
expose(globals(), _load_2())
def _load_3():
    import shutil
    import tempfile
    from pathlib import Path

    from mdprint import dialects, geometry, mdrender, presets
    from mdprint.renderstats import RenderStats
    from mdprint.styles import get_style
    NOTE = '---\ntitle: Hidden frontmatter\n---\n# Intro\n\nA first paragraph with two lines\nthat belongs to one block. ^para\n\n- [ ] A task item ^item\n\nStandalone block paragraph one.\nStandalone block paragraph two.\n\n^standalone\n\n## Start\n\nStart body with **bold**.\n\n### Nested\n\nNested body.\n\n## End\n\nEnd body.\n\n## After\n\nAfter body should not be included.\n'
    class TransclusionTest(unittest.TestCase):
        def setUp(self):
            self.folder = Path(tempfile.mkdtemp(prefix='mdp-embed-')); self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
            (self.folder / 'Note.md').write_text(NOTE, encoding='utf-8')
        def resolve(self, text):
            stats = RenderStats(); result = dialects.resolve_embeds(text, base=self.folder, vault=None, stats=stats)
            return (result, stats)
        def test_block_id_inlines_paragraph_without_marker(self):
            result, stats = self.resolve('![[Note#^para]]\n'); self.assertIn('A first paragraph with two lines', result)
            self.assertIn('that belongs to one block.', result); self.assertNotIn('^para', result)
            self.assertNotIn('Hidden frontmatter', result); self.assertEqual(stats.embed_warnings, [])
            self.assertEqual(stats.embeds, 1)
        def test_block_id_on_list_item_and_standalone_block(self):
            result, _stats = self.resolve('![[Note#^item]]\n'); self.assertIn('A task item', result)
            self.assertNotIn('^item', result); result, _stats = self.resolve('![[Note#^standalone]]\n')
            self.assertIn('Standalone block paragraph one.', result); self.assertIn('Standalone block paragraph two.', result)
            self.assertNotIn('^standalone', result)
        def test_missing_block_is_visible_and_reported(self):
            result, stats = self.resolve('![[Note#^missing]]\n'); self.assertIn('[embed: Note#^missing]', result)
            self.assertTrue(any(('block not found' in item for item in stats.embed_warnings)))
        def test_heading_range_includes_start_through_end_section(self):
            result, stats = self.resolve('![[Note#Start#End]]\n'); self.assertIn('## Start', result)
            self.assertIn('Start body', result); self.assertIn('### Nested', result)
            self.assertIn('Nested body', result); self.assertIn('## End', result)
            self.assertIn('End body', result); self.assertNotIn('After body', result)
            self.assertNotIn('A first paragraph', result); self.assertEqual(stats.embed_warnings, [])
            self.assertEqual(stats.embeds, 1)
        def test_heading_range_missing_endpoint_reports_section_warning(self):
            result, stats = self.resolve('![[Note#Start#Nowhere]]\n'); self.assertIn('[embed: Note#Start#Nowhere]', result)
            self.assertTrue(any(('section not found' in item for item in stats.embed_warnings)))
        def test_rendered_html_contains_transcluded_block(self):
            source = self.folder / 'doc.md'; source.write_text('# Packet\n\n![[Note#Start#End]]\n\n![[Note#^para]]\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(source)]
            job.content.markdown_flavor = 'obsidian'; job.content.markdown_embeds = True
            style = get_style(job.css.style_id or None); geom = geometry.resolve(job, style)
            markup, _body, stats = mdrender.build_html(source.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats()); self.assertIn('Start body', markup)
            self.assertIn('End body', markup); self.assertIn('A first paragraph with two lines', markup)
            self.assertNotIn('After body', markup); self.assertNotIn('^para', markup)
            self.assertGreaterEqual(stats['embeds'], 2)
    class StaticMediaTreatmentTest(unittest.TestCase):
        def setUp(self):
            self.folder = Path(tempfile.mkdtemp(prefix='mdp-media-')); self.addCleanup(lambda: shutil.rmtree(self.folder, ignore_errors=True))
            (self.folder / 'interview.mp3').write_bytes(b'0' * 4096); (self.folder / 'clip.mp4').write_bytes(b'0' * 8192)
        def test_media_cards_show_type_badge_size_and_link(self):
            stats = RenderStats(); text = '![[interview.mp3|Interview]]'
            card = dialects.resolve_embeds(text, base=self.folder, vault=None, stats=stats, media='card'); self.assertIn(':::media', card)
            self.assertIn('**Audio**', card); self.assertIn('[Interview]', card)
            self.assertIn('4 KB', card); self.assertEqual(stats.embeds, 1)
            hidden = dialects.resolve_embeds(text, base=self.folder, vault=None, stats=RenderStats(), media='hide'); self.assertEqual(hidden, '')
            linked = dialects.resolve_embeds(text, base=self.folder, vault=None, stats=RenderStats()); self.assertTrue(linked.startswith('[Interview]('))
        def test_media_card_renders_as_styled_named_block(self):
            source = self.folder / 'doc.md'; source.write_text('# Clip\n\n![[clip.mp4|Demo]]\n', encoding='utf-8')
            job = presets.default_job(); job.inputs = [str(source)]
            job.content.markdown_flavor = 'obsidian'; job.content.media_treatment = 'card'
            style = get_style(job.effective_style_id()); geom = geometry.resolve(job, style)
            markup, _body, _stats = mdrender.build_html(source.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats()); self.assertIn('class="mdp-block mdp-media"', markup)
            self.assertIn('**Video**'.replace('**', ''), markup); self.assertIn('Demo', markup)
            self.assertIn('8 KB', markup); css = (Path(__file__).resolve().parents[1] / 'mdprint' / 'styles' / '00_base.css').read_text(encoding='utf-8')
            self.assertIn('.mdp-media', css)
    return [TransclusionTest, StaticMediaTreatmentTest]
expose(globals(), _load_3())
def _load_4():
    import tempfile
    from pathlib import Path

    import pymupdf as fitz

    from mdprint import geometry, mdrender, pipeline, presets, render
    from mdprint.styles import get_style
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; STYLE = get_style(None)
    SOURCE = '---\ntitle: Fussnoten-Probe\nauthor: mdprint\n---\n\n# Einleitung\n\nEin Absatz mit einer Anmerkung[^1] und einer zweiten[^lang].\n\n[^1]: Erste Anmerkung, kurz.\n\n[^lang]: Zweite Anmerkung ueber zwei Saetze.\n\nKohaesion\n: Zusammenhalt durch sprachliche Mittel.\n\n## Zweiter Abschnitt\n\nWiederholung derselben Anmerkung[^1].\n'
    def have_renderer() -> bool:
        return render.find_browser() is not None
    def build_html(source: str, **content):
        job = presets.default_job()
        for key, value in content.items():
            setattr(job.content, key, value)
        geom = geometry.resolve(job, STYLE); return mdrender.build_html(source, geom, STYLE, job, 4.0)
    class FootnoteMarkupTest(unittest.TestCase):
        def test_references_and_notes_are_rendered(self):
            markup, _body, stats = build_html(SOURCE); self.assertIn('class="footnote-ref"', markup)
            self.assertEqual(markup.count('class="footnote-item"'), 2); self.assertIn('<section class="footnotes">', markup)
            self.assertIn('<hr class="footnotes-sep">', markup); self.assertEqual(stats['footnotes'], 2)
            self.assertNotIn('[^1]:', markup, 'the definition must not stay literal text')
        def test_repeated_reference_shows_the_note_number(self):
            import re
            markup, _body, _stats = build_html(SOURCE); self.assertNotIn('[1:1]', markup)
            labels = re.findall('class="footnote-ref"><a[^>]*>(\\[[^\\]]*\\])', markup); self.assertEqual(labels, ['[1]', '[2]', '[1]'])
            self.assertIn('id="fnref1:1"', markup); self.assertEqual(markup.count('class="footnote-backref"'), 3)
        def test_definition_lists(self):
            markup, _body, _stats = build_html(SOURCE); self.assertIn('<dl data-mdp-role="list">', markup)
            self.assertIn('<dt>Kohaesion</dt>', markup); self.assertIn('<dd>Zusammenhalt durch sprachliche Mittel.</dd>', markup)
        def test_switch_off_keeps_the_source_text(self):
            markup, _body, stats = build_html(SOURCE, footnotes=False); self.assertNotIn('class="footnote-ref"', markup)
            self.assertNotIn('class="footnotes"', markup); self.assertIn('[^1]', markup)
            self.assertIn('[^lang]:', markup); self.assertEqual(stats['footnotes'], 0)
        def test_outline_and_frontmatter_are_exposed(self):
            _markup, _body, stats = build_html(SOURCE); self.assertEqual([item[1] for item in stats['outline']], ['Einleitung', 'Zweiter Abschnitt'])
            self.assertEqual([item[0] for item in stats['outline']], [1, 2]); self.assertEqual(stats['frontmatter']['author'], 'mdprint')
        def test_option_table_offers_the_switch(self):
            from mdprint import fields as F
            field = F.FIELDS_BY_KEY['content.footnotes']; self.assertEqual(field.kind, 'bool')
            self.assertEqual(field.tab, 'Document')
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for PDF rendering')
    class FootnotePdfTest(unittest.TestCase):
        def build(self, tmp: Path, **content) -> Path:
            job = presets.default_job(); job.css.style_dir = str(FIXTURES / 'styles')
            job.css.style_id = 't-plain'; job.output_dir = str(tmp)
            job.content.columns = 1
            for key, value in content.items():
                setattr(job.content, key, value)
            md = tmp / 'probe.md'; md.write_text(SOURCE, encoding='utf-8')
            result = pipeline.build_file(job, md); return Path(result.print_pdf)
        def test_notes_reach_the_pdf_and_the_reference_does_not_stay_literal(self):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = self.build(Path(tmp)); doc = fitz.open(pdf)
                try:
                    text = doc[0].get_text()
                finally:
                    doc.close()
                self.assertIn('Erste Anmerkung, kurz.', text); self.assertIn('Zweite Anmerkung ueber zwei Saetze.', text)
                self.assertIn('Zusammenhalt durch sprachliche Mittel.', text); self.assertNotIn('[^1]', text, 'an unresolved footnote reference is a bug')
                self.assertNotIn('[^lang]', text)
        def test_pdf_metadata_comes_from_the_front_matter(self):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = self.build(Path(tmp)); doc = fitz.open(pdf)
                try:
                    meta = doc.metadata; self.assertEqual(meta.get('title'), 'Fussnoten-Probe')
                    self.assertEqual(meta.get('author'), 'mdprint'); self.assertIn('mdprint', meta.get('producer', ''))
                finally:
                    doc.close()
        def test_switched_off_the_reference_stays_text(self):
            with tempfile.TemporaryDirectory() as tmp:
                pdf = self.build(Path(tmp), footnotes=False); doc = fitz.open(pdf)
                try:
                    text = doc[0].get_text()
                finally:
                    doc.close()
                self.assertIn('[^1]', text); self.assertNotIn('Erste Anmerkung, kurz.\n1.', text)
    return [FootnoteMarkupTest, FootnotePdfTest]
expose(globals(), _load_4())
def _load_5():
    from mdprint import dialects, fields, geometry, mdrender, presets
    from mdprint.spec import Job
    from mdprint.styles import get_style
    SOURCE = 'Text with ^[a margin note] and `^[literal]` and an escaped \\^[escape].\n\n```\n^[code]\n```\n'
    class InlineFootnoteTest(unittest.TestCase):
        def build(self, style='endnote', **content):
            job = presets.default_job(); job.inputs = ['notes.md']
            job.content.inline_footnote_style = style
            for key, value in content.items():
                setattr(job.content, key, value)
            style_obj = get_style(job.effective_style_id()); geom = geometry.resolve(job, style_obj)
            markup, _body, stats = mdrender.build_html(SOURCE, geom, style_obj, job, 10.0, mdrender.RenderStats()); return (markup, stats)
        def test_default_keeps_inline_footnote_as_endnote(self):
            markup, stats = self.build(); self.assertIn('class="footnote-item"', markup)
            self.assertNotIn('mdp-sidenote', markup); self.assertEqual(stats['sidenotes'], 0)
        def test_margin_style_renders_sidenote_and_protects_code(self):
            markup, stats = self.build('margin'); self.assertIn('class="mdp-sidenote"', markup)
            self.assertIn('a margin note', markup); self.assertNotIn('class="footnote-item"', markup)
            self.assertEqual(stats['sidenotes'], 1); self.assertIn('<code>^[literal]</code>', markup)
            self.assertIn('^[code]', markup); self.assertIn('^[escape]', markup.replace('\\^[', '^['))
        def test_width_that_does_not_fit_column_falls_back_to_endnotes_with_warning(self):
            markup, stats = self.build('margin', columns=12, sidenote_width_mm=70.0); self.assertIn('class="footnote-item"', markup)
            self.assertNotIn('mdp-sidenote', markup); self.assertTrue(any(('kept as endnotes' in warning for warning in stats['markdown_warnings'])))
        def test_converter_handles_markers_inside_inline_code(self):
            converted = dialects.convert_inline_notes('a ^[one] `^[code]` ^^[already] \\^[esc]'); self.assertIn('^^[one]', converted)
            self.assertIn('`^[code]`', converted); self.assertIn('^^[already]', converted)
            self.assertIn('\\^[esc]', converted)
        def test_setting_is_editable(self):
            job = Job(); self.assertEqual(fields.get_value(job, 'content.inline_footnote_style'), 'endnote')
            fields.set_value(job, 'content.inline_footnote_style', 'margin'); self.assertEqual(job.content.inline_footnote_style, 'margin')
    return [InlineFootnoteTest]
expose(globals(), _load_5())
def _load_6():
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import geometry, mdrender, pipeline, presets
    from mdprint.styles import get_style
    MM = 72.0 / 25.4; BODY = 'Body words that fill the column and give the note something to sit beside. ' * 3
    DOC = f'# One\n\n{BODY}\n\nA sentence with a note.^^[Sidenote] More words follow it.\n'
    class SidenoteMarkupTest(unittest.TestCase):
        def render(self, source=DOC, **content):
            job = presets.default_job()
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(None); geom = geometry.resolve(job, style)
            markup, _body, stats = mdrender.build_html(source, geom, style, job, 10.0, mdrender.RenderStats()); return (markup, stats)
        def test_off_by_default_and_then_the_marker_is_not_a_sidenote(self):
            markup, stats = self.render(); self.assertNotIn('mdp-sidenote', markup)
            self.assertEqual(stats['sidenotes'], 0); self.assertIn('footnote-ref', markup)
        def test_on_the_note_becomes_a_float_beside_the_line(self):
            markup, stats = self.render(sidenotes=True); self.assertIn('class="mdp-sidenote"', markup)
            self.assertIn('style="width:34.00mm"', markup); self.assertIn('Sidenote</span>', markup)
            self.assertNotIn('^^[', markup); self.assertEqual(stats['sidenotes'], 1)
            self.assertNotIn('margin-right:-', markup); self.assertNotIn('margin-left:-', markup)
        def test_the_side_is_a_choice_because_chromium_cannot_know_the_outer_page(self):
            markup, _s = self.render(sidenotes=True, sidenote_side='left'); self.assertIn('mdp-side-left', markup)
        def test_the_width_is_the_users_number(self):
            markup, _s = self.render(sidenotes=True, sidenote_width_mm=20); self.assertIn('width:20.00mm', markup)
        def test_a_single_caret_is_still_an_ordinary_footnote(self):
            markup, stats = self.render('Text with a footnote.^[a footnote, not a sidennote] End.\n', sidenotes=True); self.assertIn('footnote-ref', markup)
            self.assertNotIn('mdp-sidenote', markup); self.assertEqual(stats['sidenotes'], 0)
        def test_nested_brackets_close_in_the_right_place(self):
            markup, stats = self.render('A note.^^[see [the table] above] done.\n', sidenotes=True); self.assertIn('see [the table] above', markup)
            self.assertIn('done', markup); self.assertEqual(stats['sidenotes'], 1)
        def test_an_unclosed_note_is_left_as_written(self):
            markup, stats = self.render('A note.^^[oops no end\n', sidenotes=True); self.assertIn('^^[oops no end', markup)
            self.assertEqual(stats['sidenotes'], 0)
        def test_inline_markdown_inside_a_note_is_rendered(self):
            markup, _s = self.render('A note.^^[**bold** and `code`] end.\n', sidenotes=True); self.assertIn('<strong>bold</strong>', markup)
            self.assertIn('<code>code</code>', markup)
        def test_several_notes_are_counted(self):
            _markup, stats = self.render('One.^^[first] Two.^^[second]\n', sidenotes=True); self.assertEqual(stats['sidenotes'], 2)
    class SidenoteColumnTest(unittest.TestCase):
        def job(self, **content):
            job = presets.default_job()
            for key, value in content.items():
                setattr(job.content, key, value)
            return job
        def geom(self, job):
            return geometry.resolve(job, get_style(None))
        def test_a_note_that_would_squeeze_the_line_is_reported(self):
            job = self.job(sidenotes=True, sidenote_width_mm=34); geom = self.geom(job)
            job.content.sidenote_width_mm = round(float(geom.column_w_mm) * 0.8, 1); warnings = pipeline.sidenote_warnings(job, geom)
            self.assertEqual(len(warnings), 1, warnings); self.assertIn('sidenote', warnings[0])
        def test_a_note_that_fits_is_silent(self):
            job = self.job(sidenotes=True, sidenote_width_mm=34, columns=1); geom = self.geom(job)
            self.assertGreater(float(geom.column_w_mm), 34); self.assertEqual(pipeline.sidenote_warnings(job, geom), [])
        def test_no_sidenotes_no_warning(self):
            job = self.job(sidenotes=False, sidenote_width_mm=200); self.assertEqual(pipeline.sidenote_warnings(job, self.geom(job)), [])
    class SidenotePrintTest(unittest.TestCase):
        def test_the_note_survives_the_print(self):
            import pymupdf as fitz
            with tempfile.TemporaryDirectory(prefix='mdp-side-') as folder:
                src = Path(folder) / 'm.md'; src.write_text(DOC, encoding='utf-8')
                job = presets.default_job(); job.inputs = [str(src)]
                job.output_dir = folder; job.content.sidenotes = True
                job.content.sidenote_width_mm = 30; job.content.margins_mm = [40, 40, 40, 40]
                job.content.columns = 1; result = pipeline.build_job(job, progress=lambda *_a: None)[0]
                doc = fitz.open(result.print_pdf)
                try:
                    page = doc[0]; note = page.search_for('Sidenote')
                    self.assertTrue(note, 'the note must print: ' + page.get_text()[:200]); self.assertTrue(page.search_for('Body'), 'the body text should print too')
                    self.assertGreater(min((rect.x0 for rect in note)), 0); self.assertLess(max((rect.x1 for rect in note)), page.rect.width)
                    self.assertLessEqual(page.rect.width, 210 * MM + 1)
                finally:
                    doc.close()
    return [SidenoteMarkupTest, SidenoteColumnTest, SidenotePrintTest]
expose(globals(), _load_6())
def _load_7():
    import base64
    import re
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import geometry, mdrender, presets
    from mdprint.styles import get_style
    PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=='); DOC = '# One\n\nTable: Bench values {#tbl:bench}\n| id | value |\n|:--:|------:|\n| a | 1 |\n\nSee @tbl:bench and @fig:flow, a missing @fig:nope, and mail a@fig.example.\n\n![A picture](shot.png)\nFigure: The flow of the thing {#fig:flow}\n\n## Two\n\nTable: Second table\n| x | y |\n|---|---|\n| 1 | 2 |\n\nAgain: @figure:flow and `@fig:flow` in code.\n'
    class CaptionTestBase(unittest.TestCase):
        def setUp(self):
            self.dir = Path(tempfile.mkdtemp(prefix='mdp-caps-')); (self.dir / 'shot.png').write_bytes(PNG)
            self.src = self.dir / 'm.md'; self.src.write_text(DOC, encoding='utf-8')
        def render(self, **content):
            job = presets.default_job(); job.inputs = [str(self.src)]
            job.output_dir = str(self.dir)
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(None); geom = geometry.resolve(job, style)
            markup, _body, stats = mdrender.build_html(self.src.read_text(encoding='utf-8'), geom, style, job, 10.0, mdrender.RenderStats()); return (markup, stats)
        @staticmethod
        def text(markup):
            return ' '.join(re.sub('<[^>]+>', ' ', markup).split())
        @staticmethod
        def numbers(markup):
            return re.findall('<span class="mdp-caption-number">([^<]*)</span>', markup)
    class NumberingTest(CaptionTestBase):
        def test_section_mode_counts_by_chapter(self):
            markup, _s = self.render(caption_numbers='section'); self.assertEqual(self.numbers(markup), ['Table 1.1.', 'Figure 1.1.', 'Table 1.2.'])
        def test_document_mode_counts_through_the_file(self):
            markup, _s = self.render(caption_numbers='document'); self.assertEqual(self.numbers(markup), ['Table 1.', 'Figure 1.', 'Table 2.'])
        def test_off_leaves_the_captions_alone(self):
            markup, _s = self.render(); self.assertEqual(self.numbers(markup), [])
            self.assertIn('Table: Bench values', self.text(markup))
        def test_a_numbered_caption_does_not_repeat_the_word_table(self):
            markup, _s = self.render(caption_numbers='document'); self.assertIn('Table 1. Bench values', self.text(markup))
            self.assertNotIn('Table: Bench values', self.text(markup))
        def test_a_caption_is_printed_once(self):
            for mode in ('off', 'document', 'section'):
                with self.subTest(mode=mode):
                    markup, _s = self.render(caption_numbers=mode); self.assertEqual(markup.count('Bench values'), 1)
        def test_a_figure_line_wins_over_the_alt_text(self):
            markup, _s = self.render(caption_numbers='document'); self.assertIn('The flow of the thing', self.text(markup))
            self.assertNotIn('A picture', self.text(markup))
    class ReferenceTest(CaptionTestBase):
        def test_a_reference_resolves_to_the_number(self):
            markup, stats = self.render(caption_numbers='section'); self.assertIn('See Table 1.1 and Figure 1.1', self.text(markup))
            self.assertEqual(stats['references'], 4); self.assertEqual(stats['references_found'], 2)
        def test_fig_and_figure_are_the_same_target(self):
            markup, _s = self.render(caption_numbers='section'); body = self.text(markup)
            self.assertIn('Figure 1.1', body); self.assertNotIn('Figure 1.1', body.split('Again:')[1].replace('Figure 1.1', '', 1))
        def test_an_unresolved_reference_is_visible_and_reported(self):
            markup, stats = self.render(caption_numbers='section'); self.assertIn('a missing ?', self.text(markup))
            self.assertEqual(stats['reference_warnings'], ['reference not found: @figure:nope'])
        def test_a_reference_with_numbering_off_says_so(self):
            markup, stats = self.render(); self.assertIn('See ? and ?', self.text(markup))
            self.assertTrue(all(('caption numbers are off' in w for w in stats['reference_warnings'][:2])), stats['reference_warnings'])
        def test_an_email_address_is_not_a_reference(self):
            markup, _s = self.render(caption_numbers='section'); self.assertIn('a@fig.example', self.text(markup))
        def test_a_reference_inside_code_stays_code(self):
            markup, _s = self.render(caption_numbers='section'); self.assertIn('<code>@fig:flow</code>', markup)
        def test_the_label_is_not_printed(self):
            markup, _s = self.render(caption_numbers='section'); self.assertNotIn('{#', markup)
    class CaptionPrintTest(CaptionTestBase):
        def test_the_numbers_and_references_print(self):
            import pymupdf as fitz

            from mdprint import pipeline
            job = presets.default_job(); job.inputs = [str(self.src)]
            job.output_dir = str(self.dir); job.content.caption_numbers = 'section'
            result = pipeline.build_job(job, progress=lambda *_a: None)[0]; doc = fitz.open(result.print_pdf)
            try:
                text = '\n'.join((page.get_text() for page in doc))
            finally:
                doc.close()
            self.assertIn('Table 1.1. Bench values', text); self.assertIn('Figure 1.1. The flow of the thing', text)
            self.assertIn('See Table 1.1 and Figure 1.1', text); self.assertEqual(text.count('Bench values'), 1)
    return [CaptionTestBase, NumberingTest, ReferenceTest, CaptionPrintTest]
expose(globals(), _load_7())
def _load_8():
    import base64
    import re
    import sys
    import tempfile
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
    from mdprint import geometry, mdrender, presets
    from mdprint.styles import get_style
    PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==')
    class FigureLineTest(unittest.TestCase):
        def setUp(self):
            self.dir = Path(tempfile.mkdtemp(prefix='mdp-figline-')); (self.dir / 'shot.png').write_bytes(PNG)
        def render(self, source: str, **content):
            job = presets.default_job(); job.inputs = [str(self.dir / 'm.md')]
            job.output_dir = str(self.dir)
            for key, value in content.items():
                setattr(job.content, key, value)
            style = get_style(None); geom = geometry.resolve(job, style)
            markup, _body, stats = mdrender.build_html(source, geom, style, job, 10.0); return (markup, stats)
        @staticmethod
        def text(markup):
            return ' '.join(re.sub('<[^>]+>', ' ', markup).split())
        @staticmethod
        def figure_warnings(stats):
            return [w for w in stats['reference_warnings'] if 'no image above it' in w]
        def test_a_bare_figure_line_stays_text_and_is_reported(self):
            src = '# Head\n\nFigure: A lone caption {#fig:lonely}\n\nSee @fig:lonely.\n'; markup, stats = self.render(src, caption_numbers='document')
            self.assertIn('A lone caption', self.text(markup)); self.assertIn('See ?', self.text(markup))
            warnings = self.figure_warnings(stats); self.assertEqual(len(warnings), 1, stats['reference_warnings'])
            self.assertIn('no image above it', warnings[0])
        def test_a_figure_line_under_an_image_does_not_report(self):
            src = '# Head\n\n![A picture](shot.png)\nFigure: A proper caption {#fig:ok}\n\nSee @fig:ok.\n'; markup, stats = self.render(src, caption_numbers='document')
            self.assertIn('A proper caption', self.text(markup)); self.assertNotIn('A picture', self.text(markup))
            self.assertIn('See Figure 1.', self.text(markup)); self.assertEqual(self.figure_warnings(stats), [], stats['reference_warnings'])
        def test_a_table_caption_above_a_table_is_unaffected(self):
            src = '# Head\n\nTable: Bench values {#tbl:bench}\n| id | value |\n|:--:|------:|\n| a | 1 |\n'; markup, stats = self.render(src, caption_numbers='document')
            self.assertIn('Bench values', self.text(markup)); self.assertNotIn('Table: Bench values', self.text(markup))
            self.assertEqual(self.figure_warnings(stats), [], stats['reference_warnings'])
    return [FigureLineTest]
expose(globals(), _load_8())
