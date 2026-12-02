#!/usr/bin/env python3
"""Read-only map of which CODING_STANDARDS.md files govern which paths.

`resolve --repo ROOT` maps the chosen root: its own standards file, the
standards of every submodule listed in `.gitmodules` (recursively, for the
initialized ones) and the routing table of each standards file. With paths
(`--path P`, repeatable, or `--paths-from FILE|-`, one per line, or NUL-separated
with `--null` as `git diff --name-only -z` writes it) it also says
which files govern each path: every CODING_STANDARDS.md in the path's
directories from the root down, plus the files a routing table sends that
path to, general first.

A routing table row is a Markdown table row whose first cell holds a
backticked path prefix and whose second cell holds a backticked `.md` path,
relative to the file that holds the table. Headings become citable sections
with their GitHub anchors.

`state` sums it up: `applies`, `none`, or `unknown` when a standard may exist
that this map could not read (an absent submodule, a symlinked path, a parent
seen only from a child). Output is JSON with paths, headings and fixed problem codes, never file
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
MAX_INPUT_BYTES = 4 * 1024 * 1024  # bytes read from --paths-from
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


def _git(root, args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, LC_ALL='C')
    try:
        proc = subprocess.run(GIT + ['-C', root, *args], capture_output=True, env=env, input=data,
                              stdin=None if data is not None else subprocess.DEVNULL, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CheckError('GIT_UNAVAILABLE') from exc
    return proc.returncode, proc.stdout.decode('utf-8', 'surrogateescape')


def _clean(path):
    """A repository-relative POSIX path, or None if it leaves the root."""
    text = str(path)  # literal: spaces and backslashes are valid in POSIX names
    if not text or '\x00' in text or text.startswith('/'):
        return None
    parts = [part for part in PurePosixPath(text).parts if part != '.']
    if any(part == '..' for part in parts):
        return None
    return '/'.join(parts)


def _join(*parts):
    return '/'.join(part for part in parts if part)


class _Unsafe(Exception):
    """A component of the path is a symlink or a special file."""


def _parent_fd(root, relative):
    """Directory descriptor that holds the last component, reached from root one
    component at a time without following symlinks. None if a directory is absent."""
    parts = relative.split('/') if relative else []
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            try:
                info = os.stat(part, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                os.close(fd)
                return None
            if stat.S_ISLNK(info.st_mode):
                raise _Unsafe()
            if not stat.S_ISDIR(info.st_mode):
                os.close(fd)
                return None
            try:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as exc:  # replaced by a symlink between the stat and the open
                raise _Unsafe() from exc
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _kind(root, relative):
    """'file', 'dir', 'other' or None for absent; raises _Unsafe for a symlink anywhere in the path."""
    if not relative:
        return 'dir'
    fd = _parent_fd(root, relative)
    if fd is None:
        return None
    try:
        info = os.stat(relative.rsplit('/', 1)[-1], dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    finally:
        os.close(fd)
    if stat.S_ISLNK(info.st_mode):
        raise _Unsafe()
    return 'file' if stat.S_ISREG(info.st_mode) else 'dir' if stat.S_ISDIR(info.st_mode) else 'other'


def _read(root, relative):
    """Text of a regular file reached without symlinks, '' if absent, None if unsafe."""
    raw = _read_bytes(root, relative)
    return None if raw is None else raw.decode('utf-8', 'replace')


def _read_bytes(root, relative):
    """Bytes of a regular file reached without symlinks, b'' if absent, None if unsafe."""
    try:
        kind = _kind(root, relative)
        if kind is None:
            return b''
        if kind != 'file':
            return None
        parent = _parent_fd(root, relative)
        if parent is None:
            return b''
        try:
            fd = os.open(relative.rsplit('/', 1)[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        finally:
            os.close(parent)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None
            raw = stream.read(MAX_FILE_BYTES + 1)  # one byte past the cap tells a cut file from a full one
    except (_Unsafe, OSError):
        return None
    return raw


def _exists(root, relative):
    try:
        return _kind(root, relative) == 'file'
    except (_Unsafe, OSError):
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
        self.unsafe = set()  # standards files that could not be read safely
        self.lost_maps = set()  # repositories ('' for the root) whose submodule map is incomplete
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
            self.lost_maps.add(relative)  # the child left out: only what is below it went unread
            return
        here = os.path.join(self.root, relative) if relative else self.root
        try:
            # A submodule reached through a symlink is never read: Git would follow it out of the root.
            initialized = relative == '' or (_kind(self.root, relative) == 'dir' and
                                             _kind(self.root, _join(relative, '.git')) in ('file', 'dir'))
        except (_Unsafe, OSError):
            self.problem('SUBMODULE_UNSAFE', submodule=relative)
            initialized = False
        self.repositories.append({'path': relative or '.', 'parent': parent, 'initialized': initialized})
        if not initialized:
            return
        # Read once through the no-symlink reader; Git parses those bytes, never the name again.
        gitmodules = _read_bytes(self.root, _join(relative, '.gitmodules'))
        if gitmodules is None or len(gitmodules) > MAX_FILE_BYTES:  # a cut manifest is a partial map
            self.problem('GITMODULES_UNREADABLE', repository=relative or '.')
            self.lost_maps.add(relative)
            return
        if not gitmodules:
            return
        code, out = _git(self.root, ['config', '--file', '-', '--null', '--get-regexp', r'^submodule\..*\.path$'],
                         data=gitmodules)
        if code not in (0, 1):
            self.problem('GITMODULES_UNREADABLE', repository=relative or '.')
            self.lost_maps.add(relative)
            return
        for entry in out.split('\0'):
            if '\n' not in entry:
                continue
            child = _clean(entry.split('\n', 1)[1])
            if child is None:
                self.problem('SUBMODULE_PATH_INVALID', repository=relative or '.')
                self.lost_maps.add(relative)
                continue
            self.map_repositories(_join(relative, child), relative or '.', depth + 1)

    def submodule_state(self):
        return {item['path']: item['initialized'] for item in self.repositories if item['path'] != '.'}

    def load(self, relative):
        """Record a standards file once; None if it is absent or unsafe."""
        if relative in self.files:
            return self.files[relative]
        raw = _read_bytes(self.root, relative)
        if raw is None:
            self.problem('STANDARDS_FILE_UNSAFE', file=relative)
            self.unsafe.add(relative)
            self.files[relative] = None
            return None
        if raw == b'':
            self.files[relative] = None
            return None
        # The cut is measured on the bytes read, never on re-encoded text: a byte in another encoding
        # is not a cut. A cut file is parsed only up to its last whole line, so no half heading or
        # half table row becomes a section or a route.
        cut = len(raw) > MAX_FILE_BYTES
        if cut:
            raw = raw[:MAX_FILE_BYTES]
            raw = raw[:max(raw.rfind(b'\n'), raw.rfind(b'\r')) + 1]  # LF, CRLF or CR-only line ends
        text = raw.decode('utf-8', 'replace')
        directory = str(PurePosixPath(relative).parent)
        sections, routes = parse_standards(text, '' if directory == '.' else directory)
        record = {'file': relative, 'repository': self.repository_of(relative), 'sections': sections,
                  'routing': [route for route in routes if route['valid']], 'applies_to': []}
        if cut:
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

    def lost_map(self, relative):
        """The repository with an incomplete submodule map that contains relative, if any.

        Anything below it may sit in a child the map never saw, so its standard is unknown.
        """
        for repo in sorted(self.lost_maps, key=len, reverse=True):
            if not repo or relative == repo or relative.startswith(repo + '/'):
                return repo or '.'
        return None

    def absent_submodule(self, relative):
        """The uninitialized submodule that contains relative, if any."""
        for path, initialized in self.submodule_state().items():
            if not initialized and (relative == path or relative.startswith(path + '/')):
                return path
        return None

    def check_route(self, file, target):
        """Report what is wrong with one routing row of file; the unknown code it implies, or None.

        The same check runs for every row of every standards file that was read, and for the rows
        that govern a queried path, so both see a lost map, an absent child or an unsafe target alike.
        """
        absent = self.absent_submodule(target)
        if absent:
            self.problem('ROUTE_TARGET_UNVERIFIED', file=file, target=target, submodule=absent)
            return 'SUBMODULE_NOT_INITIALIZED'
        if self.load(target):
            return None
        lost = self.lost_map(target)
        if lost:
            # Also for an unsafe target: the row's file and the lost map are what the caller can act on.
            self.problem('ROUTE_TARGET_UNVERIFIED', file=file, target=target, submodule_map=lost)
        if target in self.unsafe:
            return 'STANDARDS_FILE_UNSAFE'
        if lost:
            return 'SUBMODULE_MAP_INCOMPLETE'
        self.problem('ROUTE_TARGET_MISSING', file=file, target=target)
        return None

    def check_rows(self, checked):
        """Check every row of each standards file read so far and not yet in checked.

        A folder's file read while resolving one path has its other rows checked too, and so has a
        routed file, although only folder files route the paths below them.
        """
        while True:
            pending = [file for file, record in self.files.items() if record and file not in checked]
            if not pending:
                return
            for file in pending:
                checked.add(file)
                for route in self.files[file]['routing']:
                    self.check_route(file, route['standard'])

    def governing(self, relative, is_dir):
        """Standards files for one path, general first, and why some may be unknown.

        Order is by the depth of what each file governs: a folder's own file or a
        routing prefix. The most specific file comes last, whatever declared it.
        """
        parts = relative.split('/') if relative else []
        directories = [''] + ['/'.join(parts[:i]) for i in range(1, len(parts))]
        if is_dir and relative:
            directories.append(relative)
        ranked, unknown, submodule = [], None, None
        if self.absent_submodule(relative):
            directories = [directory for directory in directories
                           if not directory or not self.absent_submodule(directory)]
            unknown, submodule = 'SUBMODULE_NOT_INITIALIZED', self.absent_submodule(relative)

        def depth(path):
            return len(path.split('/')) if path else 0

        for directory in directories:
            absent = self.absent_submodule(directory) if directory else None
            if absent:
                unknown, submodule = unknown or 'SUBMODULE_NOT_INITIALIZED', submodule or absent
                break
            file = _join(directory, NAME)
            record = self.load(file)
            if record:
                ranked.append((depth(directory), len(ranked), file))
            elif file in self.unsafe:
                unknown = unknown or 'STANDARDS_FILE_UNSAFE'
        folder_files = {file for _, _, file in ranked}
        routed = {}  # routed-only target -> (depth of its deepest matching prefix, first sequence)
        for _, _, file in list(ranked):
            for route in self.files[file]['routing']:
                prefix = route['path']
                if relative == prefix or relative.startswith(prefix + '/'):
                    target = route['standard']
                    code = self.check_route(file, target)
                    if code:
                        if not unknown:
                            unknown = code
                            if code == 'SUBMODULE_NOT_INITIALIZED':
                                submodule = self.absent_submodule(target)
                    elif self.files.get(target):
                        if target in folder_files:
                            continue  # a folder's own file keeps its natural place
                        current = routed.get(target)
                        if current is None or depth(prefix) > current[0]:
                            routed[target] = (depth(prefix), current[1] if current else len(ranked) + len(routed))
        ranked.extend((place[0], place[1], target) for target, place in routed.items())
        found = [file for _, _, file in sorted(ranked)]
        return found, unknown, submodule


def resolve(root, paths=None, input_cut=False):
    if not os.path.isdir(root):
        raise CheckError('REPO_NOT_FOUND')
    code, top = _git(root, ['rev-parse', '--show-toplevel'])
    if code != 0 or not top.strip():
        raise CheckError('GIT_REPOSITORY_REQUIRED')
    # Paths are relative to the repository root even when --repo names a subfolder.
    root = os.path.realpath(top.strip())
    mapper = Mapper(root)
    if input_cut:
        mapper.truncated.append('INPUT')
    mapper.map_repositories()
    # Map mode: every repository's own file and the routes declared in them.
    for item in mapper.repositories:
        if not item['initialized']:
            continue
        repo = '' if item['path'] == '.' else item['path']
        record = mapper.load(_join(repo, NAME))
        if record is None and item['path'] != '.' and mapper.files.get(_join(
                '' if item['parent'] in (None, '.') else item['parent'], NAME)):
            mapper.problem('REPOSITORY_WITHOUT_STANDARDS', repository=item['path'])
        if record:
            agent_text = ''.join(_read(root, _join(repo, name)) or '' for name in AGENT_FILES)
            if NAME not in agent_text:
                mapper.problem('AGENTS_POINTER_MISSING', repository=item['path'])
    checked = set()
    mapper.check_rows(checked)
    for file in [file for file, record in list(mapper.files.items()) if record]:
        record = mapper.files[file]
        routed = {route['path'] for route in record['routing']}
        # A repository's own file routes each of its direct submodules by an exact row.
        if file != _join('' if record['repository'] == '.' else record['repository'], NAME):
            continue
        children = [item['path'] for item in mapper.repositories if item['parent'] == record['repository']]
        if children and not record['routing']:
            mapper.problem('ROUTING_TABLE_MISSING', file=file)
            continue
        for child in children:
            if child not in routed:
                mapper.problem('SUBMODULE_NOT_ROUTED', file=file, submodule=child)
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
            try:
                is_dir = _kind(root, relative) == 'dir' or relative in mapper.submodule_state()
            except (_Unsafe, OSError):
                is_dir = False
            found, unknown, submodule = mapper.governing(relative, is_dir)
            for file in found:
                if relative not in mapper.files[file]['applies_to']:
                    mapper.files[file]['applies_to'].append(relative)
            entry = {'path': relative, 'repository': mapper.repository_of(relative), 'standards': found}
            # A path below a repository whose submodule map is incomplete may sit in a child that was
            # never read, even when the parent's files already govern it.
            unknown = unknown or ('SUBMODULE_MAP_INCOMPLETE' if mapper.lost_map(relative) else None)
            if unknown:
                entry['unknown'] = unknown
                if submodule:
                    entry['submodule'] = submodule
            elif not found:
                entry['unknown'] = 'NO_STANDARDS'
            elif not any(mapper.files[file]['repository'] == entry['repository'] for file in found) \
                    and entry['repository'] != '.':
                entry['note'] = 'REPOSITORY_WITHOUT_STANDARDS'
            result_paths.append(entry)
        mapper.check_rows(checked)  # folder files the paths reached: all their rows, not only the matching ones
    files = [record for record in mapper.files.values() if record]
    # One verdict for the caller: unknown wins, because rules may exist that this map could not read.
    codes = {item['code'] for item in mapper.problems}
    if paths is not None:
        unknown = any(entry.get('unknown') not in (None, 'NO_STANDARDS') for entry in result_paths)
        applies = any(entry['standards'] for entry in result_paths)
    else:
        unknown = bool(codes & {'SUBMODULE_NOT_INITIALIZED', 'SUBMODULE_UNSAFE', 'STANDARDS_FILE_UNSAFE'})
        applies = bool(files)
    # Coverage this map lost may hide a governing file: cut input, an unreadable .gitmodules, a cut map.
    unknown = unknown or bool(codes & {'PARENT_STANDARDS_NOT_READ', 'GITMODULES_UNREADABLE', 'SUBMODULE_PATH_INVALID',
                                       'STANDARDS_FILE_TRUNCATED'}) \
        or bool(mapper.truncated)
    output = {'state': 'unknown' if unknown else 'applies' if applies else 'none',
              'found': bool(files), 'files': files,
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
        parser.add_argument('--null', action='store_true', help='--paths-from is NUL-separated, as git diff -z writes it')
        args = parser.parse_args(argv)
        paths, input_cut = None, False
        if args.path or args.paths_from:
            paths = list(args.path or [])
            if args.paths_from:
                stream = sys.stdin.buffer if args.paths_from == '-' else open(args.paths_from, 'rb')
                with stream:
                    data = stream.read(MAX_INPUT_BYTES + 1)
                if len(data) > MAX_INPUT_BYTES:
                    input_cut = True
                    data = data[:MAX_INPUT_BYTES]
                raw = data.decode('utf-8', 'surrogateescape')
                if args.null:
                    records = raw.split('\0')
                    if input_cut:
                        records = records[:-1]  # the last record may be a partial name
                    paths.extend(item for item in records if item)  # a name of spaces is a valid name
                else:
                    lines = raw.splitlines(keepends=True)
                    if input_cut and lines and not lines[-1].endswith(('\n', '\r')):
                        lines = lines[:-1]  # only an unterminated last line may be a partial name
                    paths.extend(item.rstrip('\r\n') for item in lines if item.strip())
        # ASCII JSON: a name Git stores in another encoding travels as an escape, never as a raw byte.
        print(json.dumps(resolve(args.repo, paths, input_cut), ensure_ascii=True, sort_keys=True))
        return 0
    except CheckError as exc:
        print(json.dumps({'error': str(exc)}))
        return 2
    except (OSError, ValueError, UnicodeError):
        print(json.dumps({'error': 'INPUT_INVALID'}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
