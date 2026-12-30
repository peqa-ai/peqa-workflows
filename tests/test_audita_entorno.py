"""Offline contracts for the private, opt-in environment audit."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/audita-entorno/scripts/audit.py"
SECRET = "CANARY_private_account"


class AuditTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def audit(self, *args, code=0):
        p = subprocess.run([sys.executable, "-I", "-B", SCRIPT, *args], cwd=self.root,
                           text=True, capture_output=True, timeout=10)
        self.assertEqual(p.returncode, code, p.stderr)
        self.assertNotIn(SECRET, p.stdout + p.stderr)
        self.assertNotIn(str(self.root), p.stdout + p.stderr)
        return json.loads(p.stdout)

    def test_inventory_is_scoped_and_private(self):
        self.write("AGENTS.md", "á")
        self.write("CLAUDE.md", "á")
        self.write(".claude/rules/local.md", "---\npaths: [src/**]\n---\n" + SECRET)
        self.write(".claude/rules/general.md", SECRET)
        for path in (".agents/skills", ".claude/skills"):
            self.write(f"{path}/{SECRET}/SKILL.md", "same")
        self.write(".env", SECRET)
        self.write(".mcp.json", json.dumps({"mcpServers": {SECRET: {"command": "touch ran"}}}))
        self.write(".codex/config.toml", "[mcp_servers." + SECRET + "]\nenabled = false\n")
        a = self.audit("inventory", self.root)
        self.assertNotIn("mcp", a)
        self.assertEqual(a["files"]["AGENTS.md"]["bytes"], 2)
        self.assertEqual(a["files"][".claude/rules"]["count"], 2)
        self.assertEqual(a["files"][".claude/rules"]["path_headers"], 1)
        self.assertEqual(a["repeated_copies"], 2)
        a = self.audit("inventory", self.root, "--configs")
        self.assertEqual(a["mcp"][".mcp.json"]["declared"], 1)
        if sys.version_info >= (3, 11):
            self.assertEqual(a["mcp"][".codex/config.toml"]["disabled"], 1)
        else:
            self.assertEqual(a["omitted"]["toml_unavailable"], 1)
        self.assertFalse((self.root / "ran").exists())

    def test_bad_config_and_oversized_files_are_not_silent(self):
        self.write(".mcp.json", SECRET)
        self.write("AGENTS.md", "a" * (1024 * 1024 + 1))
        a = self.audit("inventory", self.root, "--configs")
        self.assertEqual(a["omitted"], {"invalid_config": 1, "oversized": 1})
        self.assertNotIn("AGENTS.md", a["files"])

    @unittest.skipUnless(os.name == "posix", "Unix links and pipes")
    def test_links_and_pipes_not_consumed(self):
        target = self.write("outside/SKILL.md", SECRET)
        (self.root / "AGENTS.md").symlink_to(target)
        (self.root / "skills").symlink_to(target.parent)
        os.mkfifo(self.root / "CLAUDE.md")
        a = self.audit("inventory", self.root)
        self.assertFalse(a["files"])
        self.assertGreaterEqual(sum(a["omitted"].values()), 3)
        self.audit("usage", "claude", self.root / "AGENTS.md", code=2)
        self.audit("usage", "codex", self.root / "CLAUDE.md", code=2)

    def test_claude_one_message_multiple_blocks(self):
        def row(n):
            return {"type": "assistant", "message": {"id": SECRET, "usage": {
                "input_tokens": 20, "cache_creation_input_tokens": 5,
                "cache_read_input_tokens": 40, "output_tokens": n},
                "content": [{"type": "tool_use", "id": "a", "name": "mcp__" + SECRET,
                             "input": {"text": SECRET}}]}}
        f = self.write(SECRET, "\n".join(map(json.dumps, [row(1), row(3)])))
        a = self.audit("usage", "claude", f)
        self.assertEqual(a["tokens"], dict(new_input=25, cached_input=40, output=3))
        self.assertEqual(a["last_input"], dict(total=65, cached=40))
        self.assertEqual(a["mcp_calls"], 1)
        self.assertEqual(a["repeated"], 1)

    def test_codex_cumulative_snapshots_and_reasoning(self):
        def snapshot(n):
            return {"type": "event_msg", "payload": {"type": "token_count", "info": {
                "total_token_usage": {"input_tokens": n, "cached_input_tokens": 12,
                                      "output_tokens": 10, "reasoning_output_tokens": 5}}}}
        tool = {"type": "response_item", "payload": {"type": "function_call",
                "call_id": SECRET, "name": "exec_command", "arguments": SECRET}}
        f = self.write("codex.jsonl", "\n".join(map(json.dumps, [
            snapshot(20), snapshot(20), snapshot(50), tool, tool])))
        a = self.audit("usage", "codex", f)
        self.assertEqual(a["tokens"], dict(new_input=38, cached_input=12, output=10))
        self.assertIsNone(a["last_input"])
        self.assertEqual(a["tool_calls"], 1)
        self.assertEqual(a["mcp_calls"], 0)

    def test_last_input_uses_the_generation_and_expires_at_compaction(self):
        total = dict(input_tokens=900000, cached_input_tokens=300000, output_tokens=200)
        last = dict(input_tokens=130000, cached_input_tokens=90000, output_tokens=20)
        info = dict(total_token_usage=total, last_token_usage=last)
        event = dict(type="event_msg", payload=dict(type="token_count", info=info))
        data = json.dumps(event)
        report = self.audit("usage", "codex", self.write("session", data))
        self.assertEqual(report["last_input"], dict(total=130000, cached=90000))
        for marker in [dict(type="compacted"), dict(type="event_msg", payload=dict(type="context_compacted"))]:
            log = "\n".join([data, json.dumps(marker), data])
            self.assertIsNone(self.audit("usage", "codex", self.write("session", log))["last_input"])
        info["last_token_usage"] = dict(last, cached_input_tokens=-1)
        report = self.audit("usage", "codex", self.write("session", json.dumps(event)))
        self.assertIsNone(report["last_input"])
        self.assertEqual(report["tokens"]["new_input"], 600000)

    def test_late_claude_block_does_not_replace_newer_context(self):
        def event(ident, n):
            usage = dict(input_tokens=n, cache_creation_input_tokens=0,
                         cache_read_input_tokens=20, output_tokens=1)
            return json.dumps(dict(type="assistant", message=dict(id=ident, usage=usage)))

        log = "\n".join([event("a", 33), event("b", 17), event("a", 33)])
        self.assertEqual(self.audit("usage", "claude", self.write("session", log))["last_input"]["total"], 37)
        marker = json.dumps(dict(type="system", subtype="compact_boundary"))
        self.assertIsNone(self.audit("usage", "claude", self.write("session", log + "\n" + marker))["last_input"])

    def test_unknown_missing_negative_and_invalid_json(self):
        for payload in ({}, {"input_tokens": False, "output_tokens": 1},
                        {"input_tokens": -1, "output_tokens": 12}):
            row = {"type": "assistant", "message": {"id": SECRET, "usage": payload}}
            f = self.write("bad", json.dumps(row) + "\n" + SECRET + "\n[]")
            a = self.audit("usage", "claude", f)
            self.assertIsNone(a["tokens"])
            self.assertTrue(a["omitted"])

    def test_no_reconstruction_across_resets(self):
        def row(n):
            return json.dumps({"type": "event_msg", "payload": {"type": "token_count",
                "info": {"total_token_usage": {"input_tokens": n, "cached_input_tokens": 1,
                                               "output_tokens": 8}}}})
        f = self.write("reset", row(20) + "\n" + row(10))
        a = self.audit("usage", "codex", f)
        self.assertIsNone(a["tokens"])
        self.assertEqual(a["omitted"]["counter_reset"], 1)

    def test_concurrent_runs_do_not_write(self):
        self.write("AGENTS.md", SECRET)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            reports = list(pool.map(lambda _: self.audit("inventory", self.root), range(2)))
        self.assertEqual(reports[0], reports[1])
        self.assertEqual([p.name for p in self.root.iterdir()], ["AGENTS.md"])

    def test_redacted_pattern_counts_exclude_replayed_calls(self):
        def call(ident, name):
            return {"type": "response_item", "payload": {"type": "function_call",
                    "call_id": ident, "name": name, "arguments": SECRET}}
        one = call("1", "mcp__" + SECRET)
        data = [one, one, call("2", "mcp__" + SECRET), call("3", "spawn_agent"),
                {"type": "event_msg", "payload": {"type": "context_compacted"}}]
        f = self.write("repeat", "\n".join(map(json.dumps, data)))
        a = self.audit("usage", "codex", f)
        self.assertEqual(a["tool_calls"], 3)
        self.assertEqual(a["mcp_calls"], 2)
        self.assertEqual(a["agent_calls"], 1)
        self.assertEqual(a["repeated_calls"], 1)
        self.assertEqual(a["compactions"], 1)
        self.assertIsNone(a["tokens"])

    def test_mixed_sessions_are_rejected(self):
        rows = [{"type": "assistant", "sessionId": ident, "message": {"id": ident,
                 "usage": dict(input_tokens=1, output_tokens=2, cache_read_input_tokens=0,
                               cache_creation_input_tokens=0)}} for ident in (SECRET, "other")]
        f = self.write("mixed", "\n".join(map(json.dumps, rows)))
        self.audit("usage", "claude", f, code=2)

    def test_limit_does_not_read_following_rows(self):
        f = self.write("large", "x" * (1024 * 1024 + 2) + "\n" + SECRET)
        a = self.audit("usage", "codex", f)
        self.assertEqual(a["omitted"]["truncated"], 1)
        self.assertEqual(a["records"], 0)
        with f.open("wb") as out:
            out.truncate(64 * 1024 * 1024 + 1)
        self.audit("usage", "codex", f, code=2)

    def test_repetitions_report_sources_not_file_names(self):
        for name in ("AGENTS.md", ".claude/rules/" + SECRET + ".md"):
            self.write(name, SECRET)
        result = self.audit("inventory", self.root)
        self.assertEqual(result["duplicates"], [{".claude/rules": 1, "AGENTS.md": 1}])

    def test_config_flag_cannot_be_abbreviated_or_echo_bad_input(self):
        bad = subprocess.run([sys.executable, "-I", "-B", SCRIPT, "inventory", self.root,
                              "--conf", SECRET], capture_output=True, text=True, timeout=10)
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(SECRET, bad.stdout + bad.stderr)
        self.assertNotIn(str(self.root), bad.stdout + bad.stderr)
