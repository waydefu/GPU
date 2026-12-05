#!/usr/bin/env python3
"""Offline tests for f8-prepush-scan on throwaway repos with a bare remote (includes red controls)."""
import os
import subprocess
import sys
import tempfile
import unittest

SCAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f8-prepush-scan")
ZERO = "0" * 40
# Fake credentials are assembled at runtime so this source never contains a full key pattern.
FAKE_GH = "gh" + "p_" + "FAKE0TEST0" * 4
FAKE_PEM = "-----BEGIN " + "RSA PRIVATE" + " KEY-----"
FAKE_AWS = "AK" + "IA" + "FAKE0TEST0FAKE00"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", HOME=tempfile.gettempdir())


class PrePush(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.remote = os.path.join(self.tmp.name, "remote.git")
        self.repo = os.path.join(self.tmp.name, "work")
        subprocess.run(["git", "init", "-q", "--bare", self.remote], check=True, env=ENV)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, env=ENV)
        self.git("remote", "add", "origin", self.remote)
        self.base = self.commit({"README.md": "hello\n"})
        self.git("push", "-q", "origin", "main")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=ENV, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files, remove=()):
        for name, data in files.items():
            path = os.path.join(self.repo, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(data if isinstance(data, bytes) else data.encode())
            self.git("add", name)
        for name in remove:
            self.git("rm", "-q", name)
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def push(self, local, remote_sha, ref="refs/heads/main"):
        line = f"{ref} {local} {ref} {remote_sha}\n"
        proc = subprocess.run([sys.executable, SCAN, "origin", self.remote], cwd=self.repo, env=ENV,
                              input=line, capture_output=True, text=True)
        return proc.returncode, proc.stderr

    def test_clean_push_passes_silently(self):
        head = self.commit({"a.txt": "nothing secret here\n"})
        self.assertEqual(self.push(head, self.base), (0, ""))

    def test_forbidden_name(self):
        head = self.commit({"evidence/raw-logcat.txt": "log\n"})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("FORBIDDEN_NAME " + head[:10], err)

    def test_too_large(self):
        head = self.commit({"big.bin": b"\0" * (1048576 + 1)})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("TOO_LARGE", err)

    def test_exactly_limit_passes(self):
        head = self.commit({"edge.bin": b"\0" * 1048576})
        self.assertEqual(self.push(head, self.base), (0, ""))

    def test_secrets_reported_without_content(self):
        head = self.commit({"cfg.txt": f"ok\ntoken={FAKE_GH}\n{FAKE_PEM}\nid {FAKE_AWS}\n"})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        for line in (2, 3, 4):
            self.assertIn(f"SECRET {head[:10]} 'cfg.txt' line {line}", err)
        for secret in (FAKE_GH, FAKE_PEM, FAKE_AWS, "FAKE0TEST0"):
            self.assertNotIn(secret, err)

    def test_binary_not_content_scanned(self):
        head = self.commit({"blob.bin": b"\0\1" + FAKE_GH.encode()})
        self.assertEqual(self.push(head, self.base), (0, ""))

    def test_new_branch_scans_only_new_commits(self):
        self.commit({"k.txt": FAKE_GH + "\n"})
        self.git("push", "-q", "origin", "main")  # already public: not this push's business
        self.git("checkout", "-q", "-b", "topic")
        head = self.commit({"b.txt": "fine\n"})
        self.assertEqual(self.push(head, ZERO, "refs/heads/topic"), (0, ""))
        bad = self.commit({"c.txt": FAKE_AWS + "\n"})
        code, err = self.push(bad, ZERO, "refs/heads/topic")
        self.assertEqual(code, 1)
        self.assertIn("'c.txt'", err)
        self.assertNotIn("'k.txt'", err)

    def test_branch_deletion_passes(self):
        self.assertEqual(self.push(ZERO, self.base, "refs/heads/old"), (0, ""))

    def test_secret_removed_later_still_blocked(self):
        added = self.commit({"leak.txt": FAKE_GH + "\n"})
        head = self.commit({}, remove=["leak.txt"])
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("SECRET " + added[:10], err)

    def test_allowlist_exempts_too_large_not_forbidden_name(self):
        allow = "# test\nTOO_LARGE assets/*\nFORBIDDEN_NAME *\nSECRET docs/*.md\n"
        head = self.commit({".f8-prepush-allow": allow, "assets/big.bin": b"\0" * 1048600,
                            "docs/x.md": FAKE_GH + "\n", "x3.maps": "m\n"})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("FORBIDDEN_NAME", err)
        self.assertNotIn("TOO_LARGE", err)
        self.assertNotIn("SECRET", err)

    def test_allowlist_from_working_tree_is_ignored(self):
        head = self.commit({"assets/big.bin": b"\0" * 1048600})
        with open(os.path.join(self.repo, ".f8-prepush-allow"), "w") as handle:
            handle.write("TOO_LARGE *\n")
        self.assertEqual(self.push(head, self.base)[0], 1)

    def test_git_error_blocks_with_exit_2(self):
        code, err = self.push("1" * 40, self.base)
        self.assertEqual(code, 2)
        self.assertIn("ERROR", err)

    def test_garbage_stdin_exit_2(self):
        proc = subprocess.run([sys.executable, SCAN, "origin", "x"], cwd=self.repo, env=ENV,
                              input="not a ref line\n", capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_scan_range(self):
        head = self.commit({"collect-input.txt": "x\n"})
        proc = subprocess.run([sys.executable, SCAN, "--scan-range", f"{self.base}..{head}"], cwd=self.repo,
                              env=ENV, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("FORBIDDEN_NAME", proc.stderr)


if __name__ == "__main__":
    unittest.main()
