#!/usr/bin/env python3
"""Offline tests for f8-prepush-scan on throwaway repos with a bare remote (includes red controls)."""
import importlib.machinery
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest

SCAN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f8-prepush-scan")
_loader = importlib.machinery.SourceFileLoader("f8_prepush_scan", SCAN)
S = importlib.util.module_from_spec(importlib.util.spec_from_loader("f8_prepush_scan", _loader))
_loader.exec_module(S)
ZERO = "0" * 40
# Fake credentials are assembled at runtime so this source never contains a full key pattern.
FAKE_GH = "gh" + "p_" + "FAKE0TEST0" * 4
FAKE_PEM = "-----BEGIN " + "RSA PRIVATE" + " KEY-----"
FAKE_PGP = "-----BEGIN " + "PGP PRIVATE" + " KEY BLOCK-----"
FAKE_AWS = "AK" + "IA" + "FAKE0TEST0FAKE00"
FAKE_PAT = "github" + "_pat_" + "FAKE0TEST0" * 3
FAKE_ANT = "sk" + "-ant-" + "FAKE0TEST0" * 3 + "FAK"  # 33 chars: below the generic sk- length
FAKE_SK = "s" + "k-" + "FAKE0TEST0" * 5
FAKE_GOOGLE = "AI" + "za" + "FAKE0TEST0" * 3 + "FAKE0"
FAKE_SLACK = "xo" + "xb-" + "FAKE0TEST0FAKE"
FAKE_SLACK_E = "xo" + "xe-" + "FAKE0TEST0FAKE"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", HOME=tempfile.gettempdir())


