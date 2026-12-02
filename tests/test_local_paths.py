"""The shared local-path redactor and detector, as one table of the cases found in PR #35 and #36.

Each row is checked four ways: the redactor, the detector on the raw and on the redacted text,
both transports of review_plan.py (inline comment, Orca note and out-of-diff bullet), and the
render pipeline of review_checks.py (redact the record, escape, then detect).
"""

import importlib.util
import os
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/revisa/scripts'
HOME = os.path.expanduser('~')
PR_URL = 'https://github.com/peqa-ai/sample-app/pull/123'
DIFF = ('diff --git a/src/auth.py b/src/auth.py\n--- a/src/auth.py\n+++ b/src/auth.py\n'
        '@@ -10,1 +10,2 @@\n x\n+y\n')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


# (case, root, raw free text, text after redaction, detector hits on the raw text)
CASES = [
    ('J1 raíz con doble espacio', '/tmp/mi  raiz', 'Rutas en /tmp/mi  raiz/src', 'Rutas en src',
     ['/tmp/mi  raiz/src']),
    ('K1 ID con la raíz', '/Volumes/Datos/mi repo', 'F1 /Volumes/Datos/mi repo/caso', 'F1 caso',
     ['/Volumes/Datos/mi repo/caso']),
    ('K1 raíz partida por un salto de línea', '/Volumes/Datos/mi repo', 'Falla en /Volumes/Datos/mi\nrepo/a.py',
     'Falla en a.py', ['/Volumes/Datos/mi\nrepo/a.py']),
    ('K3 raíz con guion y punto', '/Volumes/Datos/proyecto-uno', 'Ver /Volumes/Datos/proyecto-uno/a.txt.',
     'Ver a.txt.', ['/Volumes/Datos/proyecto-uno/a.txt']),
    ('L1 raíz entre guiones bajos', '/Volumes/D/mi repo', 'Abrir _/Volumes/D/mi repo_ hoy.', 'Abrir _<repo>_ hoy.',
     ['/Volumes/D/mi repo']),
    ('L2 raíz con ~ literal', '~/proyecto', f'Ver {HOME}/proyecto/a.py y ~/proyecto/b.py', 'Ver a.py y b.py',
     [f'{HOME}/proyecto/a.py', '~/proyecto/b.py']),
    ('L4 URL del PR y ruta relativa con la raíz corta', '/app',
     'https://github.com/demo/app/pull/35, src/app/file.py y /app/data.',
     'https://github.com/demo/app/pull/35, src/app/file.py y data.', ['/app/data']),
    ('M1 URI file://', '/app', 'Captura en file:///app/out/index.html', 'Captura en file://<repo>/out/index.html',
     ['/app/out/index.html']),
    ('M1 opción corta pegada', '/app', 'Compila con cc -I/app/inc -L/app', 'Compila con cc -I<repo>/inc -L<repo>',
     ['/app/inc', '/app']),
    ('M2 raíz con &', '/work/A&B', 'Ver /work/A&B/local.md', 'Ver local.md', ['/work/A&B/local.md']),
    ('M3 la raíz tras un signo que no abre ruta', '/app', 'Regla en c++/app/normas.md', 'Regla en c++/app/normas.md',
     []),
    ('M3 la raíz /pull dentro de una URL', '/pull', 'PR https://github.com/demo/service_/pull/35',
     'PR https://github.com/demo/service_/pull/35', []),
    ('M4 hermanos con guion bajo', '/app', 'Ver /app_/x y /app__old/x', 'Ver /app_/x y /app__old/x', []),
    ('M4 guion bajo de cierre', '/app', 'Ver _/app_.', 'Ver _<repo>_.', ['/app']),
    ('M5 ruta ajena entre guiones bajos', None, 'Copia en _/Volumes/Otro/x.md_', 'Copia en _/Volumes/Otro/x.md_',
     ['/Volumes/Otro/x.md']),
    ('N3 motivo del registro', '/Users/ana/repo', 'Verificar /Users/ana/repo/src/a&b.py', 'Verificar src/a&b.py',
     ['/Users/ana/repo/src/a&b.py']),
    ('Otros directorios con el mismo prefijo', '/work/app', 'Ver /work/app-old/y.py, /work/app.v2 y /work/app_old',
     'Ver /work/app-old/y.py, /work/app.v2 y /work/app_old', []),
    ('Fin de frase y delimitadores', '/work/app', 'Ver (/work/app), "/work/app" y `/work/app`.',
     'Ver (<repo>), "<repo>" y `<repo>`.', ['/work/app']),
]

# Text the render escapes the way review_checks._escape does: the detector still sees the root.
ESCAPED = [
    ('K3 raíz escapada por el render', '/Volumes/Datos/proyecto-uno',
     'Ver /Volumes/Datos/proyecto\\-uno/a\\.txt', ['/Volumes/Datos/proyecto-uno/a.txt']),
    ('M2 & convertido en entidad', '/work/A&B', 'Ver /work/A&amp;B/local\\.md', ['/work/A&B/local.md']),
    ('M5 guiones bajos escapados', None, 'Copia en \\_/Volumes/Otro/x\\.md\\_', ['/Volumes/Otro/x.md']),
    ('Salto de línea como <br>', '/Volumes/Datos/mi repo', 'Falla en /Volumes/Datos/mi<br>repo/a\\.py',
     ['/Volumes/Datos/mi\nrepo/a.py']),
]


