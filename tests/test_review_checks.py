"""Portable review checks exercised against real, isolated Git repositories."""

import importlib.util
import json
import re
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/review_checks.py'
BUDGET = Path(__file__).resolve().parents[1] / 'skills/revisa/scripts/review_budget.py'
PR_URL = 'https://github.com/team/project/pull/42'


class ReviewChecksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.repo = self.root / 'repo'
        self.make_repo(self.repo)

    def git(self, *args, repo=None):
        result = subprocess.run(['git', '-C', str(repo or self.repo),
                                 '-c', 'protocol.file.allow=always',
                                 '-c', 'user.name=Fixture',
                                 '-c', 'user.email=fixture@example.invalid', *args],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def make_repo(self, path):
        path.mkdir()
        self.git('init', '-q', repo=path)
        (path / 'fixture.txt').write_text('fixture\n')
        self.git('add', '.', repo=path)
        self.git('commit', '-qm', 'fixture', repo=path)

    def cli(self, action, *args, report=None, ok=True):
        if report is not None:
            report_path = self.root / 'report.json'
            report_path.write_text(json.dumps(report))
            args = (*args, '--report', str(report_path))
        result = subprocess.run([sys.executable, str(SCRIPT), action, '--repo', str(self.repo), *args],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stdout + result.stderr)
        return result

    def snapshot(self):
        return json.loads(self.cli('snapshot').stdout)

    def report(self, depth='deep'):
        return {
            'schema_version': 1, 'language': 'es', 'depth': depth,
            'recommendation': 'approval_recommended', 'minimums': 'met',
            'requester': None, 'reason': 'Checks pertinentes completados.',
            'criteria': {key: {'status': 'met', 'evidence': 'Evidencia registrada.'}
                         for key in ('requirements', 'tests', 'security', 'compatibility')},
            'findings': [],
            'tests': [{'command': 'python3 -m unittest', 'cwd': '.',
                       'status': 'passed', 'evidence': '12 pruebas, código 0, fixture local.'}],
            'security': {'standards': ['NIST SSDF 1.1'],
                         'controls': ['PW.7: validación de rutas revisada.'], 'limitations': []},
            'impact': 'Acotado a la herramienta local.', 'scope': self.snapshot(),
            'trace': {'models': ['Astra 6.2, esfuerzo declarado'],
                      'route': 'local', 'cr': ['change-fixture: CR 1/3']},
        }

    def validate(self, report, ok=True):
        return json.loads(self.cli('validate', report=report, ok=ok).stdout)

    def test_cli_and_api_accept_current_complete_report(self):
        report = self.report()
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []})
        spec = importlib.util.spec_from_file_location('review_checks', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.snapshot(self.repo), report['scope'])
        self.assertTrue(module.validate_report(report, self.repo)['valid'])

    def test_approval_contradicts_failed_tests_and_open_material_findings(self):
        for field in ('tests', 'findings', 'criteria', 'minimums'):
            report = self.report()
            if field == 'tests':
                report['tests'][0]['status'] = 'failed'
            elif field == 'findings':
                report['findings'] = [{'id': 'F1', 'material': True, 'status': 'open',
                                       'evidence': 'Requisito incumplido.'}]
            elif field == 'criteria':
                report['criteria']['security']['status'] = 'not_verified'
            else:
                report['minimums'] = 'not_met'
            with self.subTest(field=field):
                self.assertIn('RECOMMENDATION_CONTRADICTION', self.validate(report, ok=False)['errors'])

    def test_documentary_change_can_justify_no_applicable_functional_tests(self):
        report = self.report()
        report['criteria']['tests'] = {'status': 'not_applicable',
                                      'evidence': 'Solo prosa; sin comandos ni cambios funcionales.'}
        report['tests'][0].update(status='no_tests', command='No applicable functional command',
                                  evidence='Inspección del diff y referencias; cambio solo documental.')
        self.assertTrue(self.validate(report)['valid'])
        report['criteria']['tests']['status'] = 'met'
        self.assertFalse(self.validate(report, ok=False)['valid'])
        report['criteria']['tests']['status'] = 'not_applicable'
        for status in ('partial', 'not_run'):
            report['tests'][0]['status'] = status
            self.assertFalse(self.validate(report, ok=False)['valid'])

    def test_git_metadata_symlink_is_not_followed(self):
        metadata = self.repo / '.git'
        actual = self.root / 'metadata'
        metadata.rename(actual)
        metadata.symlink_to(actual, target_is_directory=True)
        result = self.cli('snapshot', ok=False)
        self.assertIn('REPOSITORY_PATH_UNSAFE', json.loads(result.stdout)['errors'])

    def test_gitfile_cannot_redirect_through_a_symlink(self):
        metadata = self.repo / '.git'
        actual = self.root / 'metadata'
        metadata.rename(actual)
        redirect = self.root / 'redirect'
        redirect.symlink_to(actual, target_is_directory=True)
        metadata.write_text('gitdir: ../redirect\n')
        result = self.cli('snapshot', ok=False)
        self.assertIn('REPOSITORY_PATH_UNSAFE', json.loads(result.stdout)['errors'])

    def test_linked_worktree_metadata_outside_the_root_is_supported(self):
        worktree = self.root / 'worktree'
        self.git('worktree', 'add', '-q', '--detach', str(worktree))
        self.repo = worktree
        report = self.report()
        self.assertTrue(self.validate(report)['valid'])
        self.assertEqual(report['scope']['root'], str(worktree))

    def test_requires_security_and_minimum_evidence(self):
        for mutate in (lambda r: r.pop('security'),
                       lambda r: r['criteria']['security'].update(evidence='  '),
                       lambda r: r['security'].update(controls=[]),
                       lambda r: r['criteria'].pop('tests')):
            report = self.report()
            mutate(report)
            self.assertFalse(self.validate(report, ok=False)['valid'])

    def test_strict_schema_rejects_wrong_types_and_unknown_fields(self):
        for field, value in [('schema_version', True), ('language', 'fr'),
                             ('minimums', []), ('requester', {'name': 'X'}),
                             ('trace', []), ('findings', [{'material': 1, 'status': 'open'}]),
                             ('extra', 'ignored?')]:
            report = self.report()
            report[field] = value
            with self.subTest(field=field):
                self.assertFalse(self.validate(report, ok=False)['valid'])

    def test_content_index_head_and_untracked_each_invalidate_scope(self):
        for change in ('content', 'index', 'head', 'untracked'):
            report = self.report()
            if change == 'content':
                (self.repo / 'fixture.txt').write_text('changed\n')
            elif change == 'index':
                self.git('add', 'fixture.txt')
            elif change == 'head':
                self.git('commit', '-qm', 'changed')
            else:
                (self.repo / 'new.txt').write_text('untracked\n')
            with self.subTest(change=change):
                errors = self.validate(report, ok=False)['errors']
                self.assertIn('SCOPE_STALE', errors)

    def test_scope_stale_is_invalid_even_when_changes_required(self):
        report = self.report()
        report.update(recommendation='changes_required', minimums='not_met')
        report['criteria']['requirements']['status'] = 'not_met'
        (self.repo / 'fixture.txt').write_text('new state\n')
        self.assertIn('SCOPE_STALE', self.validate(report, ok=False)['errors'])

    def test_concurrent_untracked_creation_cannot_validate_old_evidence(self):
        report = self.report()
        spec = importlib.util.spec_from_file_location('review_checks_race', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original = module._git
        changed = False

        def race(root, args, *positional, **kwargs):
            nonlocal changed
            result = original(root, args, *positional, **kwargs)
            if '--others' in args and not changed:
                changed = True
                (self.repo / 'new.txt').write_text('created during capture\n')
            return result

        with patch.object(module, '_git', side_effect=race):
            result = module.validate_report(report, self.repo)
        self.assertFalse(result['valid'])
        self.assertIn('SNAPSHOT_CHANGED_DURING_READ', result['errors'])

    def test_concurrent_edit_after_file_read_cannot_validate_old_evidence(self):
        report = self.report()
        spec = importlib.util.spec_from_file_location('review_checks_race', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original = module._record_file

        def race(*args, **kwargs):
            result = original(*args, **kwargs)
            (self.repo / 'fixture.txt').write_text('edited after read\n')
            return result

        with patch.object(module, '_record_file', side_effect=race):
            result = module.validate_report(report, self.repo)
        self.assertFalse(result['valid'])
        self.assertIn('SNAPSHOT_CHANGED_DURING_READ', result['errors'])

    def test_final_check_covers_previously_captured_nested_submodules(self):
        nested = self.nested_submodules()
        report = self.report()
        spec = importlib.util.spec_from_file_location('review_checks_race', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original = module._capture_repository

        def race(root, relative, *args, **kwargs):
            result = original(root, relative, *args, **kwargs)
            if relative == '.':
                (nested / 'fixture.txt').write_text('late nested edit\n')
            return result

        with patch.object(module, '_capture_repository', side_effect=race):
            result = module.validate_report(report, self.repo)
        self.assertFalse(result['valid'])
        self.assertIn('SNAPSHOT_CHANGED_DURING_READ', result['errors'])

    def test_snapshot_is_content_stable_and_ignores_ignored_files_only(self):
        (self.repo / '.gitignore').write_text('ignored.txt\n')
        first = self.snapshot()
        os.utime(self.repo / 'fixture.txt', None)
        (self.repo / 'ignored.txt').write_text('secret fixture\n')
        self.assertEqual(self.snapshot(), first)
        self.assertIn('ignored_files', first['exclusions'])
        self.assertNotIn('secret fixture', json.dumps(first))
        (self.repo / '.peqa').mkdir()
        (self.repo / '.peqa' / 'ordinary.txt').write_text('must count\n')
        self.assertNotEqual(self.snapshot(), first)

    def nested_submodules(self):
        leaf = self.root / 'leaf'
        child = self.root / 'child'
        self.make_repo(leaf)
        self.make_repo(child)
        self.git('submodule', 'add', '-q', str(leaf), 'nested', repo=child)
        self.git('commit', '-qam', 'nested', repo=child)
        self.git('submodule', 'add', '-q', str(child), 'child')
        self.git('commit', '-qam', 'child')
        self.git('submodule', 'update', '--init', '--recursive')
        return self.repo / 'child' / 'nested'

    def test_nested_submodules_pin_current_sha_dirty_and_missing_state(self):
        nested = self.nested_submodules()
        report = self.report()
        self.assertTrue(report['scope']['coverage']['complete'])
        leaf = next(item for item in report['scope']['submodules'] if item['path'] == 'child/nested')
        self.assertEqual(leaf['pinned_head'], self.git('rev-parse', 'HEAD', repo=nested))
        (nested / 'fixture.txt').write_text('dirty nested\n')
        self.assertIn('SCOPE_STALE', self.validate(report, ok=False)['errors'])
        self.git('commit', '-qam', 'new nested', repo=nested)
        changed = self.snapshot()
        leaf = next(item for item in changed['submodules'] if item['path'] == 'child/nested')
        self.assertNotEqual(leaf['pinned_head'], leaf['current_head'])
        self.assertEqual(leaf['state'], 'changed')
        shutil.rmtree(nested)
        report['scope'] = self.snapshot()
        self.assertFalse(report['scope']['coverage']['complete'])
        self.assertIn('COVERAGE_INCOMPLETE', self.validate(report, ok=False)['errors'])
        report.update(recommendation='review_incomplete', minimums='not_verified')
        report['criteria']['compatibility']['status'] = 'not_verified'
        self.assertTrue(self.validate(report)['valid'])

    def test_uninitialized_nested_submodule_is_not_reported_as_complete(self):
        self.nested_submodules()
        self.git('submodule', 'deinit', '-f', '--', 'nested', repo=self.repo / 'child')
        state = self.snapshot()
        self.assertFalse(state['coverage']['complete'])
        leaf = next(item for item in state['submodules'] if item['path'] == 'child/nested')
        self.assertEqual(leaf['state'], 'missing')

    def test_document_paths_never_select_another_repository(self):
        report = self.report()
        outside = self.root / 'other'
        self.make_repo(outside)
        report['scope']['root'] = str(outside)
        self.assertIn('SCOPE_STALE', self.validate(report, ok=False)['errors'])
        for cwd in ('../other', str(outside), 'a/../../other', '.git'):
            report = self.report()
            report['tests'][0]['cwd'] = cwd
            self.assertFalse(self.validate(report, ok=False)['valid'])

    def test_symlink_outside_and_special_files_are_not_read(self):
        secret = self.root / 'secret.txt'
        secret.write_text('DO_NOT_OUTPUT_OR_HASH_THIS_SECRET\n')
        (self.repo / 'link').symlink_to(secret)
        (self.repo / 'dirlink').symlink_to(self.root, target_is_directory=True)
        os.mkfifo(self.repo / 'pipe')
        scope = self.snapshot()
        self.assertFalse(scope['coverage']['complete'])
        self.assertNotIn('DO_NOT_OUTPUT', json.dumps(scope))
        report = self.report()
        self.assertIn('COVERAGE_INCOMPLETE', self.validate(report, ok=False)['errors'])

    def test_tracked_parent_replaced_by_symlink_is_not_followed(self):
        directory = self.repo / 'data'
        directory.mkdir()
        (directory / 'item').write_text('tracked\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'data')
        shutil.rmtree(directory)
        directory.symlink_to(self.root, target_is_directory=True)
        (self.root / 'item').write_text('outside secret\n')
        scope = self.snapshot()
        self.assertFalse(scope['coverage']['complete'])
        self.assertNotIn('outside secret', json.dumps(scope))

    def test_publishable_render_keeps_validated_urls_and_relative_paths(self):
        report = self.report()
        report['trace']['pr_url'] = 'https://github.com/demo/app/pull/35'
        report['reason'] = 'Ver /app/data y src/app/file.py.'
        report['findings'] = [{'id': 'S1', 'material': False, 'status': 'open', 'evidence': 'x',
                               'path': 'src/app/file.py', 'line': 3}]
        published = self.cli('render', '--language', 'es', '--local-root', '/app', report=report).stdout
        self.assertIn('https://github.com/demo/app/pull/35', published)
        self.assertIn('`src/app/file.py:3`', published)
        self.assertIn('src/app/file\\.py', published, 'a relative path in free text is not the root')
        self.assertNotIn('/app/data', published)
        home = os.path.expanduser('~')
        report['reason'] = f'Ver {home}/proyecto/a.txt.'
        tilde = self.cli('render', '--language', 'es', '--local-root', '~/proyecto', report=report).stdout
        self.assertNotIn(home.replace('-', '\\-').replace('.', '\\.'), tilde)

    def test_publishable_render_redacts_the_root_in_file_uris_and_short_options(self):
        report = self.report()
        report['reason'] = 'Captura en file:///app/out/index.html; compila con cc -I/app/inc.'
        report['trace']['pr_url'] = 'https://github.com/demo/app/pull/35'
        published = self.cli('render', '--language', 'es', '--local-root', '/app', report=report).stdout
        self.assertNotIn('/app/out', published)
        self.assertNotIn('/app/inc', published)
        self.assertIn('https://github.com/demo/app/pull/35', published)

    def test_publishable_render_removes_the_root_before_escaping(self):
        report = self.report()
        root = str(self.repo)
        report['reason'] = f'Ver {root}/sub-dir/a.txt.'
        report['criteria']['standards'] = {'status': 'met', 'evidence': 'Aplicado.'}
        report['findings'] = [{'id': 'S1', 'material': False, 'status': 'open', 'evidence': 'x',
                               'standard': {'file': 'CODING_STANDARDS.md', 'section': f'Usa `{root}/` aquí'}}]
        plain = self.cli('render', '--language', 'es', report=report).stdout
        self.assertIn('sub\\-dir', plain, 'without --local-root the escaped root stays, as before')
        published = self.cli('render', '--language', 'es', '--local-root', root, report=report).stdout
        escaped = re.sub(r'([\\`*_{}\[\]()#+.!|>-])', r'\\\\\1', root)
        self.assertNotIn(root, published)
        self.assertNotIn(escaped, published)
        self.assertIn('§ ``Usa `{repo}/` aquí``', published, 'the fence is computed after the root is gone')

    def test_a_pr_url_that_is_not_a_url_is_free_text_and_redacted(self):
        # M2: only a pr_url that SAFE_PR_URL accepts is left as it is; a root with & is found before escaping.
        root = self.repo / 'A&B'  # never created: the root is only text to look for
        report = self.report()
        report['trace']['pr_url'] = f'{root}/local.md'
        published = self.cli('render', '--language', 'es', '--local-root', str(root), report=report).stdout
        scope = next(line for line in published.splitlines() if line.startswith('**Alcance:**'))
        self.assertIn('local\\.md', scope)
        self.assertNotIn('A&amp;B', published)

    def test_publishable_render_fails_closed_on_a_local_path_left_in_it(self):
        report = self.report()
        report['reason'] = 'Captura en /Users/ana/captura.png; copia en _/Volumes/Otro/x.md_.'
        failed = self.cli('render', '--language', 'es', '--local-root', str(self.repo), report=report, ok=False)
        self.assertEqual(failed.returncode, 2)
        self.assertEqual(failed.stdout, '', 'a body redirected to a file never holds the refused paths')
        self.assertEqual(json.loads(failed.stderr), {'valid': False, 'errors': ['LOCAL_PATH_UNREDACTED'],
                                                      'local_path_hits': ['/Users/ana/captura.png',
                                                                          '/Volumes/Otro/x.md']})
        for root in ('', '/'):
            empty = self.cli('render', '--language', 'es', '--local-root', root, report=report, ok=False)
            self.assertEqual((empty.stdout, json.loads(empty.stderr)['errors']), ('', ['LOCAL_ROOT_INVALID']))
        # Q8: a bad argument of the same publishable render also leaves stdout empty; validate keeps stdout.
        bad = self.cli('render', '--local-root', str(self.repo), '--language', 'fr', report=report, ok=False)
        self.assertEqual((bad.stdout, json.loads(bad.stderr)['errors']), ('', ['ARGUMENTS_INVALID']))
        plain = self.cli('validate', '--language', 'fr', report=report, ok=False)
        self.assertEqual(json.loads(plain.stdout)['errors'], ['ARGUMENTS_INVALID'])
        # R6 and CR5 R10: an abbreviated option or an unknown one before render still selects stderr;
        # a value that reads "render" does not.
        for args, channel in ((['render', '--repo', '.', '--local-r', '/app'], 'stderr'),
                              (['validate', '--repo', 'render', '--local-root', '/app'], 'stdout'),
                              (['--langauge', 'es', 'render', '--repo', '.', '--local-root', '/app'], 'stderr'),
                              (['render', '--repo', '.', '--local', '/app', '--verbose'], 'stderr')):
            result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True,
                                    timeout=20, cwd=self.repo)
            expected = ['ARGUMENTS_INVALID'] if args[0].startswith('--') or '--verbose' in args else ['REPORT_REQUIRED']
            self.assertEqual(json.loads(getattr(result, channel))['errors'], expected, args)
            self.assertEqual(getattr(result, 'stdout' if channel == 'stderr' else 'stderr'), '')
        allowed = self.cli('render', '--language', 'es', '--local-root', str(self.repo),
                           '--allow-path', '/Users/ana/captura.png', '--allow-path', '/Volumes/Otro/x.md',
                           report=report).stdout
        self.assertIn('/Users/ana/captura\\.png', allowed)
        self.assertIn('Captura', self.cli('render', '--language', 'es', report=report).stdout,
                      'the local copy, without --local-root, is not checked')

    def test_cited_heading_with_backtick_runs_renders_as_one_code_span(self):
        report = self.report()
        report['criteria']['standards'] = {'status': 'met', 'evidence': 'Aplicado.'}
        report['findings'] = [{'id': 'S1', 'material': False, 'status': 'open', 'evidence': 'x',
                               'standard': {'file': 'CODING_STANDARDS.md', 'section': 'Usa ``a`` y *b*'}}]
        rendered = self.cli('render', '--language', 'es', report=report).stdout
        self.assertIn('§ ```Usa ``a`` y *b*```', rendered)

    def test_one_unnecessary_comment_blocks_approval_without_local_standards(self):
        for depth in ('lite', 'deep'):
            with self.subTest(depth=depth):
                report = self.report(depth)
                report['criteria']['standards'] = {'status': 'not_applicable', 'evidence': 'Sin estándar local.'}
                report['findings'] = [{'id': 'C1', 'material': True, 'status': 'open', 'path': 'cola.ts', 'line': 5,
                                       'evidence': 'La prueba de reintentos ya protege el orden descrito.',
                                       'minimal_fix': 'Eliminar el comentario.'}]
                self.assertIn('MINIMUMS_CONTRADICTION', self.validate(report, ok=False)['errors'])
                report['criteria']['requirements'] = {'status': 'not_met', 'evidence': 'Comentario prescindible.'}
                report['minimums'], report['recommendation'] = 'not_met', 'changes_required'
                self.assertTrue(self.validate(report)['valid'])
                rendered = self.cli('render', '--language', 'es', report=report).stdout
                self.assertIn('cola.ts:5', rendered)
                self.assertIn('Cambios requeridos', rendered)
                self.assertIn('| Estándares del proyecto | No aplica', rendered)

    def test_standards_axis_is_optional_validated_and_rendered_next_to_requirements(self):
        report = self.report()
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []}, 'reports before 0.26.0 stay valid')
        rule = {'file': 'services/api/CODING_STANDARDS.md', 'section': 'Errores'}
        finding = {'id': 'S1', 'material': True, 'status': 'resolved', 'evidence': 'Error armado a mano.',
                   'path': 'a.txt', 'line': 1, 'standard': rule}
        report['findings'] = [finding]
        self.assertEqual(self.validate(report, ok=False)['errors'], ['STANDARDS_CRITERION_REQUIRED'])
        report['criteria']['standards'] = {'status': 'met', 'evidence': 'services/api/CODING_STANDARDS.md aplicado.'}
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []})
        spanish = self.cli('render', '--language', 'es', report=report).stdout
        rows = [line for line in spanish.splitlines() if line.startswith('| ') and '---' not in line][1:]
        self.assertTrue(rows[0].startswith('| Requisitos acordados'))
        self.assertTrue(rows[1].startswith('| Estándares del proyecto | Cumple'))
        self.assertIn('  - Regla: `services/api/CODING_STANDARDS.md` § `Errores`', spanish)
        self.assertIn('| Project standards | Met', self.cli('render', '--language', 'en', report=report).stdout)
        # An open mandatory rule violation fails the standards criterion and the minimums.
        finding['status'] = 'open'
        report['criteria']['standards']['status'] = 'not_met'
        report['minimums'], report['recommendation'] = 'not_met', 'changes_required'
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []})
        # The axis cannot say met, or not applicable, next to an open mandatory rule violation.
        for status in ('met', 'not_applicable', 'not_verified'):
            report['criteria']['standards']['status'] = status
            self.assertIn('STANDARDS_CONTRADICTION', self.validate(report, ok=False)['errors'])
        finding['material'] = False
        report['criteria']['standards']['status'] = 'met'
        report['minimums'], report['recommendation'] = 'met', 'approval_recommended'
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []}, 'a Recomendada: does not block')
        finding['material'] = True
        report['criteria']['standards']['status'] = 'not_met'
        report['minimums'], report['recommendation'] = 'not_met', 'changes_required'
        # The standards criterion alone counts: not_met with no open finding still blocks approval.
        finding['status'] = 'resolved'
        report['minimums'], report['recommendation'] = 'met', 'approval_recommended'
        self.assertIn('MINIMUMS_CONTRADICTION', self.validate(report, ok=False)['errors'])
        report['criteria']['standards'] = {'status': 'not_applicable',
                                           'evidence': 'No hay CODING_STANDARDS.md que rija las rutas cambiadas.'}
        report['findings'] = []
        report['minimums'], report['recommendation'] = 'met', 'approval_recommended'
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []})
        for bad in ({'file': '/abs.md', 'section': 'X'}, {'file': 'a.md', 'section': 'X\nY'},
                    {'file': 'a.md'}, 'a.md § X'):
            with self.subTest(standard=bad):
                report['findings'] = [{'id': 'S2', 'material': False, 'status': 'open', 'evidence': 'x',
                                       'standard': bad}]
                self.assertIn('FINDINGS_INVALID', self.validate(report, ok=False)['errors'])
        report['findings'] = []
        report['criteria']['style'] = {'status': 'met', 'evidence': 'x'}
        self.assertIn('CRITERIA_INVALID', self.validate(report, ok=False)['errors'])

    def test_render_es_en_has_attribution_and_explicit_limits(self):
        report = self.report()
        spanish = self.cli('render', '--language', 'es', report=report).stdout
        self.assertIn('Aprobación sugerida', spanish)
        self.assertIn('Persona solicitante no identificada', spanish)
        self.assertIn('ignorados', spanish)
        self.assertIn('no ejecuta', spanish)
        report['requester'] = '<script>alert(1)</script>'
        english = self.cli('render', '--language', 'en', report=report).stdout
        self.assertIn('Approval recommended', english)
        self.assertIn('AI-generated on behalf of', english)
        self.assertNotIn('<script>', english)
        report['tests'][0]['status'] = 'failed'
        invalid = self.cli('render', '--language', 'en', report=report, ok=False)
        self.assertNotIn('# Consolidated review', invalid.stdout)

    def test_render_preserves_unknown_file_coverage(self):
        (self.repo / 'unsafe-link').symlink_to(self.root / 'outside')
        report = json.loads(self.cli('template').stdout)
        rendered = self.cli('render', report=report).stdout
        self.assertIn('incompleta', rendered)
        self.assertIn('SYMLINK', rendered)

    def test_malformed_duplicate_and_oversized_json_fail_without_traceback(self):
        path = self.root / 'bad.json'
        for content in ('{', '{"schema_version":1,"schema_version":2}', 'x' * (1024 * 1024 + 1)):
            path.write_text(content)
            result = self.cli('validate', '--report', str(path), ok=False)
            self.assertFalse(json.loads(result.stdout)['valid'])
            self.assertNotIn('Traceback', result.stderr)

    def test_report_symlinks_and_fifo_cannot_supply_report_content(self):
        source = self.root / 'source.json'
        source.write_text(json.dumps(self.report()))
        link = self.root / 'link.json'
        link.symlink_to(source)
        parent = self.root / 'linked'
        parent.symlink_to(self.root, target_is_directory=True)
        pipe = self.root / 'report-pipe'
        os.mkfifo(pipe)
        for path in (link, parent / 'source.json', pipe):
            result = self.cli('validate', '--report', str(path), ok=False)
            self.assertFalse(json.loads(result.stdout)['valid'])

    def test_sparse_missing_content_and_standalone_repositories_are_unknown(self):
        self.git('update-index', '--skip-worktree', 'fixture.txt')
        (self.repo / 'fixture.txt').unlink()
        report = self.report()
        self.assertIn('COVERAGE_INCOMPLETE', self.validate(report, ok=False)['errors'])
        self.make_repo(self.repo / 'external')
        scope = self.snapshot()
        self.assertFalse(scope['coverage']['complete'])
        self.assertEqual(len(scope['repositories']), 1)

    def test_strict_types_are_enforced_inside_the_captured_scope(self):
        report = self.report()
        report['scope']['schema_version'] = True
        self.assertIn('SCOPE_STALE', self.validate(report, ok=False)['errors'])

    def test_environment_and_fsmonitor_cannot_redirect_or_execute(self):
        outside = self.root / 'other'
        self.make_repo(outside)
        monitor = self.root / 'monitor.sh'
        marker = self.root / 'should-not-exist'
        monitor.write_text('#!/bin/sh\ntouch "' + str(marker) + '"\n')
        monitor.chmod(0o755)
        self.git('config', 'core.fsmonitor', str(monitor))
        env = dict(os.environ, GIT_DIR=str(outside / '.git'), GIT_WORK_TREE=str(outside))
        result = subprocess.run([sys.executable, str(SCRIPT), 'snapshot', '--repo', str(self.repo)],
                                env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['root'], str(self.repo))
        self.assertFalse(marker.exists())

    def test_template_is_valid_incomplete_and_does_not_write_repository(self):
        before = self.snapshot()
        report = json.loads(self.cli('template', '--language', 'en').stdout)
        self.assertEqual(report['recommendation'], 'review_incomplete')
        self.assertEqual(report['depth'], 'deep')
        self.assertTrue(self.validate(report)['valid'])
        lite = json.loads(self.cli('template', '--language', 'es', '--depth', 'lite').stdout)
        self.assertEqual(lite['depth'], 'lite')
        self.assertTrue(self.validate(lite)['valid'])
        self.assertEqual(lite['criteria']['standards']['status'], 'not_verified')
        self.assertEqual(before, self.snapshot())

    def test_depth_validation_and_lite_vs_deep_standardized_rendering(self):
        for bad_depth in ('full', '', None, 1, True):
            report = self.report()
            report['depth'] = bad_depth
            with self.subTest(bad_depth=bad_depth):
                self.assertIn('DEPTH_INVALID', self.validate(report, ok=False)['errors'])

        lite = self.report(depth='lite')
        lite['criteria']['security'] = {
            'status': 'not_applicable',
            'evidence': 'Profundidad lite: sin auditoría completa OWASP/NIST SSDF ni defectos obvios.',
        }
        lite['security'] = {'standards': [], 'controls': [], 'limitations': []}
        self.assertTrue(self.validate(lite)['valid'])
        rendered_lite = self.cli('render', '--language', 'es', report=lite).stdout
        self.assertIn('**Profundidad:** `lite`', rendered_lite)
        self.assertIn('se omitió la auditoría completa OWASP Top 10 / NIST SSDF', rendered_lite)

        # Obvious security defect in lite mode still blocks approval
        lite_fail = self.report(depth='lite')
        lite_fail['criteria']['security'] = {'status': 'not_met', 'evidence': 'Consulta SQL sin parametrizar.'}
        self.assertIn('RECOMMENDATION_CONTRADICTION', self.validate(lite_fail, ok=False)['errors'])

        deep = self.report(depth='deep')
        deep['recommendation'] = 'changes_required'
        deep['minimums'] = 'not_met'
        deep['criteria']['security'] = {'status': 'not_met', 'evidence': 'Falta aislamiento de tenant.'}
        deep['findings'] = [{
            'id': 'F1', 'material': True, 'status': 'open', 'severity': 'high',
            'path': 'fixture.txt', 'line': 1, 'evidence': 'Consulta sin filtro de tenant.',
            'conditions': 'Usuario de otro tenant.', 'impact': 'Lectura cruzada.',
            'minimal_fix': 'Añadir cláusula WHERE tenant_id = ?.',
            'visible_flow': 'GET /api/items', 'adjudication': 'Aceptado por el padre.',
        }]
        deep['trace'].update({
            'pr_url': 'https://github.com/peqa-ai/sample/pull/9',
            'base': 'main', 'head': 'abc1234',
            'requested_model': 'Astra 6.2', 'effective_model': 'Astra 6.2',
            'requested_effort': 'high', 'effective_effort': 'high',
            'session_model': 'Opus 5.5', 'fallback': None,
        })
        self.assertTrue(self.validate(deep)['valid'])
        rendered_deep = self.cli('render', '--language', 'es', report=deep).stdout
        self.assertIn('**Profundidad:** `deep`', rendered_deep)
        self.assertIn('https://github.com/peqa-ai/sample/pull/9', rendered_deep)
        self.assertIn('`main..abc1234`', rendered_deep)
        self.assertIn('solicitado Astra 6\\.2 / high; efectivo Astra 6\\.2 / high', rendered_deep)
        self.assertIn('CR 1/3', rendered_deep)
        self.assertIn('`fixture.txt:1`', rendered_deep)
        self.assertIn('Adjudicación del padre:', rendered_deep)
        self.assertIn('## Evidencia de pruebas', rendered_deep)
        self.assertIn('## Alcance del impacto (blast radius)', rendered_deep)
        self.assertIn('## Evidencia de seguridad', rendered_deep)
        self.assertIn('NIST SSDF 1\\.1', rendered_deep)

    def test_optional_finding_and_trace_fields_enforce_strict_validation(self):
        bad_cases = [
            lambda r: r['findings'].append({'id': 'F1', 'material': True, 'status': 'open',
                                            'evidence': 'x', 'severity': 'urgent'}),
            lambda r: r['findings'].append({'id': 'F1', 'material': True, 'status': 'open',
                                            'evidence': 'x', 'path': '../escape.py'}),
            lambda r: r['findings'].append({'id': 'F1', 'material': True, 'status': 'open',
                                            'evidence': 'x', 'line': 0}),
            lambda r: r['findings'].append({'id': 'F1', 'material': True, 'status': 'open',
                                            'evidence': 'x', 'unknown_key': 'nope'}),
            lambda r: r['trace'].update({'unknown_trace_key': 'nope'}),
            lambda r: r['trace'].update({'requested_model': 123}),
        ]
        for idx, mutate in enumerate(bad_cases):
            report = self.report()
            mutate(report)
            with self.subTest(case=idx):
                self.assertFalse(self.validate(report, ok=False)['valid'])

    def test_report_written_before_depth_existed_still_validates_and_reads_as_deep(self):
        legacy = self.report()
        del legacy['depth']
        self.assertEqual(self.validate(legacy), {'valid': True, 'errors': []})
        rendered = self.cli('render', '--language', 'es', report=legacy).stdout
        self.assertIn('**Profundidad:** `deep`', rendered)
        self.assertIn('- Profundidad: `deep`', rendered)
        self.assertIn('NIST SSDF 1\\.1', rendered)
        # Legacy findings and trace carried only the required keys.
        legacy['recommendation'], legacy['minimums'] = 'changes_required', 'not_met'
        legacy['findings'] = [{'id': 'F1', 'material': True, 'status': 'open', 'evidence': 'Requisito incumplido.'}]
        self.assertTrue(self.validate(legacy)['valid'])
        self.assertIn('- F1: open [material]. Requisito incumplido\\.',
                      self.cli('render', '--language', 'es', report=legacy).stdout)
        # Leniency covers the missing key only, not unknown root keys.
        legacy['depht'] = 'lite'
        self.assertEqual(self.validate(legacy, ok=False)['errors'], ['REPORT_SCHEMA_INVALID'])

    def test_lite_security_note_never_contradicts_the_security_criterion(self):
        clean_note = 'al no observarse defectos de seguridad obvios'
        empty = {'standards': [], 'controls': [], 'limitations': []}

        defect = self.report(depth='lite')
        defect['recommendation'], defect['minimums'] = 'changes_required', 'not_met'
        defect['criteria']['security'] = {'status': 'not_met', 'evidence': 'Consulta SQL sin parametrizar.'}
        defect['security'] = empty
        rendered = self.cli('render', '--language', 'es', report=defect).stdout
        self.assertNotIn(clean_note, rendered)
        self.assertIn('Se observó un defecto de seguridad en el cambio', rendered)
        self.assertIn('A security defect was observed', self.cli('render', '--language', 'en', report=defect).stdout)

        pending = self.report(depth='lite')
        pending['recommendation'], pending['minimums'] = 'review_incomplete', 'not_verified'
        pending['criteria']['security'] = {'status': 'not_verified', 'evidence': 'Sin acceso a la configuración.'}
        pending['security'] = empty
        rendered = self.cli('render', '--language', 'es', report=pending).stdout
        self.assertNotIn(clean_note, rendered)
        self.assertIn('la seguridad aplicable quedó sin verificar', rendered)

        declared = self.report(depth='lite')
        declared['criteria']['security'] = {'status': 'not_applicable', 'evidence': 'Profundidad lite.'}
        declared['security'] = {'standards': [], 'controls': [], 'limitations': ['Sin auditoría de dependencias.']}
        rendered = self.cli('render', '--language', 'es', report=declared).stdout
        self.assertNotIn(clean_note, rendered)
        self.assertIn('Sin auditoría de dependencias', rendered)

    def test_finding_location_and_exploitable_flag_are_validated(self):
        base = {'id': 'F1', 'material': True, 'status': 'open', 'evidence': 'x'}
        report = self.report()
        report['recommendation'], report['minimums'] = 'changes_required', 'not_met'
        report['findings'] = [{**base, 'path': 'fixture.txt', 'line': 1, 'security_exploitable': True}]
        self.assertTrue(self.validate(report)['valid'])
        self.assertNotIn('security_exploitable', self.cli('render', report=report).stdout)
        for extra in ({'line': 3}, {'path': 'fixture.txt', 'line': True}, {'path': 'fixture.txt', 'line': '3'},
                      {'security_exploitable': 'yes'}, {'security_exploitable': 1}, {'path': '/abs/x.py'},
                      {'path': '.git/config'}, {'adjudication': ''}, {'conditions': None}):
            report['findings'] = [{**base, **extra}]
            with self.subTest(extra=extra):
                self.assertIn('FINDINGS_INVALID', self.validate(report, ok=False)['errors'])

    def test_header_escapes_trace_fields_and_ignores_unsafe_pr_urls(self):
        report = self.report()
        report['trace'].update({
            'pr_url': 'https://example.com/o/r/pull/9?x=<script>',
            'base': 'ma`in', 'head': 'feature\nbranch',
            'requested_model': 'Astra | 6.2', 'requested_effort': '<b>high</b>',
            'session_model': '**Opus**', 'fallback': 'Subagente [del] motor actual',
        })
        rendered = self.cli('render', '--language', 'es', report=report).stdout
        self.assertNotIn('<script>', rendered)
        self.assertNotIn('<b>', rendered)
        self.assertIn('``ma`in..feature branch``', rendered)
        self.assertIn('Astra \\| 6\\.2 / &lt;b&gt;high&lt;/b&gt;; efectivo desconocido', rendered)
        self.assertIn('- Modelo de sesión: \\*\\*Opus\\*\\*', rendered)
        self.assertIn('- Fallback: Subagente \\[del\\] motor actual', rendered)
        header = [line for line in rendered.splitlines() if line.startswith('**Alcance:**')]
        self.assertEqual(len(header), 1)
        self.assertIn('https://example\\.com/o/r/pull/9?x=&lt;script&gt;', header[0])

        local = self.report()
        rendered = self.cli('render', '--language', 'en', report=local).stdout
        self.assertIn('**Model and effort:** Astra 6\\.2, esfuerzo declarado', rendered)
        self.assertIn('**Budget:** change\\-fixture: CR 1/3', rendered)
        self.assertIn('(HEAD `' + local['scope']['repositories'][0]['head'] + '`)', rendered)

    def budget(self, action, identity, *args, ok=True):
        flag = '--pr-url' if identity.startswith('https://') else '--id'
        result = subprocess.run([sys.executable, str(BUDGET), action, '--repo', str(self.repo), flag, identity, *args],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stdout)
        return json.loads(result.stdout)

    def extra_pass_report(self):
        """A PR whose ledger holds CR 4/3+ with its reason and requester."""
        self.budget('init', PR_URL, '--prior-used', '3')
        self.budget('reserve', PR_URL, '--head', 'a' * 40, '--reason', 'Verificar R2 tras CR 3/3',
                    '--requested-by', 'Persona Fixture')
        report = self.report()
        report['trace']['pr_url'] = PR_URL
        report['reason'] = 'La pasada extra CR 4/3+ verificó los arreglos de CR 3/3; supera la guía de tres.'
        return report

    def test_extra_pass_beyond_the_guide_can_back_a_suggested_approval(self):
        report = self.extra_pass_report()
        report['trace']['cr'] = [PR_URL + ': CR 4/3+ (deep)']
        self.assertEqual(self.validate(report), {'valid': True, 'errors': []})
        rendered = self.cli('render', '--language', 'es', report=report).stdout
        self.assertIn('# Review consolidado: Aprobación sugerida', rendered)
        budget_line = next(line for line in rendered.splitlines() if line.startswith('**Presupuesto:**'))
        self.assertIn('CR 4/3\\+ supera la guía de 3; motivo: Verificar R2 tras CR 3/3; solicitada por: Persona Fixture',
                      budget_line)
        english = self.cli('render', '--language', 'en', report=report).stdout
        self.assertIn('extra pass per the ledger: CR 4/3\\+ exceeds the guide of 3; reason: Verificar R2', english)

    def test_consolidated_budget_must_match_the_ledger(self):
        report = self.extra_pass_report()
        for cr in ([], [PR_URL + ': CR 3/3'], [PR_URL + ': CR 4/3'], ['CR 4/3+ sin URL', 'CR 3/3+'],
                   [PR_URL + ': CR 5/3+'], ['https://github.com/other/repo/pull/1: CR 4/3+']):
            report['trace']['cr'] = cr
            with self.subTest(cr=cr):
                self.assertIn('CR_LEDGER_MISMATCH', self.validate(report, ok=False)['errors'])
                self.cli('render', '--language', 'es', report=report, ok=False)
        report['trace']['cr'] = ['CR 4/3+']
        self.assertTrue(self.validate(report)['valid'])
        report['trace']['cr'] = ['https://GITHUB.com/Team/Project/pull/42/: CR 4/3+', 'https://github.com/other/repo/pull/1: CR 1/3']
        self.assertTrue(self.validate(report)['valid'])

    def test_local_change_ledger_is_contrasted_through_budget_id(self):
        self.budget('init', 'change-local', '--prior-used', '0')
        self.budget('reserve', 'change-local', '--head', 'a' * 40)
        report = self.report()
        report['trace'].update(budget_id='change-local', cr=['change-local: CR 1/3'])
        self.assertTrue(self.validate(report)['valid'])
        report['trace']['cr'] = ['change-local: CR 2/3']
        self.assertIn('CR_LEDGER_MISMATCH', self.validate(report, ok=False)['errors'])
        report['trace'].update(budget_id='not-a-change', cr=['CR 1/3'])
        self.assertIn('TRACE_INVALID', self.validate(report, ok=False)['errors'])
        report['trace'].update(budget_id='change-unrecorded', cr=[])
        self.assertTrue(self.validate(report)['valid'])

    def test_budget_without_a_ledger_says_it_was_not_checked(self):
        report = self.report()
        for language, note in (('es', '(no contrastado con el registro)'), ('en', '(not checked against the ledger)')):
            budget_line = next(line for line in self.cli('render', '--language', language, report=report).stdout.splitlines()
                               if line.startswith('**Presupuesto:**' if language == 'es' else '**Budget:**'))
            self.assertTrue(budget_line.endswith(note), budget_line)
        report = self.extra_pass_report()
        report['trace']['cr'] = [PR_URL + ': CR 4/3+']
        rendered = self.cli('render', '--language', 'es', report=report).stdout
        self.assertNotIn('no contrastado', rendered)

    def test_non_canonical_pr_url_is_rejected_or_falls_back_to_budget_id(self):
        report = self.extra_pass_report()
        report['trace']['cr'] = [PR_URL + ': CR 3/3']
        for url in ('http://github.com/team/project/pull/42', PR_URL + '/files'):
            report['trace']['pr_url'] = url
            with self.subTest(url=url):
                self.assertIn('PR_URL_NOT_CANONICAL', self.validate(report, ok=False)['errors'])
        report['trace']['pr_url'] = 'HTTPS://GITHUB.COM/team/project/pull/42'
        self.assertIn('CR_LEDGER_MISMATCH', self.validate(report, ok=False)['errors'])
        report['trace']['cr'] = [PR_URL + ': CR 4/3+']
        self.assertTrue(self.validate(report)['valid'])
        self.budget('init', 'change-local', '--prior-used', '0')
        self.budget('reserve', 'change-local', '--head', 'a' * 40)
        report['trace'].update(pr_url='https://example.com/merge-requests/3', budget_id='change-local', cr=['CR 3/3'])
        self.assertIn('CR_LEDGER_MISMATCH', self.validate(report, ok=False)['errors'])
        report['trace']['cr'] = ['CR 1/3']
        self.assertTrue(self.validate(report)['valid'])

    def test_each_identity_declares_its_own_label(self):
        pr4 = 'https://github.com/team/project/pull/4'
        self.budget('init', pr4, '--prior-used', '3')
        self.budget('reserve', pr4, '--head', 'a' * 40, '--reason', 'Verificar', '--requested-by', 'Fixture')
        report = self.report()
        report['trace'].update(pr_url=pr4, cr=[pr4 + ': CR 4/3+', PR_URL + ': CR 5/3+'])
        self.assertTrue(self.validate(report)['valid'])
        report['trace']['cr'] = [PR_URL + ': CR 4/3+, ' + pr4 + ': CR 4/3+']
        self.assertTrue(self.validate(report)['valid'])
        for cr in ([pr4 + ': CR 3/3 (propuesta CR 4/3+)'], ['CR 3/3 (propuesta CR 4/3+)'],
                   [pr4 + ': CR 4/2+'], [PR_URL + ': CR 4/3+']):
            report['trace']['cr'] = cr
            with self.subTest(cr=cr):
                self.assertIn('CR_LEDGER_MISMATCH', self.validate(report, ok=False)['errors'])

    def test_attached_change_alias_names_the_same_pr(self):
        self.budget('init', 'change-feat', '--prior-used', '0')
        self.budget('reserve', 'change-feat', '--head', 'a' * 40)
        self.budget('init', PR_URL, '--prior-used', '3')
        self.budget('attach', PR_URL, '--from-id', 'change-feat')
        report = self.report()
        report['trace'].update(pr_url=PR_URL, cr=['change-feat: CR 4/3+'])
        self.assertTrue(self.validate(report)['valid'])
        rendered = self.cli('render', '--language', 'es', report=report).stdout
        self.assertIn('sin motivo registrado; solicitada por: sin solicitante registrado; unida desde change\\-feat', rendered)
        report['trace']['cr'] = ['change-other: CR 4/3+']
        self.assertIn('CR_LEDGER_MISMATCH', self.validate(report, ok=False)['errors'])

    def test_ledger_reason_is_redacted_before_publication(self):
        self.budget('init', PR_URL, '--prior-used', '3')
        self.budget('reserve', PR_URL, '--head', 'a' * 40, '--reason', f'Verificar {self.repo}/src/a&b.py',
                    '--requested-by', f'Fixture en {self.repo}')
        report = self.report()
        report['trace'].update(pr_url=PR_URL, cr=[PR_URL + ': CR 4/3+'])
        published = self.cli('render', '--language', 'es', '--local-root', str(self.repo), report=report).stdout
        self.assertNotIn(str(self.repo), published)
        budget_line = next(line for line in published.splitlines() if line.startswith('**Presupuesto:**'))
        self.assertIn('motivo: Verificar src/a&amp;b\\.py; solicitada por: Fixture en \\{repo\\}', budget_line)
        local = self.cli('render', '--language', 'es', report=report).stdout
        self.assertIn('Verificar', local)

    def test_unreadable_ledger_is_an_error_not_a_skipped_check(self):
        report = self.extra_pass_report()
        report['trace']['cr'] = [PR_URL + ': CR 4/3+']
        (self.repo / '.git/peqa/reviews/budget.json').write_text('{"schema": 2}')
        self.assertIn('BUDGET_LEDGER_UNREADABLE', self.validate(report, ok=False)['errors'])

if __name__ == '__main__':
    unittest.main()
