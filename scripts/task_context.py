#!/usr/bin/env python3
"""Read-only task preparation. A Git status summary never certifies a clean tree."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

# Support invocation by absolute path with python -I, outside the plugin.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import coding_standards as standards
import environment_guarantees as guarantees
import peqa_usage as usage
import project_memory as memory


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError


def git(root, *args):
    code, output = standards._git(str(root), ["--no-replace-objects", *args])
    if code:
        raise ValueError
    return output


def revision(root):
    return git(root, "rev-parse", "--verify", "HEAD^{commit}").strip()


def path_summary(names):
    return {"changed": len(names), "paths": names[:40], "truncated": len(names) > 40}


def worktree(root):
    # Even read-only Git comparisons can execute a repository's clean filters.
    code, _ = standards._git(str(root), ["config", "--name-only", "--get-regexp", r"^filter\."])
    if code == 0:
        return {"status": "filters_configured"}
    if code != 1:
        raise ValueError
    raw = git(root, "status", "--porcelain=v1", "-z", "--no-renames",
              "--ignore-submodules=all", "--untracked-files=normal")
    return {"status": "excluding_submodules", **path_summary([row[3:] for row in raw.split("\0") if row])}


def changes(root, base, head):
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", base) or len(base) != len(head):
        raise ValueError
    git(root, "merge-base", "--is-ancestor", base, head)
    names = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                "--ignore-submodules=none", "--name-only", "-z", base, head, "--").split("\0")[:-1]
    return {"base": base, **path_summary(names)}


def prepare(args):
    if os.environ.keys() & {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"}:
        raise ValueError
    root = Path(args.repo).expanduser().resolve(strict=True)
    args.repo = str(root) if args.repo else ""
    if (not args.repo or not (root / ".git").exists() or len(args.path) > 32
            or any(not standards._clean(path) for path in args.path)):
        raise ValueError
    usage.common_directory(root)
    if Path(git(root, "rev-parse", "--show-toplevel").rstrip("\n")) != root:
        raise ValueError
    head = revision(root)
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    mapped = standards.resolve(str(root), args.path or None)
    # Keep the scope and gaps. Full heading and routing tables are available via resolve.
    if args.path:
        del mapped["files"]
    else:
        mapped["files"] = [item["file"] for item in mapped["files"]]
    store = memory.Store(root, None)
    try:
        selected = memory.retrieve(store, argparse.Namespace(
            action="select", machine=memory.slug(memory.default_machine(), "machine"),
            category=args.category, query=args.query, path=args.path, offset=0, limit=5, max_bytes=12288))
    finally:
        store.close()
    report = {"schema_version": 1, "head": head, "branch": None if branch == "HEAD" else branch,
              "worktree": worktree(root),
              "delta": changes(root, args.since_head, head) if args.since_head is not None else None,
              "usage": usage.execute("status", root), "standards": mapped, "memory": selected,
              "guarantees": guarantees.run(args)}
    if revision(root) != head or git(root, "rev-parse", "--abbrev-ref", "HEAD").strip() != branch:
        raise ValueError
    return report


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--runtime", choices=("auto", "claude", "codex"), default="auto")
    for key in ("path", "query", "category"):
        parser.add_argument("--" + key, action="append", default=[])
    parser.add_argument("--since-head")
    parser.add_argument("--merge", action="store_true")
    parser.add_argument("--deploy", action="store_true")
    parser.set_defaults(pr=None)
    try:
        report = prepare(parser.parse_args())
        output = json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode()
        if len(output) >= 32768:
            print('{"error":"OUTPUT_LIMIT_USE_SEPARATE_HELPERS"}')
            return 2
        sys.stdout.buffer.write(output + b"\n")
        return 0
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, standards.CheckError,
            guarantees.CheckError, usage.UsageError, memory.MemoryFailure):
        print('{"error":"CONTEXT_UNAVAILABLE_USE_SEPARATE_HELPERS"}')
        return 2


if __name__ == "__main__":
    sys.exit(main())
