#!/usr/bin/env python3
"""Local, explicit command evidence. Python 3.10+, macOS/Linux, standard library."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time
import uuid

if __package__:
    from . import peqa_usage as storage
else:
    import peqa_usage as storage


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError  # Do not echo unknown arguments or workspace details.


def parse(argv):
    parser = Parser(allow_abbrev=False)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("--repo", required=True)
    parser.add_argument("--environment", required=True)
    parser.add_argument("--cwd", default=".")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--receipt", type=Path)
    index = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:index])
    args.command = argv[index + 1:]
    if os.environ.keys() & {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}:
        raise ValueError  # A child Git invocation could otherwise inspect another checkout.
    if (not args.command or not args.command[0] or not args.environment.strip()
            or not 1 <= args.timeout <= 86400 or not args.repo or Path(args.cwd).is_absolute()
            or (args.action == "verify") != bool(args.receipt)):
        raise ValueError
    args.root = Path(args.repo).resolve(strict=True)
    args.cwd = (args.root / args.cwd).resolve(strict=True)
    if not args.cwd.is_dir() or not args.cwd.is_relative_to(args.root):
        raise ValueError
    return args


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(stream):
    sha = hashlib.sha256()
    for block in iter(lambda: stream.read(128 * 1024), b""):
        sha.update(block)
    return sha.hexdigest()


def tree(root, depth=0):
    """Hash actual bytes, even for dirty, untracked and assume-unchanged files."""
    if depth > 16 or not (root / ".git").exists():
        raise ValueError
    storage.common_directory(root)  # Validate .git pointers before running Git in a child.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(*argv):
        return subprocess.run(["git", "-c", "core.fsmonitor=false", *argv], cwd=root,
                              env=env, capture_output=True, check=True, timeout=30).stdout

    prefix, revision, branch = git("rev-parse", "--show-prefix", "HEAD", "--abbrev-ref", "HEAD").splitlines()
    if prefix or not re.fullmatch(rb"(?:[a-f0-9]{40}|[a-f0-9]{64})", revision):
        raise ValueError
    head = revision.decode()
    index = git("ls-files", "--stage", "-z")
    sha = hashlib.sha256(encode([str(root), head, os.fsdecode(branch), hashlib.sha256(index).hexdigest()]))

    def include(raw, gitlink=False):
        path = root / os.fsdecode(raw)
        if path.parent.resolve(strict=True) != path.parent:
            raise ValueError
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            if gitlink:
                raise
            mode = 0
        if gitlink and stat.S_ISDIR(mode):
            value = tree(path, depth + 1)
        elif gitlink:
            raise ValueError
        elif stat.S_ISLNK(mode):
            value = os.readlink(path)
        elif stat.S_ISREG(mode):
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ValueError
                value = digest(stream)
        elif not mode:
            value = None
        else:
            raise ValueError
        sha.update(encode([os.fsdecode(raw), mode, value]))

    for entry in index.split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            if not meta.endswith(b" 0"):
                raise ValueError
            include(name, meta.startswith(b"160000 "))
    for name in git("ls-files", "-z", "--others", "--exclude-standard").split(b"\0"):
        if name:
            include(name)
    return head, sha.hexdigest()


def inputs(args):
    head, state = tree(args.root)
    identity = [str(args.cwd), args.command, args.environment, sorted(os.environ.items())]
    return {"head": head, "tree_sha256": state,
            "invocation_sha256": hashlib.sha256(encode(identity)).hexdigest()}


def location(args, stack):
    """Pin the common Git directory and private children, rejecting aliases."""
    common = storage.common_directory(args.root)
    fd = os.open(common.anchor, storage.DIR_FLAGS)
    stack.callback(os.close, fd)
    for part in common.parts[1:]:
        fd = os.open(part, storage.DIR_FLAGS, dir_fd=fd)
        stack.callback(os.close, fd)
    storage.directory_owner(fd, group_writable=True)
    base = common / "peqa" / "evidence"
    create = args.action == "run"
    if create:
        key = uuid.uuid4().hex
    else:
        key = args.receipt.parent.name
        if (not re.fullmatch(r"[a-f0-9]{32}", key) or args.receipt.parent != base / key
                or not re.fullmatch(r"[a-f0-9]{64}\.json", args.receipt.name)):
            raise ValueError
    for name in ("peqa", "evidence", key):
        if name == key and create:
            os.mkdir(key, 0o700, dir_fd=fd)
        fd = storage.open_child(fd, name, create=create and name != key, private=name != "peqa")
        stack.callback(os.close, fd)
    return base / key, fd


def private_file(folder, name, create=False):
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL if create else os.O_RDONLY
    fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=folder)
    try:
        storage.check_file(fd, sys.maxsize if name == "output.log" else 4096)
        return os.fdopen(fd, "r+b" if create else "rb")
    except BaseException:
        os.close(fd)
        raise


def stop_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        return False
    return True


def execute(args, log):
    process = None
    cancelled = None

    def cancel(signum, frame):
        nonlocal cancelled
        cancelled = cancelled or signum
        if process is not None:
            stop_group(process.pid)

    with ExitStack() as handlers:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            handlers.callback(signal.signal, sig, signal.signal(sig, cancel))
        process = subprocess.Popen(args.command, cwd=args.cwd, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        if cancelled:  # Signal received while Popen was still starting.
            stop_group(process.pid)
        try:
            code = process.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            stop_group(process.pid)
            process.wait()
            return 124, "timeout"
        # A launcher can exit before its workers have finished writing the log.
        remaining = stop_group(process.pid)
        if cancelled:
            return 128 + cancelled, "interrupted"
        result = 128 - code if code < 0 else code
        if remaining:
            return result, "incomplete"
        return result, "signal" if code < 0 else "exited"


def summary(log):
    log.seek(0)
    checksum = digest(log)
    size = log.tell()
    log.seek(max(0, size - 8192))
    # Expose only a numeric unittest count, never lines, paths or command arguments.
    matches = re.findall(rb"(?m)^Ran (\d{1,9}) tests? in [0-9.]+s\r?$", log.read())
    return {"log_sha256": checksum, "log_bytes": size,
            "tests_run": int(matches[-1]) if matches else None}


ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError, storage.UsageError)


def main(argv):
    args = parse(argv)
    before = inputs(args)
    with ExitStack() as stack:
        directory, folder = location(args, stack)
        log_path = directory / "output.log"
        if args.action == "verify":
            with private_file(folder, args.receipt.name) as receipt:
                raw = receipt.read(4097)
            if hashlib.sha256(raw).hexdigest() != args.receipt.stem:
                raise ValueError
            record = json.loads(raw, object_pairs_hook=storage.unique_keys)
            if (type(record["exit_code"]) is not int or not 0 <= record["exit_code"] <= 255
                    or type(record["version"]) is not int or record["version"] != 1):
                raise ValueError
            with private_file(folder, log_path.name) as log:
                observed = summary(log)
            valid = (record["status"] == "exited" and record["exit_code"] == 0 and observed["tests_run"] != 0
                     and record["stable"] is True and record["inputs"] == before
                     and record["summary"] == observed)
            print(json.dumps({"reusable": valid, "exit_code": record["exit_code"], **observed}))
            return 0 if valid else 1

        start = time.monotonic()
        with private_file(folder, log_path.name, create=True) as log:
            code, status = execute(args, log)
            elapsed = round(time.monotonic() - start, 3)
            observed = summary(log)
        try:
            stable = before == inputs(args)
        except ERRORS:
            stable = False
        record = {"version": 1, "inputs": before, "stable": stable, "exit_code": code,
                  "status": status, "summary": observed, "seconds": elapsed,
                  "finished": datetime.now(timezone.utc).isoformat()}
        raw = encode(record)
        name = hashlib.sha256(raw).hexdigest() + ".json"
        with private_file(folder, name, create=True) as receipt:
            receipt.write(raw)
        print(json.dumps({"receipt": str(directory / name), "log": str(log_path),
                          "head": before["head"], "stable": stable, "exit_code": code,
                          "status": status, "seconds": elapsed, **observed,
                          "reusable": status == "exited" and stable and code == 0 and observed["tests_run"] != 0}))
        return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ERRORS + (KeyError, TypeError, RecursionError):
        print(json.dumps({"error": "INVALID_OR_UNAVAILABLE", "reusable": False}))
        sys.exit(2)
