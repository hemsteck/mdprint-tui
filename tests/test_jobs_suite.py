"""Consolidated behaviour suite: jobs (7 original module(s)).
Sources: test_job_api.py, test_job_templates.py, test_group_presets.py, test_locks_swatch.py, test_presets.py, test_presets_split.py, test_preset_diff.py.
"""
from __future__ import annotations

import unittest

from tests.suite_helpers import expose


def _load_1():
    import json
    import tempfile
    from pathlib import Path

    from mdprint import presets
    from mdprint.job_migrations import JOB_SCHEMA_VERSION, migrate_job_data
    from mdprint.job_ops import Change, JobDiff, MergeConflict
    from mdprint.spec import Job
    class CloneAndDiffTest(unittest.TestCase):
        def test_clone_is_independent_and_keeps_provenance(self):
            job = presets.default_job(); job.field_provenance['content.columns'] = 'explicit'
            job.css.variables['--mdp-accent'] = '#123456'; job.block_layouts['para:0'] = {'span': 2}
            copy = job.clone(); copy.content.columns = 2
            copy.css.variables['--mdp-accent'] = '#000000'; copy.block_layouts['para:0']['span'] = 1
            self.assertEqual(job.content.columns, 4); self.assertEqual(job.css.variables['--mdp-accent'], '#123456')
            self.assertEqual(job.block_layouts['para:0']['span'], 2); self.assertEqual(copy.field_provenance['content.columns'], 'explicit')
            self.assertEqual(job.diff(copy).paths(), ['content.columns', 'css.variables.--mdp-accent', 'block_layouts.para:0.span'])
        def test_diff_is_deterministic_and_skips_runtime_history(self):
            left, right = (presets.default_job(), presets.default_job()); right.setting_sources['content.columns'] = ['changed']
            right.field_provenance['content.columns'] = 'explicit'; self.assertFalse(left.diff(right))
            right.sheet.orientation = 'landscape'; diff = left.diff(right)
            self.assertEqual(diff.paths(), ['sheet.orientation']); self.assertEqual(list(diff)[0], Change('sheet.orientation', 'portrait', 'landscape'))
            self.assertEqual(diff.to_dict()['changes'][0]['path'], 'sheet.orientation')
        def test_dict_add_remove_uses_bracket_quoting_for_dotted_keys(self):
            left, right = (Job(), Job()); left.css.variables['a.b'] = '1'
            right.css.variables['a.b'] = '2'; right.css.variables['--new'] = 'x'
            diff = left.diff(right); self.assertEqual(diff.paths(), ['css.variables.--new', 'css.variables["a.b"]'])
            inverse = diff.inverse(); self.assertEqual(inverse.paths(), ['css.variables.--new', 'css.variables["a.b"]'])
            self.assertFalse(inverse.changes[0].new_present); self.assertEqual(inverse.changes[0].old, 'x')
    class PatchAndMergeTest(unittest.TestCase):
        def test_patch_inverse_round_trips_without_mutating_the_source(self):
            job = presets.default_job(); changed = job.clone()
            changed.content.columns = 2; changed.css.variables['--mdp-accent'] = '#112233'
            changed.block_layouts['para:0'] = {'span': 3}; patch = job.diff(changed)
            patched = job.apply_patch(patch); self.assertEqual(patched.to_dict(), changed.to_dict())
            self.assertEqual(job.content.columns, 4); restored = patched.apply_patch(patch.inverse())
            self.assertEqual(restored.to_dict(), job.to_dict()); self.assertEqual(JobDiff.from_dict(patch.to_dict()), patch)
        def test_apply_patch_mapping_and_unknown_path(self):
            job = presets.default_job(); patched = job.apply_patch({'content.columns': 2, 'css.variables.--mdp-accent': '#abcdef'})
            self.assertEqual(patched.content.columns, 2); self.assertEqual(patched.css.variables['--mdp-accent'], '#abcdef')
            with self.assertRaises(ValueError):
                job.apply_patch({'content.not_a_field': 1})
            with self.assertRaises(ValueError):
                job.apply_patch({'content.columns': 99})
            self.assertEqual(job.content.columns, 4)
        def test_three_way_merge_applies_disjoint_changes(self):
            base = presets.default_job(); left = base.clone()
            left.content.columns = 2; right = base.clone()
            right.css.variables['--mdp-accent'] = '#445566'; merged = left.merge(right, base=base)
            self.assertEqual(merged.content.columns, 2); self.assertEqual(merged.css.variables['--mdp-accent'], '#445566')
        def test_three_way_conflict_policies(self):
            base = presets.default_job(); left, right = (base.clone(), base.clone())
            left.content.columns = 2; right.content.columns = 3
            self.assertEqual(left.merge(right, base=base, prefer='other').content.columns, 3); self.assertEqual(left.merge(right, base=base, prefer='self').content.columns, 2)
            with self.assertRaises(MergeConflict) as caught:
                left.merge(right, base=base, prefer='raise')
            self.assertEqual(caught.exception.paths, ('content.columns',))
        def test_sparse_two_way_merge_applies_non_defaults(self):
            left = presets.default_job(); other = Job(content=presets.default_job().content.__class__(columns=2))
            merged = left.merge(other); self.assertEqual(merged.content.columns, 2)
            self.assertEqual(merged.mode, left.mode)
            with self.assertRaises(ValueError):
                left.merge(other, prefer='bad')
    class ValidationFindingsTest(unittest.TestCase):
        def test_structured_findings_and_warning_strings_agree(self):
            job = presets.default_job(); job.mode = 'zine'
            job.sheet.duplex = True; job.sheet.bleed_mm = 20
            issues = job.validate_findings(); codes = {issue.code: issue for issue in issues}
            self.assertIn('sheet.bleed_mm.range', codes); self.assertEqual(codes['sheet.bleed_mm.range'].severity, 'error')
            self.assertEqual(codes['sheet.bleed_mm.range'].key, 'sheet.bleed_mm'); self.assertTrue(codes['sheet.bleed_mm.range'].hint)
            self.assertIn('mode.zine_duplex', codes); self.assertEqual(codes['mode.zine_duplex'].severity, 'warning')
            with self.assertRaises(ValueError) as caught:
                job.validate()
            self.assertIn('bleed must be between', str(caught.exception))
        def test_validate_warning_messages_are_unchanged(self):
            job = presets.default_job(); job.sheet.guides = 'fold+cut'
            warnings = job.validate(); self.assertIn('cut guides make sense for folded sheet modes', warnings)
            self.assertEqual([issue.message for issue in job.validate_findings() if issue.severity == 'warning'], warnings); zine = presets.default_job()
            zine.mode = 'zine'; zine.sheet.duplex = True
            self.assertIn('zine prints single-sided; duplex ignored', zine.validate())
    class SchemaMigrationTest(unittest.TestCase):
        def test_current_round_trip_is_lossless(self):
            job = presets.default_job(); again = Job.from_dict(job.to_dict())
            self.assertEqual(again.to_dict(), job.to_dict()); self.assertEqual(again.schema_version, JOB_SCHEMA_VERSION)
            self.assertEqual(again.migration_report['changes'], [])
        def test_legacy_document_migrates_with_report(self):
            old = {'mode': 'pocketmod', 'sheet': {'orientation': 'portrait'}, 'content': {'columns': 4}}; job = Job.from_dict(old)
            report = job.migration_report; self.assertEqual(report['to'], JOB_SCHEMA_VERSION)
            self.assertEqual(report['from'], 0); self.assertIn({'path': 'mode', 'old': 'pocketmod', 'new': 'zine'}, report['changes'])
            self.assertEqual(job.mode, 'zine'); self.assertEqual(job.schema_version, JOB_SCHEMA_VERSION)
            self.assertIn('pocketmod', ' '.join(job.validate()))
        def test_future_schema_version_is_rejected(self):
            with self.assertRaises(ValueError):
                Job.from_dict({'schema_version': JOB_SCHEMA_VERSION + 1})
            with self.assertRaises(ValueError):
                migrate_job_data({'schema_version': -1})
        def test_load_writes_one_time_backup_for_migrated_file(self):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'legacy.json'; legacy = {'mode': 'pocketmod', 'sheet': {'orientation': 'portrait'}}
                path.write_text(json.dumps(legacy), encoding='utf-8'); job = Job.load(path)
                backup = Path(job.migration_backup); self.assertTrue(backup.is_file())
                self.assertEqual(json.loads(backup.read_text(encoding='utf-8')), legacy); self.assertEqual(job.mode, 'zine')
                current = Path(tmp) / 'current.json'; job.save(current)
                loaded = Job.load(current); self.assertEqual(loaded.migration_backup, '')
                self.assertEqual(loaded.schema_version, JOB_SCHEMA_VERSION)
    return [CloneAndDiffTest, PatchAndMergeTest, ValidationFindingsTest, SchemaMigrationTest]
