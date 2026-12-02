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
    ('L1 raíz entre guiones bajos', '/Volumes/D/mi repo', 'Abrir _/Volumes/D/mi repo_ hoy.', 'Abrir _{repo}_ hoy.',
     ['/Volumes/D/mi repo']),
    ('L2 raíz con ~ literal', '~/proyecto', f'Ver {HOME}/proyecto/a.py y ~/proyecto/b.py', 'Ver a.py y b.py',
     [f'{HOME}/proyecto/a.py', '~/proyecto/b.py']),
    ('L4 URL del PR y ruta relativa con la raíz corta', '/app',
     'https://github.com/demo/app/pull/35, src/app/file.py y /app/data.',
     'https://github.com/demo/app/pull/35, src/app/file.py y data.', ['/app/data']),
    ('M1 URI file://', '/app', 'Captura en file:///app/out/index.html', 'Captura en file://{repo}/out/index.html',
     ['/app/out/index.html']),
    ('M1 opción corta pegada', '/app', 'Compila con cc -I/app/inc -L/app', 'Compila con cc -I{repo}/inc -L{repo}',
     ['/app/inc', '/app']),
    ('M2 raíz con &', '/work/A&B', 'Ver /work/A&B/local.md', 'Ver local.md', ['/work/A&B/local.md']),
    ('M3 la raíz tras un signo que no abre ruta', '/app', 'Regla en c++/app/normas.md', 'Regla en c++/app/normas.md',
     []),
    ('M3 la raíz /pull dentro de una URL', '/pull', 'PR https://github.com/demo/service_/pull/35',
     'PR https://github.com/demo/service_/pull/35', []),
    ('M4 hermanos con guion bajo', '/app', 'Ver /app_/x y /app__old/x', 'Ver /app_/x y /app__old/x', []),
    ('M4 guion bajo de cierre', '/app', 'Ver _/app_.', 'Ver _{repo}_.', ['/app']),
    ('M5 ruta ajena entre guiones bajos', None, 'Copia en _/Volumes/Otro/x.md_', 'Copia en _/Volumes/Otro/x.md_',
     ['/Volumes/Otro/x.md']),
    ('N3 motivo del registro', '/Users/ana/repo', 'Verificar /Users/ana/repo/src/a&b.py', 'Verificar src/a&b.py',
     ['/Users/ana/repo/src/a&b.py']),
    ('Otros directorios con el mismo prefijo', '/work/app', 'Ver /work/app-old/y.py, /work/app.v2 y /work/app_old',
     'Ver /work/app-old/y.py, /work/app.v2 y /work/app_old', []),
    ('P1 redirecciones de shell', '/app', 'cmd >/app/out.log 2>/app/err',
     'cmd >{repo}/out.log 2>{repo}/err', ['/app/out.log', '/app/err']),
    ('P1 opción corta escapada', '/app', 'cc \\-I/app/inc', 'cc \\-I{repo}/inc', ['/app/inc']),
    ('P5 la raíz dentro de una URL remota', '/app', 'Ver https://example.org/login?next=/app/help y /app/x',
     'Ver https://example.org/login?next=/app/help y x', ['/app/x']),
    ('P5 enlace Markdown a una URL remota', '/app', '[ayuda](https://example.org/?n=/app/y)',
     '[ayuda](https://example.org/?n=/app/y)', []),
    ('Q1 redirección pegada a la palabra anterior', '/app', 'printf x>/app/out y>>/app/a',
     'printf x>{repo}/out y>>{repo}/a', ['/app/out', '/app/a']),
    ('Q2 separador citado dentro de una ruta relativa', '/app', 'cc src\\/app/norma.md',
     'cc src\\/app/norma.md', []),
    ('Q3 URI de archivo con autoridad localhost', '/app', 'Ver file://localhost/app/x',
     'Ver file://localhost{repo}/x', ['/app/x']),
    ('Q4 el destino del enlace siguiente no es parte de la URL', '/app',
     '[a](https://example.org/)[b](/app/x)', '[a](https://example.org/)[b](x)', ['/app/x']),
    ('Q10 autoridad IPv6 en la URL', '/app', '[a](https://[2001:db8::1]/x?next=/app/help)',
     '[a](https://[2001:db8::1]/x?next=/app/help)', []),
    ('Q10 paréntesis equilibrados en la URL', '/app', '[a](https://e.org/wiki/A_(b)?next=/app/help)',
     '[a](https://e.org/wiki/A_(b)?next=/app/help)', []),
    ('Q10 el comando siguiente no es parte de la URL', '/app', 'curl https://example.org/health;/app/bin/run',
     'curl https://example.org/health;bin/run', ['/app/bin/run']),
    ('R2 conexión SQLite con ruta absoluta', '/app', 'Base en sqlite:////app/db.sqlite',
     'Base en sqlite:///{repo}/db.sqlite', ['/app/db.sqlite']),
    ('R2 enlace de editor a un archivo', '/app', 'Abrir vscode://file/app/x.py:3', 'Abrir vscode://file{repo}/x.py:3',
     ['/app/x.py:3']),
    ('R3 ; dentro del destino de un enlace', '/app', '[g](https://example.org/guide;v=1?next=/app/help)',
     '[g](https://example.org/guide;v=1?next=/app/help)', []),
    ('CR5 R2 URI de pip con autoridad vacía', '/app', 'pip install git+file:///app/pkg',
     'pip install git+file://{repo}/pkg', ['/app/pkg']),
    ('CR5 R2 socket de Docker', '/app', 'DOCKER_HOST=unix:///app/docker.sock', 'DOCKER_HOST=unix://{repo}/docker.sock',
     ['/app/docker.sock']),
    ('CR5 R7 comillas tipográficas de GLib', '/app', 'Failed to open file “/app/x.txt”: No such file',
     'Failed to open file “x.txt”: No such file', ['/app/x.txt']),
    ('Raíz larga pegada a una palabra', '/Users/ana/mi repo', 'Ver x/Users/ana/mi repo/y', 'Ver x{repo}/y',
     ['/Users/ana/mi repo/y']),
    ('Raíz larga dentro de una URL remota, codificada', '/Users/ana/mi repo',
     'https://e.org/?p=/Users/ana/mi%20repo/x', 'https://e.org/?p={repo}/x',
     ['/Users/ana/mi%20repo/x', '/Users/ana/mi repo/x']),
    ('Raíz larga tras un esquema desconocido', '/home/ana/repo', 'Ver unknown:/home/ana/repo/z y git@h:/home/ana/repo',
     'Ver unknown:z y git@h:{repo}', ['/home/ana/repo/z', '/home/ana/repo']),
    ('CR6 S1 esquema sqlite3 de golang-migrate', '/app', 'migrate -database sqlite3:///app/x.db up',
     'migrate -database sqlite3://{repo}/x.db up', ['/app/x.db']),
    ('CR6 S3 ruta larga pegada a la URL del PR', '/home/ana/repo', 'https://github.com/o/r/pull/3/home/ana/repo/x',
     'https://github.com/o/r/pull/3{repo}/x', ['/home/ana/repo/x']),
    ('Fin de frase y delimitadores', '/work/app', 'Ver (/work/app), "/work/app" y `/work/app`.',
     'Ver ({repo}), "{repo}" y `{repo}`.', ['/work/app']),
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

    def test_a_long_root_is_removed_as_a_substring_except_in_a_pr_url(self):
        # Option (c): below /Users, /home, /Volumes or the home directory, the root is personal. It is
        # removed and checked wherever it appears, so a new way of writing a path cannot hide it.
        paths = self.paths.LocalPaths('/home/ana/repo')
        self.assertEqual(paths.redact('https://github.com/home/ana/pull/3'), 'https://github.com/home/ana/pull/3')
        self.assertEqual(paths.hits('PR https://github.com/home/ana/pull/3'), [])
        self.assertEqual(paths.redact('Hermano /home/ana/repoX/a'), 'Hermano {repo}X/a', 'the declared cost')
        home = self.paths.LocalPaths(HOME + '/proyecto')
        self.assertEqual(home.redact(f'x{HOME}/proyecto/a y x~/proyecto/b'), 'x{repo}/a y x{repo}/b')
        self.assertEqual(home.hits(f'raro:{HOME}/proyecto'), [HOME + '/proyecto'])
        # A short root keeps the start rule: /app inside a word is another path.
        self.assertEqual(self.paths.LocalPaths('/app').redact('x/app/y'), 'x/app/y')

    def test_a_long_root_in_another_encoding_fails_closed(self):
        # CR6 S2 and S4, and the rest of that family: the detector looks in decoded forms of the text.
        paths = self.paths.LocalPaths('/home/ana/repo')
        self.assertEqual(paths.hits('https://slidev.example/?file=%2Fhome%2Fana%2Frepo%2Fslides.md'),
                         ['/home/ana/repo/slides.md'])
        self.assertEqual(paths.hits('https://x.example/?q=+%2Fhome%2Fana%2Frepo'), ['/home/ana/repo'])
        self.assertEqual(paths.hits('{"p": "\\u002fhome\\u002fana\\u002frepo"}'), ['/home/ana/repo'])
        self.assertEqual(paths.hits('JSON \\/home\\/ana\\/repo\\/x'), ['/home/ana/repo/x'])
        accented = self.paths.LocalPaths('/home/ana/réseau')
        self.assertEqual(accented.hits('+++ "b/home/ana/r\\303\\251seau/x.txt"'), ['/home/ana/réseau/x.txt'])
        self.assertEqual(paths.hits('PR https://github.com/o/r/pull/3, 100% de las pruebas y a+b.'), [])

    def test_the_macos_alias_follows_the_system(self):
        # P8 and Q7: /tmp/ck is the root only where the system makes it /private/tmp/ck.
        paths = self.paths.LocalPaths('/private/tmp/ck')
        same = os.path.realpath('/tmp/ck') == os.path.realpath('/private/tmp/ck')
        self.assertEqual(paths.redact('Ver /tmp/ck/a.py'), 'Ver a.py' if same else 'Ver /tmp/ck/a.py')
        self.assertEqual('/tmp/ck' in self.paths.root_spellings('/private/tmp/ck'), same)

    def test_root_spellings(self):
        spell = self.paths.root_spellings
        for root in (None, '', '/', '//'):
            self.assertEqual(spell(root), [])
        self.assertIn('/work/app', spell('/work/app/'))
        self.assertIn('~/proyecto', spell('~/proyecto'))
        self.assertIn(HOME + '/proyecto', spell('~/proyecto'))
        self.assertNotIn('~', spell(HOME), 'a bare ~ would match prose')
        self.assertEqual(spell('.'), spell(os.getcwd()))

    def test_allowed_paths_never_cover_the_root(self):
        paths = self.paths.LocalPaths('/Users/ana/repo', allowed=['/Users/ana/repo', '/Users/ana/otro.png'])
        self.assertEqual(paths.hits('Ver /Users/ana/repo y /Users/ana/otro.png.'), ['/Users/ana/repo'])

    def test_an_allowed_path_is_matched_whole_and_exactly(self):
        # P7: a name with a space is allowed whole; a longer or shorter name is not the allowed one.
        paths = self.paths.LocalPaths(allowed=['/tmp/Revisión móvil/antes.png'])
        self.assertEqual(paths.hits('Ver ![antes](/tmp/Revisión móvil/antes.png).'), [])
        self.assertEqual(paths.hits('Ver /tmp/Revisión móvil/antes.png.bak'), ['/tmp/Revisión'])
        self.assertEqual(paths.hits('Ver /tmp/Revisión'), ['/tmp/Revisión'])
        # Q5: the exact path does not cover its descendants.
        self.assertEqual(paths.hits('Ver /tmp/Revisión móvil/antes.png/x'), ['/tmp/Revisión'])
        self.assertEqual(self.paths.LocalPaths(allowed=['/tmp/a']).hits('Ver /tmp/a, /tmp/a/b y /tmp/a.'),
                         ['/tmp/a/b'])
        # Q11: inside a delimited citation, a short allowed path does not cover a longer name.
        short = self.paths.LocalPaths(allowed=['/tmp/manual'])
        self.assertEqual(short.hits('Ver `/tmp/manual final.md` y "/tmp/manual final.md"'), ['/tmp/manual'])
        self.assertEqual(short.hits('Ver `/tmp/manual`, "/tmp/manual", (/tmp/manual) y _/tmp/manual_.'), [])
        # R4: the citation opens before the word the path is glued to, or before a code span's padding.
        self.assertEqual(short.hits('"--file=/tmp/manual final.md" y ` /tmp/manual final.md `'),
                         ['/tmp/manual'])
        self.assertEqual(short.hits('"--file=/tmp/manual" y ` /tmp/manual `'), [])
        # R5: a link may carry a title after the allowed destination.
        self.assertEqual(short.hits('[guía](/tmp/manual "Guía de prueba")'), [])
        # CR5 R8: a parenthesis in a cited name is not a link title.
        self.assertEqual(short.hits('Ver (/tmp/manual (copia).pdf)'), ['/tmp/manual'])
        # CR5 R9: the innermost open delimiter closes the citation; a code span closed before = does not.
        self.assertEqual(short.hits('`"--file=/tmp/manual"` y `VAR`=/tmp/manual y “/tmp/manual”'), [])
        # CR6 S6: a code span opened with two backticks closes with two.
        self.assertEqual(short.hits('Ver ``/tmp/manual final.md``'), ['/tmp/manual'])
        self.assertEqual(short.hits('Ver ``/tmp/manual`` y `` /tmp/manual ``'), [])
        # CR6 S7: a long link title is read whole.
        self.assertEqual(short.hits('[guía](/tmp/manual "' + 'Título descriptivo ' * 6 + '")'), [])

    def test_file_uris_are_local_whatever_their_first_directory(self):
        # P2: the catalog does not limit a file:// URI; a remote URL with the same path is not local.
        hits = self.paths.LocalPaths().hits('Ver file:///srv/data/x.json, https://example.org/srv/data, '
                                            'file://localhost/srv/y y /srv/x')
        self.assertEqual(hits, ['/srv/data/x.json', '/srv/y'])
        # R2: other URIs that name a local file; a relative or in-memory database and a PR URL do not.
        local = self.paths.LocalPaths().hits('sqlite:////srv/x.db, vscode://file/srv/y.py:3, sqlite:///rel.db, '
                                            'sqlite:///:memory: y https://github.com/demo/app/pull/35')
        self.assertEqual(local, ['/srv/x.db', '/srv/y.py:3'])
        # CR6 S1: sqlite3 is not a SQLAlchemy dialect; its empty authority is local too.
        self.assertEqual(self.paths.LocalPaths().hits('sqlite3:///srv/m.db'), ['/srv/m.db'])
        # CR5 R2 and R7: three-slash URIs other than SQLite, and a typographic quote before a catalog path.
        self.assertEqual(self.paths.LocalPaths().hits('git+file:///srv/a, unix:///srv/b, sqlite:///rel.db y “/private/x”'),
                         ['/private/x', '/srv/a', '/srv/b'])

    def test_the_placeholder_survives_markdown(self):
        # P10: <repo> would be read as an HTML tag and vanish from a comment or a note.
        self.assertEqual(self.paths.PLACEHOLDER, '{repo}')
        self.assertEqual(self.paths.LocalPaths('/app').redact('_/app_ y file:///app/x'), '_{repo}_ y file://{repo}/x')

    def test_hits_cost_stays_linear_on_crafted_input(self):
        # P12: many root matches with long tokens, and many distinct foreign paths, stop at the cap.
        import time
        start = time.monotonic()
        self.paths.LocalPaths('/app').hits('=/app/x' * 50000)
        self.paths.LocalPaths().hits('=/tmp/z' * 50000)
        self.paths.LocalPaths('/app').redact(('https://a/?q=' + '=/app/x' * 50 + ' ') * 1000)
        nested = 'https://a/?' + 'u=https://b/' * 100000  # Q6: each URL end is searched once
        self.paths.LocalPaths('/app').hits(nested)
        self.assertLess(time.monotonic() - start, 5)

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
