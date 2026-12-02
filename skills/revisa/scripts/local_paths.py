#!/usr/bin/env python3
"""Local paths in text that will be published: one redactor and one detector.

Python 3.10+ standard library only. No I/O beyond resolving the root spelling.

`review_checks.py render --local-root` and `review_plan.py pr-review-payload` share
this module, so the redactor and the fail-closed detector use the same definition
of a local path.

How to use it:

1. Call `redact` once per free-text field, before any escaping or formatting.
   Validated values (the PR URL, relative paths, the cited standards file, a test
   cwd) are never passed to it: there is nothing local in them to remove, and
   rewriting them could only corrupt them.
2. Call `hits` on every text that is about to be published. It undoes Markdown
   and HTML escapes before looking, and returns what is still local: the root in
   any spelling, and any foreign local path that the caller did not allow. A
   non-empty result means do not publish.

Where a path starts. At the start of the text or after whitespace or one of
`( [ { < " ' ` | = , ; :` or a typographic opening quote (“ ‘ «), then optionally a run of Markdown emphasis markers
(`_`, `*`) and then optionally `file://` or `file://localhost` (any case), a
short option glued to the path (`-I`, `-L`, or `\\-I` as Markdown escapes it) or
a shell redirection (`>`, `>>`, `2>`, `&>`). A redirection also opens a path
glued to the word before it (`x>/p`). Anything else before the slash means the
slash continues something else: a URL path (github.com/demo/app), a relative
path (src/app, src\\/app) or a word (c++/app, service_/pull).

Local URIs. `file://localhost`, `vscode://file/abs`, the SQLite dialects with
four slashes (`sqlite:////abs/x.db`; three slashes is a relative database) and
any other scheme with an empty authority and an absolute path (`file:///abs`,
`git+file:///abs`, `unix:///abs`) name a file on this machine: the path after
them is a path start.

Remote URLs. From a scheme with an authority, other than the local URIs, to
the first whitespace, one of `< > " ' ` | ;`, or a `)` or `]` the URL did not
open (https://host/?next=/app/x), a root that lies wholly inside is part of the
URL and is neither rewritten nor reported. Balanced parentheses and brackets
belong to the URL, and so does a `;` inside a Markdown link destination. The foreign
prefixes below are still reported there.

Where the root ends. At `/`, the end of the text, whitespace, one of
`) ] } < > " ' ` | , ;`, a typographic closing quote (” ’ »), or a run of `. : ! ? _ *` followed by one of those.
Any other character continues the name: /app-old, /app_old, /app.v2, /app_/x
and /app__old/x are other directories.

What the redactor writes. `/root/rest` becomes `rest`, a relative path. After
`file://`, a short option or a redirection it becomes `{repo}/rest`, so the URI,
the option or the redirection keeps its shape. The root alone becomes `{repo}`,
which Markdown shows as written.

Spellings of the root. Its absolute and resolved forms after expanding `~`,
the form without `/private` where the system resolves both to one place
(/tmp, /var and /etc on macOS), and its `~` form when it
lies below the home directory. Whitespace inside the root matches any
whitespace run, so line folding cannot hide it.

Long roots. A root below /Users/, /home/, /Volumes/ or the home directory
names a person. After the rules above, every remaining occurrence of it as a
substring, anywhere in the text, becomes `{repo}`: its real, resolved and `~`
forms and each one as written inside a URL (`%20` for a space). The only
exception is a PR URL (https://host/owner/repo/pull/n). The detector reports any
such occurrence, so a way of writing a path these rules do not know cannot hide
a long root. The cost: a sibling directory that starts with the root's name
(/home/ana/repoX) is rewritten too. A short root (/app, /work/app) keeps only the
start rule, and its limits above stay. For a long root, the detector also
looks in the text as other encodings would show it: percent and `+` (a URL
query value with `%2F`), Git's octal quoting of non-ASCII names, JSON's
`\\/` and `\\uXXXX`, HTML entities and Markdown escapes. It does not need to know
where such a form sits to fail closed; the redactor only covers the forms
listed above, so any other one blocks the publication instead of leaking.

Foreign local paths. A path start followed by /Users/, /home/, /private/,
/tmp/, /var/folders/, /Volumes/ or ~/, and any absolute path after a local URI.
A caller may allow a foreign path it cites on purpose by its exact spelling,
which does not cover its descendants nor, inside backticks, quotes or
parentheses, a longer name; the root is never allowed.

Known limit. The final check reads the published text, so a validated relative
path whose name holds an opener or a redirection followed by the root (a file
named `docs/x >/app/y`) makes it fail closed rather than pass, and the same
name written as free text is rewritten as if the operator were a redirection.
An apostrophe ends a remote URL.
"""
from __future__ import annotations