expose(globals(), _load_1())
def _load_2():
    import json
    import os
    import tempfile
    from pathlib import Path

    from mdprint import cli, job_templates, presets, provenance
    from mdprint.job_ops import MergeConflict
    from mdprint.job_templates import JobTemplate
    from mdprint.spec import Job
    class TemplateVariantTest(unittest.TestCase):
        def setUp(self):
            self.base = presets.default_job(); self.template = JobTemplate('report', self.base)
        def test_variant_inheritance_resolves_parent_chain(self):
            compact = self.base.clone(); compact.content.columns = 2
            self.template.set_variant('compact', compact); dark = compact.clone()
            dark.content.toc = True; dark.css.variables['--mdp-accent'] = '#112233'
            self.template.set_variant('compact-dark', dark, based_on='compact'); resolved = self.template.resolve('compact-dark')
            self.assertEqual(resolved.content.columns, 2); self.assertTrue(resolved.content.toc)
            self.assertEqual(resolved.css.variables['--mdp-accent'], '#112233'); self.assertEqual(self.template.variant_names(), ['compact', 'compact-dark'])
        def test_cycle_and_missing_variant_errors(self):
            self.template.variants['a'] = {'based_on': 'b', 'changes': {'changes': []}}; self.template.variants['b'] = {'based_on': 'a', 'changes': {'changes': []}}
            with self.assertRaises(ValueError):
                self.template.resolve('a')
            with self.assertRaises(KeyError):
                self.template.resolve('missing')
        def test_remove_variant_refuses_orphaning_dependants(self):
            compact = self.base.clone(); compact.content.columns = 2
            self.template.set_variant('compact', compact); self.template.set_variant('child', compact, based_on='compact')
            with self.assertRaises(ValueError):
                self.template.remove_variant('compact')
            self.template.remove_variant('child'); self.template.remove_variant('compact')
            self.assertEqual(self.template.variants, {})
        def test_merge_variants_three_way_and_conflicts(self):
            left = self.base.clone(); left.content.columns = 2
            right = self.base.clone(); right.content.toc = True
            self.template.set_variant('left', left); self.template.set_variant('right', right)
            merged = self.template.merge_variants('', 'left', 'right', name='merged'); self.assertEqual(merged.content.columns, 2)
            self.assertTrue(merged.content.toc); self.assertEqual(self.template.resolve('merged').content.columns, 2)
            conflict_right = self.base.clone(); conflict_right.content.columns = 3
            self.template.set_variant('conflict', conflict_right)
            with self.assertRaises(MergeConflict):
                self.template.merge_variants('', 'left', 'conflict', name='bad', prefer='raise')
            chosen = self.template.merge_variants('', 'left', 'conflict', name='chosen'); self.assertEqual(chosen.content.columns, 3)
            kept = self.template.merge_variants('', 'left', 'conflict', name='kept', prefer='self'); self.assertEqual(kept.content.columns, 2)
        def test_three_way_diff_reports_paths_and_conflicts(self):
            left = self.base.clone(); left.content.columns = 2
            right = self.base.clone(); right.content.columns = 3
            right.content.toc = True; self.template.set_variant('left', left)
            self.template.set_variant('right', right); report = self.template.three_way_diff('left', 'right')
            self.assertEqual(report['left_changes'], ['content.columns']); self.assertEqual(report['right_changes'], ['content.columns', 'content.toc'])
            self.assertEqual(report['conflicts'], ['content.columns']); self.assertIn('changes', report['diff'])
    class TemplateStoreTest(unittest.TestCase):
        def setUp(self):
            self.temp = tempfile.TemporaryDirectory(); self.path = Path(self.temp.name) / 'templates.json'
            self._old = os.environ.get('MDPRINT_TEMPLATES'); os.environ['MDPRINT_TEMPLATES'] = str(self.path)
        def tearDown(self):
            if self._old is None:
                os.environ.pop('MDPRINT_TEMPLATES', None)
            else:
                os.environ['MDPRINT_TEMPLATES'] = self._old
            self.temp.cleanup()
        def test_save_load_round_trip_and_delete(self):
            job = presets.default_job(); template = JobTemplate('myreport', job)
            variant_job = job.clone(); variant_job.content.columns = 2
            template.set_variant('compact', variant_job); job_templates.save_template(template)
            self.assertEqual(job_templates.list_templates(), ['myreport']); loaded = job_templates.get_template('myreport')
            self.assertEqual(loaded.job.to_dict(), job.to_dict()); self.assertEqual(loaded.resolve('compact').content.columns, 2)
            applied = job_templates.apply_template('myreport', 'compact'); self.assertEqual(applied.content.columns, 2)
            job_templates.delete_template('myreport'); self.assertEqual(job_templates.list_templates(), [])
            with self.assertRaises(KeyError):
                job_templates.get_template('myreport')
    class ProvenanceTimelineTest(unittest.TestCase):
        def test_timeline_combines_history_and_current_origin(self):
            job = presets.default_job(); provenance.record_event(job, 'content.columns', 'preset a4-4column')
            provenance.mark(job, 'content.columns', provenance.EXPLICIT); timeline = provenance.timeline(job, 'content.columns')
            self.assertEqual(timeline['content.columns'][0], {'kind': 'history', 'source': 'preset a4-4column'}); self.assertEqual(timeline['content.columns'][-1], {'kind': 'current', 'source': provenance.EXPLICIT})
            self.assertIn('content.columns', provenance.timeline(job))
        def test_history_is_bounded(self):
            job = presets.default_job()
            for index in range(40):
                provenance.record_event(job, 'content.columns', f'edit {index}')
            history = job.setting_sources['content.columns']; self.assertEqual(len(history), provenance.MAX_TIMELINE_ENTRIES)
            self.assertEqual(history[0], 'edit 8'); self.assertEqual(history[-1], 'edit 39')
    class TemplateCliTest(unittest.TestCase):
        def setUp(self):
            self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
            self.store = self.root / 'templates.json'; self._old_store = os.environ.get('MDPRINT_TEMPLATES')
            os.environ['MDPRINT_TEMPLATES'] = str(self.store)
        def tearDown(self):
            if self._old_store is None:
                os.environ.pop('MDPRINT_TEMPLATES', None)
            else:
                os.environ['MDPRINT_TEMPLATES'] = self._old_store
            self.temp.cleanup()
        def run_cli(self, args):
            import contextlib
            import io
            out, err = (io.StringIO(), io.StringIO())
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(args)
            return (code, out.getvalue(), err.getvalue())
        def test_templates_cli_save_apply_merge_diff_delete(self):
            base = presets.default_job(); base.content.columns = 2
            base_path = self.root / 'base.json'; base.save(base_path)
            code, out, _ = self.run_cli(['templates', 'save', 'report', '--job', str(base_path)]); self.assertEqual(code, 0)
            self.assertIn('Saved template', out); left = base.clone()
            left.content.columns = 3; left_path = self.root / 'left.json'
            left.save(left_path); right = base.clone()
            right.content.columns = 4; right.content.toc = True
            right_path = self.root / 'right.json'; right.save(right_path)
            self.assertEqual(self.run_cli(['templates', 'save', 'report', '--variant', 'left', '--job', str(left_path)])[0], 0); self.assertEqual(self.run_cli(['templates', 'save', 'report', '--variant', 'right', '--job', str(right_path)])[0], 0)
            code, out, _ = self.run_cli(['templates', 'list', '--json']); self.assertEqual(code, 0)
            self.assertEqual(json.loads(out), {'report': ['left', 'right']}); code, out, _ = self.run_cli(['templates', 'show', 'report', '--variant', 'left', '--json'])
            self.assertEqual(code, 0); self.assertEqual(Job.from_dict(json.loads(out)).content.columns, 3)
            code, out, _ = self.run_cli(['templates', 'diff', 'report', '--left', 'left', '--right', 'right']); self.assertEqual(code, 0)
            report = json.loads(out); self.assertIn('content.columns', report['conflicts'])
            code, out, _ = self.run_cli(['templates', 'merge', 'report', '--left', 'left', '--right', 'right', '--new-name', 'merged']); self.assertEqual(code, 0)
            self.assertIn('Merged', out); code, out, _ = self.run_cli(['templates', 'apply', 'report', '--variant', 'merged'])
            self.assertEqual(code, 0); merged = Job.from_dict(json.loads(out))
            self.assertTrue(merged.content.toc); self.assertEqual(merged.content.columns, 4)
            code, out, _ = self.run_cli(['templates', 'apply', 'report', '--variant', 'merged', '-o', str(self.root / 'applied.json')]); self.assertEqual(code, 0)
            self.assertTrue((self.root / 'applied.json').is_file()); self.assertEqual(self.run_cli(['templates', 'delete', 'report'])[0], 0)
            self.assertEqual(self.run_cli(['templates', 'list', '--json'])[1].strip(), '{}'); code, _, err = self.run_cli(['templates', 'show', 'missing'])
            self.assertEqual(code, 2); self.assertIn('Unknown template', err)
    return [TemplateVariantTest, TemplateStoreTest, ProvenanceTimelineTest, TemplateCliTest]