def folded(text):
    return ' '.join(text.split())


class LocalPathTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = load('local_paths_table', SCRIPTS / 'local_paths.py')
        cls.plan = load('review_plan_table', SCRIPTS / 'review_plan.py')
        cls.checks = load('review_checks_table', ROOT / 'scripts/review_checks.py')

    def test_redactor_and_detector_share_one_definition(self):
        for case, root, raw, redacted, hits in CASES:
            with self.subTest(case=case):
                paths = self.paths.LocalPaths(root)
                self.assertEqual(paths.redact(raw), redacted)
                self.assertEqual(paths.hits(raw), hits)
                if root is not None:
                    self.assertEqual(paths.hits(redacted), [], 'nothing local is left after redacting')
                    self.assertEqual(paths.redact(redacted), redacted, 'redacting twice changes nothing')

    def test_detector_undoes_markdown_and_html_escapes(self):
        for case, root, text, hits in ESCAPED:
            with self.subTest(case=case):
                self.assertEqual(self.paths.LocalPaths(root).hits(text), hits)

    def test_both_payload_transports_publish_the_redacted_text(self):
        for case, root, raw, redacted, hits in CASES:
            if root is None:
                continue
            with self.subTest(case=case):
                inline = {'id': 'F1', 'material': True, 'status': 'open', 'evidence': raw,
                          'path': 'src/auth.py', 'line': 11}
                outside = dict(inline, id='F2', path='src/other.py')
                result = self.plan.build_pr_review_payload(PR_URL, 'a' * 40, '# Review', [inline, outside], DIFF,
                                                           local_root=root)
                published = [result['payload']['body'], result['payload']['comments'][0]['body'],
                             *result['orca_notes']]
                for text in published:
                    self.assertIn(folded(redacted), folded(text))

    def test_render_pipeline_redacts_the_record_before_escaping(self):
        for case, root, raw, redacted, hits in CASES:
            if root is None:
                continue
            with self.subTest(case=case):
                paths = self.paths.LocalPaths(root)
                record = {'reason': raw, 'findings': [{'path': 'src/app/file.py', 'standard': {
                    'file': 'c++/app/normas.md', 'section': raw}}], 'trace': {'pr_url': PR_URL}}
                clean = self.checks._redact_root(record, paths)
                self.assertEqual(clean['reason'], redacted)
                self.assertEqual(clean['findings'][0]['standard']['section'], redacted)
                self.assertEqual(clean['findings'][0]['path'], 'src/app/file.py', 'validated paths are untouched')
                self.assertEqual(clean['findings'][0]['standard']['file'], 'c++/app/normas.md')
                self.assertEqual(clean['trace']['pr_url'], PR_URL)
                self.assertEqual(paths.hits(self.checks._escape(clean['reason'])), [])

    def test_a_pr_url_is_exempt_only_when_it_is_a_pr_url(self):
        paths = self.paths.LocalPaths('/pull')
        record = {'trace': {'pr_url': 'https://github.com/demo/service_/pull/35'}}
        self.assertEqual(self.checks._redact_root(record, paths), record)
        local = {'trace': {'pr_url': '/work/A&B/local.md'}}
        self.assertEqual(self.checks._redact_root(local, self.paths.LocalPaths('/work/A&B')),
                         {'trace': {'pr_url': 'local.md'}})

    def test_root_spellings(self):
        spell = self.paths.root_spellings
        for root in (None, '', '/', '//'):
            self.assertEqual(spell(root), [])
        self.assertIn('/work/app', spell('/work/app/'))
        self.assertIn('~/proyecto', spell('~/proyecto'))
        self.assertIn(HOME + '/proyecto', spell('~/proyecto'))
        self.assertEqual(spell('.'), spell(os.getcwd()))

    def test_allowed_paths_never_cover_the_root(self):
        paths = self.paths.LocalPaths('/Users/ana/repo', allowed=['/Users/ana/repo', '/Users/ana/otro.png.'])
        self.assertEqual(paths.hits('Ver /Users/ana/repo y /Users/ana/otro.png.'), ['/Users/ana/repo'])

    def test_hits_are_capped(self):
        text = ' '.join(f'/tmp/x{number}' for number in range(30))
        self.assertEqual(len(self.paths.LocalPaths().hits(text)), self.paths.MAX_HITS)

    def test_ordinary_text_is_never_touched(self):
        text = 'Versión 1.2.3 en ./src, a.b.c, https://example.com/home/page y src/tmp/x.'
        for root in (None, '.', '/', '/src', '/home'):
            with self.subTest(root=root):
                paths = self.paths.LocalPaths(root)
                self.assertEqual(paths.redact(text), text)
                self.assertEqual(paths.hits(text), [])


if __name__ == '__main__':
    unittest.main()
