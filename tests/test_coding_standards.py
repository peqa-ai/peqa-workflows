"""coding_standards resolve exercised against real temporary Git repositories."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/coding_standards.py'
GIT_ENV = {**{k: v for k, v in os.environ.items() if not k.startswith('GIT_')},
           'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}
CHILD_RULES = '# API\n\n## Errores\n- Los errores usan ProblemDetail.\n\n## Errores\n- Duplicado a propósito.\n'
PARENT_RULES = '''# Plataforma

## Reglas comunes
- Ningún servicio lee la base de otro.

## Enrutamiento
| Ruta | Estándar | Stack | Cuándo aplica |
| --- | --- | --- | --- |
| `services/api/` | `services/api/CODING_STANDARDS.md` | FastAPI | Cambios en la API |

```markdown
| `fenced/` | `fenced/CODING_STANDARDS.md` | ejemplo | no es una fila real |
```
'''


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def git(self, repo, *args):
        result = subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Fixture',
                                 '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false',
                                 '-c', 'protocol.file.allow=always', *args],
                                capture_output=True, text=True, timeout=30, env=GIT_ENV)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def repo(self, name, files):
        path = self.root / name
        path.mkdir(parents=True)
        self.git(path, 'init', '-q')
        self.write(path, files or {'README.md': 'x\n'})
        self.git(path, 'add', '-A')
        self.git(path, 'commit', '-qm', 'init')
        return path

    def write(self, base, files):
        for relative, content in files.items():
            target = base / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding='utf-8')

    def platform(self, parent_files=None):
        """A parent with an API child that has standards and a web child that has none."""
        api = self.repo('api', {'CODING_STANDARDS.md': CHILD_RULES, 'AGENTS.md': 'Lee CODING_STANDARDS.md.\n',
                                'src/app.py': 'x = 1\n'})
        web = self.repo('web', {'src/app.ts': 'export {}\n'})
        parent = self.repo('parent', parent_files or {'CODING_STANDARDS.md': PARENT_RULES})
        self.git(parent, 'submodule', 'add', '-q', str(api), 'services/api')
        self.git(parent, 'submodule', 'add', '-q', str(web), 'apps/web')
        self.git(parent, 'commit', '-qm', 'children')
        return parent

    def run_helper(self, repo, *args, stdin=None):
        result = subprocess.run([sys.executable, '-I', str(SCRIPT), 'resolve', '--repo', str(repo), *args],
                                capture_output=True, text=True, input=stdin, timeout=60, env=GIT_ENV)
        return result.returncode, json.loads(result.stdout)

    def resolve(self, repo, *paths):
        args = [item for path in paths for item in ('--path', path)]
        code, output = self.run_helper(repo, *args)
        self.assertEqual(code, 0, output)
        return output

    @staticmethod
    def codes(output):
        return {item['code'] for item in output['problems']}

    @staticmethod
    def by_path(output):
        return {item['path']: item for item in output['paths']}


class ResolveTests(Fixture):
    def test_repository_without_standards_says_so(self):
        repo = self.repo('solo', {'src/app.py': 'x = 1\n'})
        output = self.resolve(repo, 'src/app.py')
        self.assertFalse(output['found'])
        self.assertEqual(output['state'], 'none')
        self.assertEqual(output['files'], [])
        self.assertEqual(output['paths'], [{'path': 'src/app.py', 'repository': '.', 'standards': [],
                                            'unknown': 'NO_STANDARDS'}])

    def test_single_repository_lists_citable_sections(self):
        repo = self.repo('solo', {'CODING_STANDARDS.md': CHILD_RULES, 'CLAUDE.md': '@CODING_STANDARDS.md\n'})
        output = self.resolve(repo, 'src/app.py')
        self.assertTrue(output['found'])
        self.assertEqual(self.by_path(output)['src/app.py']['standards'], ['CODING_STANDARDS.md'])
        self.assertEqual([section['anchor'] for section in output['files'][0]['sections']],
                         ['api', 'errores', 'errores-1'])
        self.assertEqual(output['problems'], [])

    def test_monorepo_folder_adds_its_own_file_after_the_root(self):
        repo = self.repo('mono', {'CODING_STANDARDS.md': '# Común\n', 'AGENTS.md': 'CODING_STANDARDS.md\n',
                                  'packages/ui/CODING_STANDARDS.md': '# UI\n', 'packages/ui/src/a.ts': '\n'})
        output = self.resolve(repo, 'packages/ui/src/a.ts', 'packages/other/b.ts')
        paths = self.by_path(output)
        self.assertEqual(paths['packages/ui/src/a.ts']['standards'],
                         ['CODING_STANDARDS.md', 'packages/ui/CODING_STANDARDS.md'])
        self.assertEqual(paths['packages/other/b.ts']['standards'], ['CODING_STANDARDS.md'])

    def test_parent_and_child_standards_both_govern_a_child_path(self):
        parent = self.platform()
        output = self.resolve(parent, 'services/api/src/app.py', 'services/api', 'apps/web/src/app.ts')
        paths = self.by_path(output)
        both = ['CODING_STANDARDS.md', 'services/api/CODING_STANDARDS.md']
        self.assertEqual(paths['services/api/src/app.py']['standards'], both)
        self.assertEqual(paths['services/api']['standards'], both, 'a moved gitlink gets the child file too')
        self.assertEqual(paths['apps/web/src/app.ts']['standards'], ['CODING_STANDARDS.md'])
        self.assertEqual(paths['apps/web/src/app.ts']['note'], 'REPOSITORY_WITHOUT_STANDARDS')
        routing = next(item for item in output['files'] if item['file'] == 'CODING_STANDARDS.md')['routing']
        self.assertEqual(routing, [{'path': 'services/api', 'standard': 'services/api/CODING_STANDARDS.md',
                                    'when': 'Cambios en la API'}], 'fenced rows are not routes')
        self.assertEqual(self.codes(output), {'AGENTS_POINTER_MISSING', 'REPOSITORY_WITHOUT_STANDARDS',
                                              'SUBMODULE_NOT_ROUTED'})
        self.assertIn({'code': 'SUBMODULE_NOT_ROUTED', 'file': 'CODING_STANDARDS.md', 'submodule': 'apps/web'},
                      output['problems'])
        self.assertIn({'code': 'AGENTS_POINTER_MISSING', 'repository': '.'}, output['problems'])

    def test_complete_parent_has_no_problems(self):
        rules = PARENT_RULES.replace('| Cambios en la API |\n',
                                     '| Cambios en la API |\n| `apps/web/` | `docs/web.md` | TanStack | Web |\n')
        parent = self.platform({'CODING_STANDARDS.md': rules, 'docs/web.md': '# Web\n## Rutas\n',
                                'AGENTS.md': 'Lee CODING_STANDARDS.md y el del hijo.\n'})
        output = self.resolve(parent, 'apps/web/src/app.ts')
        self.assertEqual(self.by_path(output)['apps/web/src/app.ts']['standards'],
                         ['CODING_STANDARDS.md', 'docs/web.md'], 'a routed file outside the child applies')
        self.assertEqual(self.codes(output), {'REPOSITORY_WITHOUT_STANDARDS'})

    def test_child_opened_alone_warns_that_parent_rules_also_govern(self):
        parent = self.platform()
        output = self.resolve(parent / 'services/api', 'src/app.py')
        self.assertEqual(self.by_path(output)['src/app.py']['standards'], ['CODING_STANDARDS.md'])
        self.assertIn({'code': 'PARENT_STANDARDS_NOT_READ'}, output['problems'])
        (parent / 'CODING_STANDARDS.md').unlink()
        self.assertNotIn('PARENT_STANDARDS_NOT_READ', self.codes(self.resolve(parent / 'services/api')))

    def test_absent_child_is_unknown_not_empty(self):
        parent = self.platform()
        self.git(parent, 'submodule', 'deinit', '-q', '-f', 'services/api')
        output = self.resolve(parent, 'services/api/src/app.py')
        entry = self.by_path(output)['services/api/src/app.py']
        self.assertEqual(entry['unknown'], 'SUBMODULE_NOT_INITIALIZED')
        self.assertEqual(entry['submodule'], 'services/api')
        self.assertEqual(entry['standards'], ['CODING_STANDARDS.md'])
        self.assertIn('ROUTE_TARGET_UNVERIFIED', self.codes(output))
        self.assertIn({'code': 'SUBMODULE_NOT_INITIALIZED', 'submodule': 'services/api'}, output['problems'])

    def test_broken_routes_and_missing_table_are_reported(self):
        parent = self.platform({'CODING_STANDARDS.md': '# P\n| `apps/web/` | `apps/web/NOPE.md` | x | y |\n'
                                                       '| `../fuera/` | `../fuera.md` | x | y |\n'})
        output = self.resolve(parent)
        self.assertNotIn('paths', output)
        self.assertTrue({'ROUTE_TARGET_MISSING', 'ROUTE_INVALID', 'SUBMODULE_NOT_ROUTED'} <= self.codes(output))

    def test_parent_without_routing_table_is_reported(self):
        child = self.repo('api', {'src/app.py': 'x = 1\n'})
        parent = self.repo('parent', {'CODING_STANDARDS.md': '# Solo reglas\n', 'AGENTS.md': 'CODING_STANDARDS.md'})
        self.git(parent, 'submodule', 'add', '-q', str(child), 'api')
        self.assertIn('ROUTING_TABLE_MISSING', self.codes(self.resolve(parent)))

    def test_symlinked_standards_file_is_not_followed(self):
        repo = self.repo('solo', {'outside.md': '# Fuera\n'})
        os.symlink(repo / 'outside.md', repo / 'CODING_STANDARDS.md')
        output = self.resolve(repo, 'a.py')
        self.assertFalse(output['found'])
        self.assertIn({'code': 'STANDARDS_FILE_UNSAFE', 'file': 'CODING_STANDARDS.md'}, output['problems'])

    def test_paths_from_stdin_subfolder_repo_and_invalid_paths(self):
        repo = self.repo('solo', {'CODING_STANDARDS.md': '# R\n', 'AGENTS.md': 'CODING_STANDARDS.md',
                                  'src/a.py': '\n'})
        code, output = self.run_helper(repo / 'src', '--paths-from', '-', stdin='src/a.py\n\n../x\n/abs\n')
        self.assertEqual(code, 0)
        self.assertEqual([item['path'] for item in output['paths']], ['src/a.py'])
        self.assertEqual(output['problems'], [{'code': 'PATH_INVALID'}])

    def test_symlinked_intermediate_directory_is_not_followed(self):
        outside = self.root / 'outside'
        (outside / 'pkg').mkdir(parents=True)
        (outside / 'pkg' / 'CODING_STANDARDS.md').write_text('# Ajeno\n## Secreto\n', encoding='utf-8')
        repo = self.repo('solo', {'CODING_STANDARDS.md': '# R\n', 'AGENTS.md': 'CODING_STANDARDS.md'})
        os.symlink(outside, repo / 'linked')
        output = self.resolve(repo, 'linked/pkg/a.py')
        entry = self.by_path(output)['linked/pkg/a.py']
        self.assertEqual(entry['standards'], ['CODING_STANDARDS.md'])
        self.assertEqual(entry['unknown'], 'STANDARDS_FILE_UNSAFE')
        self.assertEqual(output['state'], 'unknown')
        self.assertNotIn('Secreto', json.dumps(output))

    def test_symlinked_submodule_path_is_never_mapped(self):
        outside = self.repo('outside', {'CODING_STANDARDS.md': '# Ajeno\n'})
        parent = self.repo('parent', {'.gitmodules': '[submodule "x"]\n\tpath = x\n\turl = ../outside\n'})
        os.symlink(outside, parent / 'x')
        output = self.resolve(parent, 'x/a.py')
        self.assertIn({'code': 'SUBMODULE_UNSAFE', 'submodule': 'x'}, output['problems'])
        self.assertEqual(output['files'], [])
        self.assertEqual(output['state'], 'unknown')

    def test_state_is_unknown_not_none_when_the_only_child_is_absent(self):
        api = self.repo('api', {'CODING_STANDARDS.md': CHILD_RULES, 'src/app.py': 'x\n'})
        parent = self.repo('parent', {})
        self.git(parent, 'submodule', 'add', '-q', str(api), 'api')
        self.git(parent, 'commit', '-qm', 'child')
        self.git(parent, 'submodule', 'deinit', '-q', '-f', 'api')
        output = self.resolve(parent, 'api/src/app.py')
        self.assertFalse(output['found'])
        self.assertEqual(output['state'], 'unknown')
        self.assertEqual(self.resolve(self.repo('none', {}), 'a.py')['state'], 'none')
        self.assertEqual(self.resolve(parent / '..' / 'api', 'src/app.py')['state'], 'applies')

    def test_nul_separated_paths_keep_accents_that_git_would_quote(self):
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md', 'móvil/CODING_STANDARDS.md': '# Móvil\n',
                                  'móvil/pago.py': 'x\n'})
        quoted = subprocess.run(['git', '-C', str(repo), 'ls-files', 'móvil/pago.py'], capture_output=True,
                                text=True, env=GIT_ENV).stdout.strip()
        self.assertTrue(quoted.startswith('"'), 'Git quotes the accented path by default')
        code, output = self.run_helper(repo, '--paths-from', '-', '--null', stdin='móvil/pago.py\0')
        self.assertEqual(code, 0)
        self.assertEqual(output['paths'][0]['standards'], ['móvil/CODING_STANDARDS.md'])

    def test_most_specific_file_comes_last_whoever_declares_it(self):
        repo = self.repo('mono', {
            'CODING_STANDARDS.md': '# Común\n| `packages/` | `docs/packages.md` | x | Paquetes |\n',
            'AGENTS.md': 'CODING_STANDARDS.md', 'docs/packages.md': '# Paquetes\n',
            'packages/ui/CODING_STANDARDS.md': '# UI\n', 'packages/ui/a.ts': '\n'})
        output = self.resolve(repo, 'packages/ui/a.ts')
        self.assertEqual(self.by_path(output)['packages/ui/a.ts']['standards'],
                         ['CODING_STANDARDS.md', 'docs/packages.md', 'packages/ui/CODING_STANDARDS.md'])

    def test_intermediate_repository_must_route_its_own_children(self):
        lib = self.repo('lib', {'CODING_STANDARDS.md': '# Lib\n', 'AGENTS.md': 'CODING_STANDARDS.md'})
        api = self.repo('api', {'CODING_STANDARDS.md': '# API\n', 'AGENTS.md': 'CODING_STANDARDS.md'})
        self.git(api, 'submodule', 'add', '-q', str(lib), 'lib')
        self.git(api, 'commit', '-qm', 'lib')
        parent = self.repo('parent', {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md':
                                      '# P\n| `services/` | `services/api/CODING_STANDARDS.md` | x | y |\n'})
        self.git(parent, 'submodule', 'add', '-q', str(api), 'services/api')
        self.git(parent, 'submodule', 'update', '-q', '--init', '--recursive')
        output = self.resolve(parent)
        self.assertIn({'code': 'ROUTING_TABLE_MISSING', 'file': 'services/api/CODING_STANDARDS.md'},
                      output['problems'])
        self.assertIn({'code': 'SUBMODULE_NOT_ROUTED', 'file': 'CODING_STANDARDS.md', 'submodule': 'services/api'},
                      output['problems'], 'a shared prefix is not a row for the child')

    def test_moved_gitlink_of_an_unreadable_child_is_unknown(self):
        outside = self.repo('outside', {'CODING_STANDARDS.md': '# Ajeno\n'})
        parent = self.repo('parent', {'.gitmodules': '[submodule "api"]\n\tpath = api\n\turl = ../outside\n'})
        os.symlink(self.root / 'missing', parent / 'api')
        for path in ('api', 'api/a.py'):
            with self.subTest(path=path):
                output = self.resolve(parent, path)
                self.assertEqual(output['state'], 'unknown')
                self.assertEqual(self.by_path(output)[path]['submodule'], 'api')

    def test_moved_gitlink_of_an_absent_child_is_unknown(self):
        absent = self.platform()
        self.git(absent, 'submodule', 'deinit', '-q', '-f', 'services/api')
        self.assertEqual(self.resolve(absent, 'services/api')['state'], 'unknown')

    def test_lost_coverage_is_unknown_not_none(self):
        repo = self.repo('solo', {'deep/CODING_STANDARDS.md': '# Hondo\n', 'AGENTS.md': 'CODING_STANDARDS.md'})
        code, output = self.run_helper(repo, '--paths-from', '-', stdin='x.py\n' * 2000 + 'deep/a.py\n')
        self.assertEqual(code, 0)
        self.assertEqual(output['truncated'], ['PATHS'])
        self.assertEqual(output['state'], 'unknown')
        broken = self.repo('broken', {'.gitmodules': '[submodule "x"\n\tpath = x\n'})
        output = self.resolve(broken, 'a.py')
        self.assertIn({'code': 'GITMODULES_UNREADABLE', 'repository': '.'}, output['problems'])
        self.assertEqual(output['state'], 'unknown')

    def test_gitmodules_behind_a_symlink_is_not_read(self):
        outside = self.root / 'outside.ini'
        outside.write_text('[submodule "x"]\n\tpath = x\n', encoding='utf-8')
        repo = self.repo('solo', {})
        os.symlink(outside, repo / '.gitmodules')
        output = self.resolve(repo)
        self.assertIn({'code': 'GITMODULES_UNREADABLE', 'repository': '.'}, output['problems'])
        self.assertEqual([item['path'] for item in output['repositories']], ['.'])

    def test_folder_file_stays_after_a_routed_root_file(self):
        repo = self.repo('mono', {'AGENTS.md': 'CODING_STANDARDS.md',
                                  'CODING_STANDARDS.md': '# P\n| `contracts/` | `CODING_STANDARDS.md` | OpenAPI | x |\n',
                                  'contracts/CODING_STANDARDS.md': '# Contratos\n'})
        self.assertEqual(self.by_path(self.resolve(repo, 'contracts/a.yaml'))['contracts/a.yaml']['standards'],
                         ['CODING_STANDARDS.md', 'contracts/CODING_STANDARDS.md'])

    def test_null_mode_keeps_literal_posix_names_and_json_stays_ascii(self):
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md'})
        for folder in (' Gente', 'a\\b'):
            (repo / folder).mkdir()
            (repo / folder / 'CODING_STANDARDS.md').write_text('# X\n', encoding='utf-8')
        code, output = self.run_helper(repo, '--paths-from', '-', '--null', stdin=' Gente/app.py\0a\\b/c.py\0')
        self.assertEqual(code, 0)
        self.assertEqual([entry['standards'] for entry in output['paths']],
                         [[' Gente/CODING_STANDARDS.md'], ['a\\b/CODING_STANDARDS.md']])
        result = subprocess.run([sys.executable, '-I', str(SCRIPT), 'resolve', '--repo', str(repo), '--paths-from', '-',
                                 '--null'], input=b'caf\xff.py\0', capture_output=True, timeout=60, env=GIT_ENV)
        self.assertEqual(result.returncode, 0)
        result.stdout.decode('ascii')
        self.assertEqual(json.loads(result.stdout)['paths'][0]['unknown'], 'NO_STANDARDS')

    def test_nested_routes_to_shared_files_keep_the_deepest_prefix(self):
        table = ('# P\n| `services/` | `docs/common.md` | x | y |\n| `services/api/` | `docs/api.md` | x | y |\n'
                 '| `services/api/legacy/` | `docs/common.md` | x | y |\n')
        repo = self.repo('mono', {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md': table,
                                  'docs/common.md': '# C\n', 'docs/api.md': '# A\n'})
        self.assertEqual(self.by_path(self.resolve(repo, 'services/api/legacy/a.py'))['services/api/legacy/a.py']
                         ['standards'], ['CODING_STANDARDS.md', 'docs/api.md', 'docs/common.md'])
        self.assertEqual(self.by_path(self.resolve(repo, 'services/api/a.py'))['services/api/a.py']['standards'],
                         ['CODING_STANDARDS.md', 'docs/common.md', 'docs/api.md'])

    def test_files_past_the_read_cap_make_the_map_unknown(self):
        big = '# R\n' + '- regla\n' * 40000 + '| `x/` | `x.md` | a | b |\n'
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md': big})
        output = self.resolve(repo, 'a.py')
        self.assertIn({'code': 'STANDARDS_FILE_TRUNCATED', 'file': 'CODING_STANDARDS.md'}, output['problems'])
        self.assertEqual(output['state'], 'unknown')
        exact = self.repo('exact', {'AGENTS.md': 'CODING_STANDARDS.md',
                                    'CODING_STANDARDS.md': '# R\n' + 'x' * (256 * 1024 - 5) + '\n'})
        self.assertEqual(self.resolve(exact, 'a.py')['state'], 'applies', 'a file exactly at the cap is whole')
        manifest = '[submodule "pad"]\n\tpath = pad\n' + '#' * (256 * 1024) + '\n[submodule "x"]\n\tpath = x\n'
        cut = self.repo('cut', {'.gitmodules': manifest})
        output = self.resolve(cut, 'x/a.py')
        self.assertIn({'code': 'GITMODULES_UNREADABLE', 'repository': '.'}, output['problems'])
        self.assertEqual(output['state'], 'unknown')

    def test_input_past_the_cap_is_reported_and_a_space_is_a_name(self):
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md'})
        (repo / ' ').mkdir()
        (repo / ' ' / 'CODING_STANDARDS.md').write_text('# Espacio\n', encoding='utf-8')
        code, output = self.run_helper(repo, '--paths-from', '-', '--null', stdin=' \0')
        self.assertEqual((code, output['paths'][0]['standards']), (0, [' /CODING_STANDARDS.md']))
        code, output = self.run_helper(repo, '--paths-from', '-', stdin=('a' * 200 + '.py\n') * 22000)
        self.assertEqual(code, 0)
        self.assertIn('INPUT', output['truncated'])
        self.assertEqual(output['state'], 'unknown')

    def test_a_cut_file_is_parsed_only_up_to_its_last_whole_line(self):
        cap = 256 * 1024
        heading = '# R\n' + 'x' * (cap - 7) + '\n## Reglas completas\n'  # the cut falls inside the heading
        row = ('# R\n| `a/` | `a.md` | x | y |\n' + 'x' * (cap - 33) + '\n'
               '| `b/` | `d.md` | x | y |\n')  # the cut falls after the second cell of the last row
        for name, body in (('heading', heading), ('row', row)):
            with self.subTest(name):
                repo = self.repo(name, {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md': body,
                                        'a.md': '# A\n', 'd.md': '# D\n'})
                output = self.resolve(repo, 'b/x.py')
                record = output['files'][0]
                self.assertEqual([item['title'] for item in record['sections']], ['R'])
                self.assertNotIn('d.md', [route['standard'] for route in record['routing']])
                self.assertEqual(self.by_path(output)['b/x.py']['standards'], ['CODING_STANDARDS.md'])
                self.assertEqual(output['state'], 'unknown')

    def test_cut_is_measured_on_bytes_not_on_reencoded_text(self):
        latin = b'# Reglas\n' + b'- caf\xe9\n' * 20000  # about 140 KB, each 0xE9 becomes U+FFFD
        edge = b'# R\n' + b'x' * (256 * 1024 - 5) + b'\xff'  # exactly at the cap, ending in an invalid byte
        for name, body in (('latin', latin), ('edge', edge)):
            with self.subTest(name):
                repo = self.repo(name, {'AGENTS.md': 'CODING_STANDARDS.md'})
                (repo / 'CODING_STANDARDS.md').write_bytes(body)
                output = self.resolve(repo, 'a.py')
                self.assertNotIn('STANDARDS_FILE_TRUNCATED', self.codes(output))
                self.assertEqual(output['state'], 'applies')

    def test_a_lost_submodule_map_never_says_no_standards_for_a_path(self):
        manifest = '[submodule "pad"]\n\tpath = pad\n' + '#' * (256 * 1024) + '\n[submodule "x"]\n\tpath = x\n'
        cut = self.repo('cut', {'.gitmodules': manifest})
        entry = self.by_path(self.resolve(cut, 'x/a.py'))['x/a.py']
        self.assertEqual(entry['unknown'], 'SUBMODULE_MAP_INCOMPLETE')

    def test_a_lost_map_marks_only_paths_under_that_repository_even_with_known_standards(self):
        manifest = '[submodule "pad"]\n\tpath = pad\n' + '#' * (256 * 1024) + '\n[submodule "child"]\n\tpath = child\n'
        rules = '# P\n| `child/` | `child/CODING_STANDARDS.md` | x | y |\n'
        parent = self.repo('parent', {'.gitmodules': manifest, 'CODING_STANDARDS.md': rules,
                                      'AGENTS.md': 'CODING_STANDARDS.md'})
        output = self.resolve(parent, 'child/a.py')
        entry = self.by_path(output)['child/a.py']
        self.assertEqual(entry['standards'], ['CODING_STANDARDS.md'])
        self.assertEqual(entry['unknown'], 'SUBMODULE_MAP_INCOMPLETE', 'known common rules do not make it complete')
        self.assertIn('ROUTE_TARGET_UNVERIFIED', self.codes(output))
        self.assertNotIn('ROUTE_TARGET_MISSING', self.codes(output))
        # Only mod lost its map: a sibling outside mod keeps its plain result.
        mod = self.repo('mod', {'.gitmodules': manifest})
        top = self.repo('top', {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md':
                                '# T\n| `mod/` | `mod/CODING_STANDARDS.md` | x | y |\n'})
        self.git(top, 'submodule', 'add', '-q', str(mod), 'mod')
        output = self.resolve(top, 'mod/child/a.py', 'outside/a.py')
        paths = self.by_path(output)
        self.assertEqual(paths['mod/child/a.py']['unknown'], 'SUBMODULE_MAP_INCOMPLETE')
        self.assertNotIn('unknown', paths['outside/a.py'])

    def test_a_cut_file_with_cr_only_line_ends_keeps_its_whole_lines(self):
        body = (b'# General\r| `api/` | `pkg.md` | x | y |\r' + b'x' * (256 * 1024) + b'\r')
        repo = self.repo('cr', {'AGENTS.md': 'CODING_STANDARDS.md', 'pkg.md': '# Pkg\n'})
        (repo / 'CODING_STANDARDS.md').write_bytes(body)
        output = self.resolve(repo, 'api/a.py')
        self.assertEqual([item['title'] for item in output['files'][0]['sections']], ['General'])
        self.assertEqual(self.by_path(output)['api/a.py']['standards'], ['CODING_STANDARDS.md', 'pkg.md'])

    def test_repository_cap_marks_the_child_left_out_not_its_parent(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('coding_standards_capped', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.MAX_REPOSITORIES = 2  # the root and mod0 fit; mod1 is left out
        parent = self.repo('parent', {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md':
                                      '# P\n| `docs/` | `docs/ausente.md` | x | y |\n'})
        for name in ('mod0', 'mod1'):
            self.git(parent, 'submodule', 'add', '-q', str(self.repo(name, {})), name)
        output = module.resolve(str(parent), ['docs/x.md', 'mod1/a.py'])
        paths = {entry['path']: entry for entry in output['paths']}
        self.assertEqual(paths['mod1/a.py']['unknown'], 'SUBMODULE_MAP_INCOMPLETE')
        self.assertNotIn('unknown', paths['docs/x.md'])
        self.assertIn({'code': 'ROUTE_TARGET_MISSING', 'file': 'CODING_STANDARDS.md', 'target': 'docs/ausente.md'},
                      output['problems'])

    def test_folder_standard_row_into_a_lost_map_names_its_file_and_target(self):
        manifest = '[submodule "pad"]\n\tpath = pad\n' + '#' * (256 * 1024) + '\n[submodule "child"]\n\tpath = child\n'
        mid = self.repo('mid', {'.gitmodules': manifest})
        top = self.repo('top', {'AGENTS.md': 'CODING_STANDARDS.md',
                                'pkg/CODING_STANDARDS.md': '# Pkg\n| `api/` | `mid/child/rules.md` | x | y |\n'})
        self.git(top, 'submodule', 'add', '-q', str(mid), 'pkg/mid')
        output = self.resolve(top, 'pkg/api/a.py')
        self.assertIn({'code': 'ROUTE_TARGET_UNVERIFIED', 'file': 'pkg/CODING_STANDARDS.md',
                       'target': 'pkg/mid/child/rules.md', 'submodule_map': 'pkg/mid'}, output['problems'])
        self.assertEqual(self.by_path(output)['pkg/api/a.py']['unknown'], 'SUBMODULE_MAP_INCOMPLETE')

    def test_an_unsafe_target_under_a_lost_map_still_names_the_row(self):
        # M7: a symlinked target below a repository whose map was cut is unverified, with its row's file.
        manifest = '[submodule "pad"]\n\tpath = pad\n' + '#' * (256 * 1024) + '\n[submodule "child"]\n\tpath = child\n'
        mid = self.repo('mid', {'.gitmodules': manifest, 'README.md': 'x\n'})
        (mid / 'child').mkdir()
        os.symlink('../README.md', mid / 'child' / 'rules.md')
        self.git(mid, 'add', '-A')
        self.git(mid, 'commit', '-qm', 'link')
        top = self.repo('top', {'AGENTS.md': 'CODING_STANDARDS.md',
                                'pkg/CODING_STANDARDS.md': '# Pkg\n| `api/` | `mid/child/rules.md` | x | y |\n'})
        self.git(top, 'submodule', 'add', '-q', str(mid), 'pkg/mid')
        output = self.resolve(top, 'pkg/api/a.py')
        self.assertIn({'code': 'ROUTE_TARGET_UNVERIFIED', 'file': 'pkg/CODING_STANDARDS.md',
                       'target': 'pkg/mid/child/rules.md', 'submodule_map': 'pkg/mid'}, output['problems'])
        self.assertIn({'code': 'STANDARDS_FILE_UNSAFE', 'file': 'pkg/mid/child/rules.md'}, output['problems'])
        self.assertEqual(self.by_path(output)['pkg/api/a.py']['unknown'], 'STANDARDS_FILE_UNSAFE')

    def test_every_row_of_a_folder_standard_is_checked_whatever_path_found_it(self):
        # M7: pkg/other/a.py reaches pkg/CODING_STANDARDS.md; its api/ row is broken and is reported anyway.
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md', 'CODING_STANDARDS.md': '# R\n',
                                  'pkg/CODING_STANDARDS.md': '# Pkg\n| `api/` | `ausente.md` | x | y |\n'})
        output = self.resolve(repo, 'pkg/other/a.py')
        self.assertIn({'code': 'ROUTE_TARGET_MISSING', 'file': 'pkg/CODING_STANDARDS.md',
                       'target': 'pkg/ausente.md'}, output['problems'])
        self.assertNotIn('unknown', self.by_path(output)['pkg/other/a.py'])

    def test_rows_of_a_routed_standard_with_another_name_are_checked(self):
        # P11: docs/python.md is read as a routed standard, so its broken row is reported too.
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md',
                                  'CODING_STANDARDS.md': '# R\n| `src/` | `docs/python.md` | x | y |\n',
                                  'docs/python.md': '# Py\n| `src/api/` | `ausente.md` | x | y |\n'})
        output = self.resolve(repo, 'src/main.py')
        self.assertEqual(self.by_path(output)['src/main.py']['standards'], ['CODING_STANDARDS.md', 'docs/python.md'])
        self.assertIn({'code': 'ROUTE_TARGET_MISSING', 'file': 'docs/python.md', 'target': 'docs/ausente.md'},
                      output['problems'])

    def test_an_unsafe_route_target_is_not_reported_as_missing(self):
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md', 'outside.md': '# Fuera\n',
                                  'CODING_STANDARDS.md': '# R\n| `api/` | `api.md` | x | y |\n'})
        os.symlink('outside.md', repo / 'api.md')
        output = self.resolve(repo)
        self.assertIn({'code': 'STANDARDS_FILE_UNSAFE', 'file': 'api.md'}, output['problems'])
        self.assertNotIn('ROUTE_TARGET_MISSING', self.codes(output))
        self.assertEqual(output['state'], 'unknown')

    def test_a_cut_line_input_keeps_a_last_line_that_ended_inside_the_cap(self):
        repo = self.repo('solo', {'AGENTS.md': 'CODING_STANDARDS.md', 'src/CODING_STANDARDS.md': '# S\n'})
        cap = 4 * 1024 * 1024
        data = ' ' * (cap - 10) + '\nsrc/a.py\n' + 'z'
        code, output = self.run_helper(repo, '--paths-from', '-', stdin=data)
        self.assertEqual(code, 0)
        self.assertEqual([entry['path'] for entry in output['paths']], ['src/a.py'])
        self.assertIn('INPUT', output['truncated'])
        code, output = self.run_helper(repo, '--paths-from', '-', stdin=' ' * (cap - 6) + '\nsrc/a.py')
        self.assertEqual(output['paths'], [], 'an unterminated last line past the cap may be a partial name')

    def test_outside_a_repository_is_a_fixed_error(self):
        plain = self.root / 'plain'
        plain.mkdir()
        self.assertEqual(self.run_helper(plain), (2, {'error': 'GIT_REPOSITORY_REQUIRED'}))
        self.assertEqual(self.run_helper(self.root / 'missing'), (2, {'error': 'REPO_NOT_FOUND'}))


if __name__ == '__main__':
    unittest.main()