from bisect import bisect_right
import html
import os
import re
from urllib.parse import quote, unquote_plus


PLACEHOLDER = '{repo}'
MAX_HITS = 20
OPENERS = '([{<"\'`|=,;:“‘«'
CLOSERS = ')]}<>"\'`|,;”’»'
TRAILING = '.:!?_*'
FOREIGN_PREFIXES = ('Users', 'home', 'private', 'tmp', 'var/folders', 'Volumes')
MACOS_PRIVATE = ('/private/tmp', '/private/var', '/private/etc')
# A root below these, or below the home directory, is long and personal: it is removed and checked
# as a substring anywhere in the text, not only where a path starts.
LONG_PREFIXES = ('/Users/', '/home/', '/Volumes/')
# The validated PR URL is the only text a long root is never removed from.
_PR_URL = re.compile(r'https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9][0-9]*/?')

_CLOSE_CLASS = '[\\s' + re.escape(CLOSERS) + ']'
_NAME = '[^\\s' + re.escape(CLOSERS) + ']'
_ANCHOR = '(?:^|(?<=[\\s' + re.escape(OPENERS) + ']))'
_REDIRECT = '[0-9&]?>>?'
# URIs that name a file on this machine: file://localhost, the editor links vscode://file/abs, the
# SQLite dialects (four slashes for an absolute path: sqlite:////abs/db) and any other scheme with an
# empty authority and an absolute path (file:///abs, git+file:///abs, unix:///abs).
_LOCAL_URI = ('(?i:file://localhost|vscode(?:-insiders)?://file|sqlite(?:\\+[a-z0-9]+)?:///(?=/)'
              '|(?!sqlite(?:\\+[a-z0-9]+)?://)[a-z][a-z0-9+.-]*://(?=/))')
# After a start: emphasis, then a local URI, a short option (also as Markdown escaped it, \-I) or a
# redirection. A redirection also opens a path glued to a word (x>/p).
_LEAD = ('(?:' + _ANCHOR + '(?P<emph>[_*]*)'
         '(?P<kind>' + _LOCAL_URI + '|\\\\?-[A-Za-z]|' + _REDIRECT + ')?'
         '|(?<=\\S)(?P<redir>' + _REDIRECT + '))')
_END = '(?=$|/|' + _CLOSE_CLASS + '|[' + re.escape(TRAILING) + ']+(?:$|' + _CLOSE_CLASS + '))'
_TOKEN = re.compile(_NAME + '*')
_FOREIGN = re.compile(_LEAD + '(?P<path>(?:/(?:' + '|'.join(re.escape(p) for p in FOREIGN_PREFIXES) + ')/|~/)'
                      + _NAME + '*)')
_FILE_URI = re.compile(_ANCHOR + '[_*]*' + _LOCAL_URI + '(?P<path>/' + _NAME + '*)')
# Remote: a scheme with an authority, other than the local URIs above.
_REMOTE_SCHEME = re.compile(r'(?i)(?<![A-Za-z0-9+.-])(?!file://|vscode(?:-insiders)?://file/)'
                            r'[a-z][a-z0-9+.-]*://(?!/)')
