"""End-to-end preparation on local repositories, without a host or account."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class TaskContextTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.git("init", "-q")
        self.git("commit", "--allow-empty", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.repo, "-c", "user.name=Fixture",
                                        "-c", "user.email=test@example.invalid", *args], text=True).strip()

    def prepare(self, *args, code=0, env=None):
        res = subprocess.run([sys.executable, "-I", SCRIPTS / "task_context.py", "--repo", self.repo,
                              "--runtime", "codex", *args], capture_output=True, text=True, env=env)
        self.assertEqual(res.returncode, code, res)
        self.assertFalse(res.stderr)
        self.assertLessEqual(len(res.stdout.encode()), 32768)
        return json.loads(res.stdout)

    def test_read_only_from_outside_and_concurrent(self):
        (self.repo / ".env").write_text("SENSITIVE")
        (self.repo / "CODING_STANDARDS.md").write_text("# Standards\n## Scope\n- Rule")
        (self.repo / "AGENTS.md").write_text("CODING_STANDARDS.md")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            reports = list(pool.map(lambda _: self.prepare("--path", "lib/app.py"), range(2)))
        for report in reports:
            self.assertEqual(report["head"], self.base)
            self.assertEqual(report["standards"]["paths"][0]["standards"], ["CODING_STANDARDS.md"])
            self.assertFalse(report["memory"]["store_exists"])
            self.assertFalse(report["usage"]["enabled"])
            self.assertIn("secrets", report["guarantees"]["not_verified"])
            self.assertNotIn("SENSITIVE", str(report))
        self.assertFalse((self.repo / ".git/peqa").exists())
        self.assertFalse((self.repo / ".peqa").exists())

    def test_only_relevant_memory_and_bounded_committed_delta(self):
        for topic in ["ledger", "unrelated"]:
            subprocess.run([sys.executable, SCRIPTS / "project_memory.py", "save", "--repo", self.repo,
                            "--category", topic, "--id", topic, "--title", topic, "--source", "test",
                            "--scope", "project", "--body", topic + " details"], check=True, capture_output=True)
        self.git("add", ".")
        self.git("commit", "-qm", "notes")
        report = self.prepare("--path", "ledger.py", "--since-head", self.base)
        self.assertEqual([n["metadata"]["id"] for n in report["memory"]["items"]], ["ledger"])
        expected = self.git("diff", "--name-only", self.base, "HEAD").splitlines()
        self.assertEqual(report["delta"]["paths"], expected)
        self.assertEqual(report["delta"]["changed"], len(expected))
        self.assertEqual(report["delta"]["base"], self.base)
        self.assertNotIn("unrelated details", str(report))
        self.git("checkout", "-q", "--detach", self.base)
        self.prepare("--query", "ledger", "--since-head", report["head"], code=2)
        self.assertIsNone(self.prepare("--query", "ledger")["branch"])

    def test_rejects_unbounded_or_ambiguous_input(self):
        for args in [[], ["--path", "../outside"], ["--path", "/outside"],
                     ["--path", "a"] * 33, ["--query", "abc", "--since-head", "HEAD"],
                     ["--invalid", "secret"]]:
            self.assertNotIn("secret", str(self.prepare(*args, code=2)))
        self.prepare("--path", "a", env=dict(os.environ, PATH=""), code=2)

    def test_worktree_status_excludes_ignored_content_and_skips_filter_drivers(self):
        (self.repo / "tracked").write_text("before")
        (self.repo / ".gitignore").write_text("private\n")
        self.git("add", ".")
        self.git("commit", "-qm", "tracked")
        (self.repo / "tracked").write_text("after")
        (self.repo / "new").touch()
        (self.repo / "private").touch()
        state = self.prepare("--query", "example")["worktree"]
        self.assertEqual(state["changed"], 2)
        self.assertEqual(set(state["paths"]), {"tracked", "new"})
        self.git("config", "filter.sample.clean", "touch unexpected")
        (self.repo / ".gitattributes").write_text("* filter=sample\n")
        self.assertEqual(self.prepare("--path", "tracked")["worktree"]["status"], "filters_configured")
        self.assertFalse((self.repo / "unexpected").exists())

    def test_delta_truncation_is_visible(self):
        for n in range(45):
            (self.repo / str(n)).touch()
        self.git("add", ".")
        self.git("commit", "-qm", "large delta")
        report = self.prepare("--query", "example", "--since-head", self.base)
        self.assertEqual(report["delta"]["changed"], 45)
        self.assertTrue(report["delta"]["truncated"])
        self.assertEqual(len(report["delta"]["paths"]), 40)
