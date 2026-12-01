#!/usr/bin/env python3
"""Read-only map of which CODING_STANDARDS.md files govern which paths.

`resolve --repo ROOT` maps the chosen root: its own standards file, the
standards of every submodule listed in `.gitmodules` (recursively, for the
initialized ones) and the routing table of each standards file. With paths
(`--path P`, repeatable, or `--paths-from FILE|-`, one per line) it also says
which files govern each path: every CODING_STANDARDS.md in the path's
directories from the root down, plus the files a routing table sends that
path to, general first.

A routing table row is a Markdown table row whose first cell holds a
backticked path prefix and whose second cell holds a backticked `.md` path,
relative to the file that holds the table. Headings become citable sections
with their GitHub anchors.

Output is JSON with paths, headings and fixed problem codes, never file
bodies. Nothing is written, no hook or filter runs, no remote is reached and
submodules are never initialized: an absent one is reported, not guessed.
Python 3.10+, Git, macOS/Linux.
"""
import argparse
import json
import os
from pathlib import PurePosixPath
import re
import stat
import subprocess
import sys
import unicodedata

NAME = 'CODING_STANDARDS.md'
AGENT_FILES = ('AGENTS.md', 'CLAUDE.md')
MAX_FILE_BYTES = 256 * 1024  # bytes read from one standards or agent file
MAX_PATHS = 2000  # paths resolved in one call
MAX_REPOSITORIES = 128  # repositories mapped
MAX_DEPTH = 16  # submodule nesting followed
GIT_SECONDS = 10
GIT = ['git', '--no-pager', '--no-optional-locks', '-c', 'core.fsmonitor=',
       '-c', 'core.hooksPath=' + os.devnull, '-c', 'protocol.allow=never']
FENCE = re.compile(r'^\s*(```|~~~)')
HEADING = re.compile(r'^(#{1,4})\s+(.*?)\s*#*\s*$')
ROW = re.compile(r'^\s*\|(.*)\|\s*$')
TICKED = re.compile(r'`([^`]+)`')
LIMITS = ['ONLY_CODING_STANDARDS_MD_AT_DIRECTORY_LEVEL_AND_ROUTED_FILES',
          'ABSENT_SUBMODULES_NOT_READ', 'RULE_CONTENT_NOT_INTERPRETED']


class CheckError(Exception):
    """Only fixed codes cross the CLI boundary."""