# A remote URL ends at whitespace, a quote, a shell separator, or a ) or ] it did not open itself
# (balanced ones belong to it: a path with parentheses, an IPv6 authority).
_URL_STOP = re.compile('[\\s' + re.escape('()[]<>"\'`|;') + ']')
_LINK_DESTINATION = re.compile(r'\]\(<?$')
_DELIMITED = {'`': '`', '"': '"', "'": "'", '(': ')', '<': '>', '[': ']', '“': '”', '‘': '’', '«': '»'}
_SYMMETRIC = '`"\''
_LINK_TITLE = re.compile(r'\s+(?:"[^"]*"|\'[^\']*\'|\([^)]*\))\s*\)')
# An allowed path ends like a name ends; a slash would continue it into a descendant.
_ALLOWED_END = re.compile('$|' + _CLOSE_CLASS + '|[' + re.escape(TRAILING) + ']+(?:$|' + _CLOSE_CLASS + ')')


def root_spellings(local_root: str | None) -> list[str]:
    """Every spelling of the checkout root worth looking for, longest first; [] for no root or `/`."""
    if not local_root or not isinstance(local_root, str):
        return []
    expanded = os.path.expanduser(local_root)  # a literal ~ would otherwise resolve under the cwd
    spellings = set()
    for candidate in (os.path.abspath(expanded), os.path.realpath(expanded)):
        candidate = candidate.rstrip('/')
        if len(candidate) > 1:
            spellings.add(candidate)
            for private in MACOS_PRIVATE:
                alias = candidate[len('/private'):]
                # Only where the system makes them one place, as macOS does with /tmp and /private/tmp.
                if (candidate == private or candidate.startswith(private + '/')) and \
                        os.path.realpath(alias) == os.path.realpath(candidate):
                    spellings.add(alias)
    home = os.path.realpath(os.path.expanduser('~')).rstrip('/'), os.path.expanduser('~').rstrip('/')
    for candidate in list(spellings):
        for prefix in home:
            if len(prefix) > 1 and candidate.startswith(prefix + '/'):  # a bare ~ would match prose
                spellings.add('~' + candidate[len(prefix):])
    return sorted(spellings, key=len, reverse=True)


def _is_long(spellings) -> bool:
    homes = {os.path.expanduser('~').rstrip('/'), os.path.realpath(os.path.expanduser('~')).rstrip('/')}
    return any(spelling.startswith(LONG_PREFIXES) or spelling.startswith('~/') or
               any(len(home) > 1 and spelling.startswith(home + '/') for home in homes)
               for spelling in spellings)


def _pattern(spellings) -> str:
    """The spellings as one alternation, longest first; whitespace in a root matches any whitespace run."""
    return '|'.join(''.join('\\s+' if run.isspace() else re.escape(run) for run in re.findall(r'\s+|\S', spelling))
                    for spelling in sorted(spellings, key=len, reverse=True))


def _outside_pr_urls(text, matches):
    """The matches not wholly inside a PR URL; one that runs past the URL is not protected by it."""
    spans = [match.span() for match in _PR_URL.finditer(text)]
    for match in matches:
        if not any(start <= match.start() and match.end() <= end for start, end in spans):
            yield match


def _decoded(text: str) -> list[str]:
    """The text as other encodings would show it, for the long-root check only: percent and + (URL
    query values, %2F included), Git's octal quoting of non-ASCII names, and JSON's \\uXXXX. Markdown
    escapes (JSON's \\/ among them) and HTML entities are undone by plain_text before this."""
    url = unquote_plus(text)
    git = re.sub(r'(?:\\[0-3][0-7]{2})+',
                 lambda m: bytes(int(o, 8) for o in m.group().split('\\')[1:]).decode('utf-8', 'replace'), text)
    json_text = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), text)
    return [url, git, json_text, unquote_plus(json_text), unquote_plus(git)]


def plain_text(text: str) -> str:
    """Published Markdown with its escapes undone, so an escaped root is still visible to `hits`."""
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'\\([!-/:-@\[-`{-~])', r'\1', text)  # CommonMark backslash escapes
    return html.unescape(text)


