from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/continuity.py"
PRIVATE = "private-canary"
BLIND = dict(objective="Revisar", version="r42", sources="src/app", acceptance="Sin duplicados")
BRIEF = dict(BLIND, state="Cambio local", decisions="Sin migración", evidence="Pruebas pendientes",
             pending="Verificar", next_action="Ejecutar pruebas")


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def invoke(self, *args, data=None, code=0):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        result = subprocess.run([sys.executable, "-I", "-B", SCRIPT, *args], cwd=self.root,
                                input=raw, capture_output=True, timeout=10)
        self.assertNotIn(PRIVATE.encode(), result.stdout + result.stderr)
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def test_decision_boundaries(self):
        cases = [
            ([], "unknown"),
            (["--idle-minutes", "60"], "prepare"),
            (["--input-tokens", "119999"], "continue"),
            (["--input-tokens", "120000"], "prepare"),
            (["--input-tokens", "199999", "--phase-change"], "prepare"),
            (["--input-tokens", "200000"], "prepare"),
            (["--input-tokens", "200000", "--phase-change"], "consider_fresh"),
            (["--input-tokens", "120000", "--idle-minutes", "59"], "prepare"),
            (["--input-tokens", "120000", "--idle-minutes", "60"], "consider_fresh"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(self.invoke("advise", *args)["action"], expected)

    def test_cache_and_repetitions_are_independent(self):
        for cached, expected in [("0", True), ("190000", False), (None, None)]:
            flags = ["--cached-tokens", cached] if cached else []
            report = self.invoke("advise", "--input-tokens", "200000", *flags, "--repeated-calls", "4")
            self.assertIs(report["large_uncached_input"], expected)
            self.assertTrue(report["check_repetitions"])
            self.assertEqual(report["action"], "prepare")

    def test_only_last_call_counts(self):
        usage = dict(tokens=dict(new_input=999999), omitted={}, last_input=None, repeated_calls=0)
        self.assertEqual(self.invoke("advise", "--audit", data=usage)["action"], "unknown")
        usage["last_input"] = dict(total=250000, cached=230000)
        report = self.invoke("advise", "--audit", "--phase-change", data=usage)
        self.assertEqual(report["action"], "consider_fresh")
        self.assertFalse(report["large_uncached_input"])
        usage["omitted"] = {"truncated": 1}
        self.assertEqual(self.invoke("advise", "--audit", data=usage)["action"], "unknown")
        self.invoke("advise", "--audit", "--input-tokens", "1", data=usage, code=2)

    def test_real_audit_pipeline_uses_latest_call_and_detects_repeated_reads(self):
        audit = SCRIPT.parents[1] / "skills/audita-entorno/scripts/audit.py"
        path = self.root / "session.jsonl"
        tool = dict(type="function_call", arguments=PRIVATE, name="read_file")
        total = dict(input_tokens=550000, cached_input_tokens=110000, output_tokens=400)
        last = dict(input_tokens=210000, cached_input_tokens=0, output_tokens=200)
        info = dict(total_token_usage=total, last_token_usage=last)
        rows = [dict(type="event_msg", payload=dict(type="token_count", info=None)),
                dict(type="response_item", payload=dict(tool, call_id="a")),
                dict(type="response_item", payload=dict(tool, call_id="b")),
                dict(type="event_msg", payload=dict(type="token_count", info=info))]
        path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
        data = subprocess.check_output([sys.executable, "-I", "-B", audit, "usage", "codex", path])
        self.assertNotIn(PRIVATE.encode(), data)
        self.assertEqual(self.invoke("advise", "--audit", "--idle-minutes", "60", data=data),
                         dict(input_tokens=210000, action="consider_fresh",
                              large_uncached_input=True, check_repetitions=True))

    def test_reject_invalid_without_echo(self):
        for args in [["--cached-tokens", "2"], ["--input-tokens", "1", "--cached-tokens", "2"],
                     ["--idle-minutes", "-1"], ["--input-tokens", PRIVATE], ["--repeated-calls", "2.5"]]:
            self.invoke("advise", *args, code=2)
        for bad in [dict(omitted={}, last_input=dict(total=True, cached=0), repeated_calls=0),
                    {}, b'{"k":0,"k":1}', b"[", b"x" * 17000]:
            self.invoke("advise", "--audit", data=bad, code=2)

    def test_brief_modes_are_separate(self):
        self.assertEqual(self.invoke("brief", data=BRIEF), BRIEF)
        self.assertEqual(self.invoke("brief", "--blind", data=BLIND), BLIND)
        self.invoke("brief", "--blind", data=dict(BRIEF, decisions=PRIVATE), code=2)
        self.invoke("brief", data=BLIND, code=2)
        for value in ["   ", "a " * 301, "a" * 17000, [], 0, "x\x00"]:
            self.invoke("brief", data=dict(BRIEF, sources=value), code=2)

    def test_isolated_concurrent_tasks(self):
        def task(n):
            return self.invoke("brief", data=dict(BRIEF, version=str(n)))["version"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(task, range(6))), list(map(str, range(6))))
        self.assertEqual(list(self.root.iterdir()), [])
