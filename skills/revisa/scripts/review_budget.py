#!/usr/bin/env python3
"""Atomically reserve review dispatches per PR in a shared Git repo.

Three passes per PR is the recommended guide, not a cap. A pass beyond it is
allowed only with a reason and the person who asked for it; it is recorded as an
extra pass (CR 4/3+) and the receipt carries a warning.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import uuid
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
from git_paths import GitPathError, check_git_marker

LIMIT = 3  # Recommended passes per PR. Passes beyond it are extra, never refused.
MAX_PRIOR = 100
DEPTHS = ('lite', 'deep')
CHANGE_ID = re.compile(r'^change-[a-z0-9][a-z0-9-]{0,79}$')
LEGACY_ID = re.compile(r'^pr-([1-9][0-9]*)$')
IDENTITY = re.compile(r'^(?:pr-[1-9][0-9]*|pr-url-[0-9a-f]{64}|change-[a-z0-9][a-z0-9-]{0,79})$')


class BudgetError(Exception):
    pass


def _safe_label(value, code):
    """Optional pass metadata. An empty value, such as an unset shell variable, records nothing."""
    if value is None or (type(value) is str and not value.strip()):
        return None
    if type(value) is not str or len(value) > 256:
        raise BudgetError(code)
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise BudgetError(code)
    return value.strip()


def now():
    return datetime.now(timezone.utc).isoformat()


def pr_identity(value):
    """Normalize a GitHub-style web PR URL, including enterprise hosts."""
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise BudgetError('HTTPS_PR_URL_REQUIRED')
    host = parsed.hostname.lower().rstrip('.')
    if not re.fullmatch(r'[a-z0-9.-]+', host):
        raise BudgetError('INVALID_PR_HOST')
    port = parsed.port
    if port is not None and not 1 <= port <= 65535:
        raise BudgetError('INVALID_PR_PORT')
    if port not in (None, 443):
        host += ':' + str(port)
    match = re.fullmatch(r'/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)/?', parsed.path)
    if not match or any(part in ('.', '..') for part in match.groups()[:2]):
        raise BudgetError('PR_WEB_URL_REQUIRED')
    owner, repo, number = match.groups()
    canonical = f'https://{host}/{owner.lower()}/{repo.lower()}/pull/{number}'
    return 'pr-url-' + hashlib.sha256(canonical.encode('utf-8')).hexdigest(), canonical, number


def directory(repo):
    root = Path(repo).resolve()
    check_git_marker(root)
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment.update(GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--git-common-dir'], capture_output=True, text=True,
                            env=environment, timeout=10)
    if result.returncode:
        raise BudgetError('GIT_REPOSITORY_REQUIRED')
    common = Path(result.stdout.strip())
    if not common.is_absolute():
        common = root / common
    common = Path(os.path.abspath(common))
    fd = os.open(common.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in common.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        for part in ('peqa', 'reviews'):
            try:
                os.mkdir(part, 0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
    finally:
        os.close(fd)
    location = common / 'peqa' / 'reviews'
    return location


@contextmanager
def locked(location):
    fd = os.open(location / 'budget.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'a+b') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise BudgetError('LEDGER_INVALID')
        if os.name == 'nt':
            import msvcrt
            if stream.seek(0, 2) == 0:
                stream.write(b'\0')
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def resolve(entries, identity):
    seen = set()
    while identity not in seen:
        seen.add(identity)
        data = entries.get(identity)
        if data is None:
            return identity, None
        if 'redirect' not in data:
            if not isinstance(data.get('passes'), list):
                raise BudgetError('LEDGER_INVALID')
            return identity, data
        identity = data['redirect']
        if not isinstance(identity, str) or not IDENTITY.fullmatch(identity):
            raise BudgetError('LEDGER_INVALID')
    raise BudgetError('LEDGER_REDIRECT_CYCLE')


def save(path, data):
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('w') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def label(number):
    """CR n/3 inside the guide; CR n/3+ for an extra pass beyond it."""
    return f'CR {number}/{LIMIT}' + ('+' if number > LIMIT else '')


def result(path, data):
    used = len(data['passes']) if data else 0
    return {'ledger': str(path), 'identity': data.get('identity') if data else None, 'pr_url': data.get('pr_url') if data else None, 'initialized': data is not None, 'used': used, 'remaining': max(0, LIMIT - used), 'limit': LIMIT, 'over_budget': used > LIMIT, 'extra_used': max(0, used - LIMIT), 'passes': data['passes'] if data else []}


def merge(data, source, source_identity):
    """Append the source passes. One that lands past the guide without a documented decision keeps
    its provenance, so the report can say where an unexplained extra came from."""
    tokens = {p['token'] for p in data['passes']}
    for item in source['passes']:
        if item['token'] in tokens:
            continue
        data['passes'].append(item)
        if len(data['passes']) > LIMIT and not documented(item):
            item.setdefault('merged_from', source_identity)


def extra_warning(number):
    return (f'{label(number)}: this pass exceeds the recommended {LIMIT} passes per PR. '
            'It is recorded as extra with its reason and requester; the consolidated report must say so.')


def position(data, review):
    return next(n for n, item in enumerate(data['passes'], 1) if item is review)


def documented(review):
    """An extra pass is admissible only with its decision persisted in the ledger."""
    return review.get('extra') is True and bool(review.get('reason')) and bool(review.get('requested_by'))


def pending(data, token, head):
    """The reservation verify and claim may admit. Beyond the guide it must be a documented extra:
    attach and migrate can move an ordinary reservation past three."""
    review = next((p for p in data['passes'] if p['token'] == token), None)
    if review is None:
        raise BudgetError('UNKNOWN_RESERVATION')
    if review.get('status') != 'reserved':
        raise BudgetError('RESERVATION_NOT_PENDING')
    if review.get('dispatch_claimed_at'):
        raise BudgetError('RESERVATION_ALREADY_DISPATCHED')
    if not head or review.get('head') != head:
        raise BudgetError('RESERVATION_HEAD_MISMATCH')
    if position(data, review) > LIMIT and not documented(review):
        raise BudgetError('EXTRA_PASS_REASON_REQUIRED')
    return review


def admission(data, review):
    """Receipt for verify and claim. Extra passes say so; others keep the original shape."""
    out = {'valid': True, 'identity': data['identity'], 'used': len(data['passes']), 'limit': LIMIT}
    if review.get('depth'):
        out['depth'] = review['depth']
    number = position(data, review)
    if number > LIMIT:
        out.update(extra=True, label=label(number), reason=review['reason'], requested_by=review['requested_by'])
    return out


def read_only_database(repo):
    """Read the shared ledger without creating directories or files; None when nothing is recorded."""
    root = Path(repo).resolve()
    check_git_marker(root)
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment.update(GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    proc = subprocess.run(['git', '-C', str(root), 'rev-parse', '--git-common-dir'],
                          capture_output=True, text=True, timeout=10, env=environment)
    if proc.returncode:
        raise BudgetError('GIT_REPOSITORY_REQUIRED')
    common = Path(proc.stdout.strip())
    common = Path(os.path.abspath(common if common.is_absolute() else root / common))
    fd = os.open(common.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for component in common.parts[1:]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        for component in ('peqa', 'reviews'):
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        source = os.open('budget.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(source, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise BudgetError('LEDGER_INVALID')
            raw = stream.read(1048577)
            if len(raw) > 1048576:
                raise BudgetError('LEDGER_TOO_LARGE')
            database = json.loads(raw)
    except FileNotFoundError:
        return None
    finally:
        os.close(fd)
    if not isinstance(database, dict) or database.get('schema') != 1 or not isinstance(database.get('entries'), dict):
        raise BudgetError('LEDGER_INVALID')
    return database


def requested_identity(value):
    """Ledger identity for a PR web URL or a change-* label."""
    if value[:8].lower() == 'https://':
        return pr_identity(value)
    if not CHANGE_ID.fullmatch(value):
        raise BudgetError('PR_URL_REQUIRED_OR_CHANGE_ID')
    return value, None, None


def history(repo, value):
    """Read-only passes recorded for a PR URL or change id, or None. Used by review_checks."""
    requested, _, number = requested_identity(value)
    database = read_only_database(repo)
    if database is None:
        return None
    entries = database['entries']
    if number and ('pr-' + number) in entries:
        legacy, _ = resolve(entries, 'pr-' + number)
        if not legacy.startswith('pr-url-'):
            raise BudgetError('LEGACY_PR_ASSOCIATION_REQUIRED')
    _, data = resolve(entries, requested)
    return data


def verify(args, requested, number):
    """Inspect an existing reservation without creating, reserving or refunding state."""
    if not args.token or not args.head:
        raise BudgetError('TOKEN_AND_HEAD_REQUIRED')
    database = read_only_database(args.repo)
    if database is None:
        raise BudgetError('LEDGER_UNINITIALIZED')
    entries = database['entries']
    if number and ('pr-' + number) in entries:
        legacy, _ = resolve(entries, 'pr-' + number)
        if not legacy.startswith('pr-url-'):
            raise BudgetError('LEGACY_PR_ASSOCIATION_REQUIRED')
    _, data = resolve(entries, requested)
    if data is None:
        raise BudgetError('LEDGER_UNINITIALIZED')
    return admission(data, pending(data, args.token, args.head))


def run(args):
    if args.pr_url:
        requested, pr_url, number = pr_identity(args.pr_url)
    else:
        if not CHANGE_ID.fullmatch(args.id):
            raise BudgetError('PR_URL_REQUIRED_OR_CHANGE_ID')
        requested, pr_url, number = args.id, None, None
    if args.action in ('attach', 'migrate') and not pr_url:
        raise BudgetError('PR_URL_REQUIRED')
    if args.action == 'verify':
        return verify(args, requested, number)
    location = directory(args.repo)
    with locked(location):
        path = location / 'budget.json'
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            database = {'schema': 1, 'entries': {}}
        else:
            with os.fdopen(fd, 'rb') as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise BudgetError('LEDGER_INVALID')
                raw = stream.read(1048577)
                if len(raw) > 1048576:
                    raise BudgetError('LEDGER_TOO_LARGE')
                database = json.loads(raw)
        if database.get('schema') != 1 or not isinstance(database.get('entries'), dict):
            raise BudgetError('LEDGER_INVALID')
        entries = database['entries']
        identity, data = resolve(entries, requested)
        if args.action == 'migrate':
            legacy = LEGACY_ID.fullmatch(args.from_id or '')
            if not legacy or legacy.group(1) != number:
                raise BudgetError('MATCHING_LEGACY_PR_ID_REQUIRED')
            source_identity, source = resolve(entries, args.from_id)
            if source is None:
                raise BudgetError('SOURCE_LEDGER_UNINITIALIZED')
            if source_identity.startswith('pr-url-'):
                if source_identity != identity:
                    raise BudgetError('LEGACY_ALREADY_BOUND_TO_ANOTHER_PR')
                return result(path, data)
            if data is None:
                data = {'identity': identity, 'pr_url': pr_url, 'created_at': source['created_at'], 'passes': []}
                entries[identity] = data
            merge(data, source, source_identity)
            entries[source_identity] = {'redirect': identity}
            save(path, database)
            return result(path, data)
        if number and ('pr-' + number) in entries:
            legacy_identity, _ = resolve(entries, 'pr-' + number)
            if not legacy_identity.startswith('pr-url-'):
                raise BudgetError('LEGACY_PR_ASSOCIATION_REQUIRED')
        if args.action == 'inspect':
            return result(path, data)
        if args.action == 'init':
            if data is not None:
                raise BudgetError('LEDGER_ALREADY_EXISTS')
            if args.prior_used is None or not 0 <= args.prior_used <= MAX_PRIOR:
                raise BudgetError('VERIFIED_PRIOR_COUNT_REQUIRED')
            data = {'identity': identity, 'pr_url': pr_url, 'created_at': now(), 'passes': [{'token': uuid.uuid4().hex, 'status': 'imported', 'head': None, 'reserved_at': now()} for _ in range(args.prior_used)]}
            entries[identity] = data
            save(path, database)
            return result(path, data)
        if data is None:
            raise BudgetError('LEDGER_UNINITIALIZED')
        if args.action == 'claim':
            review = pending(data, args.token, args.head)
            review['dispatch_claimed_at'] = now()
            save(path, database)
            return admission(data, review)
        if args.action == 'reserve':
            if not args.head or not re.fullmatch(r'[a-fA-F0-9]{7,64}', args.head):
                raise BudgetError('REVIEWED_REVISION_REQUIRED')
            if args.depth is not None and args.depth not in DEPTHS:
                raise BudgetError('INVALID_DEPTH')
            model = _safe_label(args.model, 'INVALID_MODEL')
            effort = _safe_label(args.effort, 'INVALID_EFFORT')
            reason = _safe_label(args.reason, 'INVALID_REASON')
            requested_by = _safe_label(args.requested_by, 'INVALID_REQUESTED_BY')
            number = len(data['passes']) + 1
            extra = number > LIMIT
            # Beyond the guide the pass is allowed, but only as a recorded decision.
            if extra and (reason is None or requested_by is None):
                raise BudgetError('EXTRA_PASS_REASON_REQUIRED')
            token = uuid.uuid4().hex
            entry = {'token': token, 'status': 'reserved', 'head': args.head, 'reserved_at': now()}
            if extra:
                entry['extra'] = True
            if reason is not None:
                entry['reason'] = reason
            if requested_by is not None:
                entry['requested_by'] = requested_by
            if args.depth is not None:
                entry['depth'] = args.depth
            if model is not None:
                entry['model'] = model
            if effort is not None:
                entry['effort'] = effort
            data['passes'].append(entry)
            save(path, database)
            receipt = {**result(path, data), 'token': token, 'label': label(number), 'extra': extra}
            if extra:
                receipt['warning'] = 'BEYOND_RECOMMENDED_PASSES'
                receipt['warning_message'] = extra_warning(number)
            if args.depth is not None:
                receipt['depth'] = args.depth
            if model is not None:
                receipt['model'] = model
            if effort is not None:
                receipt['effort'] = effort
            return receipt
        if args.action == 'justify':
            # Documents the decision for a reservation that attach or migrate moved past the guide,
            # without charging another pass. Only before dispatch.
            review = next((p for p in data['passes'] if p['token'] == args.token), None)
            if review is None:
                raise BudgetError('UNKNOWN_RESERVATION')
            if review.get('status') != 'reserved' or review.get('dispatch_claimed_at'):
                raise BudgetError('RESERVATION_NOT_PENDING')
            number = position(data, review)
            if number <= LIMIT:
                raise BudgetError('NOT_AN_EXTRA_PASS')
            reason = _safe_label(args.reason, 'INVALID_REASON')
            requested_by = _safe_label(args.requested_by, 'INVALID_REQUESTED_BY')
            if reason is None or requested_by is None:
                raise BudgetError('EXTRA_PASS_REASON_REQUIRED')
            if documented(review):
                # The first documented decision is the record; repeating it is harmless, replacing it is not.
                if (review['reason'], review['requested_by']) != (reason, requested_by):
                    raise BudgetError('EXTRA_PASS_ALREADY_DOCUMENTED')
            review.update(extra=True, reason=reason, requested_by=requested_by)
            save(path, database)
            return {**result(path, data), 'token': review['token'], 'label': label(number), 'extra': True,
                    'warning': 'BEYOND_RECOMMENDED_PASSES', 'warning_message': extra_warning(number)}
        if args.action == 'finish':
            review = next((p for p in data['passes'] if p['token'] == args.token), None)
            if review is None:
                raise BudgetError('UNKNOWN_RESERVATION')
            if review['status'] not in ['reserved', args.status]:
                raise BudgetError('RESERVATION_ALREADY_FINISHED')
            # Failed and cancelled keep their consumption; only a completed extra must carry its decision.
            if args.status == 'completed' and position(data, review) > LIMIT and not documented(review):
                raise BudgetError('EXTRA_PASS_REASON_REQUIRED')
            review.update(status=args.status, finished_at=now())
            save(path, database)
            return result(path, data)
        if not args.from_id or not CHANGE_ID.fullmatch(args.from_id):
            raise BudgetError('SOURCE_IDENTITY_REQUIRED')
        source_identity, source = resolve(entries, args.from_id)
        if source is None:
            raise BudgetError('SOURCE_LEDGER_UNINITIALIZED')
        if source_identity == identity:
            return result(path, data)
        if not CHANGE_ID.fullmatch(source_identity):
            raise BudgetError('LEGACY_PR_ASSOCIATION_REQUIRED' if LEGACY_ID.fullmatch(source_identity)
                              else 'SOURCE_CHANGE_ALREADY_BOUND_TO_ANOTHER_PR')
        merge(data, source, source_identity)
        # Counter and alias are committed together, including across process interruption.
        entries[source_identity] = {'redirect': identity}
        save(path, database)
        return result(path, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['inspect', 'init', 'reserve', 'claim', 'finish', 'attach', 'migrate', 'verify', 'justify'])
    parser.add_argument('--repo', required=True)
    identity = parser.add_mutually_exclusive_group(required=True)
    identity.add_argument('--id', help='Stable local change label: change-feature')
    identity.add_argument('--pr-url', help='Full HTTPS PR web URL, including host, owner/repository and /pull/number')
    parser.add_argument('--prior-used', type=int, help='Verified earlier review dispatch count; required for init')
    parser.add_argument('--head')
    parser.add_argument('--depth', choices=DEPTHS, help='Review depth recorded on the pass: lite or deep')
    parser.add_argument('--model', help='Requested reviewer model recorded on the pass')
    parser.add_argument('--effort', help='Requested reviewer effort recorded on the pass')
    parser.add_argument('--reason', help='Why this pass is needed; required beyond the recommended three (reserve, justify)')
    parser.add_argument('--requested-by', help='Who asked for the pass; required beyond the recommended three')
    parser.add_argument('--token')
    parser.add_argument('--status', choices=['completed', 'failed', 'cancelled'])
    parser.add_argument('--from-id', help='Source change label for attach, or verified legacy pr-N for migrate')
    args = parser.parse_args()
    if args.action == 'finish' and (not args.token or not args.status):
        parser.error('finish requires --token and --status')
    try:
        output = run(args)
        print(json.dumps(output, ensure_ascii=False))
        if output.get('warning'):
            print('WARNING ' + output['warning'] + ': ' + output['warning_message'], file=sys.stderr)
    except (BudgetError, GitPathError, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, subprocess.TimeoutExpired) as exc:
        error = str(exc) if isinstance(exc, (BudgetError, GitPathError)) else type(exc).__name__
        print(json.dumps({'error': error, 'limit': LIMIT}))
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