def _remote_spans(text: str) -> list[tuple[int, int]]:
    """From each remote URL scheme to where that URL ends, in order; each character is read once."""
    spans = []
    for match in _REMOTE_SCHEME.finditer(text):
        if spans and match.start() < spans[-1][1]:
            continue  # a URL inside the query of another: already covered
        # In a Markdown link destination a ; belongs to the URL (a path parameter); elsewhere it
        # separates shell commands.
        in_link = bool(_LINK_DESTINATION.search(text, max(0, match.start() - 3), match.start()))
        spans.append((match.start(), _url_end(text, match.end(), in_link)))
    return spans


def _url_end(text: str, position: int, in_link: bool = False) -> int:
    depth = {'(': 0, '[': 0}
    while True:
        stop = _URL_STOP.search(text, position)
        if stop is None:
            return len(text)
        char = stop.group()
        if char == ';' and in_link:
            pass
        elif char in depth:
            depth[char] += 1
        elif char in ')]' and depth['(' if char == ')' else '['] > 0:
            depth['(' if char == ')' else '['] -= 1
        else:
            return stop.start()
        position = stop.end()


def _run_before(text: str, end: int) -> str:
    start = end
    while start > 0 and text[start - 1] == '`':
        start -= 1
    return text[start:end]


def _citation_closer(text: str, lead: int):
    """The closer of the delimited citation a path at lead belongs to, or None when it is not delimited."""
    if lead <= 0:
        return None
    for end in (lead, lead - 1):  # right before the path, or before a code span's padding space
        if end == lead - 1 and text[end:lead] != ' ':
            continue
        if end > 0 and text[end - 1] == '`':
            return _run_before(text, end)  # a code span closes with a run of the same length
    if text[lead - 1] in _DELIMITED:
        return _DELIMITED[text[lead - 1]]
    start = lead
    while start > 0 and lead - start < 256 and not text[start - 1].isspace():
        start -= 1
    # The innermost delimiter still open in the word: `"--file=/x"` closes at the quote, and a code
    # span already closed before = (`VAR`=/x) does not count.
    prefix, best, closer = text[start:lead], -1, None
    runs = {}
    for run in re.finditer('`+', prefix):
        runs.setdefault(len(run.group()), []).append(run.start())
    for length, positions in runs.items():  # a code span opened by a run still open in the word
        if len(positions) % 2 == 1 and positions[-1] > best:
            best, closer = positions[-1], '`' * length
    for opener, close in _DELIMITED.items():
        if opener == '`':
            continue
        if opener in _SYMMETRIC:
            is_open = prefix.count(opener) % 2 == 1
        else:
            is_open = prefix.count(opener) > prefix.count(close)
        if is_open and prefix.rfind(opener) > best:
            best, closer = prefix.rfind(opener), close
    return closer


def _inside(spans, start, end):
    """True when start..end lies wholly inside one remote URL."""
    index = bisect_right(spans, (start, float('inf'))) - 1
    return index >= 0 and spans[index][0] < start and end <= spans[index][1]