expose(globals(), _load_2())
def _load_3():
    import tempfile
    from pathlib import Path
    from unittest import mock

    from mdprint import fields as F
    from mdprint import preset_scope, presets
    from mdprint.presets import GROUP_ATTR, KIND_ATTR
    from mdprint.spec import Job
    class VariableGroupTest(unittest.TestCase):
        def setUp(self):
            self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
            env = mock.patch.dict('os.environ', {'MDPRINT_PRESETS': str(Path(self.tmp.name) / 'presets.json'), 'MDPRINT_LOCKS': str(Path(self.tmp.name) / 'locks.json')}); env.start()
            self.addCleanup(env.stop)
        def test_five_groups_have_disjoint_sparse_variable_sets(self):
            self.assertEqual(list(preset_scope.VARIABLE_GROUPS), ['ink', 'type', 'rhythm', 'tables', 'code']); self.assertEqual([preset_scope.group_label(name) for name in preset_scope.VARIABLE_GROUPS], ['Ink & paper', 'Type', 'Rhythm', 'Tables', 'Code'])
            sets = {name: set(preset_scope.group_keys(name)) for name in preset_scope.VARIABLE_GROUPS}; self.assertIn('--mdp-accent', sets['ink'])
            self.assertIn('--mdp-ink-2', sets['ink']); self.assertIn('--mdp-body-size', sets['type'])
            self.assertIn('--mdp-para-gap', sets['rhythm']); self.assertIn('--mdp-cell-pad', sets['tables'])
            self.assertIn('--mdp-code-bg', sets['code']); self.assertTrue(all((sets[name] for name in sets)))
            for first in sets:
                for second in sets:
                    if first < second:
                        self.assertFalse(sets[first] & sets[second], (first, second))
            with self.assertRaises(ValueError):
                preset_scope.group_keys('missing')
        def test_project_group_is_sparse_css_map_and_format_stays_disjoint(self):
            job = presets.default_job(); job.content.cell_pad_mm = 2.5
            presets.save_preset('Tables: airy', job, 'css', group='tables'); preset = presets.get_preset('Tables: airy')
            self.assertEqual(presets.kind_of(job=preset), 'css'); self.assertEqual(getattr(preset, GROUP_ATTR), 'tables')
            self.assertEqual(set(preset.css.variables), preset_scope.group_keys('tables')); self.assertIn('Tables: airy', presets.all_presets('css'))
            self.assertNotIn('Tables: airy', presets.all_presets('format')); blob = presets.as_blob(preset, 'css')
            self.assertEqual(blob['kind'], 'css'); self.assertEqual(blob['group'], 'tables')
            self.assertEqual(set(blob['css']['variables']), preset_scope.group_keys('tables')); project = preset_scope.project(job, 'css', group='tables')
            self.assertEqual(set(project['css']['variables']), preset_scope.group_keys('tables'))
            with self.assertRaises(ValueError):
                preset_scope.project(job, 'format', group='tables')
        def test_apply_changes_only_group_variables_and_respects_explicit_and_pins(self):
            job = presets.default_job(); job.content.cell_pad_mm = 2.5
            presets.save_preset('Tables: airy', job, 'css', group='tables'); preset = presets.get_preset('Tables: airy')
            target = presets.default_job(); updated, changes = preset_scope.compose(target, preset, 'css')
            self.assertTrue(changes); allowed = preset_scope.group_keys('tables')
            for name, value in updated.css.variables.items():
                self.assertIn(name, allowed)
            self.assertEqual(updated.css.variables['--mdp-cell-pad'], '2.5mm'); self.assertEqual(target.css.variables, {})
            self.assertEqual(updated.content.columns, target.content.columns); self.assertEqual(updated.css.extra_css, '')
            explicit = presets.default_job(); F.set_value(explicit, 'content.cell_pad_mm', '7')
            kept, _changes = preset_scope.compose(explicit, preset, 'css'); self.assertNotIn('--mdp-cell-pad', kept.css.variables)
            self.assertEqual(kept.content.cell_pad_mm, 7.0); trace = []
            pinned_target = presets.default_job(); pinned, changes = preset_scope.compose(pinned_target, preset, 'css', locks={'content.cell_pad_mm'}, trace=trace)
            self.assertNotIn('--mdp-cell-pad', pinned.css.variables); self.assertTrue(any((change.key == 'css.var.mdp-cell-pad' and change.pinned for change in trace)))
            self.assertTrue(all(('--mdp-cell-pad' not in change.key for change in changes)))
        def test_group_store_round_trip_and_scope_errors(self):
            job = presets.default_job(); job.content.body_size_pt = 11.5
            presets.save_preset('Type: roomy', job, 'css', group='type'); presets.save_preset('Ink: warm', job, 'css', group='ink')
            self.assertEqual(presets.get_preset('Type: roomy').css.variables['--mdp-body-size'], '11.5pt'); self.assertEqual(getattr(presets.get_preset('Ink: warm'), GROUP_ATTR), 'ink')
            with self.assertRaises(ValueError):
                presets.save_preset('Type: roomy', job, 'css', group='ink')
            with self.assertRaises(ValueError):
                presets.save_preset('Bad scope', job, 'format', group='tables')
            with self.assertRaises(ValueError):
                presets.save_preset('Mixed', job, 'css', module='tables', group='tables')
            payload = {'css': {'variables': {'--mdp-body-size': '12pt'}}, 'kind': 'css', 'group': 'tables'}
            with self.assertRaises(ValueError):
                presets._decode(payload)
        def test_export_import_round_trip_keeps_group(self):
            job = presets.default_job(); job.content.cell_pad_mm = 2.0
            presets.save_preset('Tables: airy', job, 'css', group='tables'); path = Path(self.tmp.name) / 'export.json'
            presets.export_presets(path, ['Tables: airy']); presets.delete_preset('Tables: airy')
            self.assertNotIn('Tables: airy', presets.all_presets()); presets.import_presets(path)
            restored = presets.get_preset('Tables: airy'); self.assertEqual(presets.kind_of(job=restored), 'css')
            self.assertEqual(getattr(restored, GROUP_ATTR), 'tables'); self.assertEqual(set(restored.css.variables), preset_scope.group_keys('tables'))
            self.assertEqual(restored.css.variables['--mdp-cell-pad'], '2mm')
    return [VariableGroupTest]
