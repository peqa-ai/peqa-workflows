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

    def test_outside_a_repository_is_a_fixed_error(self):
        plain = self.root / 'plain'
        plain.mkdir()
        self.assertEqual(self.run_helper(plain), (2, {'error': 'GIT_REPOSITORY_REQUIRED'}))
        self.assertEqual(self.run_helper(self.root / 'missing'), (2, {'error': 'REPO_NOT_FOUND'}))


if __name__ == '__main__':
    unittest.main()
