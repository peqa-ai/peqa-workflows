"""Inventario local y contadores de una sesión. Solo lectura. Python 3.10+."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

MIB = 1024 * 1024
MAX_ENTRIES = 1024
MAX_BYTES = 64 * MIB
ROOT_FILES = ("AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md",
              ".claude/CLAUDE.md", ".codex/AGENTS.md")
SKILL_DIRS = ("skills", ".agents/skills", ".claude/skills", ".codex/skills")


@contextmanager
def directory(path):
    """Resolve each component relative to an open directory, never via a link."""
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("Unsupported platform")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    if ".." in path.parts:
        raise OSError("Use a direct path")
    fd = os.open(path.anchor or ".", flags)
    try:
        for part in path.parts[1 if path.anchor else 0:]:
            old, fd = fd, os.open(part, flags, dir_fd=fd)
            os.close(old)
        yield fd
    finally:
        os.close(fd)


@contextmanager
def regular(path):
    with directory(path.parent) as parent:
        meta = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISREG(meta.st_mode):
            raise OSError("Not a regular file")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        if not os.path.samestat(meta, os.fstat(fd)):
            raise OSError("File changed")
        yield stream


def mcp_config(raw, toml):
    if toml:
        import tomllib
        doc = tomllib.loads(raw.decode("utf-8"))
    else:
        doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError
    servers = doc.get("mcp_servers" if toml else "mcpServers", {})
    if not isinstance(servers, dict) or not all(isinstance(s, dict) for s in servers.values()):
        raise ValueError
    return {"declared": len(servers),
            "disabled": sum(s.get("enabled") is False or s.get("disabled") is True
                            for s in servers.values())}


def inventory(root, configs):
    with directory(root):
        pass
    omitted, hashes = Counter(), defaultdict(Counter)
    files, mcp = {}, {}
    remaining = MAX_BYTES

    def inspect(path, group, config=False):
        nonlocal remaining
        try:
            with regular(path) as f:
                data = f.read(min(MIB, remaining) + 1)
        except FileNotFoundError:
            return
        except OSError:
            omitted["unreadable_or_link"] += 1
            return
        if len(data) > remaining:
            remaining = 0
            omitted["byte_limit"] += 1
            return
        remaining -= len(data)
        if len(data) > MIB:
            omitted["oversized"] += 1
            return
        if config:
            try:
                mcp[group] = mcp_config(data, group.endswith(".toml"))
            except ImportError:
                omitted["toml_unavailable"] += 1
            except (ValueError, RecursionError):
                omitted["invalid_config"] += 1
            return
        stats = files.setdefault(group, {"bytes": 0, "count": 0})
        stats["count"] += 1
        stats["bytes"] += len(data)
        if data.strip():
            hashes[hashlib.sha256(data).digest()][group] += 1
        if group == ".claude/rules":
            lines = data.splitlines()
            front = lines[1:lines.index(b"---", 1)] if lines[:1] == [b"---"] and b"---" in lines[1:] else []
            stats.setdefault("path_headers", 0)
            stats["path_headers"] += any(line.startswith(b"paths:") for line in front)

    for name in ROOT_FILES:
        inspect(root / name, name)
    if configs:
        for name in (".mcp.json", ".codex/config.toml"):
            inspect(root / name, name, config=True)
    for group in (*SKILL_DIRS, ".claude/rules"):
        try:
            with directory(root / group) as fd, os.scandir(fd) as entries:
                for i, entry in enumerate(entries):
                    if i >= MAX_ENTRIES or not remaining:
                        omitted["truncated_directories"] += 1
                        break
                    if entry.is_symlink():
                        omitted["unreadable_or_link"] += 1
                    elif group in SKILL_DIRS:
                        if entry.is_dir(follow_symlinks=False):
                            inspect(root / group / entry.name / "SKILL.md", group)
                    elif entry.is_dir(follow_symlinks=False):
                        omitted["nested_rules"] += 1
                    elif entry.name.endswith(".md"):
                        inspect(root / group / entry.name, group)
        except FileNotFoundError:
            continue
        except OSError:
            omitted["unreadable_or_link"] += 1
    groups = [g for g in hashes.values() if sum(g.values()) > 1]
    groups.sort(key=lambda g: (-sum(g.values()), sorted(g.items())))
    if len(groups) > 10:
        omitted["duplicate_groups"] = len(groups) - 10
    result = dict(files=files, duplicates=groups[:10],
                  repeated_copies=sum(sum(g.values()) - 1 for g in groups), omitted=omitted)
    if configs:
        result["mcp"] = mcp
    return result


def counts(data, claude):
    def number(key):
        value = data.get(key)
        if type(value) is not int or not 0 <= value <= 10**15:
            raise ValueError
        return value

    incoming, output = number("input_tokens"), number("output_tokens")
    if claude:
        cached = number("cache_read_input_tokens")
        incoming += number("cache_creation_input_tokens")
    else:
        cached = number("cached_input_tokens")
        incoming -= cached
        if incoming < 0:
            raise ValueError
    return incoming, cached, output


def usage(path, claude):
    omitted, messages, tools = Counter(), {}, {}
    previous = None
    last_call = last_message = None
    session = None
    repeated = records = compactions = 0

    def tool(block):
        ident = block.get("id" if claude else "call_id")
        name = block.get("name")
        if not isinstance(ident, str) or not ident or not isinstance(name, str):
            omitted["missing_tool_fields"] += 1
        else:
            arguments = block.get("input" if claude else "arguments")
            signature = None
            if arguments is not None:
                data = json.dumps([name, arguments], sort_keys=True).encode()
                signature = hashlib.sha256(data).digest()
            tools[ident] = (name.startswith("mcp__"), name in {"Task", "Agent", "spawn_agent",
                                                              "mcp__t3_code_direct__delegate_task"},
                            signature)

    with regular(path) as f:
        if os.fstat(f.fileno()).st_size > MAX_BYTES:
            raise ValueError
        while True:
            line = f.readline(MIB + 1)
            if not line:
                break
            if len(line) > MIB or f.tell() > MAX_BYTES or records >= 100000:
                omitted["truncated"] += 1
                break
            records += 1
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError
                source = row.get("sessionId") if claude else None
                if not claude and row.get("type") == "session_meta":
                    source = row["payload"]["id"]
                if source is not None:
                    if not isinstance(source, str) or not source:
                        raise ValueError
                    if session is not None and session != source:
                        raise OSError("Mixed sessions")
                    session = source
                if claude:
                    if row.get("type") == "system" and row.get("subtype") == "compact_boundary":
                        compactions += 1
                        last_call = last_message = None
                    if row.get("type") != "assistant":
                        continue
                    msg = row["message"]
                    for part in msg.get("content", []):
                        if isinstance(part, dict) and part.get("type") == "tool_use":
                            tool(part)
                    ident = msg["id"]
                    if not isinstance(ident, str) or not ident:
                        raise ValueError
                    current = counts(msg["usage"], True)
                    repeated += ident in messages
                    if ident not in messages or ident == last_message:
                        last_message = ident
                        last_call = current
                    messages[ident] = current
                else:
                    payload = row.get("payload")
                    if row.get("type") == "compacted" or (
                            row.get("type") == "event_msg" and payload.get("type") == "context_compacted"):
                        compactions += 1
                        last_call = None
                    if row.get("type") == "response_item" and payload.get("type") == "function_call":
                        tool(payload)
                    if row.get("type") != "event_msg" or payload.get("type") != "token_count":
                        continue
                    if payload["info"] is None:
                        last_call = None
                        continue
                    current = counts(payload["info"]["total_token_usage"], False)
                    if previous is not None:
                        repeated += current == previous
                        if any(a < b for a, b in zip(current, previous)):
                            omitted["counter_reset"] += 1
                            break
                    if current != previous:
                        previous = current
                        last_call = None
                        last = payload["info"].get("last_token_usage")
                        if last is not None:
                            last_call = counts(last, False)
            except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                omitted["invalid_record"] += 1

    totals = None
    values = tuple(map(sum, zip(*messages.values()))) if claude else previous
    if values and not omitted["counter_reset"]:
        totals = dict(zip(("new_input", "cached_input", "output"), values))
    if not values:
        omitted["no_usage"] += 1
    signatures = [sig for _, _, sig in tools.values() if sig is not None]
    last_input = None
    if last_call is not None and not omitted:
        last_input = dict(total=last_call[0] + last_call[1], cached=last_call[1])
    return dict(tokens=totals, last_input=last_input, records=records, repeated=repeated, tool_calls=len(tools),
                mcp_calls=sum(mcp for mcp, _, _ in tools.values()),
                agent_calls=sum(agent for _, agent, _ in tools.values()),
                repeated_calls=len(signatures) - len(set(signatures)),
                compactions=compactions, omitted=omitted)


class PrivateParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"error": "invalid_arguments"}\n')


def main():
    parser = PrivateParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="mode", required=True)
    inv = commands.add_parser("inventory", allow_abbrev=False, help="Examinar una raíz sin entrar en historiales")
    inv.add_argument("root", type=Path)
    inv.add_argument("--configs", action="store_true", help="Contar declaraciones en .mcp.json y .codex/config.toml")
    log = commands.add_parser("usage", help="Resumir un JSONL autorizado de una sola sesión")
    log.add_argument("format", choices=("codex", "claude"))
    log.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        report = (inventory(args.root, args.configs) if args.mode == "inventory"
                  else usage(args.file, args.format == "claude"))
    except (OSError, ValueError):
        print(json.dumps({"error": "unavailable_or_unsafe_input"}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