expose(globals(), _load_3())
def _load_4():
    import os
    import tempfile
    from pathlib import Path

    from mdprint import fields as F
    from mdprint import presets, render, swatch
    FIXTURES = Path(__file__).resolve().parent / 'fixtures'; SAMPLE = FIXTURES / 'sample.md'
    def have_renderer() -> bool:
        return render.find_browser() is not None
    class LockStoreTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old_p = os.environ.get('MDPRINT_PRESETS')
            self._old_l = os.environ.get('MDPRINT_LOCKS'); os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json')
            os.environ['MDPRINT_LOCKS'] = str(Path(self._tmp.name) / 'locks.json')
        def tearDown(self):
            for key, old in (('MDPRINT_PRESETS', self._old_p), ('MDPRINT_LOCKS', self._old_l)):
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            self._tmp.cleanup()
        def test_locks_next_to_presets_by_default(self):
            os.environ.pop('MDPRINT_LOCKS', None); self.assertEqual(presets.locks_path().name, 'locks.json')
            self.assertEqual(presets.locks_path().parent, presets.store_path().parent)
        def test_roundtrip_and_clear(self):
            self.assertEqual(presets.load_locks(), set()); path = presets.save_locks({'content.columns', 'sheet.paper', 'sheet.paper'})
            self.assertTrue(Path(path).is_file()); self.assertEqual(presets.load_locks(), {'content.columns', 'sheet.paper'})
            presets.save_locks(set()); self.assertEqual(presets.load_locks(), set())
            self.assertFalse(Path(path).is_file(), 'empty lock set removes the file')
        def test_corrupt_and_foreign_formats(self):
            Path(os.environ['MDPRINT_LOCKS']).write_text('{ kaputt', encoding='utf-8'); self.assertEqual(presets.load_locks(), set())
            Path(os.environ['MDPRINT_LOCKS']).write_text('["sheet.paper"]', encoding='utf-8'); self.assertEqual(presets.load_locks(), {'sheet.paper'})
        def test_heading_reports_keys(self):
            presets.save_locks({'content.columns'}); info = presets.heading()
            self.assertEqual(info['count'], 1); self.assertIn('content.columns', info['locked'])
    class LockedValuesTest(unittest.TestCase):
        def test_roundtrip_every_field_kind(self):
            job = presets.default_job(); F.set_value(job, 'content.columns', '4')
            F.set_value(job, 'content.body_size_pt', '7.5'); F.set_value(job, 'sheet.duplex', True)
            F.set_value(job, 'sheet.paper', 'A5'); F.set_value(job, 'name_suffix', 'probe')
            F.set_value(job, 'output_dir', 'C:/tmp/ausgabe'); F.set_value(job, 'css.extra_css', 'h1 { color: red; }')
            F.set_value(job, 'content.margins_explicit', '10,8,12,6'); F.set_value(job, 'content.scale_mode', 'manuell')
            keys = ['content.columns', 'content.body_size_pt', 'sheet.duplex', 'sheet.paper', 'name_suffix', 'output_dir', 'css.extra_css', 'content.margins_explicit', 'content.scale_mode']; keep = F.get_locked_values(job, keys)
            self.assertEqual(len(keep), len(keys)); disturbed = presets.apply_to_job(job, presets.get_preset('a7-booklet-a4'))
            disturbed = presets.apply_to_job(disturbed, presets.get_preset('a4-3column')); self.assertNotEqual(F.get_value(disturbed, 'content.columns'), F.get_value(job, 'content.columns'))
            restored = F.set_locked_values(disturbed, keep); self.assertEqual(restored, sorted(keys))
            for key in keys:
                self.assertEqual(F.get_value(disturbed, key), keep[key], key)
        def test_unknown_keys_are_ignored(self):
            job = presets.default_job(); restored = F.set_locked_values(job, {'gibts.nicht': 1, 'content.columns': 2})
            self.assertEqual(restored, ['content.columns']); self.assertEqual(job.content.columns, 2)
        def test_broken_value_does_not_stop_the_rest(self):
            job = presets.default_job()
            class Boom:
                pass
            restored = F.set_locked_values(job, {'sheet.duplex': Boom(), 'content.columns': 3}); self.assertIn('content.columns', restored)
            self.assertEqual(job.content.columns, 3)
    @unittest.skipUnless(have_renderer(), 'no Chromium/Edge for rendering')
    class SwatchTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self.dir = Path(self._tmp.name)
        def tearDown(self):
            self._tmp.cleanup()
        def job(self, **kw) -> 'object':
            job = presets.default_job(); job.css.style_dir = str(FIXTURES / 'styles')
            for key, value in kw.items():
                F.set_value(job, key, value)
            return job
        def test_sample_written_once_and_stable(self):
            first = swatch.sample_path(self.dir); self.assertTrue(first.is_file())
            self.assertEqual(first.read_text(encoding='utf-8'), swatch.SWATCH_TEXT); mtime = first.stat().st_mtime
            self.assertEqual(swatch.sample_path(self.dir), first); self.assertEqual(first.stat().st_mtime, mtime)
        def test_key_changes_with_style_and_settings(self):
            job = self.job(); base = swatch.swatch_key(job, 't-plain')
            self.assertNotEqual(base, swatch.swatch_key(job, 't-air')); job.content.columns = 3
            self.assertNotEqual(base, swatch.swatch_key(job, 't-plain')); job.content.columns = 1
            job.sheet.paper = 'A5'; self.assertNotEqual(base, swatch.swatch_key(job, 't-plain'))
            job.sheet.paper = 'A4'; job.content.variables = {'--mdp-accent': '#ff0000'}
            self.assertNotEqual(base, swatch.swatch_key(job, 't-plain'))
        def test_catalogue_tier_survives_typography_changes(self):
            job = self.job(); base = swatch.swatch_key(job, 't-plain', tier='catalogue')
            job.content.body_size_pt = 9.5; job.content.leading = 1.7
            job.content.margins_mm = (20, 20, 20, 20); job.content.variables = {'--mdp-accent': '#ff0000'}
            job.css.variables = {'--mdp-rule': '1px'}; self.assertEqual(base, swatch.swatch_key(job, 't-plain', tier='catalogue'), 'typography must not invalidate catalogue cards')
            exact = swatch.swatch_key(job, 't-plain'); job.content.body_size_pt = 7.0
            self.assertNotEqual(exact, swatch.swatch_key(job, 't-plain'))
        def test_catalogue_tier_follows_paper_and_columns(self):
            job = self.job(); base = swatch.swatch_key(job, 't-plain', tier='catalogue')
            job.content.columns = 3; self.assertNotEqual(base, swatch.swatch_key(job, 't-plain', tier='catalogue'))
            job.content.columns = 1; job.sheet.paper = 'A5'
            self.assertNotEqual(base, swatch.swatch_key(job, 't-plain', tier='catalogue'))
        def test_tiers_do_not_collide(self):
            job = self.job(); self.assertNotEqual(swatch.swatch_key(job, 't-plain'), swatch.swatch_key(job, 't-plain', tier='catalogue'))
            from mdprint.styles import get_style
            style = get_style('t-plain', str(FIXTURES / 'styles')); exact_pdf, exact_png = swatch.swatch_paths(job, style, self.dir, 't-plain')
            cat_pdf, cat_png = swatch.swatch_paths(job, style, self.dir, 't-plain', tier='catalogue'); self.assertNotEqual(exact_png, cat_png)
            self.assertNotEqual(exact_pdf, cat_pdf)
        def test_renders_a_page_and_caches_it(self):
            from mdprint.styles import get_style
            style = get_style('t-plain', str(FIXTURES / 'styles')); job = self.job()
            png = swatch.swatch_png(job, style, self.dir, height_px=420); self.assertTrue(png.is_file())
            from PIL import Image
            with Image.open(png) as image:
                self.assertLessEqual(abs(image.height - 420), 12, f'swatch height {image.height} does not match the request')
            pdf_path, png_path = swatch.swatch_paths(job, style, self.dir, style.id); self.assertEqual(png, png_path)
            self.assertTrue(pdf_path.is_file())
            import pymupdf as fitz
            doc = fitz.open(str(swatch.swatch_pdf(job, style, self.dir, style.id)))
            try:
                self.assertIn('Typography sample', doc[0].get_text())
            finally:
                doc.close()
            mtime = png.stat().st_mtime; self.assertEqual(swatch.swatch_png(job, style, self.dir), png)
            self.assertEqual(png.stat().st_mtime, mtime)
        def test_prewarm_reports_and_stops(self):
            from mdprint.styles import get_style
            styles = [get_style('t-plain', str(FIXTURES / 'styles')), get_style('t-air', str(FIXTURES / 'styles'))]; job = self.job()
            seen: list[str] = []; done = swatch.prewarm(job, self.dir, styles, progress=lambda sid, info: seen.append(sid))
            self.assertEqual(sorted(done), sorted((s.id for s in styles))); self.assertEqual(sorted(seen), sorted((s.id for s in styles)))
            other = Path(self._tmp.name) / 'stop'; seen.clear()
            calls = {'n': 0}
            def stop():
                calls['n'] += 1; return calls['n'] > 1
            swatch.prewarm(job, other, styles, progress=lambda sid, info: seen.append(sid), should_stop=stop); self.assertLess(len(seen), len(styles))
    return [LockStoreTest, LockedValuesTest, SwatchTest]
