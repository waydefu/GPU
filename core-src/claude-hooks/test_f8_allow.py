#!/usr/bin/env python3
"""Tests for f8-allow (user passes) and its contract with f8-redline.py. Run: python3 test_f8_allow.py"""
import json, os, re, stat, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ALLOW = os.path.join(HERE, "f8-allow")
GUARD = os.path.join(HERE, "f8-redline.py")


def read(path):
    with open(path) as f:
        return f.read()


class F8Allow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "allow")
        self.env = dict(os.environ, F8_REDLINE_ALLOW_DIR=self.dir, F8_REDLINE_LOG="", HOME=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_allow(self, *args):
        return subprocess.run([sys.executable, ALLOW, *args], env=self.env, capture_output=True, text=True)

    def files(self):
        return sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []

    def load(self, name):
        with open(os.path.join(self.dir, name)) as f:
            return json.load(f)

    def guard(self, cmd):
        p = subprocess.run([sys.executable, "-I", GUARD], env=self.env, capture_output=True, text=True,
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}))
        return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if p.stdout else "allow"

    def test_sha_pass_default_hour_mode_600(self):
        r = self.run_allow("AB12cd34ef56")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.files(), ["sha-ab12cd34ef56.json"])
        o = self.load("sha-ab12cd34ef56.json")
        self.assertEqual(o["sha"], "ab12cd34ef56")
        self.assertAlmostEqual(o["until"], time.time() + 3600, delta=5)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.dir, "sha-ab12cd34ef56.json")).st_mode), 0o600)

    def test_sha_pass_for(self):
        self.assertEqual(self.run_allow("ab12cd34ef56", "--for", "30m").returncode, 0)
        self.assertAlmostEqual(self.load("sha-ab12cd34ef56.json")["until"], time.time() + 1800, delta=5)

    def test_bad_input_exits_2(self):
        for args in (["xyz"], ["ab12cd34ef5"], ["ab12cd34ef56", "--for", "25h"], ["ab12cd34ef56", "--for", "10"],
                     ["--rule", "kill", "--for", "2d"], ["--rule", "kill", "--for", "0m"], ["--rule", "nope", "--for", "1h"],
                     ["--rule", "stable", "--for", "1h"], ["--rule", "frozen", "--for", "1h"],
                     ["--rule", "guard-pass", "--for", "1h"], ["--rule", "gpu-client", "--for", "1h"],
                     ["--rule", "display", "--for", "1h"], ["--bogus"], []):
            self.assertEqual(self.run_allow(*args).returncode, 2, args)
        self.assertEqual(self.files(), [])

    def test_rule_pass(self):
        r = self.run_allow("--rule", "kill", "--for", "2h")
        self.assertEqual(r.returncode, 0, r.stderr)
        (name,) = self.files()
        o = self.load(name)
        self.assertEqual(o["id"], "kill")
        self.assertAlmostEqual(o["until"], time.time() + 7200, delta=5)
        self.assertEqual(self.run_allow("--rule", "kill", "--for", "24h").returncode, 0)

    def test_rule_pass_defaults_to_3h_and_speaks_chinese(self):
        r = self.run_allow("--rule", "delete-root")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r'^已放行「刪掉整個資料夾」這一類操作，到 (明天 )?[0-9]{2}:[0-9]{2} 為止。\n$')
        (name,) = self.files()
        self.assertAlmostEqual(self.load(name)["until"], time.time() + 3 * 3600, delta=5)
        self.assertRegex(self.run_allow("ab12cd34ef56").stdout, r'^已放行這一條指令一次，到 (明天 )?[0-9]{2}:[0-9]{2} 前有效。\n$')
        r = self.run_allow("--rule", "stable")
        self.assertEqual((r.returncode, r.stderr), (2, "「動到日常使用的桌面（Stable :1）」這一類不能放行。\n"))
        self.assertEqual(self.run_allow("--rule", "kill", "--for", "25h").stderr, "放行最長 24 小時。\n")
        self.assertEqual(self.run_allow("--rule", "nope").stderr, "沒有這條規則：nope。\n")

    def test_list_and_revoke(self):
        self.run_allow("ab12cd34ef56")
        self.run_allow("--rule", "kill", "--for", "1h")
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, "junk.json"), "w") as f:
            f.write("not json")
        out = self.run_allow("--list").stdout
        self.assertIn("sha-ab12cd34ef56.json：這一條指令（sha ab12cd34ef56）一次，到 ", out)
        self.assertIn("：「一次關掉一批程式」這一類操作，到 ", out)
        self.assertNotIn("junk", out)
        self.assertEqual(len(out.splitlines()), 2)
        r = self.run_allow("--revoke", "sha-ab12cd34ef56")
        self.assertEqual((r.returncode, r.stdout), (0, "已撤銷 sha-ab12cd34ef56.json。\n"))
        self.assertNotIn("sha-ab12cd34ef56.json", self.files())
        self.assertEqual(self.run_allow("--revoke", "sha-ab12cd34ef56").returncode, 2)
        self.assertEqual(self.run_allow("--revoke", "../x").returncode, 2)
        self.assertEqual(self.run_allow("--help").returncode, 0)
        for n in self.files():
            self.run_allow("--revoke", n)
        self.assertEqual(self.run_allow("--list").stdout, "目前沒有任何放行。\n")

    def test_rule_ids_and_labels_match_the_guard(self):
        src = read(GUARD)
        guard_ids = set(re.findall(r'deny\("([a-z-]+)"', src)) | {"internal-error", "unknown-client"}
        ns, g = {}, {}
        exec(compile(read(ALLOW).replace('if __name__ == "__main__":', 'if False:'), ALLOW, "exec"), ns)
        exec(compile(src.replace('if __name__ == "__main__":', 'if False:'), GUARD, "exec"), g)
        self.assertEqual(set(ns["LABELS"]), guard_ids)
        self.assertEqual(ns["LABELS"], {k: v[0] for k, v in g["ZH"].items()})
        self.assertEqual(ns["NEVER"], g["NEVER_PASS"] | {"unknown-client"})
        self.assertTrue(all(g["ZH"][k][1] for k in g["CATASTROPHIC"]))

    def test_guard_honours_passes(self):
        reason = self.guard("pkill zzz")
        sha = re.search(r'\[kill sha=([0-9a-f]{12})\]$', reason).group(1)
        self.run_allow(sha)
        self.assertEqual(self.guard("pkill zzz"), "allow")
        self.assertEqual(self.files(), [])  # used up
        self.assertNotEqual(self.guard("pkill zzz"), "allow")
        self.run_allow("--rule", "kill", "--for", "1m")
        self.assertEqual(self.guard("pkill zzz"), "allow")
        self.assertEqual(self.guard("killall q"), "allow")
        self.assertIn("[guard-pass sha=", self.guard("f8-allow " + sha))
        self.assertEqual(self.guard("f8-allow --list"), "allow")


if __name__ == "__main__":
    unittest.main()
