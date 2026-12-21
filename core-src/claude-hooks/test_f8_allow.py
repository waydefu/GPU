#!/usr/bin/env python3
"""Tests for f8-allow (user passes) and its contract with f8-redline.py. Run: python3 test_f8_allow.py"""
import contextlib, io, json, os, re, stat, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ALLOW = os.path.join(HERE, "f8-allow")
GUARD = os.path.join(HERE, "f8-redline.py")


def read(path):
    with open(path) as f:
        return f.read()


def load_guard():
    g = {"__name__": "f8_redline"}
    exec(compile(read(GUARD).replace('if __name__ == "__main__":', 'if False:'), GUARD, "exec"), g)
    return g


class F8Allow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "allow")
        self.log = os.path.join(self.tmp.name, "decisions.jsonl")
        self.env = dict(os.environ, F8_REDLINE_ALLOW_DIR=self.dir, F8_REDLINE_LOG=self.log, HOME=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_allow(self, *args):
        return subprocess.run([sys.executable, ALLOW, *args], env=self.env, capture_output=True, text=True)

    def logged(self, sha, rid, decision="deny"):
        with open(self.log, "a") as f:
            f.write(json.dumps({"ts": 1, "client": "claude", "tool": "Bash", "id": rid, "class": "x", "cmd_sha": sha,
                                "word": "w", "decision": decision}) + "\n")

    def files(self):
        return sorted(os.listdir(self.dir)) if os.path.isdir(self.dir) else []

    def load(self, name):
        with open(os.path.join(self.dir, name)) as f:
            return json.load(f)

    def guard(self, cmd, cwd=None):
        d = {"tool_name": "Bash", "tool_input": {"command": cmd}}
        if cwd:
            d["cwd"] = cwd
        p = subprocess.run([sys.executable, "-I", GUARD], env=self.env, capture_output=True, text=True,
                           input=json.dumps(d))
        return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if p.stdout else "allow"

    def test_sha_pass_names_its_rule_default_hour_mode_600(self):
        self.logged("ab12cd34ef56", "kill")
        r = self.run_allow("AB12cd34ef56")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.files(), ["sha-ab12cd34ef56-kill.json"])
        o = self.load("sha-ab12cd34ef56-kill.json")
        self.assertEqual((o["sha"], o["id"]), ("ab12cd34ef56", "kill"))
        self.assertAlmostEqual(o["until"], time.time() + 3600, delta=5)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.dir, "sha-ab12cd34ef56-kill.json")).st_mode), 0o600)
        self.assertRegex(r.stdout, r'^已放行這一條指令的「一次關掉一批程式」一次，到 (明天 )?[0-9]{2}:[0-9]{2} 前有效。\n$')

    def test_sha_pass_takes_the_latest_logged_rule(self):
        self.logged("ab12cd34ef56", "repo-delete")
        self.logged("000000000000", "kill")
        self.logged("ab12cd34ef56", "delete-root")
        self.assertEqual(self.run_allow("ab12cd34ef56").returncode, 0)
        self.assertEqual(self.files(), ["sha-ab12cd34ef56-delete-root.json"])

    def test_sha_pass_needs_a_log_line(self):
        for env in ({}, {"F8_REDLINE_LOG": ""}, {"F8_REDLINE_LOG": os.path.join(self.tmp.name, "missing")}):
            self.env.update(env)
            r = self.run_allow("ab12cd34ef56")
            self.assertEqual(r.returncode, 2, env)
            self.assertIn("f8-allow --rule <規則>", r.stderr)
        self.assertEqual(self.files(), [])

    def test_sha_pass_never_for_never_ids_but_for_internal_error(self):
        self.logged("ab12cd34ef56", "guard-pass")
        r = self.run_allow("ab12cd34ef56")
        self.assertEqual((r.returncode, r.stderr), (2, "「代理替自己放行」這一類不能放行。\n"))
        self.logged("ab12cd34ef56", "internal-error")
        self.assertEqual(self.run_allow("ab12cd34ef56").returncode, 0)
        self.assertEqual(self.files(), ["sha-ab12cd34ef56-internal-error.json"])
        r = self.run_allow("--rule", "internal-error")
        self.assertEqual(r.returncode, 2)
        self.assertIn("f8-allow <sha>", r.stderr)

    def test_sha_pass_for(self):
        self.logged("ab12cd34ef56", "kill")
        self.assertEqual(self.run_allow("ab12cd34ef56", "--for", "30m").returncode, 0)
        self.assertAlmostEqual(self.load("sha-ab12cd34ef56-kill.json")["until"], time.time() + 1800, delta=5)

    def test_temp_file_never_follows_a_link(self):
        self.logged("ab12cd34ef56", "kill")
        os.makedirs(self.dir)
        target = os.path.join(self.tmp.name, "target")
        with open(target, "w") as f:
            f.write("keep")
        os.symlink(target, os.path.join(self.dir, "sha-ab12cd34ef56-kill.json.tmp"))
        self.assertEqual(self.run_allow("ab12cd34ef56").returncode, 0)
        self.assertEqual(read(target), "keep")
        self.assertEqual(self.files(), ["sha-ab12cd34ef56-kill.json"])
        self.assertFalse(os.path.islink(os.path.join(self.dir, "sha-ab12cd34ef56-kill.json")))

    def test_bad_input_exits_2(self):
        for args in (["xyz"], ["ab12cd34ef5"], ["ab12cd34ef56", "--for", "25h"], ["ab12cd34ef56", "--for", "10"],
                     ["--rule", "kill", "--for", "2d"], ["--rule", "kill", "--for", "0m"], ["--rule", "nope", "--for", "1h"],
                     ["--rule", "frozen", "--for", "1h"], ["--rule", "guard-pass", "--for", "1h"],
                     ["--rule", "unknown-client", "--for", "1h"], ["--rule", "internal-error"], ["--bogus"], []):
            self.assertEqual(self.run_allow(*args).returncode, 2, args)
        self.assertEqual(self.files(), [])

    def test_stable_ids_take_a_pass(self):  # the user's decision of 2026-12-21: Stable :1 is liftable by a pass
        for rid in ("stable", "display", "gpu-client"):
            r = self.run_allow("--rule", rid, "--for", "1h")
            self.assertEqual(r.returncode, 0, (rid, r.stderr))
        names = self.files()
        self.assertEqual(sorted(self.load(n)["id"] for n in names), ["display", "gpu-client", "stable"])
        for n in names:
            self.assertAlmostEqual(self.load(n)["until"], time.time() + 3600, delta=5)
        self.logged("ab12cd34ef56", "stable")
        self.assertEqual(self.run_allow("ab12cd34ef56").returncode, 0)
        self.assertIn("sha-ab12cd34ef56-stable.json", self.files())

    def test_rule_pass(self):
        r = self.run_allow("--rule", "kill", "--for", "2h")
        self.assertEqual(r.returncode, 0, r.stderr)
        (name,) = self.files()
        o = self.load(name)
        self.assertEqual(o["id"], "kill")
        self.assertNotIn("sha", o)
        self.assertAlmostEqual(o["until"], time.time() + 7200, delta=5)
        self.assertEqual(self.run_allow("--rule", "kill", "--for", "24h").returncode, 0)

    def test_rule_pass_defaults_to_3h_and_speaks_chinese(self):
        r = self.run_allow("--rule", "delete-root")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r'^已放行「刪掉整個資料夾」這一類操作，到 (明天 )?[0-9]{2}:[0-9]{2} 為止。\n$')
        (name,) = self.files()
        self.assertAlmostEqual(self.load(name)["until"], time.time() + 3 * 3600, delta=5)
        r = self.run_allow("--rule", "frozen")
        self.assertEqual((r.returncode, r.stderr), (2, "「改動已凍結的證據」這一類不能放行。\n"))
        self.assertEqual(self.run_allow("--rule", "kill", "--for", "25h").stderr, "放行最長 24 小時。\n")
        self.assertEqual(self.run_allow("--rule", "nope").stderr, "沒有這條規則：nope。\n")

    def test_list_and_revoke(self):
        self.logged("ab12cd34ef56", "kill")
        self.run_allow("ab12cd34ef56")
        self.run_allow("--rule", "kill", "--for", "1h")
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, "junk.json"), "w") as f:
            f.write("not json")
        with open(os.path.join(self.dir, "noid.json"), "w") as f:  # a sha pass without an id: the guard ignores it
            json.dump({"sha": "ab12cd34ef56", "until": time.time() + 99}, f)
        with open(os.path.join(self.dir, "far.json"), "w") as f:  # too far ahead: the guard ignores it
            json.dump({"id": "kill", "until": time.time() + 3 * 86400}, f)
        out = self.run_allow("--list").stdout
        self.assertIn("sha-ab12cd34ef56-kill.json：這一條指令（sha ab12cd34ef56）的「一次關掉一批程式」一次，到 ", out)
        self.assertIn("：「一次關掉一批程式」這一類操作，到 ", out)
        self.assertNotIn("junk", out)
        self.assertNotIn("noid", out)
        self.assertNotIn("far", out)
        self.assertEqual(len(out.splitlines()), 2)
        r = self.run_allow("--revoke", "sha-ab12cd34ef56-kill")
        self.assertEqual((r.returncode, r.stdout), (0, "已撤銷 sha-ab12cd34ef56-kill.json。\n"))
        self.assertNotIn("sha-ab12cd34ef56-kill.json", self.files())
        self.assertEqual(self.run_allow("--revoke", "sha-ab12cd34ef56-kill").returncode, 2)
        self.assertEqual(self.run_allow("--revoke", "../x").returncode, 2)
        self.assertEqual(self.run_allow("--help").returncode, 0)
        self.assertEqual(self.run_allow("-h").returncode, 0)
        for n in self.files():
            self.run_allow("--revoke", n)
        self.assertEqual(self.run_allow("--list").stdout, "目前沒有任何放行。\n")

    def test_list_replaces_control_characters(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "x\x1b[2J\ny.json"), "w") as f:
            json.dump({"id": "ki\x1bll‮", "until": time.time() + 99}, f)
        out = self.run_allow("--list").stdout
        self.assertEqual(out, out.replace("\x1b", "").replace("‮", ""))
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("x?[2J?y.json：「ki?ll?」這一類操作", out)

    def test_rule_ids_and_labels_match_the_guard(self):
        src = read(GUARD)
        guard_ids = set(re.findall(r'deny\("([a-z-]+)"', src)) | {"internal-error", "unknown-client"}
        ns = {}
        exec(compile(read(ALLOW).replace('if __name__ == "__main__":', 'if False:'), ALLOW, "exec"), ns)
        g = load_guard()
        self.assertEqual(set(ns["LABELS"]), guard_ids)
        self.assertEqual(ns["LABELS"], {k: v[0] for k, v in g["ZH"].items()})
        self.assertEqual(ns["NEVER"], g["NEVER_PASS"] | {"unknown-client"})
        self.assertEqual(ns["NO_RULE"], g["NO_RULE"])
        self.assertEqual(ns["MAX_SECONDS"] + 300, g["PASS_AHEAD"])
        self.assertTrue(all(g["ZH"][k][1] for k in g["CATASTROPHIC"]))

    def test_internal_error_takes_a_sha_pass_not_a_rule_pass(self):
        g = load_guard()
        os.makedirs(self.dir)
        with mock.patch.dict(os.environ, {"F8_REDLINE_ALLOW_DIR": self.dir}):
            with open(os.path.join(self.dir, "a.json"), "w") as f:
                json.dump({"id": "internal-error", "until": time.time() + 99}, f)
            self.assertIsNone(g["Passes"]().check("internal-error", "ab12cd34ef56", ""))
            self.assertEqual(g["Passes"]().check("kill", "ab12cd34ef56", ""), None)
            with open(os.path.join(self.dir, "b.json"), "w") as f:
                json.dump({"sha": "ab12cd34ef56", "id": "internal-error", "until": time.time() + 99}, f)
            self.assertEqual(g["Passes"]().check("internal-error", "ab12cd34ef56", ""), ("b.json", True))
            self.assertIsNone(g["Passes"]().check("internal-error", "000000000000", ""))

    def test_guard_denies_when_a_one_time_pass_cannot_be_used_up(self):
        reason = self.guard("pkill zzz")
        sha = re.search(r'\[kill sha=([0-9a-f]{12})\]$', reason).group(1)
        self.assertEqual(self.run_allow(sha).returncode, 0)
        g = load_guard()
        out = io.StringIO()
        stdin = io.StringIO(json.dumps({"tool_name": "Bash", "tool_input": {"command": "pkill zzz"}}))
        with mock.patch.dict(os.environ, {"F8_REDLINE_ALLOW_DIR": self.dir, "F8_REDLINE_LOG": ""}), \
                mock.patch.object(sys, "argv", ["f8-redline.py"]), mock.patch.object(sys, "stdin", stdin), \
                mock.patch.object(g["os"], "unlink", side_effect=FileNotFoundError), contextlib.redirect_stdout(out):
            g["main"]()
        self.assertIn("[kill sha=%s]" % sha, out.getvalue())
        self.assertEqual(self.guard("pkill zzz"), "allow")  # the real unlink works

    def test_guard_honours_passes(self):
        reason = self.guard("pkill zzz")
        sha = re.search(r'\[kill sha=([0-9a-f]{12})\]$', reason).group(1)
        self.assertNotEqual(sha, re.search(r'sha=([0-9a-f]{12})\]$', self.guard("pkill zzz", "/x")).group(1))
        self.assertEqual(self.run_allow(sha).returncode, 0)
        self.assertNotEqual(self.guard("pkill zzz", "/x"), "allow")  # another cwd is another command
        self.assertEqual(self.guard("pkill zzz"), "allow")
        self.assertEqual(self.files(), [])  # used up
        self.assertNotEqual(self.guard("pkill zzz"), "allow")
        self.run_allow("--rule", "kill", "--for", "1m")
        self.assertEqual(self.guard("pkill zzz"), "allow")
        self.assertEqual(self.guard("killall q"), "allow")
        self.assertIn("[guard-pass sha=", self.guard("f8-allow " + sha))
        self.assertIn("[guard-pass sha=", self.guard("python3 %s --rule kill" % ALLOW))
        self.assertEqual(self.guard("f8-allow --list"), "allow")
        self.assertEqual(self.guard("f8-allow -h"), "allow")


if __name__ == "__main__":
    unittest.main()