expose(globals(), _load_4())
def _load_5():
    import json
    import os
    import tempfile
    from pathlib import Path

    from mdprint import presets
    from mdprint.spec import Job
    class PresetStoreTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old = os.environ.get('MDPRINT_PRESETS')
            os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json')
        def tearDown(self):
            if self._old is None:
                os.environ.pop('MDPRINT_PRESETS', None)
            else:
                os.environ['MDPRINT_PRESETS'] = self._old
            self._tmp.cleanup()
        def test_default_job_is_a4_four_columns(self):
            job = presets.default_job(); self.assertEqual(job.mode, 'pages')
            self.assertEqual(job.sheet.paper, 'A4'); self.assertEqual(job.sheet.pages_per_sheet, 1)
            self.assertFalse(job.sheet.duplex, 'single-sided by default'); self.assertEqual(job.content.columns, 4, 'four columns by default')
            from mdprint import geometry
            from mdprint.styles import get_style
            geom = geometry.resolve(job, get_style(None)); self.assertEqual(geom.page_w_mm, 210.0)
            self.assertEqual(geom.page_h_mm, 297.0); self.assertFalse(geom.duplex)
        def test_default_job_is_the_default_output_plus_default_format(self):
            from mdprint.spec import DEFAULT_FORMAT_PRESET, DEFAULT_OUTPUT_PRESET
            base = presets.get_preset(DEFAULT_OUTPUT_PRESET); look = presets.get_preset(DEFAULT_FORMAT_PRESET)
            combined = presets.apply_to_job(base, look, kind='format'); job = presets.default_job()
            self.assertEqual(job.mode, combined.mode); self.assertEqual(job.sheet.paper, combined.sheet.paper)
            self.assertEqual(job.content.columns, combined.content.columns); self.assertEqual(job.content.body_size_pt, combined.content.body_size_pt)
        def test_builtin_presets_available(self):
            store = presets.all_presets()
            for name in ('a4-1sheet', 'a7-booklet-a4', 'zine-a4', 'pocketfold-a4', 'nup-4-handout'):
                self.assertIn(name, store); self.assertTrue(presets.is_builtin(name))
            self.assertEqual(presets.get_preset('a4-1seite').sheet.paper, 'A4')
        def test_built_in_presets_declare_their_kind(self):
            from mdprint.spec import PRESET_KIND, PRESET_KINDS
            for name, kind in PRESET_KIND.items():
                self.assertIn(kind, PRESET_KINDS, name)
            for name in ('a7-booklet-a4', 'zine-a4', 'pocketfold-a4', 'nup-4-handout'):
                self.assertEqual(PRESET_KIND[name], 'output')
            for name in ('a4-2column', 'a4-3column'):
                self.assertEqual(PRESET_KIND[name], 'format')
        def test_kind_lists_are_disjoint_for_builtins(self):
            output = set(presets.all_presets('output')); fmt = set(presets.all_presets('format'))
            self.assertIn('a7-booklet-a4', output); self.assertNotIn('a7-booklet-a4', fmt)
            self.assertIn('a4-3column', fmt); self.assertNotIn('a4-3column', output)
        def test_module_round_trip_keeps_pins_and_other_scopes(self):
            source = Job(); source.content.table_scale = 0.82
            source.content.table_banding = 'accent'; source.content.body_size_pt = 13
            source.css.extra_css = 'p { color: red }'; source.sheet.paper = 'A3'
            presets.save_preset('Tuned tables', source, 'format', module='tables'); archive = presets.export_presets(Path(self._tmp.name) / 'export.json')
            self.assertTrue(presets.delete_preset('Tuned tables')); self.assertEqual(presets.import_presets(archive), ['Tuned tables'])
            recipe = presets.get_preset('Tuned tables'); self.assertEqual(presets.style_module(recipe), 'tables')
            self.assertNotIn('Tuned tables', presets.all_presets('format')); self.assertEqual(set(presets.as_blob(recipe)), {'kind', 'module', 'content'})
            base = presets.default_job(); base.content.code_wrap = False
            applied, changes = presets.compose_module(base, recipe, locks={'content.table_banding'}); self.assertEqual(applied.content.table_scale, 0.82)
            self.assertEqual(applied.content.table_banding, base.content.table_banding); self.assertTrue(next((change for change in changes if change.key == 'content.table_banding')).pinned)
            self.assertEqual(applied.sheet, base.sheet); self.assertEqual(applied.css, base.css)
            self.assertEqual(applied.content.body_size_pt, base.content.body_size_pt); self.assertFalse(applied.content.code_wrap)
            with self.assertRaisesRegex(ValueError, 'style module'):
                presets.apply_to_job(base, recipe)
        def test_modules_apply_in_order_and_keep_sparse_values(self):
            base = presets.default_job(); base.content.table_banding = 'accent'
            base.content.code_wrap = False; applied = presets.selected(base, 'a7-booklet-a4', 'a4-3column', ('Compact tables', 'Ruled tables', 'Wrapped code'))
            self.assertEqual(applied.mode, 'booklet'); self.assertEqual(applied.content.columns, 3)
            self.assertEqual(applied.content.table_scale, 0.9); self.assertEqual(applied.content.table_banding, 'shade')
            self.assertEqual(applied.content.cell_pad_mm, 0.4); self.assertTrue(applied.content.code_wrap)
            with self.assertRaisesRegex(ValueError, 'another preset scope'):
                presets.save_preset('Ruled tables', base, 'format', module='code')
        def test_an_output_preset_leaves_the_look_alone(self):
            job = presets.default_job(); job.css.style_id = '13-zine-punk'
            job.content.leading = 1.42; merged = presets.apply_to_job(job, presets.get_preset('a7-booklet-a4'))
            self.assertEqual(merged.mode, 'booklet'); self.assertEqual(merged.sheet.pages_per_sheet, 16)
            self.assertEqual(merged.content.columns, 4, 'the look must survive'); self.assertEqual(merged.content.leading, 1.42)
            self.assertEqual(merged.css.style_id, '13-zine-punk')
        def test_a_format_preset_leaves_the_print_setup_alone(self):
            job = presets.apply_to_job(presets.default_job(), presets.get_preset('a7-booklet-a4')); merged = presets.apply_to_job(job, presets.get_preset('a4-3column'))
            self.assertEqual(merged.mode, 'booklet', 'the set-up must survive'); self.assertEqual(merged.sheet.pages_per_sheet, 16)
            self.assertEqual(merged.content.columns, 3); self.assertEqual(merged.content.body_size_pt, 6.0)
        def test_store_blob_carries_only_its_kind(self):
            job = presets.default_job(); presets.save_preset('look', job, kind='format')
            presets.save_preset('setup', job, kind='output'); blob = json.loads(Path(os.environ['MDPRINT_PRESETS']).read_text(encoding='utf-8'))
            look, setup = (blob['presets']['look'], blob['presets']['setup']); self.assertEqual(look['kind'], 'format')
            self.assertEqual(setup['kind'], 'output'); self.assertIn('content', look)
            self.assertNotIn('paper', look['sheet']); self.assertIn('running_head', look['sheet'])
            self.assertIn('sheet', setup); self.assertNotIn('content', setup, 'a set-up must not pin the columns')
            self.assertEqual(presets.kind_of(job=presets.get_preset('look')), 'format'); self.assertIn('look', presets.all_presets('format'))
            self.assertIn('setup', presets.all_presets('output'))
        def test_legacy_preset_requires_a_kind(self):
            legacy = {'mode': 'nup', 'sheet': {'paper': 'A5'}, 'content': {'columns': 5}}; self.assertEqual(presets.kind_of(legacy, 'old'), 'both')
            with self.assertRaises(ValueError):
                presets.apply_to_job(presets.default_job(), Job.from_dict(legacy))
            merged = presets.apply_to_job(presets.default_job(), Job.from_dict(legacy), 'output'); self.assertEqual(merged.content.columns, 4)
            merged = presets.apply_to_job(merged, Job.from_dict(legacy), 'format'); self.assertEqual(merged.mode, 'nup')
            self.assertEqual(merged.sheet.paper, 'A5'); self.assertEqual(merged.content.columns, 5)
            path = presets.store_path(); path.write_text(json.dumps({'presets': {'old': legacy}}), encoding='utf-8')
            presets.rename_preset('old', 'renamed'); stored = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(stored['presets']['renamed'], legacy)
            for kind in ('format', 'output'):
                projected = presets.all_presets(kind)['renamed']; self.assertEqual(presets.identity('renamed', projected), presets.legacy_identity('old'))
        def test_pocketmod_preset_is_gone(self):
            self.assertNotIn('pocketmod-a4', presets.all_presets())
            with self.assertRaises(KeyError):
                presets.get_preset('pocketmod-a4')
        def test_apply_loads_every_value(self):
            job = presets.default_job(); job.inputs = ['C:/tmp/a.md']
            job.output_dir = 'C:/tmp/out'; job.open_after = True
            target = Job.from_dict(presets.get_preset('a7-booklet-a4').to_dict()); target.content.columns = 2
            target.content.body_size_pt = 7.5; target.content.leading = 1.15
            target.content.variables = {'--mdp-page-tint': '#ffeecc'}; target.css.extra_css = 'h1 { color: red; }'
            target.css.style_id = '13-zine-punk'; target.sheet.page_numbers = 'off'
            target.renderer = 'edge'; merged = presets.apply_to_job(job, target, 'output')
            merged = presets.apply_to_job(merged, target, 'format'); self.assertEqual(merged.mode, 'booklet')
            self.assertEqual(merged.content.columns, 2); self.assertEqual(merged.content.body_size_pt, 7.5)
            self.assertEqual(merged.content.leading, 1.15); self.assertEqual(merged.content.variables['--mdp-page-tint'], '#ffeecc')
            self.assertEqual(merged.css.extra_css, 'h1 { color: red; }'); self.assertEqual(merged.css.style_id, '13-zine-punk')
            self.assertEqual(merged.sheet.page_numbers, 'off'); self.assertEqual(merged.renderer, job.renderer)
            self.assertEqual(merged.inputs, ['C:/tmp/a.md']); self.assertEqual(merged.output_dir, 'C:/tmp/out')
            self.assertTrue(merged.open_after)
        def test_capture_drops_session_fields(self):
            job = presets.default_job(); job.inputs = ['x.md']
            job.output_dir = 'out'; captured = presets.capture(job)
            self.assertEqual(captured.inputs, []); self.assertEqual(captured.output_dir, '')
            self.assertEqual(captured.mode, 'pages')
        def test_save_update_delete_roundtrip(self):
            job = presets.default_job(); job.content.columns = 3
            path = presets.save_preset('meine-3-spalten', job, 'format'); self.assertTrue(Path(path).is_file())
            self.assertIn('meine-3-spalten', presets.all_presets()); self.assertFalse(presets.is_builtin('meine-3-spalten'))
            job2 = presets.get_preset('meine-3-spalten'); self.assertEqual(job2.content.columns, 3)
            job2.content.columns = 1; job2.sheet.paper = 'A5'
            presets.save_preset('meine-3-spalten', job2); reloaded = presets.get_preset('meine-3-spalten')
            self.assertEqual(reloaded.content.columns, 1); self.assertEqual(reloaded.sheet.paper, 'A4')
            self.assertTrue(presets.delete_preset('meine-3-spalten')); self.assertNotIn('meine-3-spalten', presets.all_presets())
            self.assertFalse(presets.delete_preset('meine-3-spalten'))
        def test_user_preset_can_shadow_a_builtin(self):
            job = presets.default_job(); job.sheet.paper = 'A3'
            job.content.columns = 5; presets.save_preset('a4-1sheet', job, 'output')
            self.assertEqual(presets.get_preset('a4-1sheet').sheet.paper, 'A3'); self.assertEqual(presets.get_preset('a4-1sheet').content.columns, 0)
            presets.delete_preset('a4-1sheet'); self.assertEqual(presets.get_preset('a4-1sheet').content.columns, 0)
            self.assertEqual(presets.get_preset('a4-1sheet').sheet.paper, 'A4')
        def test_builtin_cannot_be_deleted(self):
            self.assertFalse(presets.delete_preset('zine-a4')); self.assertIn('zine-a4', presets.all_presets())
        def test_rename(self):
            job = presets.default_job(); presets.save_preset('alt', job, 'format')
            original = presets.identity('alt', presets.get_preset('alt')); presets.rename_preset('alt', 'neu')
            names = presets.all_presets(); self.assertIn('neu', names)
            self.assertNotIn('alt', names); self.assertEqual(presets.identity('neu', presets.all_presets('format')['neu']), original)
            presets.save_preset('alt', job, 'format'); self.assertNotEqual(presets.identity('alt', presets.get_preset('alt')), original)
            with self.assertRaises(KeyError):
                presets.rename_preset('gibtsnicht', 'egal')
        def test_empty_name_rejected(self):
            with self.assertRaises(ValueError):
                presets.save_preset('   ', presets.default_job())
        def test_export_import_roundtrip(self):
            job = presets.default_job(); job.content.columns = 4
            job.css.style_id = '05-journal-serif'; presets.save_preset('vier-spalten', job, 'format')
            target = Path(self._tmp.name) / 'share.json'; presets.export_presets(target)
            blob = json.loads(target.read_text(encoding='utf-8')); self.assertEqual(blob['version'], presets.STORE_VERSION)
            self.assertIn('vier-spalten', blob['presets']); self.assertNotIn('inputs', blob['presets']['vier-spalten'])
            self.assertNotIn('preset_ids', blob); presets.delete_preset('vier-spalten')
            touched = presets.import_presets(target); self.assertEqual(touched, ['vier-spalten'])
            back = presets.get_preset('vier-spalten'); self.assertEqual(back.content.columns, 4)
            self.assertEqual(back.css.style_id, '05-journal-serif')
        def test_import_keep_does_not_overwrite(self):
            job = presets.default_job(); job.content.columns = 2
            presets.save_preset('p', job, 'format'); original = presets.identity('p', presets.get_preset('p'))
            other = presets.default_job(); other.content.columns = 7
            share = Path(self._tmp.name) / 'other.json'; presets.export_presets(share, names=[])
            share.write_text(json.dumps({'version': 1, 'presets': {'p': presets.capture(other).to_dict()}}), encoding='utf-8'); self.assertEqual(presets.import_presets(share, overwrite=False), [])
            self.assertEqual(presets.get_preset('p').content.columns, 2); self.assertEqual(presets.import_presets(share, overwrite=True), ['p'])
            self.assertEqual(presets.get_preset('p').content.columns, 7); self.assertEqual(presets.kind_of(job=presets.get_preset('p')), 'format')
            self.assertEqual(presets.identity('p', presets.get_preset('p')), original)
        def test_corrupt_store_is_ignored(self):
            Path(os.environ['MDPRINT_PRESETS']).write_text('{ not json', encoding='utf-8'); self.assertEqual(presets.user_presets(), {})
            self.assertIn('a7-booklet-a4', presets.all_presets())
        def test_import_review_validates_the_whole_batch_against_the_current_store(self):
            source = Path(self._tmp.name) / 'import.json'; source.write_text(json.dumps({'presets': {'Existing': {'kind': 'format', 'content': {'columns': 5}}, 'Fresh': {'kind': 'format', 'module': 'tables', 'content': {'table_rules': 'all'}}, 'Malformed': 'invalid'}}), encoding='utf-8')
            job = presets.default_job(); presets.save_preset('Existing', job, 'output')
            review = presets.review_import(source); self.assertEqual([name for name, _ in review.rejected], ['Malformed'])
            self.assertIn('another preset scope', review.conflict('Existing'))
            with self.assertRaisesRegex(ValueError, 'another preset scope'):
                presets.apply_import(review, {'Existing': 'Existing', 'Fresh': 'Fresh'})
            with self.assertRaisesRegex(ValueError, 'More than one preset'):
                presets.apply_import(review, {'Existing': 'Fresh', 'Fresh': 'Fresh'})
            self.assertNotIn('Fresh', presets.all_presets()); presets.save_preset('Copy', job, 'format')
            with self.assertRaisesRegex(ValueError, 'changed'):
                presets.apply_import(review, {'Existing': 'Copy', 'Fresh': 'Fresh'})
            self.assertNotIn('Fresh', presets.all_presets()); self.assertEqual(presets.apply_import(review, {'Existing': 'New style', 'Fresh': 'Fresh'}), ['Fresh', 'New style'])
            self.assertEqual(presets.kind_of(job=presets.get_preset('Existing')), 'output'); self.assertEqual(presets.get_preset('New style').content.columns, 5)
            self.assertEqual(presets.style_module(presets.get_preset('Fresh')), 'tables')
        def test_describe_mentions_mode_and_kind(self):
            text = presets.describe('a4-1sheet', presets.get_preset('a4-1sheet')); self.assertIn('pages', text)
            self.assertIn('built-in', text); self.assertIn('print set-up', text)
            look = presets.describe('a4-2column', presets.get_preset('a4-2column')); self.assertIn('2 columns', look)
            self.assertIn('look', look)
    return [PresetStoreTest]
