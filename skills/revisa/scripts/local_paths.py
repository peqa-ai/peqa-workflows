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
`( [ { < " ' ` | = , ; :`, then optionally a run of Markdown emphasis markers
(`_`, `*`) and then optionally `file://` (any case) or a short option glued to
the path (`-I`, `-L`). Anything else before the slash means the slash continues
something else: a URL (github.com/demo/app), a relative path (src/app) or a word
(c++/app, service_/pull). `>` is not a start, so `<repo>/x` never looks local.

Where the root ends. At `/`, the end of the text, whitespace, one of
`) ] } < > " ' ` | , ;`, or a run of `. : ! ? _ *` followed by one of those.
Any other character continues the name: /app-old, /app_old, /app.v2, /app_/x
and /app__old/x are other directories.

What the redactor writes. `/root/rest` becomes `rest`, a relative path. After
`file://` or a short option it becomes `<repo>/rest`, so the URI or the option
keeps its shape. The root alone becomes `<repo>`.

Spellings of the root. Its absolute and resolved forms after expanding `~`,
and its `~/` form when it lies under the home directory. Whitespace inside the
root matches any whitespace run, so line folding cannot hide it.

Foreign local paths. A path start followed by /Users/, /home/, /private/,
/tmp/, /var/folders/, /Volumes/ or ~/.
"""
from __future__ import annotations

import html
import os
import re


PLACEHOLDER = '<repo>'
MAX_HITS = 20
OPENERS = '([{<"\'`|=,;:'
CLOSERS = ')]}<>"\'`|,;'
TRAILING = '.:!?_*'
FOREIGN_PREFIXES = ('Users', 'home', 'private', 'tmp', 'var/folders', 'Volumes')

_CLOSE_CLASS = '[\\s' + re.escape(CLOSERS) + ']'
_LEAD = ('(?:^|(?<=[\\s' + re.escape(OPENERS) + ']))'
         '(?P<emph>[_*]*)'
         '(?P<kind>(?i:file)://|-[A-Za-z])?')
_END = '(?=$|/|' + _CLOSE_CLASS + '|[' + re.escape(TRAILING) + ']+(?:$|' + _CLOSE_CLASS + '))'
_TOKEN = re.compile('[^\\s' + re.escape(CLOSERS) + ']*')
_FOREIGN = re.compile(_LEAD + '(?P<path>(?:/(?:' + '|'.join(re.escape(p) for p in FOREIGN_PREFIXES) + ')/|~/)'
                      '[^\\s' + re.escape(CLOSERS) + ']*)')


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
    home = os.path.expanduser('~').rstrip('/')
    if len(home) > 1:
        for candidate in list(spellings):
            if candidate.startswith(home + '/'):
                spellings.add('~' + candidate[len(home):])
    return sorted(spellings, key=len, reverse=True)


def plain_text(text: str) -> str:
    """Published Markdown with its escapes undone, so an escaped root is still visible to `hits`."""
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'\\([!-/:-@\[-`{-~])', r'\1', text)  # CommonMark backslash escapes
    return html.unescape(text)


def _trim(token: str) -> str:
    return token.rstrip(TRAILING)


class LocalPaths:
    """The redactor and the detector for one checkout root and one list of allowed foreign paths."""

    def __init__(self, local_root: str | None = None, allowed=()):
        self.spellings = root_spellings(local_root)
        self.allowed = {_trim(item) for item in allowed or () if isinstance(item, str) and item}
        self._root = None
        if self.spellings:
            alternatives = '|'.join(''.join('\\s+' if run.isspace() else re.escape(run)
                                            for run in re.findall(r'\s+|\S', spelling))
                                    for spelling in self.spellings)
            self._root = re.compile(_LEAD + '(?P<root>' + alternatives + ')'
                                    '(?:(?P<slash>/)(?=[^\\s' + re.escape(CLOSERS) + '])|' + _END + ')')

    def redact(self, text: str) -> str:
        """Free text with every occurrence of the root removed; call it before escaping or formatting."""
        if self._root is None or not isinstance(text, str):
            return text

        def replace(match):
            lead = match.group('emph') + (match.group('kind') or '')
            if match.group('slash'):
                return lead + (PLACEHOLDER + '/' if match.group('kind') else '')
            return lead + PLACEHOLDER
        return self._root.sub(replace, text)

    def hits(self, text: str) -> list[str]:
        """What is still local in a text about to be published: the root, then unallowed foreign paths."""
        text = plain_text(text)
        found, starts = [], set()
        if self._root is not None:
            for match in self._root.finditer(text):
                starts.add(match.start('root'))
                # The root itself may hold whitespace; the rest of its path ends at the first one.
                token = _trim(match.group('root') + _TOKEN.match(text, match.end('root')).group())
                if token not in found:
                    found.append(token)
        for match in _FOREIGN.finditer(text):
            if match.start('path') in starts:
                continue
            token = _trim(match.group('path'))
            if token not in self.allowed and token not in found:
                found.append(token)
        return found[:MAX_HITS]