def _git(root, args):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, LC_ALL='C')
    try:
        proc = subprocess.run(GIT + ['-C', root, *args], capture_output=True, env=env,
                              stdin=subprocess.DEVNULL, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CheckError('GIT_UNAVAILABLE') from exc
    return proc.returncode, proc.stdout.decode('utf-8', 'replace')


def _clean(path):
    """A repository-relative POSIX path, or None if it leaves the root."""
    text = str(path).strip().replace('\\', '/')
    if not text or '\x00' in text or text.startswith('/'):
        return None
    parts = [part for part in PurePosixPath(text).parts if part != '.']
    if any(part == '..' for part in parts):
        return None
    return '/'.join(parts)


def _join(*parts):
    return '/'.join(part for part in parts if part)


def _read(root, relative):
    """Return text of a regular, non-symlinked file, '' if absent, None if unsafe."""
    full = os.path.join(root, relative)
    try:
        info = os.lstat(full)
    except FileNotFoundError:
        return ''
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    try:
        fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(MAX_FILE_BYTES)
    except OSError:
        return None
    return raw.decode('utf-8', 'replace')


def _exists(root, relative):
    try:
        return stat.S_ISREG(os.lstat(os.path.join(root, relative)).st_mode)
    except OSError:
        return False


def slug(heading):
    """GitHub heading anchor: lowercase, drop punctuation, spaces become hyphens."""
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', heading).replace('`', '')
    text = unicodedata.normalize('NFC', text).lower()
    kept = [char for char in text if char in '-_ ' or unicodedata.category(char)[0] in 'LNM']
    return ''.join(kept).replace(' ', '-')


def parse_standards(text, file_dir):
    """Sections (title, anchor) and routing rows from a standards file body."""
    sections, routes, seen, fenced = [], [], {}, False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        heading = HEADING.match(line)
        if heading:
            base = slug(heading.group(2))
            count = seen.get(base, 0)
            seen[base] = count + 1
            sections.append({'title': heading.group(2), 'anchor': base if count == 0 else f'{base}-{count}'})
            continue
        row = ROW.match(line)
        if not row:
            continue
        cells = row.group(1).split('|')
        if len(cells) < 2:
            continue
        prefix = TICKED.findall(cells[0])
        target = [item for item in TICKED.findall(cells[1]) if item.endswith('.md')]
        if not prefix or not target:
            continue
        clean_prefix = _clean(_join(file_dir, prefix[0].rstrip('/')))
        clean_target = _clean(_join(file_dir, target[0]))
        if clean_prefix is None or clean_target is None or not clean_prefix:
            routes.append({'path': prefix[0], 'standard': target[0], 'valid': False})
            continue
        when = cells[-1].strip() if len(cells) >= 3 else ''
        routes.append({'path': clean_prefix, 'standard': clean_target, 'when': when, 'valid': True})
    return sections, routes


class Mapper:
    def __init__(self, root):
        self.root = root
        self.repositories = []  # {'path', 'initialized', 'parent'}
        self.files = {}  # relative file -> record
        self.problems = []
        self.truncated = []

    def problem(self, code, **fields):
        item = {'code': code, **fields}
        if item not in self.problems:
            self.problems.append(item)

    def map_repositories(self, relative='', parent=None, depth=0):
        if len(self.repositories) >= MAX_REPOSITORIES or depth > MAX_DEPTH:
            if 'REPOSITORIES' not in self.truncated:
                self.truncated.append('REPOSITORIES')
            return
        here = os.path.join(self.root, relative) if relative else self.root
        initialized = relative == '' or os.path.lexists(os.path.join(here, '.git'))
        self.repositories.append({'path': relative or '.', 'parent': parent, 'initialized': initialized})
        if not initialized or not _exists(here, '.gitmodules'):
            return
        code, out = _git(here, ['config', '--file', '.gitmodules', '--null', '--get-regexp', r'^submodule\..*\.path$'])
        if code not in (0, 1):
            self.problem('GITMODULES_UNREADABLE', repository=relative or '.')
            return
        for entry in out.split('\0'):
            if '\n' not in entry:
                continue
            child = _clean(entry.split('\n', 1)[1])
            if child is None:
                self.problem('SUBMODULE_PATH_INVALID', repository=relative or '.')
                continue
            self.map_repositories(_join(relative, child), relative or '.', depth + 1)

    def submodule_state(self):
        return {item['path']: item['initialized'] for item in self.repositories if item['path'] != '.'}

    def load(self, relative):
        """Record a standards file once; None if it is absent or unsafe."""
        if relative in self.files:
            return self.files[relative]
        text = _read(self.root, relative)
        if text is None:
            self.problem('STANDARDS_FILE_UNSAFE', file=relative)
            self.files[relative] = None
            return None
        if text == '':
            self.files[relative] = None
            return None
        directory = str(PurePosixPath(relative).parent)
        sections, routes = parse_standards(text, '' if directory == '.' else directory)
        record = {'file': relative, 'repository': self.repository_of(relative), 'sections': sections,
                  'routing': [route for route in routes if route['valid']], 'applies_to': []}
        if len(text.encode('utf-8')) >= MAX_FILE_BYTES:
            self.problem('STANDARDS_FILE_TRUNCATED', file=relative)
        for route in routes:
            if not route['valid']:
                self.problem('ROUTE_INVALID', file=relative, route=route['path'])
        for route in record['routing']:
            del route['valid']
        self.files[relative] = record
        return record

    def repository_of(self, relative):
        best = '.'
        for item in self.repositories:
            path = item['path']
            if path != '.' and (relative == path or relative.startswith(path + '/')) and len(path) > len(best if best != '.' else ''):
                best = path
        return best

    def absent_submodule(self, relative):
        """The uninitialized submodule that contains relative, if any."""
        for path, initialized in self.submodule_state().items():
            if not initialized and (relative == path or relative.startswith(path + '/')):
                return path
        return None

    def governing(self, relative, is_dir):
        """Standards files for one path, general first, and why some may be unknown."""
        parts = relative.split('/') if relative else []
        directories = [''] + ['/'.join(parts[:i]) for i in range(1, len(parts))]
        if is_dir and relative:
            directories.append(relative)
        found, unknown = [], None
        for directory in directories:
            absent = self.absent_submodule(directory) if directory else None
            if absent:
                unknown = absent
                break
            record = self.load(_join(directory, NAME))
            if record:
                found.append(record['file'])
        for file in list(found):
            for route in self.files[file]['routing']:
                prefix = route['path']
                if relative == prefix or relative.startswith(prefix + '/'):
                    target = route['standard']
                    if self.absent_submodule(target):
                        unknown = unknown or self.absent_submodule(target)
                    elif self.load(target):
                        if target not in found:
                            found.append(target)
                    else:
                        self.problem('ROUTE_TARGET_MISSING', file=file, target=target)
        return found, unknown


def resolve(root, paths=None):
    if not os.path.isdir(root):
        raise CheckError('REPO_NOT_FOUND')
    code, top = _git(root, ['rev-parse', '--show-toplevel'])
    if code != 0 or not top.strip():
        raise CheckError('GIT_REPOSITORY_REQUIRED')
    # Paths are relative to the repository root even when --repo names a subfolder.
    root = os.path.realpath(top.strip())
    mapper = Mapper(root)
    mapper.map_repositories()
    # Map mode: every repository's own file and the routes declared in them.
    for item in mapper.repositories:
        if not item['initialized']:
            continue
        repo = '' if item['path'] == '.' else item['path']
        record = mapper.load(_join(repo, NAME))
        if record is None and item['path'] != '.' and mapper.files.get(NAME):
            mapper.problem('REPOSITORY_WITHOUT_STANDARDS', repository=item['path'])
        if record:
            agent_text = ''.join(_read(root, _join(repo, name)) or '' for name in AGENT_FILES)
            if NAME not in agent_text:
                mapper.problem('AGENTS_POINTER_MISSING', repository=item['path'])
    for file in [file for file, record in list(mapper.files.items()) if record]:
        record = mapper.files[file]
        routed = {route['path'] for route in record['routing']}
        for route in record['routing']:
            if mapper.absent_submodule(route['standard']):
                mapper.problem('ROUTE_TARGET_UNVERIFIED', file=file, target=route['standard'],
                               submodule=mapper.absent_submodule(route['standard']))
            elif not mapper.load(route['standard']):
                mapper.problem('ROUTE_TARGET_MISSING', file=file, target=route['standard'])
        # A file that routes anything must route every direct submodule of its repository.
        if routed:
            for item in mapper.repositories:
                if item['parent'] == record['repository'] and not any(
                        item['path'] == prefix or item['path'].startswith(prefix + '/') for prefix in routed):
                    mapper.problem('SUBMODULE_NOT_ROUTED', file=file, submodule=item['path'])
    root_record = mapper.files.get(NAME)
    if root_record and not root_record['routing'] and any(item['parent'] == '.' for item in mapper.repositories):
        mapper.problem('ROUTING_TABLE_MISSING', file=NAME)
    # A submodule opened on its own: the parent's common rules exist but this map cannot see them.
    code, superproject = _git(root, ['rev-parse', '--show-superproject-working-tree'])
    if code == 0 and superproject.strip() and _exists(superproject.strip(), NAME):
        mapper.problem('PARENT_STANDARDS_NOT_READ')
    absent = [item['path'] for item in mapper.repositories if not item['initialized']]
    for path in absent:
        mapper.problem('SUBMODULE_NOT_INITIALIZED', submodule=path)
    result_paths = []
    if paths is not None:
        if len(paths) > MAX_PATHS:
            mapper.truncated.append('PATHS')
            paths = paths[:MAX_PATHS]
        for raw in paths:
            relative = _clean(raw)
            if relative is None:
                mapper.problem('PATH_INVALID')
                continue
            is_dir = os.path.isdir(os.path.join(root, relative)) or relative in mapper.submodule_state()
            found, unknown = mapper.governing(relative, is_dir)
            for file in found:
                if relative not in mapper.files[file]['applies_to']:
                    mapper.files[file]['applies_to'].append(relative)
            entry = {'path': relative, 'repository': mapper.repository_of(relative), 'standards': found}
            if unknown:
                entry['unknown'] = 'SUBMODULE_NOT_INITIALIZED'
                entry['submodule'] = unknown
            elif not found:
                entry['unknown'] = 'NO_STANDARDS'
            elif not any(mapper.files[file]['repository'] == entry['repository'] for file in found) \
                    and entry['repository'] != '.':
                entry['note'] = 'REPOSITORY_WITHOUT_STANDARDS'
            result_paths.append(entry)
    files = [record for record in mapper.files.values() if record]
    output = {'found': bool(files), 'files': files,
              'repositories': mapper.repositories, 'problems': mapper.problems,
              'truncated': mapper.truncated, 'limits': LIMITS}
    if paths is not None:
        output['paths'] = result_paths
    return output


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CheckError('ARGUMENTS_INVALID')


def main(argv=None):
    try:
        parser = _Parser(description=__doc__)
        parser.add_argument('action', choices=('resolve',))
        parser.add_argument('--repo', required=True)
        parser.add_argument('--path', action='append')
        parser.add_argument('--paths-from')
        args = parser.parse_args(argv)
        paths = None
        if args.path or args.paths_from:
            paths = list(args.path or [])
            if args.paths_from:
                stream = sys.stdin if args.paths_from == '-' else open(args.paths_from, encoding='utf-8')
                with stream:
                    paths.extend(line.rstrip('\n') for line in stream.read(4 * 1024 * 1024).splitlines() if line.strip())
        print(json.dumps(resolve(args.repo, paths), ensure_ascii=False, sort_keys=True))
        return 0
    except CheckError as exc:
        print(json.dumps({'error': str(exc)}))
        return 2
    except (OSError, ValueError, UnicodeError):
        print(json.dumps({'error': 'INPUT_INVALID'}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