class LocalPaths:
    """The redactor and the detector for one checkout root and one list of allowed foreign paths."""

    def __init__(self, local_root: str | None = None, allowed=()):
        self.spellings = root_spellings(local_root)
        self.allowed = sorted({item for item in allowed or () if isinstance(item, str) and item},
                              key=len, reverse=True)
        self._root = self._anywhere = None
        if self.spellings:
            self._root = re.compile(_LEAD + '(?P<root>' + _pattern(self.spellings) + ')'
                                    '(?:(?P<slash>/)(?=' + _NAME + ')|' + _END + ')')
        if _is_long(self.spellings):
            # Real, resolved and ~ forms, plus each as it is written inside a URL (%20 for a space).
            forms = set(self.spellings) | {quote(spelling, safe='/~') for spelling in self.spellings}
            self._anywhere = re.compile(_pattern(forms))

    def _roots(self, text):
        """The root matches that are local paths, not part of a remote URL."""
        if self._root is None:
            return
        spans = _remote_spans(text)
        for match in self._root.finditer(text):
            if not _inside(spans, match.start('root'), match.end('root')):
                yield match

    def redact(self, text: str) -> str:
        """Free text with every occurrence of the root removed; call it before escaping or formatting."""
        if self._root is None or not isinstance(text, str):
            return text
        parts, last = [], 0
        for match in self._roots(text):
            kind = match.group('kind') or match.group('redir') or ''
            lead = (match.group('emph') or '') + kind
            if match.group('slash'):
                lead += PLACEHOLDER + '/' if kind else ''
            else:
                lead += PLACEHOLDER
            parts.append(text[last:match.start()] + lead)
            last = match.end()
        text = ''.join(parts) + text[last:]
        if self._anywhere is not None:
            # A long root is removed wherever it is: inside a URL, glued to a word, after a scheme.
            parts, last = [], 0
            for match in _outside_pr_urls(text, self._anywhere.finditer(text)):
                parts.append(text[last:match.start()] + PLACEHOLDER)
                last = match.end()
            text = ''.join(parts) + text[last:]
        return text

    def _allowed_at(self, text, position, lead):
        """The allowed path written at position, ending where that citation ends, or None.

        Inside backticks, quotes, parentheses or brackets the citation ends at its closer, so a short
        allowed path does not cover a longer name with a space (`/tmp/manual final.md`). The opener
        is the one right before the path, after a padded code span's space, or the one that opens
        the word the path is glued to ("--file=/tmp/x y"). A link may carry a title after its
        destination.
        """
        closer = _citation_closer(text, lead)
        # A title may follow only a link destination: ](/path "Title").
        link = closer == ')' and lead >= 2 and text[lead - 2:lead] == ']('
        for item in self.allowed:
            if not text.startswith(item, position):
                continue
            after = position + len(item)
            if closer is not None:
                tail = text[after:after + 64]
                padding = ' ?' if closer.startswith('`') else ''  # a padded code span closes after a space
                exact = '(?!`)' if closer.startswith('`') else ''
                if re.match('[_*]*' + padding + re.escape(closer) + exact, tail) or (
                        link and _LINK_TITLE.match(text, after)):
                    return item
            elif _ALLOWED_END.match(text, after):
                return item
        return None

    def hits(self, text: str) -> list[str]:
        """What is still local in a text about to be published: the root, then unallowed foreign paths.

        Stops at MAX_HITS: a longer list would not change the verdict.
        """
        text = plain_text(text)
        found, seen, starts = [], set(), set()

        def add(token):
            if token not in seen:
                seen.add(token)
                found.append(token)
            return len(found) >= MAX_HITS

        for match in self._roots(text):
            starts.add(match.start('root'))
            # The root itself may hold whitespace; the rest of its path ends at the first one.
            if add((match.group('root') + _TOKEN.match(text, match.end('root')).group()).rstrip(TRAILING)):
                return found
        if self._anywhere is not None:
            for match in _outside_pr_urls(text, self._anywhere.finditer(text)):
                starts.add(match.start())
                if add((match.group() + _TOKEN.match(text, match.end()).group()).rstrip(TRAILING)):
                    return found
            # Fail closed on a long root written in another encoding; where it sits does not matter.
            for variant in _decoded(text):
                if variant == text:
                    continue
                for match in _outside_pr_urls(variant, self._anywhere.finditer(variant)):
                    if add((match.group() + _TOKEN.match(variant, match.end()).group()).rstrip(TRAILING)):
                        return found
        for pattern in (_FOREIGN, _FILE_URI):
            for match in pattern.finditer(text):
                position = match.start('path')
                if position in starts or self._allowed_at(text, position, match.start()):
                    continue
                starts.add(position)
                if add(match.group('path').rstrip(TRAILING)):
                    return found
        return found
