#!/usr/bin/env python3
"""Offline tests for f8-prepush-scan on throwaway repos with a bare remote (includes red controls)."""
import importlib.machinery
import importlib.util
import io
import os
import subprocess
import re
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

# F8_PREPUSH_SCAN_UNDER_TEST points the suite at another copy (red control against an older scanner).
SCAN = os.environ.get("F8_PREPUSH_SCAN_UNDER_TEST") or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                     "f8-prepush-scan")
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
F10 = "FAKE0TEST0"
H8 = "dead" + "beef"
# name: (shortest real-format fake, near misses that must pass: too short, wrong prefix)
NEW_FAKES = {
    "gocspx": ("GOC" + "SPX-" + F10 * 2 + "FAKE0TES", ["GOC" + "SPX-" + F10 * 2 + "FAKE0TE",
                                                       "GOC" + "SPY-" + F10 * 2 + "FAKE0TES"]),
    "ya29": ("ya" + "29." + F10 * 5, ["ya" + "29." + F10 * 4 + "FAKE0TEST", "ya" + "28." + F10 * 5]),
    "refresh": ("1/" + "/0" + F10 * 4, ["1/" + "/0" + F10 * 3 + "FAKE0TEST", "1/" + "/1" + F10 * 4]),
    "jwt": ("ey" + "J" + F10 + ".ey" + "J" + F10 + "." + F10 * 2,
            ["ey" + "J" + F10 + ".ey" + "J" + F10 + "." + F10 + "FAKE0TEST",
             "ey" + "J" + F10 + ".ab" + "J" + F10 + "." + F10 * 2]),
    "hf": ("h" + "f_" + F10 * 3 + "FAKE", ["h" + "f_" + F10 * 3 + "FAK", "h" + "g_" + F10 * 3 + "FAKE"]),
    "npm": ("np" + "m_" + F10 * 3 + "FAKE0T", ["np" + "m_" + F10 * 3 + "FAKE0", "np" + "x_" + F10 * 3 + "FAKE0T"]),
    "stripe_sk": ("s" + "k_live_" + F10 * 2 + "FAKE", ["s" + "k_live_" + F10 * 2 + "FAK",
                                                        "s" + "k_test_" + F10 * 2 + "FAKE"]),
    "stripe_rk": ("r" + "k_live_" + F10 * 2 + "FAKE", ["r" + "k_live_" + F10 * 2 + "FAK",
                                                        "r" + "k_life_" + F10 * 2 + "FAKE"]),
    "putty": ("PuTTY-User-Key-" + "File-3: ssh-" + "ed25519", ["PuTTY-User-Key-" + "File: ssh-" + "ed25519",
                                                              "PuTTY-User-Key-" + "File-3: none"]),
    # 2026-12-14 gitleaks-derived formats: short, wrong prefix, wrong alphabet.
    "sendgrid": ("S" + "G." + F10 * 2 + "FA." + F10 * 4 + "FAK", ["S" + "G." + F10 * 2 + "FA." + F10 * 4 + "FA",
                                                                  "S" + "H." + F10 * 2 + "FA." + F10 * 4 + "FAK"]),
    "shopify": ("sh" + "pat_" + H8 * 4, ["sh" + "pat_" + H8 * 3 + "dead0be", "sh" + "pxx_" + H8 * 4,
                                         "sh" + "pat_" + F10 * 3 + "FA"]),
    "digitalocean": ("d" + "op_v1_" + H8 * 8, ["d" + "op_v1_" + H8 * 7 + "dead0be", "d" + "ox_v1_" + H8 * 8,
                                               "d" + "op_v1_" + H8.upper() * 8]),
    "databricks": ("da" + "pi" + H8 * 4 + "-1", ["da" + "pi" + H8 * 3 + "dead0be", "da" + "px" + H8 * 4,
                                                 "da" + "pi" + H8.upper() * 4]),
    "terraform": (F10 + "FAKE" + ".atlas" + "v1." + F10 * 6, [F10 + "FAK" + ".atlas" + "v1." + F10 * 6,
                                                              F10 + "FAKE" + ".atlas" + "v1." + F10 * 5 + "FAKE0TEST",
                                                              F10 + "FAKE" + ".atlas" + "v2." + F10 * 6]),
    "grafana_cloud": ("gl" + "c_" + F10 * 3 + "FA", ["gl" + "c_" + F10 * 3 + "F", "gl" + "x_" + F10 * 3 + "FA"]),
    "grafana_sa": ("gl" + "sa_" + F10 * 3 + "FA_" + H8, ["gl" + "sa_" + F10 * 3 + "FA_" + "dead0beg",
                                                         "gl" + "sa_" + F10 * 3 + "F_" + H8]),
    "grafana_legacy": ("eyJr" + "Ijoi" + F10 * 7, ["eyJr" + "Ijoi" + F10 * 6 + "FAKE0TEST", "eyJr" + "Ijox" + F10 * 7]),
    "postman": ("PM" + "AK-" + H8 * 3 + "-" + H8 * 4 + "de", ["PM" + "AK-" + H8 * 3 + "-" + H8 * 4 + "d",
                                                              "PM" + "AX-" + H8 * 3 + "-" + H8 * 4 + "de",
                                                              "PM" + "AK-" + F10 * 2 + "FAKE-" + H8 * 4 + "de"]),
    "pulumi": ("pu" + "l-" + H8 * 5, ["pu" + "l-" + H8 * 4 + "dead0be", "pu" + "l-" + H8.upper() * 5]),
    "sentry_user": ("sntr" + "yu_" + H8 * 8, ["sntr" + "yu_" + H8 * 7 + "dead0be", "sntr" + "yx_" + H8 * 8]),
    "sentry_org": ("sntr" + "ys_eyJpYXQiO" + F10 + "LCJyZWdp" + "b25fdXJs" + F10 + "_" + F10 * 4 + "FAK",
                   ["sntr" + "ys_eyJpYXQiO" + F10 + "LCJyZWdp" + "b25fdXJs" + F10 + "_" + F10 * 4 + "FA",
                    "sntr" + "ys_eyJpYXQiO" + F10 + "LCJyZWdp" + "b25fdXJx" + F10 + "_" + F10 * 4 + "FAK"]),
    "telegram": ("12345" + "6789:" + "A" + F10 * 3 + "FAKE", ["1234:" + "A" + F10 * 3 + "FAKE",
                                                             "12345" + "6789:" + "A" + F10 * 3 + "FAK",
                                                             "12345" + "6789:" + "a" + F10 * 3 + "FAKE"]),
    # Quoted: the Azure end set excludes `;`, which the harness appends.
    "azure_ad": ("'FAK" + "8Q~" + F10 * 3 + "F'", ["'FAK" + "8Q~" + F10 * 3 + "'", "'FAK" + "8Q-" + F10 * 3 + "F'",
                                                    "xFAK" + "8Q~" + F10 * 3 + "F'"]),
    # Escaped JSON (`{\"clientSecret\":\"<secret>\"}`): a backslash on either side is a delimiter, as in gitleaks.
    "azure_ad_escaped": ('{\\"s\\":\\"FAK' + "8Q~" + F10 * 3 + 'F\\"}', ['{\\"s\\":\\"xFAK' + "8Q~" + F10 * 3 + 'F\\"}']),
    # 2026-12-16 password inside a URL: short, placeholder word, variable, scp form, port and a later `@`.
    "url_password": ("https://" + "deploy:" + F10 + "@host.invalid/r.git",
                     ["https://" + "deploy:" + "FAKE0TE" + "@host.invalid/r.git",
                      "https://" + "user:" + "PASSWORD" + "@host.invalid/r.git",
                      "https://" + "user:" + "${DEPLOY_TOKEN}" + "@host.invalid/r.git",
                      "https://" + "user:" + "<password>" + "@host.invalid/r.git",
                      "git@" + "host.invalid:" + F10 + "/r.git",
                      "https://" + "host.invalid:" + "8443/r?mail=someone" + "@host.invalid"]),
    "url_password_no_user": ("redis://" + ":" + F10 + "@host.invalid:6379/0",
                             ["docker://" + "node:" + "20-alpine" + "@sha256:" + H8 * 8,
                              "redis://" + ":" + "FAKE0TE" + "@host.invalid:6379/0"]),
    "pypi": ("py" + "pi-AgEIcHlwaS5vcmc" + F10 * 5, ["py" + "pi-AgEIcHlwaS5vcmc" + F10 * 4 + "FAKE0TEST",
                                                    "py" + "pi-AgEJcHlwaS5vcmc" + F10 * 5]),
}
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

    def test_each_new_secret_rule_blocks(self):
        head = self.commit({f"{name}.txt": f"x\nkey = {fake}\n" for name, (fake, _) in NEW_FAKES.items()})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        for name in NEW_FAKES:
            self.assertIn(f"SECRET {head[:10]} '{name}.txt' line 2", err)
        self.assertNotIn("FAKE0TEST0", err)

    def test_new_secret_rule_near_misses_pass(self):
        for name, (fake, misses) in NEW_FAKES.items():
            with self.subTest(name):
                self.assertTrue(S.SECRET.search(f"key = {fake};"), name)
                for miss in misses:
                    self.assertIsNone(S.SECRET.search(f"key = {miss};"), (name, miss))
        files = {f"{name}{i}.txt": f"key = {miss}\n" for name, (_, misses) in NEW_FAKES.items()
                 for i, miss in enumerate(misses)}
        self.assertEqual(self.push(self.commit(files), self.base), (0, ""))

    def test_no_large_bounded_repeat(self):
        for low, high in re.findall(r"\{(\d+),?(\d*)\}", S.SECRET.pattern):
            self.assertLessEqual(int(high or low), 200)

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

    def scan_new_topic_after_public_secret(self):
        """main (with a secret) is already on origin; returns (secret commit, clean topic head, stdin)."""
        old = self.commit({"k.txt": FAKE_GH + "\n"})
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-b", "topic")
        head = self.commit({"b.txt": "fine\n"})
        return old, f"refs/heads/topic {head} refs/heads/topic {ZERO}\n"

    def test_new_branch_unreachable_destination_scans_everything(self):
        old, stdin = self.scan_new_topic_after_public_secret()
        code, err = self.run_scan(stdin, "origin", os.path.join(self.tmp.name, "missing.git"))
        self.assertEqual(code, 1)
        self.assertIn(f"SECRET {old[:10]} 'k.txt'", err)
        self.assertIn("cannot list", err)

    def test_new_branch_hanging_destination_times_out_and_scans_everything(self):
        old, stdin = self.scan_new_topic_after_public_secret()
        helper = os.path.join(self.tmp.name, "bin", "git-remote-hang")
        os.makedirs(os.path.dirname(helper))
        with open(helper, "w") as handle:
            handle.write("#!/bin/sh\nsleep 60\n")
        os.chmod(helper, 0o755)
        env = dict(ENV, PATH=os.path.dirname(helper) + os.pathsep + ENV["PATH"], F8_PREPUSH_LSREMOTE_TIMEOUT="1")
        start = time.monotonic()
        proc = subprocess.run([sys.executable, SCAN, "origin", "hang::x"], cwd=self.repo, env=env, input=stdin,
                              capture_output=True, text=True, timeout=50)
        self.assertLess(time.monotonic() - start, 30)
        self.assertEqual(proc.returncode, 1)
        self.assertIn(f"SECRET {old[:10]} 'k.txt'", proc.stderr)

    def test_new_branch_helper_holding_output_after_git_exits_0_scans_everything(self):
        # git itself exits 0 but leaves a helper in its own session holding stdout open: the listing times out,
        # the kill finds only git (already exited, status 0), and the scan must still fall back to full history.
        old, stdin = self.scan_new_topic_after_public_secret()
        bindir = os.path.join(self.tmp.name, "fakebin")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "git"), "w") as handle:
            handle.write(f'#!/bin/sh\nif [ "$1" = ls-remote ]; then setsid sleep 20 & exit 0; fi\n'
                         f'exec "{shutil.which("git", path=ENV["PATH"])}" "$@"\n')
        os.chmod(os.path.join(bindir, "git"), 0o755)
        env = dict(ENV, PATH=bindir + os.pathsep + ENV["PATH"], F8_PREPUSH_LSREMOTE_TIMEOUT="1")
        start = time.monotonic()
        proc = subprocess.run([sys.executable, SCAN, "origin", self.remote], cwd=self.repo, env=env, input=stdin,
                              capture_output=True, text=True, timeout=50)
        self.assertLess(time.monotonic() - start, 10)  # does not wait for the helper to close its output
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("cannot list", proc.stderr)
        self.assertIn(f"SECRET {old[:10]} 'k.txt'", proc.stderr)

    def test_new_branch_ignores_advertised_sha_missing_locally(self):
        other = os.path.join(self.tmp.name, "other")
        subprocess.run(["git", "clone", "-q", "-b", "main", self.remote, other], check=True, env=ENV)
        with open(os.path.join(other, "o.txt"), "w") as handle:
            handle.write("other\n")
        for args in (("add", "o.txt"), ("commit", "-q", "-m", "o"), ("push", "-q", "origin", "HEAD:refs/heads/other")):
            subprocess.run(["git", *args], cwd=other, check=True, env=ENV)
        self.git("checkout", "-q", "-b", "topic")
        bad = self.commit({"c.txt": FAKE_AWS + "\n"})
        code, err = self.push(bad, ZERO, "refs/heads/topic")
        self.assertEqual(code, 1)
        self.assertIn("'c.txt'", err)
        self.assertNotIn("ERROR", err)

    def test_bad_lsremote_timeout_exit_2(self):
        _old, stdin = self.scan_new_topic_after_public_secret()
        proc = subprocess.run([sys.executable, SCAN, "origin", self.remote], cwd=self.repo, input=stdin,
                              env=dict(ENV, F8_PREPUSH_LSREMOTE_TIMEOUT="soon"), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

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

    def test_scan_range_bad_arguments_name_the_expected_form(self):
        for spec in ("main", "..main", "main..", "main...main"):
            code, err = self.scan_range(spec)
            self.assertEqual(code, 2, spec)
            self.assertIn("expected --scan-range A..B", err, spec)

    def test_scan_range_with_extra_argument_exit_2(self):
        head = self.commit({"collect-input.txt": "x\n"})
        code, err = self.run_scan("", "--scan-range", f"{self.base}..{head}", "extra")
        self.assertEqual(code, 2)
        self.assertIn("usage", err)

    def test_malformed_ref_lines_exit_2(self):
        head = self.commit({"a.txt": "fine\n"})
        for line in (f"refs/heads/main {head} refs/heads/main {self.base} extra",
                     f"refs/heads/main main refs/heads/main {self.base}",
                     f"refs/heads/main {head} refs/heads/main main"):
            code, err = self.run_scan(line + "\n")
            self.assertEqual(code, 2, line)
            self.assertIn("cannot parse pre-push stdin", err, line)

    def test_allowlist_blank_lines_ignored(self):
        head = self.commit({".f8-prepush-allow": "\nTOO_LARGE assets/*\n\n", "assets/big.bin": b"\0" * 1048600})
        self.assertEqual(self.push(head, self.base), (0, ""))

    def test_allowlist_exemption_only_covers_its_glob(self):
        head = self.commit({".f8-prepush-allow": "TOO_LARGE assets/*\n", "assets/big.bin": b"\0" * 1048600,
                            "other/big.bin": b"\1" * 1048600})
        code, err = self.push(head, self.base)
        self.assertEqual(code, 1)
        self.assertIn(f"TOO_LARGE {head[:10]} 'other/big.bin'", err)
        self.assertNotIn("assets/big.bin", err)

    def test_same_hit_in_two_refs_reported_once(self):
        bad = self.commit({"leak.txt": FAKE_GH + "\n"})
        code, err = self.run_scan(f"refs/heads/main {bad} refs/heads/main {self.base}\n"
                                  f"refs/heads/topic {bad} refs/heads/topic {ZERO}\n")
        self.assertEqual(code, 1)
        self.assertEqual(err.count("f8-prepush-scan: SECRET"), 1, err)

    def test_zero_or_negative_lsremote_timeout_exit_2(self):
        _old, stdin = self.scan_new_topic_after_public_secret()
        for value in ("0", "-1"):
            proc = subprocess.run([sys.executable, SCAN, "origin", self.remote], cwd=self.repo, input=stdin,
                                  env=dict(ENV, F8_PREPUSH_LSREMOTE_TIMEOUT=value), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, value)
            self.assertIn("F8_PREPUSH_LSREMOTE_TIMEOUT", proc.stderr, value)

    def test_new_branch_ignores_blank_and_non_sha_destination_lines(self):
        # A `git` wrapper adds a blank line and a ref name ("HEAD", which resolves locally) to the ls-remote output.
        self.git("checkout", "-q", "-b", "topic")
        bad = self.commit({"c.txt": FAKE_AWS + "\n"})
        bindir = os.path.join(self.tmp.name, "fakebin")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "git"), "w") as handle:
            handle.write(f'#!/bin/sh\nif [ "$1" = ls-remote ]; then printf "\\nHEAD\\tHEAD\\n"; fi\n'
                         f'exec "{shutil.which("git", path=ENV["PATH"])}" "$@"\n')
        os.chmod(os.path.join(bindir, "git"), 0o755)
        env = dict(ENV, PATH=bindir + os.pathsep + ENV["PATH"])
        proc = subprocess.run([sys.executable, SCAN, "origin", self.remote], cwd=self.repo, env=env,
                              input=f"refs/heads/topic {bad} refs/heads/topic {ZERO}\n", capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn(f"SECRET {bad[:10]} 'c.txt'", proc.stderr)

    def test_cat_file_failure_at_end_blocks_scan(self):
        cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        failing = BlobReader.blobs(None, b"", code=128)
        with mock.patch.object(S, "Blobs", lambda: failing):
            with self.assertRaises(S.ScanError):
                S.main(["--scan-range", f"{self.base}..{self.base}"])


class RealPush(unittest.TestCase):
    """Real `git push` through a pre-push hook that runs the scanner; destinations are local bare repositories."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.hooks = self.path("hooks")
        os.makedirs(self.hooks)
        hook = os.path.join(self.hooks, "pre-push")
        with open(hook, "w") as handle:
            handle.write(f'#!/bin/sh\nexec "{sys.executable}" -B "{SCAN}" "$@"\n')
        os.chmod(hook, 0o755)
        self.priv, self.pub = self.path("priv.git"), self.path("pub.git")
        for bare in (self.priv, self.pub):
            self.run_git(None, "init", "-q", "--bare", "-b", "main", bare)
        seed = self.path("seed")
        self.run_git(None, "init", "-q", "-b", "main", seed)
        self.secret_commit = self.commit_in(seed, {"leak.txt": FAKE_GH + "\n"})
        self.commit_in(seed, {"leak.txt": "gone\n"})
        self.run_git(seed, "push", "-q", self.priv, "main")
        self.secret_blob = self.run_git(seed, "rev-parse", f"{self.secret_commit}:leak.txt")
        self.pu = self.path("pu")
        self.run_git(None, "clone", "-q", self.priv, self.pu)
        self.run_git(self.pu, "config", "core.hooksPath", self.hooks)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def run_git(self, cwd, *args, check=True):
        proc = subprocess.run(["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True)
        if check and proc.returncode:
            raise AssertionError(f"git {args} failed: {proc.stderr}")
        return proc.stdout.strip() if check else proc

    def commit_in(self, repo, files):
        for name, data in files.items():
            with open(os.path.join(repo, name), "w") as handle:
                handle.write(data)
            self.run_git(repo, "add", name)
        self.run_git(repo, "commit", "-q", "-m", "c")
        return self.run_git(repo, "rev-parse", "HEAD")

    def push(self, *args):
        return self.run_git(self.pu, "push", *args, check=False)

    def assert_blocked_and_nothing_landed(self, proc):
        self.assertNotEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("f8-prepush-scan: SECRET " + self.secret_commit[:10], proc.stderr)
        self.assertEqual(self.run_git(None, "ls-remote", self.pub), "")
        self.assertNotEqual(self.run_git(self.pub, "cat-file", "-e", self.secret_blob, check=False).returncode, 0)

    def test_separate_push_url_does_not_count_as_public(self):
        self.run_git(self.pu, "remote", "set-url", "--push", "origin", self.pub)
        self.assert_blocked_and_nothing_landed(self.push("origin", "main"))

    def test_replaced_remote_url_does_not_count_as_public(self):
        self.run_git(self.pu, "remote", "set-url", "origin", self.pub)
        self.assert_blocked_and_nothing_landed(self.push("origin", "main"))

    def test_push_to_bare_path_does_not_count_as_public(self):
        self.assert_blocked_and_nothing_landed(self.push(self.pub, "main"))

    def test_destination_that_has_base_scans_only_new_commits(self):
        mirror = self.path("mirror.git")
        self.run_git(None, "clone", "-q", "--bare", self.priv, mirror)
        self.run_git(self.pu, "remote", "set-url", "--push", "origin", mirror)
        self.run_git(self.pu, "update-ref", "-d", "refs/remotes/origin/main")  # only the destination decides
        self.run_git(self.pu, "checkout", "-q", "-b", "topic")
        clean = self.commit_in(self.pu, {"b.txt": "fine\n"})
        proc = self.push("origin", "topic")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("f8-prepush-scan", proc.stderr)
        self.run_git(self.pu, "checkout", "-q", "-b", "topic2")
        bad = self.commit_in(self.pu, {"c.txt": FAKE_AWS + "\n"})
        proc = self.push("origin", "topic2")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("SECRET " + bad[:10] + " 'c.txt'", proc.stderr)
        self.assertNotIn(self.secret_commit[:10], proc.stderr)
        self.assertEqual(self.run_git(None, "ls-remote", mirror, "refs/heads/topic").split()[0], clean)
        self.assertEqual(self.run_git(None, "ls-remote", mirror, "refs/heads/topic2"), "")

    def test_clean_new_branch_to_empty_destination_passes(self):
        clean = self.path("clean")
        self.run_git(None, "init", "-q", "-b", "main", clean)
        first = self.commit_in(clean, {"a.txt": "fine\n"})
        self.commit_in(clean, {"b.txt": "also fine\n"})
        self.run_git(clean, "config", "core.hooksPath", self.hooks)
        proc = self.run_git(clean, "push", self.pub, "main", check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(first, self.run_git(self.pub, "rev-list", "main"))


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

    def test_well_formed_blob_is_read_and_scanned(self):
        data = ("x\n" + FAKE_GH + "\n").encode()
        out = b"a" * 40 + b" blob %d\n" % len(data) + data + b"\n"
        self.assertEqual(self.blobs(out).info("a" * 40), (len(data), [2]))

    def test_bad_batch_output_raises_scan_error(self):
        for out in (b"",  # cat-file gone
                    b"a" * 40 + b" tree 3\nabc\n",  # not a blob
                    b"a" * 40 + b" blob 10\nab\n",  # short, but ends in a newline
                    b"a" * 40 + b" blob 3\nabcd"):  # right length, no closing newline
            with self.subTest(out), self.assertRaises(S.ScanError):
                self.blobs(out).info("a" * 40)


class DiffTreeParsing(unittest.TestCase):
    META = b":100644 100644 " + b"1" * 40 + b" " + b"2" * 40 + b" M"

    def changed(self, out):
        with mock.patch.object(S, "git", lambda *args, **kw: out):
            return S.changed_blobs("c" * 40)

    def test_record_without_final_nul(self):
        self.assertEqual(self.changed(self.META + b"\0p.txt"), [("p.txt", "2" * 40)])

    def test_bad_records_raise_scan_error(self):
        for out in (self.META, b"garbage\0p.txt\0"):  # no path after the record; not a record
            with self.subTest(out), self.assertRaises(S.ScanError):
                self.changed(out)


if __name__ == "__main__":
    unittest.main()