expose(globals(), _load_5())
def _load_6():
    from pathlib import Path
    class PresetsSplitTest(unittest.TestCase):
        def test_presets_package_and_text_helpers(self):
            from mdprint import presets
            from mdprint.presets import text
            self.assertEqual(presets.columns_text(0), 'style default'); self.assertEqual(presets.columns_text(1), '1 column')
            self.assertEqual(presets.columns_text(4), '4 columns'); self.assertEqual(presets.kind_text('format'), 'look')
            self.assertIsInstance(presets.heading(), dict); self.assertTrue(callable(presets.all_presets))
            self.assertTrue(callable(presets.default_job)); self.assertTrue(callable(presets.get_preset))
            self.assertIs(presets.columns_text, text.columns_text); self.assertTrue(text.__doc__)
        def test_presets_is_a_package_with_focused_text_module(self):
            root = Path(__file__).resolve().parent.parent / 'mdprint'; self.assertFalse((root / 'presets.py').exists())
            package = root / 'presets'; self.assertTrue((package / '__init__.py').is_file())
            self.assertTrue((package / 'text.py').is_file()); self.assertLess(len((package / 'text.py').read_text(encoding='utf-8').splitlines()), 100)
    return [PresetsSplitTest]
expose(globals(), _load_6())
def _load_7():
    import contextlib
    import io
    import json
    import os
    import tempfile
    from pathlib import Path

    from mdprint import presets
    from mdprint.cli import main
    def run_cli(*argv: str) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = main(list(argv))
        return (code, buffer.getvalue())
    class PresetDiffTest(unittest.TestCase):
        def setUp(self):
            self._tmp = tempfile.TemporaryDirectory(); self._old = os.environ.get('MDPRINT_PRESETS')
            os.environ['MDPRINT_PRESETS'] = str(Path(self._tmp.name) / 'presets.json')
        def tearDown(self):
            if self._old is None:
                os.environ.pop('MDPRINT_PRESETS', None)
            else:
                os.environ['MDPRINT_PRESETS'] = self._old
            self._tmp.cleanup()
        def test_two_builtins_show_both_values(self):
            code, out = run_cli('preset', 'diff', 'a7-booklet-a4', 'zine-a4'); self.assertEqual(code, 0)
            self.assertIn('sheet.pages_per_sheet', out); self.assertIn('16', out)
            self.assertIn('vs', out); self.assertIn('print set-up', out)
        def test_builtin_against_a_custom_preset(self):
            job = presets.default_job(); job.content.columns = 3
            job.content.body_size_pt = 8.0; presets.save_preset('mine', job, 'format')
            code, out = run_cli('preset', 'diff', 'a4-2column', 'mine'); self.assertEqual(code, 0)
            self.assertIn('content.columns', out); self.assertIn('own', out)
        def test_identical_presets_disagree_about_nothing(self):
            code, out = run_cli('preset', 'diff', 'a4-2column', 'a4-2column'); self.assertEqual(code, 0)
            self.assertIn('no setting differs', out)
        def test_unknown_preset_gets_a_near_miss_not_a_traceback(self):
            code, out = run_cli('preset', 'diff', 'a7-booklet', 'zine-a4'); self.assertEqual(code, 2)
            self.assertIn('no such preset: a7-booklet', out); self.assertIn('did you mean', out)
            self.assertIn('a7-booklet-a4', out)
        def test_json_shape(self):
            code, out = run_cli('preset', 'diff', 'a4-2column', 'a4-3column', '--json'); self.assertEqual(code, 0)
            blob = json.loads(out); self.assertEqual(blob['a'], 'a4-2column')
            self.assertEqual(blob['b'], 'a4-3column'); self.assertEqual(blob['kinds'], ['format', 'format'])
            keys = {d['key'] for d in blob['differences']}; self.assertIn('content.columns', keys)
            self.assertIn('content.body_size_pt', keys); columns = next((d for d in blob['differences'] if d['key'] == 'content.columns'))
            self.assertEqual((columns['a'], columns['b']), ('2', '3'))
        def test_driven_off_the_field_table(self):
            from mdprint import fields as F
            code, out = run_cli('preset', 'diff', 'a7-booklet-a4', 'zine-a4', '--json'); self.assertEqual(code, 0)
            for item in json.loads(out)['differences']:
                self.assertIn(item['key'], F.FIELDS_BY_KEY)
        def test_preset_without_a_subcommand_is_a_clear_error(self):
            code, out = run_cli('preset'); self.assertEqual(code, 2)
            self.assertIn('needs a subcommand', out)
    return [PresetDiffTest]
