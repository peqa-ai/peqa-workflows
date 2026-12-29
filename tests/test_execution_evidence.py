"""Integration tests with isolated Git projects and real local commands."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/execution_evidence.py"
COMMAND = [sys.executable, "-c", "print('OK')"]


class ExecutionEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "my repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.file = self.repo / "a file"
        self.file.write_text("a")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")

    def git(self, *args, root=None):
        subprocess.run(["git", "-C", str(root or self.repo), "-c", "user.name=Tests",
                        "-c", "user.email=test@example.invalid", *args],
                       check=True, capture_output=True)

    def invoke(self, receipt=None, *options, cmd=COMMAND, env=None, expected=0):
        args = ["run"] if receipt is None else ["verify", "--receipt", str(receipt)]
        result = subprocess.run([sys.executable, str(SCRIPT), *args, "--repo", str(self.repo),
                                 "--environment", "linux-test-1", *options, "--", *cmd],
                                capture_output=True, text=True, timeout=25, env=env)
        self.assertEqual(result.returncode, expected, result)
        self.assertEqual(result.stderr, "")
        self.assertLess(len(result.stdout), 4096)
        return json.loads(result.stdout)

    def test_abandoned_process_group_invalidates_a_successful_launcher(self):
        worker = "import time; time.sleep(3)"
        cmd = [sys.executable, "-c", "import subprocess,sys; subprocess.Popen([sys.executable, '-c', sys.argv[1]])", worker]
        record = self.invoke(cmd=cmd)
        self.assertEqual(record["status"], "incomplete")
        self.assertFalse(record["reusable"])
        self.invoke(record["receipt"], cmd=cmd, expected=1)

    def test_host_cancellation_stops_the_isolated_group(self):
        for sig in (signal.SIGTERM, signal.SIGHUP):
            ready = self.repo / f"ready-{sig}"
            cmd = [sys.executable, "-c",
                   "import os,pathlib,sys,time; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(15)",
                   str(ready)]
            with subprocess.Popen([sys.executable, str(SCRIPT), "run", "--repo", str(self.repo),
                                   "--environment", "test", "--", *cmd], stdout=subprocess.PIPE) as proc:
                for _ in range(500):
                    if ready.exists() and ready.stat().st_size:
                        break
                    time.sleep(0.02)
                pid = int(ready.read_text())
                try:
                    proc.send_signal(sig)
                    out, _ = proc.communicate(timeout=5)
                    self.assertEqual(proc.returncode, 128 + sig)
                    self.assertEqual(json.loads(out)["status"], "interrupted")
                    with self.assertRaises(ProcessLookupError):
                        os.kill(pid, 0)
                finally:
                    try:
                        os.killpg(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_private_summary_and_concurrent_runs(self):
        cmd = [sys.executable, "-c", "print('sensitive'*100000); print('Ran 14 tests in 0.234s')"]
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            records = list(pool.map(lambda _: self.invoke(cmd=cmd), range(2)))
        self.assertNotEqual(records[0]["receipt"], records[1]["receipt"])
        for result in records:
            self.assertTrue(result["reusable"])
            self.assertEqual(result["tests_run"], 14)
            self.assertNotIn("sensitive", json.dumps(result))
            log, receipt = Path(result["log"]), Path(result["receipt"])
            self.assertIn("sensitive", log.read_text())
            self.assertNotIn("sensitive", receipt.read_text())
            self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(log.parent.stat().st_mode), 0o700)
            self.assertTrue(self.invoke(receipt, cmd=cmd)["reusable"])

    def test_invalid_receipt_does_not_echo_fields_or_accept_false_as_success(self):
        receipt = Path(self.invoke()["receipt"])
        record = json.loads(receipt.read_bytes())
        for code in ("sensitive", False, 0.0, -1, 256):
            raw = json.dumps(dict(record, exit_code=code)).encode()
            replacement = receipt.with_name(hashlib.sha256(raw).hexdigest() + ".json")
            replacement.write_bytes(raw)
            replacement.chmod(0o600)
            response = self.invoke(replacement, expected=2)
            self.assertFalse(response["reusable"])
            self.assertNotIn("sensitive", json.dumps(response))

    def test_exact_argv_environment_cwd_and_head(self):
        sub = self.repo / "sub"
        sub.mkdir()
        result = self.invoke(None, "--cwd", "sub")
        receipt = result["receipt"]
        for opts, cmd, env in [
            ([], COMMAND, None),
            (["--cwd", "sub"], COMMAND + ["extra"], None),
            (["--cwd", "sub"], COMMAND, dict(os.environ, EVIDENCE_TEST="changed")),
            (["--cwd", "sub", "--environment", "new"], COMMAND, None),
        ]:
            self.assertFalse(self.invoke(receipt, *opts, cmd=cmd, env=env, expected=1)["reusable"])
        self.git("commit", "--allow-empty", "-qm", "new head")
        self.assertFalse(self.invoke(receipt, "--cwd", "sub", expected=1)["reusable"])

    def test_modified_staged_untracked_and_changed_while_running(self):
        untracked = self.repo / "untracked"
        untracked.write_text("before")
        self.file.write_text("dirty")
        receipt = self.invoke()["receipt"]
        untracked.write_text("after")
        self.invoke(receipt, expected=1)
        untracked.write_text("before")
        self.assertTrue(self.invoke(receipt)["reusable"])
        self.file.write_text("other")
        self.invoke(receipt, expected=1)
        self.file.write_text("dirty")
        self.git("add", ".")
        self.invoke(receipt, expected=1)
        cmd = [sys.executable, "-c", "open('new', 'w').close()"]
        changed = self.invoke(cmd=cmd)
        self.assertFalse(changed["reusable"])
        self.invoke(changed["receipt"], cmd=cmd, expected=1)

    def test_nested_gitlink_and_untracked_child(self):
        child = self.repo / "child"
        self.git("clone", "-q", str(self.repo), str(child))
        self.git("add", "child")
        self.git("commit", "-qm", "gitlink")
        receipt = self.invoke()["receipt"]
        (child / "new").write_text("only in child")
        self.invoke(receipt, expected=1)
        (child / "new").unlink()
        self.git("commit", "--allow-empty", "-qm", "child head", root=child)
        self.invoke(receipt, expected=1)
        (child / ".git").rename(child / "inactive")
        self.invoke(receipt, expected=2)

    def test_zero_tests_and_ambiguous_checkout_do_not_validate(self):
        cmd = [sys.executable, "-c", "print('Ran 0 tests in 0.000s')"]
        record = self.invoke(cmd=cmd)
        self.assertFalse(record["reusable"])
        self.invoke(record["receipt"], cmd=cmd, expected=1)
        self.invoke(env=dict(os.environ, GIT_DIR="elsewhere"), expected=2)
        receipt = self.invoke()["receipt"]
        self.git("checkout", "-qb", "new-branch")
        self.invoke(receipt, expected=1)

    def test_failed_signal_timeout_and_invalid_arguments(self):
        for source, code in [
            ("import sys; print('sensitive',file=sys.stderr); sys.exit(19)", 19),
            ("import os,signal; os.kill(os.getpid(),signal.SIGTERM)", 128 + signal.SIGTERM),
            ("import time; time.sleep(10)", 124),
        ]:
            cmd = [sys.executable, "-c", source]
            result = self.invoke(None, "--timeout", "1", cmd=cmd, expected=code)
            self.assertFalse(result["reusable"])
            self.assertEqual(result["exit_code"], code)
            self.assertNotIn("sensitive", json.dumps(result))
            self.invoke(result["receipt"], cmd=cmd, expected=1)
        for opts in [["--timeout", "0"], ["--cwd", ".."], ["--bad-flag", "sensitive"]]:
            self.assertNotIn("sensitive", json.dumps(self.invoke(None, *opts, expected=2)))
        self.invoke(cmd=[], expected=2)
        self.invoke(cmd=["missing-executable-peqa-test"], expected=2)
        self.invoke(env=dict(os.environ, PATH=""), expected=2)

    def test_tampered_log_receipt_and_unsafe_paths(self):
        record = self.invoke()
        receipt, log = Path(record["receipt"]), Path(record["log"])
        log.write_text("changed")
        self.invoke(receipt, expected=1)
        receipt.write_text("{}")
        self.invoke(receipt, expected=2)
        self.invoke(self.file, expected=2)
        other = self.invoke()
        Path(other["log"]).unlink()
        Path(other["log"]).symlink_to(self.file)
        self.invoke(other["receipt"], expected=2)
        self.assertEqual(self.file.read_text(), "a")

    def test_no_implicit_shell_and_no_symlink_storage(self):
        cmd = [sys.executable, "-c", "import sys; print(sys.argv[1])", "$(touch vulnerable)"]
        self.invoke(cmd=cmd)
        self.assertFalse((self.repo / "vulnerable").exists())
        base = self.repo / ".git" / "peqa" / "evidence"
        base.rename(base.with_name("old"))
        base.symlink_to(self.repo)
        self.invoke(expected=2)
        self.assertEqual(sorted(p.name for p in self.repo.iterdir()), [".git", "a file"])
