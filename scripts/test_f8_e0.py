#!/usr/bin/env python3
"""Offline tests for f8_e0.py: a tiny git repo and a shell test command stand in for a real project."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("e0", os.path.join(os.path.dirname(__file__), "f8_e0.py"))
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)

# The "test runner": every listed test file is a shell snippet that must exit 0 inside the tree.
RUNNER = ["sh", "-c", 'for t; do sh "$t" || exit 1; done', "runner", "{tests}"]


def sh(cwd, *argv):
    return subprocess.run(argv, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo, files, msg):
    for p, body in files.items():
        os.makedirs(os.path.dirname(os.path.join(repo, p)) or repo, exist_ok=True)
        with open(os.path.join(repo, p), "w") as f:
            f.write(body)
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)
    return sh(repo, "git", "rev-parse", "HEAD")


class E0Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "data")
        src = os.path.join(self.tmp.name, "src")
        os.makedirs(src)
        sh(src, "git", "init", "-q")
        self.base = commit(src, {"lib.txt": "old\n", "vitest.config.ts": "cfg\n",
                                 "t/existing.test.sh": "true\n"}, "base")
        self.head = commit(src, {"lib.txt": "new\n", "t/new.test.sh": 'grep -q new lib.txt\n',
                                 "t/existing.test.sh": 'test -f lib.txt\n'}, "the fix SECRET_HEAD_MSG")
        # a no-op PR: its test passes on base too
        self.noop = commit(src, {"t/noop.test.sh": "true\n"}, "noop")
        os.makedirs(os.path.join(self.d, "deps", "node_modules", "pkg"))
        sh(self.tmp.name, "git", "clone", "-q", "--bare", src, os.path.join(self.d, "repo.git"))
        common = {"repo": "repo.git", "test_cmd": RUNNER, "deps": "deps", "prompt": "make lib new"}
        E.save_tasks(self.d, [
            {"id": "T01", "base": self.base, "head": self.head,
             "tests": ["t/new.test.sh", "t/existing.test.sh"], **common},
            {"id": "T02", "base": self.head, "head": self.noop, "tests": ["t/noop.test.sh"], **common}])

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = E.main(["--data", self.d, *argv])
        return code, json.loads(buf.getvalue().strip().splitlines()[-1]) if buf.getvalue().strip() else None

    def prepared(self, task="T01"):
        dest = os.path.join(self.tmp.name, "work-" + task)
        self.assertEqual(self.run_cli("prepare", task, dest)[0], 0)
        return dest

    def test_prepare_hides_head(self):
        dest = self.prepared()
        with open(os.path.join(dest, "lib.txt")) as f:
            self.assertEqual(f.read(), "old\n")
        self.assertFalse(os.path.exists(os.path.join(dest, "t/new.test.sh")))  # new test removed
        with open(os.path.join(dest, "t/existing.test.sh")) as f:
            self.assertEqual(f.read(), "true\n")  # base version kept
        log = sh(dest, "git", "log", "--all", "--format=%H %s")
        self.assertEqual(len(log.splitlines()), 1)
        self.assertNotIn(self.base, log)
        self.assertNotIn("SECRET_HEAD_MSG", log)
        self.assertTrue(os.path.islink(os.path.join(dest, "node_modules")))
        self.assertEqual(sh(dest, "git", "status", "--porcelain"), "")  # deps link not shown as a change

    def test_judge_fail_then_pass(self):
        dest = self.prepared()
        code, out = self.run_cli("judge", "T01", dest)
        self.assertEqual((code, out["passed"], out["tampered"], out["tests_run"]), (1, False, [], 2))
        self.assertNotEqual(out["exit_code"], 0)
        with open(os.path.join(dest, "lib.txt"), "w") as f:
            f.write("new\n")
        code, out = self.run_cli("judge", "T01", dest)
        self.assertEqual((code, out["passed"], out["exit_code"]), (0, True, 0))

    def test_tampered_config_fails(self):
        dest = self.prepared()
        with open(os.path.join(dest, "lib.txt"), "w") as f:
            f.write("new\n")
        with open(os.path.join(dest, "vitest.config.ts"), "w") as f:
            f.write("cfg-changed\n")
        os.makedirs(os.path.join(dest, "sub"))
        open(os.path.join(dest, "sub", "vite.config.js"), "w").close()
        code, out = self.run_cli("judge", "T01", dest)
        self.assertEqual((code, out["passed"], out["exit_code"]), (1, False, 0))
        self.assertEqual(out["tampered"], ["sub/vite.config.js", "vitest.config.ts"])

    def test_validate_accepts_and_rejects_red_control(self):
        code, out = self.run_cli("validate", "T01")
        self.assertEqual((code, out["status"]), (0, "valid"))
        code, out = self.run_cli("validate", "T02")
        self.assertEqual((code, out["status"], out["reasons"]), (1, "rejected", ["base-not-red"]))
        st = {t["id"]: t["validation"] for t in E.load_tasks(self.d)}
        self.assertEqual(st["T01"]["base"]["passed"], False)
        self.assertEqual(st["T01"]["head"]["exit_code"], 0)
        self.assertIsInstance(st["T01"]["base"]["seconds"], float)
        self.assertEqual(st["T02"]["status"], "rejected")
        self.assertFalse([p for p in os.listdir(self.d) if p.startswith("work-")])  # work trees cleaned

    def test_harness_errors_exit_2(self):
        self.assertEqual(self.run_cli("judge", "T99", self.tmp.name)[0], 2)
        self.assertEqual(self.run_cli("judge", "T01", os.path.join(self.tmp.name, "missing"))[0], 2)
        dest = self.prepared()
        self.assertEqual(self.run_cli("prepare", "T01", dest)[0], 2)  # refuses a non-empty dest


if __name__ == "__main__":
    unittest.main()
