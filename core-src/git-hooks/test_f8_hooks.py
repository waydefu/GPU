#!/usr/bin/env python3
"""Offline tests for the global hooks (f8-hooks/, install-global-hooks.sh) on throwaway repos; includes red controls."""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
INSTALL = os.path.join(HERE, "install-global-hooks.sh")
FAKE_GH = "gh" + "p_" + "FAKE0TEST0" * 4  # assembled at runtime: this source holds no full key pattern
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1")


class GlobalHooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.dest = os.path.join(t, "hooks")
        self.root = os.path.join(t, "projects")
        os.makedirs(self.root)
        self.env = dict(ENV, HOME=t, GIT_CONFIG_GLOBAL=os.path.join(t, "gitconfig"), F8_HOOKS_DIR=self.dest,
                        F8_HOOKS_SCAN_ROOT=self.root)
        self.remote = os.path.join(t, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", self.remote], check=True, env=self.env)
        self.repo = os.path.join(self.root, "app")
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, env=self.env)
        self.git("remote", "add", "origin", self.remote)
        self.commit({"README.md": "hello\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, *args, cwd=None):
        return subprocess.run(args, cwd=cwd or self.repo, env=self.env, capture_output=True, text=True)

    def git(self, *args, cwd=None):
        p = self.run_("git", *args, cwd=cwd)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def commit(self, files, cwd=None):
        cwd = cwd or self.repo
        for name, body in files.items():
            path = os.path.join(cwd, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(body)
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", "c", cwd=cwd)

    def install(self, *args):
        return self.run_("bash", INSTALL, *args)

    def own_hook(self, name, body, cwd=None):
        path = os.path.join(self.git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd), "hooks", name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(path, 0o755)
        return path

    def remote_heads(self):
        return self.git("ls-remote", "--heads", "origin")

    def test_install_sets_global_path(self):
        p = self.install()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.git("config", "--global", "--get", "core.hooksPath"), self.dest)
        self.assertEqual(sorted(os.listdir(self.dest)), ["f8-prepush-scan", "passthru", "pre-push"])
        self.assertEqual(self.install().returncode, 0)  # re-install updates in place
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual(self.run_("git", "config", "--global", "--get", "core.hooksPath").returncode, 1)

    def test_install_waits_for_owed_review(self):
        origin = subprocess.run(["git", "-C", HERE, "remote", "get-url", "origin"], capture_output=True, text=True,
                                env=ENV).stdout.strip()
        ledger = os.path.join(self.tmp.name, "ledger.jsonl")
        with open(ledger, "w") as f:
            f.write('{"head_sha": "%s", "url": "u", "pr": 1, "status": "pending", "remote_url": "%s"}\n'
                    % ("a" * 40, origin))
        self.env["F8_SHIP_LEDGER"] = ledger
        p = self.install()
        self.assertEqual(p.returncode, 1)
        self.assertIn("review owed", p.stderr)
        self.assertFalse(os.path.exists(self.dest))
        with open(ledger, "a") as f:
            f.write('{"head_sha": "%s", "status": "approve"}\n' % ("a" * 40))
        self.assertEqual(self.install().returncode, 0)

    def test_install_refuses_foreign_hooks_path(self):
        self.git("config", "--global", "core.hooksPath", "/elsewhere")
        p = self.install()
        self.assertEqual(p.returncode, 1)
        self.assertIn("already /elsewhere", p.stderr)
        self.assertEqual(self.git("config", "--global", "--get", "core.hooksPath"), "/elsewhere")
        self.assertEqual(self.install("--uninstall").returncode, 0)  # not ours: left alone
        self.assertEqual(self.git("config", "--global", "--get", "core.hooksPath"), "/elsewhere")

    def test_secret_push_blocked_clean_push_passes(self):
        self.install()
        self.commit({"k.txt": FAKE_GH + "\n"})
        p = self.run_("git", "push", "origin", "main")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SECRET", p.stderr)
        self.assertEqual(self.remote_heads(), "")
        self.git("reset", "-q", "--hard", "HEAD~1")
        p = self.run_("git", "push", "origin", "main")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("refs/heads/main", self.remote_heads())

    def test_without_install_secret_goes_through(self):
        """Red control: the scan above comes from the global hook, not from git or the fixture."""
        self.commit({"k.txt": FAKE_GH + "\n"})
        self.assertEqual(self.run_("git", "push", "origin", "main").returncode, 0)

    def test_own_pre_push_runs_with_same_input(self):
        self.install()
        log = os.path.join(self.tmp.name, "own.log")
        self.own_hook("pre-push", f'echo "$1 $2" >> {log}; cat >> {log}\n')
        self.assertEqual(self.run_("git", "push", "origin", "main").returncode, 0)
        with open(log) as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[0], f"origin {self.remote}")
        self.assertEqual(lines[1].split()[0], "refs/heads/main")
        self.own_hook("pre-push", "exit 3\n")
        self.commit({"b.txt": "b\n"})
        self.assertNotEqual(self.run_("git", "push", "origin", "main").returncode, 0)

    def test_own_hook_identical_to_scanner_runs_once(self):
        self.install()
        log = os.path.join(self.tmp.name, "scan.log")
        fake = f"#!/bin/sh\necho run >> {log}\ncat >/dev/null\n"
        with open(os.path.join(self.dest, "f8-prepush-scan"), "w") as f:
            f.write(fake)
        self.own_hook("pre-push", fake[len("#!/bin/sh\n"):])
        self.assertEqual(self.run_("git", "push", "origin", "main").returncode, 0)
        with open(log) as f:
            self.assertEqual(f.read().split(), ["run"])

    def test_missing_scanner_blocks(self):
        self.install()
        os.remove(os.path.join(self.dest, "f8-prepush-scan"))
        p = self.run_("git", "push", "origin", "main")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("missing", p.stderr)
        self.assertEqual(self.remote_heads(), "")

    def test_other_hooks_warned_then_passed_through(self):
        self.install()
        mark = os.path.join(self.tmp.name, "pc")
        self.own_hook("pre-commit", f"touch {mark}\n")
        self.commit({"x.txt": "x\n"})
        self.assertFalse(os.path.exists(mark))  # hidden by the global path ...
        p = self.run_("git", "push", "origin", "main")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("--add pre-commit", p.stderr)  # ... and the push says so
        self.assertEqual(self.install("--add", "pre-commit").returncode, 0)
        self.commit({"y.txt": "y\n"})
        self.assertTrue(os.path.exists(mark))
        self.assertNotIn("--add", self.run_("git", "push", "origin", "main").stderr)
        self.assertEqual(self.install("--add", "pre-commit.bak").returncode, 2)

    def test_install_adds_pass_through_for_hooks_in_use(self):
        self.own_hook("commit-msg", "exit 0\n")
        self.own_hook("pre-commit.bak", "exit 0\n")  # not a hook name: ignored
        other = os.path.join(self.root, "lib")
        subprocess.run(["git", "init", "-q", other], check=True, env=self.env)
        self.git("config", "core.hooksPath", ".githooks", cwd=other)  # its own path wins: skipped
        self.own_hook("post-merge", "exit 0\n", cwd=other)
        p = self.install()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(os.listdir(self.dest)), ["commit-msg", "f8-prepush-scan", "passthru", "pre-push"])

    def test_linked_worktree_uses_common_hooks(self):
        self.install()
        wt = os.path.join(self.tmp.name, "wt")
        self.git("worktree", "add", "-q", "-b", "feat", wt)
        mark = os.path.join(self.tmp.name, "own")
        self.own_hook("pre-push", f"touch {mark}; cat >/dev/null\n")
        self.commit({"k.txt": FAKE_GH + "\n"}, cwd=wt)
        self.assertNotEqual(self.run_("git", "push", "origin", "feat", cwd=wt).returncode, 0)
        self.git("reset", "-q", "--hard", "HEAD~1", cwd=wt)
        self.assertEqual(self.run_("git", "push", "origin", "feat", cwd=wt).returncode, 0)
        self.assertTrue(os.path.exists(mark))


if __name__ == "__main__":
    unittest.main()
