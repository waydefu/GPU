#!/usr/bin/env python3
"""Offline tests for install-wiring.py and claude-settings-hooks.json. Run: python3 -B core-src/claude-hooks/test_install_wiring.py"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

D = os.path.dirname(os.path.abspath(__file__))
INSTALL = os.path.join(D, "install-wiring.py")
with open(os.path.join(D, "claude-settings-hooks.json"), encoding="utf-8") as _fh:
    MANIFEST = json.load(_fh)
sys.path.insert(0, D)
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("install_wiring", INSTALL)
iw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(iw)


class ManifestTest(unittest.TestCase):
    def entries(self, event):
        return [h for g in MANIFEST.get(event, []) for h in g["hooks"]]

    def test_redline_fails_closed(self):
        red = [h for h in self.entries("PreToolUse") if "f8-redline" in h["command"]]
        self.assertEqual(len(red), 1)
        self.assertEqual(red[0].get("onFailure"), "block")

    def test_only_the_guard_blocks_on_failure(self):
        # a broken language guard, sampler or notifier must not stop the session
        blocking = [h["command"] for ev in MANIFEST for h in self.entries(ev) if h.get("onFailure") == "block"]
        self.assertEqual(len(blocking), 1)
        self.assertIn("f8-redline", blocking[0])

    def test_events_wired(self):
        for ev in ("SubagentStart", "SubagentStop", "StopFailure", "PermissionDenied", "Notification"):
            self.assertTrue(any("f8-resource-sample.sh" in h["command"] for h in self.entries(ev)), ev)
        # the desktop app does not raise Notification, so the turn end is reported from Stop and StopFailure;
        # SubagentStop stays without it (a subagent ending is not the user's turn)
        for ev in ("Notification", "Stop", "StopFailure"):
            self.assertEqual(sum("f8-notify.py" in h["command"] for h in self.entries(ev)), 1, ev)
        self.assertEqual([ev for ev in MANIFEST if any("f8-notify.py" in h["command"] for h in self.entries(ev))],
                         ["Stop", "StopFailure", "Notification"])
        # the reviewer ledger hook stays scoped to f8-reviewer
        self.assertIn("f8-reviewer", [g.get("matcher") for g in MANIFEST["SubagentStop"]])

    def test_every_hook_has_a_timeout_and_no_hint_hook(self):
        for ev in MANIFEST:
            for h in self.entries(ev):
                self.assertGreater(h.get("timeout", 0), 0, h["command"])
        self.assertNotIn("hybrid2-prompt-hint", json.dumps(MANIFEST))

    def test_hook_files_found(self):
        files = iw.hook_files(MANIFEST)
        for f in ("/root/.claude/hooks/f8-redline.py", "/root/.claude/hooks/f8-notify.py",
                  "/root/.claude/hooks/bin/f8-lang-guard", "/root/.claude/hooks/f8-review-record.py"):
            self.assertIn(f, files)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(self.root + "/root/.claude/hooks/bin")
        self.settings = {"env": {"A": "1"}, "hooks": {"Stop": []}, "permissions": {"allow": ["x"]}}
        self.write_settings(self.settings)
        for f in iw.hook_files(MANIFEST):  # files installed by other installers
            if not any(f == dst for _, dst, _ in iw.FILES):
                open(self.root + f, "w").close()

    def write_settings(self, s):
        with open(self.root + iw.SETTINGS, "w") as fh:
            json.dump(s, fh)

    def run_install(self, *args):
        env = dict(os.environ, F8_WIRING_ROOT=self.root)
        return subprocess.run([sys.executable, "-I", INSTALL, *args], capture_output=True, text=True, env=env, timeout=30)

    def test_install(self):
        r = self.run_install()
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.root + iw.SETTINGS) as fh:
            s = json.load(fh)
        self.assertEqual(list(s), ["env", "hooks", "permissions"])  # key order kept
        self.assertEqual(s["hooks"], MANIFEST)
        self.assertEqual((s["env"], s["permissions"]), (self.settings["env"], self.settings["permissions"]))
        backups = [n for n in os.listdir(self.root + "/root/.claude") if n.startswith("settings.json.pre-wiring-")]
        self.assertEqual(len(backups), 1)
        with open(self.root + "/root/.claude/" + backups[0]) as fh:
            self.assertEqual(json.load(fh), self.settings)
        with open(self.root + iw.DEPLOYED) as fh:
            lines = fh.read().split("\n")[:-1]
        self.assertEqual(len(lines), len(iw.FILES))
        for line in lines:
            digest, path = line.split("  ", 1)
            with open(self.root + path, "rb") as fh:
                self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), digest)
        self.assertTrue(os.access(self.root + "/root/.claude/hooks/bin/f8-redline-client", os.X_OK))

    def test_second_run_keeps_the_original_backup(self):
        self.assertEqual(self.run_install().returncode, 0)
        self.assertEqual(self.run_install().returncode, 0)
        backups = sorted(n for n in os.listdir(self.root + "/root/.claude") if n.startswith("settings.json.pre-wiring-"))
        self.assertEqual(len(backups), 2)
        originals = []
        for b in backups:
            with open(self.root + "/root/.claude/" + b) as fh:
                originals.append(json.load(fh) == self.settings)
        self.assertEqual(originals.count(True), 1)

    def test_dry_run_changes_nothing(self):
        before = sorted(os.listdir(self.root + "/root/.claude/hooks"))
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("would change", r.stdout)
        with open(self.root + iw.SETTINGS) as fh:
            self.assertEqual(json.load(fh), self.settings)
        self.assertEqual(sorted(os.listdir(self.root + "/root/.claude/hooks")), before)

    def test_missing_hook_file_stops_before_settings(self):
        os.unlink(self.root + "/root/.claude/hooks/bin/f8-lang-guard")
        r = self.run_install()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("f8-lang-guard", r.stderr)
        with open(self.root + iw.SETTINGS) as fh:
            self.assertEqual(json.load(fh), self.settings)
        self.assertFalse(os.path.exists(self.root + iw.DEPLOYED))


if __name__ == "__main__":
    unittest.main()