class PrePush(unittest.TestCase):
    def add_remote(self, name, url):
        # Newer git refuses `remote add` for a name nested under another remote; older gits and hand-edited configs allow it.
        self.git("config", f"remote.{name}.url", url)
        self.git("config", f"remote.{name}.fetch", f"+refs/heads/*:refs/remotes/{name}/*")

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

    def git(self, *args, input=None):
        return subprocess.run(["git", *args], cwd=self.repo, env=ENV, check=True, input=input,
                              capture_output=True, text=True).stdout.strip()

    def write(self, name, data):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else data.encode())
        self.git("add", name)

    def commit(self, files, remove=()):
        for name, data in files.items():
            self.write(name, data)
        for name in remove:
            self.git("rm", "-q", name)
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def run_scan(self, stdin, *args):
        proc = subprocess.run([sys.executable, SCAN, *(args or ("origin", self.remote))], cwd=self.repo, env=ENV,
                              input=stdin, capture_output=True, text=True)
        return proc.returncode, proc.stderr

    def push(self, local, remote_sha, ref="refs/heads/main"):
        return self.run_scan(f"{ref} {local} {ref} {remote_sha}\n")

    def scan_range(self, spec):
        return self.run_scan("", "--scan-range", spec)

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

    def test_each_secret_rule(self):
        fakes = {"pat.txt": FAKE_PAT, "ant.txt": FAKE_ANT, "sk.txt": FAKE_SK, "google.txt": FAKE_GOOGLE,
                 "slack.txt": FAKE_SLACK, "slack_e.txt": FAKE_SLACK_E, "pgp.txt": FAKE_PGP,
                 "under.txt": "x_" + FAKE_AWS, "under2.txt": "TOKEN_" + FAKE_GH}
        head = self.commit({name: f"x\n{value}\n" for name, value in fakes.items()})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        for name in fakes:
            self.assertIn(f"SECRET {head[:10]} {name!r} line 2", err)
        self.assertNotIn("FAKE0TEST0", err)

    def test_line_numbers_only_count_newlines(self):
        head = self.commit({"ff.txt": "a\fb c\r\n" + FAKE_GH + "\n"})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("'ff.txt' line 2", err)

    def test_binary_with_nul_still_content_scanned(self):
        head = self.commit({"blob.bin": b"\0\1" + FAKE_GH.encode()})
        self.assertEqual(self.push(head, self.base)[0], 1)

    def test_utf16_bom_and_interleaved_scanned(self):
        text = "x\n" + FAKE_GH + "\n"
        head = self.commit({"bom.txt": text.encode("utf-16"), "le.txt": text.encode("utf-16-le"),
                            "be.txt": text.encode("utf-16-be")})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        for name in ("bom.txt", "le.txt", "be.txt"):
            self.assertIn(f"{name!r} line 2", err)

    def test_utf16_mostly_cjk_without_bom_scanned(self):
        # U+4E41 encodes to "AN"/"NA": after dropping NULs an alphanumeric byte sits right before the key.
        text = "中文" * 300 + "\n乁" + FAKE_GH + "乁\n"
        head = self.commit({"le.txt": text.encode("utf-16-le"), "be.txt": text.encode("utf-16-be")})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        for name in ("le.txt", "be.txt"):
            self.assertIn(f"{name!r} line 2", err)

    def test_nul_separated_non_utf16_scanned(self):
        head = self.commit({"sep.bin": b"\0\0\0".join(bytes([c]) for c in FAKE_GH.encode())})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("'sep.bin' line 1", err)

    def test_large_text_secret_scanned_despite_size_exemption(self):
        head = self.commit({".f8-prepush-allow": "TOO_LARGE big.txt\n",
                            "big.txt": "a\n" * 600000 + FAKE_AWS + "\n"})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("SECRET", err)
        self.assertNotIn("TOO_LARGE", err)

    def test_secret_in_path_is_redacted(self):
        head = self.commit({f"dir/{FAKE_GH}.txt": "fine\n"})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("SECRET " + head[:10] + " <redacted path>", err)
        self.assertNotIn("FAKE0TEST0", err)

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

    def test_new_branch_ignores_refs_of_other_remote_with_prefix_name(self):
        self.git("checkout", "-q", "-b", "topic")
        bad = self.commit({"leak.txt": FAKE_GH + "\n"})
        self.add_remote("origin/priv", self.remote + "-priv")
        self.git("update-ref", "refs/remotes/origin/priv/x", bad)
        code, err = self.push(bad, ZERO, "refs/heads/topic")
        self.assertEqual(code, 1)
        self.assertIn("'leak.txt'", err)

    def test_new_branch_does_not_trust_ambiguous_tracking_refs(self):
        # Remote `a` (private) owns branch `b/x`; pushing to remote `a/b` must not treat it as public.
        self.git("checkout", "-q", "-b", "topic")
        bad = self.commit({"leak.txt": FAKE_GH + "\n"})
        self.git("remote", "add", "a", self.remote + "-a")
        self.add_remote("a/b", self.remote)
        self.git("update-ref", "refs/remotes/a/b/x", bad)
        code, err = self.run_scan(f"refs/heads/topic {bad} refs/heads/topic {ZERO}\n", "a/b", self.remote)
        self.assertEqual(code, 1)
        self.assertIn("'leak.txt'", err)

    def test_non_utf8_tracking_ref_name(self):
        subprocess.run([b"git", b"update-ref", b"refs/remotes/origin/\xff", self.base.encode()], cwd=self.repo,
                       env=ENV, check=True)
        self.git("checkout", "-q", "-b", "topic")
        head = self.commit({"b.txt": "fine\n"})
        self.assertEqual(self.push(head, ZERO, "refs/heads/topic"), (0, ""))

    def test_branch_deletion_passes(self):
        self.assertEqual(self.push(ZERO, self.base, "refs/heads/old"), (0, ""))

    def test_secret_removed_later_still_blocked(self):
        added = self.commit({"leak.txt": FAKE_GH + "\n"})
        head = self.commit({}, remove=["leak.txt"])
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn("SECRET " + added[:10], err)

    def test_merge_resolution_content_scanned(self):
        self.git("checkout", "-q", "-b", "side")
        self.commit({"s.txt": "side\n"})
        self.git("checkout", "-q", "main")
        self.commit({"m.txt": "main\n"})
        self.git("merge", "-q", "--no-commit", "side")
        self.write("evil.txt", FAKE_AWS + "\n")
        self.git("commit", "-q", "-m", "merge")
        merge = self.git("rev-parse", "HEAD")
        code, err = self.push(merge, self.base)
        self.assertEqual(code, 1)
        self.assertIn(f"SECRET {merge[:10]} 'evil.txt'", err)

    def test_gitlink_skipped(self):
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},sub")
        self.git("commit", "-q", "-m", "sub")
        self.assertEqual(self.push(self.git("rev-parse", "HEAD"), self.base), (0, ""))

    def test_replace_refs_do_not_hide_content(self):
        head = self.commit({"leak.txt": FAKE_GH + "\n"})
        bad = self.git("rev-parse", "HEAD:leak.txt")
        clean = self.git("hash-object", "-w", "--stdin", input="clean\n")
        self.git("replace", bad, clean)
        self.assertEqual(self.push(head, self.base)[0], 1)

    def test_tag_to_tree_and_blob_scanned(self):
        self.write("evidence/raw-logcat.txt", "log\n")
        self.write("k.txt", FAKE_GH + "\n")
        tree = self.git("write-tree")
        blob = self.git("rev-parse", ":k.txt")
        self.git("tag", "lt", tree)
        self.git("tag", "-a", "-m", "t", "at", tree)
        self.git("tag", "bt", blob)
        for ref in ("lt", "at"):
            code, err = self.push(self.git("rev-parse", ref), ZERO, "refs/tags/" + ref)
            self.assertEqual(code, 1, ref)
            self.assertIn("FORBIDDEN_NAME", err)
            self.assertIn("SECRET", err)
        code, err = self.push(blob, ZERO, "refs/tags/bt")
        self.assertEqual(code, 1)
        self.assertIn("SECRET", err)

    def test_tag_to_tree_with_gitlink(self):
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},sub")
        tree = self.git("write-tree")
        self.git("tag", "gt", tree)
        self.assertEqual(self.push(tree, ZERO, "refs/tags/gt"), (0, ""))

    def test_multiple_refs_and_blank_lines(self):
        clean = self.commit({"a.txt": "fine\n"})
        self.git("checkout", "-q", "-b", "topic")
        bad = self.commit({"b.txt": FAKE_GH + "\n"})
        stdin = (f"\nrefs/heads/main {clean} refs/heads/main {self.base}\n\n"
                 f"refs/heads/topic {bad} refs/heads/topic {clean}\n")
        code, err = self.run_scan(stdin)
        self.assertEqual(code, 1)
        self.assertIn("'b.txt'", err)
        self.assertEqual(self.run_scan(f"\nrefs/heads/main {clean} refs/heads/main {self.base}\n\n"), (0, ""))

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

    def test_malformed_allowlist_exit_2(self):
        for bad in ("SECRET\n", "BOGUS *\n", "SECRET a b\n"):
            head = self.commit({".f8-prepush-allow": bad})
            self.assertEqual(self.push(head, self.base)[0], 2, bad)

    def test_git_error_blocks_with_exit_2(self):
        code, err = self.push("1" * 40, self.base)
        self.assertEqual(code, 2)
        self.assertIn("ERROR", err)

    def test_garbage_stdin_exit_2(self):
        self.assertEqual(self.run_scan("not a ref line\n")[0], 2)

    def test_scan_range(self):
        head = self.commit({"collect-input.txt": "x\n"})
        code, err = self.scan_range(f"{self.base}..{head}")
        self.assertEqual(code, 1)
        self.assertIn("FORBIDDEN_NAME", err)

    def test_scan_range_bad_arguments_exit_2(self):
        for spec in ("main", "..main", "main..", "main...main", "nosuch..main"):
            self.assertEqual(self.scan_range(spec)[0], 2, spec)
        self.assertEqual(self.run_scan("", "--scan-range")[0], 2)


class FakeProc:
    def __init__(self, out, code=0):
        self.stdin, self.stdout, self.code = io.BytesIO(), io.BytesIO(out), code

    def wait(self):
        return self.code


class BlobReader(unittest.TestCase):
    def blobs(self, out, code=0):
        blobs = S.Blobs.__new__(S.Blobs)
        blobs.proc, blobs.cache = FakeProc(out, code), {}
        return blobs

    def test_truncated_batch_output_raises(self):
        with self.assertRaises(S.ScanError):
            self.blobs(b"a" * 40 + b" blob 10\nabc").info("a" * 40)

    def test_nonzero_cat_file_exit_raises(self):
        with self.assertRaises(S.ScanError):
            self.blobs(b"", code=128).close()


if __name__ == "__main__":
    unittest.main()