expose(globals(), _load_7())


def _load_8():
    from mdprint import module_presets, presets
    from mdprint.fields import FIELDS
    from mdprint.preset_scope import STYLE_MODULES, module_keys
    by_key = {field.key: field for field in FIELDS}
    class BuiltinModulePresetTest(unittest.TestCase):
        def test_catalogue_is_substantial_and_covers_every_scope(self):
            self.assertGreaterEqual(len(module_presets.BUILTIN_MODULES), 65)
            scopes = {scope for scope, _ in module_presets.BUILTIN_MODULES.values()}
            self.assertEqual(scopes, set(STYLE_MODULES))
            counts = {scope: sum(1 for s, _ in module_presets.BUILTIN_MODULES.values() if s == scope) for scope in STYLE_MODULES}
            self.assertTrue(all(count >= 12 for count in counts.values()), counts)
        def test_every_entry_is_inside_its_scope_and_has_valid_values(self):
            for name, (scope, settings) in module_presets.BUILTIN_MODULES.items():
                with self.subTest(preset=name):
                    self.assertIn(scope, STYLE_MODULES)
                    self.assertTrue(settings, 'a module preset must set something')
                    allowed = module_keys(scope)
                    for key, value in settings.items():
                        full = key if '.' in key else f'content.{key}'
                        self.assertIn(full, allowed, f'{key} is outside the {scope} scope')
                        field = by_key.get(full)
                        self.assertIsNotNone(field, f'no field row for {full}')
                        if field.kind == 'enum':
                            self.assertIn(value, field.choices, f'{full}={value!r}')
                        elif field.kind == 'bool':
                            self.assertIsInstance(value, bool)
                        elif field.kind == 'slider':
                            self.assertGreaterEqual(value, field.lo, full)
                            self.assertLessEqual(value, field.hi, full)
                        elif field.kind == 'color':
                            self.assertRegex(value, r'^[0-9a-fA-F]{6}$', full)
        def test_builtin_presets_decode_as_style_modules(self):
            builtins = presets.builtin_presets()
            for name, (scope, _settings) in module_presets.BUILTIN_MODULES.items():
                with self.subTest(preset=name):
                    self.assertIn(name, builtins)
                    self.assertEqual(presets.style_module(builtins[name]), scope)
                    self.assertTrue(presets.is_builtin(name))
        def test_names_are_unique_and_human_readable(self):
            names = list(module_presets.BUILTIN_MODULES)
            self.assertEqual(len(names), len(set(names)))
            for name in names:
                self.assertTrue(name.strip() and name == name.strip(), name)
                self.assertNotIn('/', name)
    return [BuiltinModulePresetTest]
expose(globals(), _load_8())
