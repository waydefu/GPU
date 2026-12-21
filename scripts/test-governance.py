"""Offline fixtures for evidence, content, and display safety."""

import gzip
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


governance = load("governance", "scripts/check-governance.py")
tiny = load("tiny", "patches/run_tiny_pixmap.py")


class ContentTest(unittest.TestCase):
    def test_cli_blocks_sensitive_values_without_echo(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            for name in governance.ACTIVE:
                path = root / name
                if (ROOT / name).is_dir():
                    path /= "fixture.txt"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("clean fixture\n")
            value = "ghs_" + "A" * 32
            readme = root / "README.md"
            readme.write_text(value)
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            command = [sys.executable, str(ROOT / "scripts/check-governance.py"), "scan"]
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1)
            self.assertIn("README.md", result.stderr)
            self.assertNotIn(value, result.stdout + result.stderr)
            readme.unlink()
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 2)

    def test_private_endpoints(self):
        for address in (
            "10.1.2.3", "172.16.0.1", "172.31.255.254", "192.168.1.5",
            "169.254.10.5", "100.64.0.1", "[fd12::5]", "[fe80::20%wlan0]",
        ):
            with self.subTest(address=address):
                self.assertEqual(governance.content_flags(address + ":4321"), ["private LAN endpoint"])
        sentence = "connected to 192.168." + "1.5:4321."
        self.assertEqual(governance.content_flags(sentence), ["private LAN endpoint"])
        for address in ("192.0.2.1", "172.32.0.1", "172.15.0.1", "10.265.0.1", "[2001:db8::1]"):
            self.assertEqual(governance.content_flags(address + ":4321"), [])

    def test_credential_and_path_patterns(self):
        for marker in (
            "ghs_" + "A" * 32,
            "ghu_" + "A" * 32,
            "github_pat_" + "A" * 32,
            "AKIA" + "A" * 16,
            "AIza" + "A" * 35,
            "ya29." + "A" * 35,
            "sk-proj-" + "A" * 35,
            "xoxb-" + "9" * 25,
            "glpat-" + "A" * 22,
            "npm_" + "A" * 32,
            "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
            ".".join(("eyJ" + "A" * 20, "eyJ" + "B" * 20, "C" * 20)),
            '"refresh_' + 'token": "' + "1//0g" + "A" * 30 + '"',
            "client_" + "secret=GOCSPX-" + "A" * 28,
        ):
            self.assertEqual(governance.content_flags(marker), ["credential pattern"])
        self.assertEqual(governance.content_flags("/root/" + ".gemini/session"), ["local session path"])
        self.assertEqual(governance.content_flags("COMMIT=a0a1e5fa; token=example"), [])


class FrozenTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.closed = self.write("evidence/session/gl/old.txt", "closed")
        self.active = self.write("evidence/session/proot/old.txt", "published")
        self.archived = self.write("docs/archive/handoffs/old.md", "archived")
        self.base = self.commit("initial")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def write(self, name, contents):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(contents)
        return path

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def guard(self, base, head, event, pr_head=None):
        self.git("update-ref", "refs/remotes/origin/main", "main")  # what actions/checkout fetches (fetch-depth: 0)
        if pr_head is None and event == "pull_request":  # what GitHub sends: the head merged into the base
            parents = self.git("rev-list", "--parents", "-n", "1", head).split()
            pr_head = parents[2] if len(parents) == 3 else head
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/check-governance.py"), "freeze"],
            cwd=self.root,
            env={**os.environ, "COMPARE_BASE": base, "GITHUB_SHA": head, "GITHUB_EVENT_NAME": event,
                 "PR_HEAD": pr_head or "", "GITHUB_BASE_REF": "main"},
            capture_output=True, text=True, check=False,
        )

    def pr_merge(self, files, advance=None):
        """A pull request branch with `files`, then main moved on by `advance` and GitHub's merge commit of the two:
        (the base the event names, the merge commit, the pull request head)."""
        declared = self.git("rev-parse", "main")
        self.git("switch", "-qc", "candidate")
        for name, contents in files.items():
            self.write(name, contents)
        pr_head = self.commit("candidate")
        self.git("switch", "-q", "main")
        for name, contents in (advance or {}).items():
            self.write(name, contents)
        if advance:
            self.commit("another pull request merged meanwhile")
        self.git("merge", "--no-ff", "-qm", "synthetic PR merge", "candidate")
        return declared, self.git("rev-parse", "HEAD"), pr_head

    def test_push_accepts_new_evidence_on_active_track(self):
        self.write("evidence/session/proot/new.txt", "new evidence")
        head = self.commit("append")
        self.assertEqual(self.guard(self.base, head, "push").returncode, 0)

    def test_push_rejects_frozen_edits_and_wrong_checkout(self):
        self.active.write_text("modified")
        self.archived.unlink()
        head = self.commit("changed")
        failure = self.guard(self.base, head, "push")
        self.assertEqual(failure.returncode, 1)
        self.assertIn("proot/old.txt", failure.stderr)
        self.assertIn("handoffs/old.md", failure.stderr)
        self.assertEqual(self.guard(self.base, self.base, "push").returncode, 2)
        self.assertEqual(self.guard("0" * 40, head, "push").returncode, 2)

    def test_sensitive_file_names_are_refused_without_being_printed(self):
        name = "evidence/session/proot/at-192.168." + "1.9:5555.txt"
        self.write(name, "clean")
        failure = self.guard(self.base, self.commit("named"), "push")
        self.assertEqual(failure.returncode, 1, failure.stderr)
        self.assertIn("sensitive path name", failure.stderr)
        self.assertNotIn("1.9:5555", failure.stdout + failure.stderr)

    def test_comparison_must_match_the_checkout(self):
        self.write("evidence/session/proot/one.txt", "one")
        first = self.commit("one")
        self.write("evidence/session/proot/two.txt", "two")
        second = self.commit("two")
        self.assertEqual(self.guard(self.base, second, "pull_request").returncode, 2)
        self.git("switch", "-qc", "sibling", self.base)
        self.write("other.txt", "sibling")
        sibling = self.commit("sibling")
        self.assertEqual(self.guard(first, sibling, "push").returncode, 2)

    def test_pr_base_that_lags_is_compared_from_the_merged_base(self):
        """2026-12-21: the event's base SHA lagged behind main after another merge (waydefu/GPU#280, 9 red runs since
        12-09). The merge commit's first parent is the base; what main brought meanwhile is not this PR's change."""
        declared, merge, pr_head = self.pr_merge({"evidence/session/proot/new.txt": "mine"},
                                                 advance={"evidence/session/gl/main-only.txt": "merged before"})
        passed = self.guard(declared, merge, "pull_request", pr_head)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.git("switch", "-q", "candidate")
        self.write("evidence/session/gl/mine.txt", "closed track addition")
        pr_head = self.commit("guarded addition")
        self.git("switch", "-q", "main")
        self.git("merge", "--no-ff", "-qm", "synthetic PR merge again", "candidate")
        failure = self.guard(declared, self.git("rev-parse", "HEAD"), "pull_request", pr_head)
        self.assertEqual(failure.returncode, 1, failure.stderr)
        self.assertIn("gl/mine.txt", failure.stderr)
        self.assertNotIn("main-only.txt", failure.stderr)

    def test_pr_merge_made_against_another_base_is_refused(self):
        """A stacked PR (B on A) moved to main while GitHub's merge is still B into A: the first parent is A's tip, not
        on main. Comparing from it would hide what A changes (review of #293 at cc96aa2); it fails, as before #293."""
        self.git("switch", "-qc", "a")
        self.closed.write_text("rewritten on A")
        self.commit("A rewrites closed evidence")
        self.git("switch", "-qc", "b")
        self.write("other.txt", "B")
        pr_head = self.commit("B")
        self.git("switch", "-q", "a")
        self.git("merge", "--no-ff", "-qm", "B merged into A", "b")
        stale = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", stale)
        failure = self.guard(self.base, stale, "pull_request", pr_head)
        self.assertEqual(failure.returncode, 2, failure.stderr)
        self.assertIn("does not match the pull request base", failure.stderr)

    def test_pr_checkout_must_be_the_merge_of_the_event_head(self):
        declared, merge, pr_head = self.pr_merge({"other.txt": "x"}, advance={"more.txt": "y"})
        for name, (base, head, claimed) in {
            "no head named": (declared, merge, ""),
            "another head": (declared, merge, declared),
            "the head itself, not the merge": (declared, pr_head, pr_head),
            "a base that is not on the merged base": (pr_head, merge, pr_head),
        }.items():
            with self.subTest(name):
                self.git("checkout", "-q", head)
                self.assertEqual(self.guard(base, head, "pull_request", claimed).returncode, 2)

    def test_push_keeps_closed_gate_records_in_docs_frozen(self):
        record = self.write("docs/r8-run-1/report.md", "verdict")
        base = self.commit("record")
        record.write_text("rewritten")
        self.write("docs/r9-later/new.md", "late addition")
        self.write("docs/readme-note.md", "ordinary doc")
        failure = self.guard(base, self.commit("rewrite"), "push")
        self.assertEqual(failure.returncode, 1)
        self.assertIn("r8-run-1/report.md", failure.stderr)
        self.assertIn("r9-later/new.md", failure.stderr)
        self.assertNotIn("readme-note.md", failure.stderr)

    def test_push_rejects_new_runs_of_a_closed_ladder(self):
        self.write("evidence/session/tiny-pixmap-ab12/run.txt", "new capture")
        failure = self.guard(self.base, self.commit("rerun"), "push")
        self.assertEqual(failure.returncode, 1)
        self.assertIn("tiny-pixmap-ab12/run.txt", failure.stderr)

    def test_pr_rejects_new_file_in_closed_track_on_merge_checkout(self):
        self.git("switch", "-qc", "candidate")
        self.write("evidence/session/gl/new.txt", "closed track addition")
        self.commit("guarded addition")
        self.git("switch", "-q", "main")
        self.write("other.txt", "base advanced")
        base = self.commit("advance base")
        self.git("merge", "--no-ff", "-qm", "synthetic PR merge", "candidate")
        head = self.git("rev-parse", "HEAD")
        failure = self.guard(base, head, "pull_request")
        self.assertEqual(failure.returncode, 1)
        self.assertIn("gl/new.txt", failure.stderr)


    def test_freeze_screens_added_content_in_any_directory(self):
        secret = "ghs_" + "B" * 32
        endpoint = "192.168." + "1.9:41111"
        for name, contents in (
            ("evidence/session/proot/leak.txt", secret),
            ("evidence/session/proot/lan.log", "connect " + endpoint),
            ("core-src/tool.sh", "adb connect " + endpoint),
            ("evidence/session/proot/raw-logcat.txt", "bulk capture"),
            ("docs/adbkey", "key"),
            ("docs/build.apk", "package"),
            ("evidence/session/proot/binary", "\x7fELF"),
            ("evidence/session/proot/renamed.bin", "PK\x03\x04"),
            ("evidence/session/proot/pointer.log", "version https://git-lfs.github.com/spec/v1\noid sha256:0\n"),
            ("evidence/session/proot/huge.txt", "x" * (governance.MAX_ADDED_BYTES + 1)),
            (governance.LAN_FIXTURES[0], secret),
        ):
            with self.subTest(name=name):
                base = self.git("rev-parse", "HEAD")
                self.write(name, contents)
                failure = self.guard(base, self.commit("add " + name), "push")
                self.assertEqual(failure.returncode, 1, failure.stderr)
                self.assertIn(name, failure.stderr)
                self.assertNotIn(secret, failure.stdout + failure.stderr)

    def test_freeze_reads_compressed_additions_and_only_new_lines_of_edits(self):
        secret = "ghs_" + "C" * 32
        for name, blob in (
            ("capture.txt.gz", gzip.compress(secret.encode())),
            ("capture.LOG.GZ", gzip.compress(secret.encode())),
            ("capture.bin", gzip.compress(gzip.compress(secret.encode()))),
        ):
            base = self.git("rev-parse", "HEAD")
            (self.root / "evidence/session/proot" / name).write_bytes(blob)
            failure = self.guard(base, self.commit("packed " + name), "push")
            self.assertEqual(failure.returncode, 1, failure.stderr)
            self.assertIn(name, failure.stderr)
        if shutil.which("zstd"):
            base = self.git("rev-parse", "HEAD")
            packed = self.root / "evidence/session/proot/capture.dat"
            packed.write_bytes(subprocess.run(
                ["zstd", "-cq"], input=secret.encode(), capture_output=True, check=True,
            ).stdout)
            self.assertEqual(self.guard(base, self.commit("zstd"), "push").returncode, 1)
        note = self.write("docs/note.md", "old " + secret + "\nkeep\n")
        base = self.commit("legacy line")
        note.write_text("old " + secret + "\nkeep\nclean addition\n")
        clean = self.commit("clean edit")
        self.assertEqual(self.guard(base, clean, "push").returncode, 0)
        note.write_text("keep\n" + secret.replace("C", "D") + "\n")
        self.assertEqual(self.guard(clean, self.commit("dirty edit"), "push").returncode, 1)

    def test_freeze_allows_synthetic_endpoints_only_in_listed_fixtures(self):
        self.write(governance.LAN_FIXTURES[0], "adb connect 192.168." + "1.5:41111")
        self.assertEqual(self.guard(self.base, self.commit("fixture"), "push").returncode, 0)


class DocsAndSourceTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)

    def write(self, name, contents):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(contents)
        subprocess.run(["git", "-C", str(self.root), "add", name], check=True)

    def run_check(self, command):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/check-governance.py"), command],
            cwd=self.root, capture_output=True, text=True, check=False,
        )

    def scan_fixture(self):
        for name in governance.ACTIVE:
            self.write(f"{name}/fixture.txt" if (ROOT / name).is_dir() else name, "clean fixture\n")
        return self.run_check("scan")

    def test_scan_rejects_broken_links_but_not_external_or_local_only_ones(self):
        self.assertEqual(self.scan_fixture().returncode, 0)
        self.write("docs/index.md", "[ok](../README.md#top) [web](https://example.invalid/x) "
                   "[phone](../src/tree/file) [dir](../scripts/)\n```\n[code](missing-in-fence.md)\n```\n")
        self.write("evidence/old.md", "[frozen](gone.md)\n")
        self.assertEqual(self.run_check("scan").returncode, 0)
        self.write("docs/index.md", "[bad](gone.md)\n")
        failure = self.run_check("scan")
        self.assertEqual(failure.returncode, 1)
        self.assertIn("docs/index.md:1", failure.stderr)

    def test_scan_requires_actions_pinned_to_a_commit(self):
        pinned = "      - uses: actions/checkout@" + "a" * 40 + " # v4\n      - uses: ./local\n"
        self.assertEqual(governance.unpinned_actions(pinned), [])
        self.scan_fixture()
        self.write(".github/workflows/x.yml", "steps:\n  - uses: actions/checkout@v4\n")
        failure = self.run_check("scan")
        self.assertEqual(failure.returncode, 1)
        self.assertIn("x.yml", failure.stderr)

    def test_syntax_rejects_broken_sources_including_extensionless_shell(self):
        self.write("ok.py", "value = 1\n")
        self.write("tool", "#!/usr/bin/env bash\ntrue\n")
        self.write("evidence/broken.py", "def (\n")
        self.assertEqual(self.run_check("syntax").returncode, 0)
        self.write("tool", "#!/usr/bin/env bash\nif true; then\n")
        self.assertEqual(self.run_check("syntax").returncode, 1)
        self.write("tool", "#!/bin/sh\ntrue\n")
        self.write("ok.py", "def (\n")
        self.assertEqual(self.run_check("syntax").returncode, 1)


class AdbTest(unittest.TestCase):
    def test_selected_device_has_explicit_lane_and_scrubbed_env(self):
        serial = "192.0.2.1:4321"
        with patch.dict(os.environ, {
            "ADB_SERIAL": serial, "ADB_SERVER_SOCKET": "tcp:wrong:5037",
            "ANDROID_ADB_SERVER_ADDRESS": "wrong", "ANDROID_ADB_SERVER_PORT": "5037",
        }, clear=True), patch.object(
            tiny.subprocess, "check_output", side_effect=["device\n", "myron\n"],
        ) as reader:
            adb, env = tiny.adb_target()
        self.assertEqual(adb, (tiny.ADB, "-H", "127.0.0.1", "-P", "5038", "-s", serial))
        self.assertEqual(set(env), {"ADB_SERIAL"})
        self.assertEqual(reader.call_args_list[0].args[0], [*adb, "get-state"])
        self.assertEqual(reader.call_args_list[1].args[0], [*adb, "shell", "getprop", "ro.product.device"])
        with patch.object(tiny.subprocess, "run") as runner:
            tiny.start_activity(adb, env)
        argv = runner.call_args.args[0]
        self.assertEqual(tuple(argv[:len(adb)]), adb)
        self.assertEqual(argv[-1], "com.waydefu.x11gpu/com.termux.x11.MainActivity")
        self.assertTrue(runner.call_args.kwargs["check"])
        with tempfile.TemporaryDirectory() as out, patch.object(tiny, "EVDIR", out), patch.object(
            tiny.subprocess, "check_output", return_value=b"fixture\n",
        ) as dump:
            tiny.snapshot_logcat("fixture", adb, env)
        self.assertEqual(tuple(dump.call_args.args[0][:len(adb)]), adb)

    def test_ambiguous_isolated_devices_and_wrong_product_fail(self):
        entries = "192.0.2.1:4321\tdevice\n192.0.2.2:4321\tdevice\n"
        with patch.dict(os.environ, {}, clear=True), patch.object(
            tiny.subprocess, "check_output", return_value=entries,
        ) as reader, self.assertRaises(RuntimeError):
            tiny.adb_target()
        self.assertEqual(reader.call_args.args[0], [*tiny.ADB_LANE, "devices"])
        with patch.dict(os.environ, {"ADB_SERIAL": "192.0.2.1:4321"}, clear=True), patch.object(
            tiny.subprocess, "check_output", side_effect=["device", "other-model"],
        ), self.assertRaises(RuntimeError):
            tiny.adb_target()

    def test_stable_uses_runtime_pid_starttime_display_and_socket(self):
        with tempfile.TemporaryDirectory() as temp, socket.socket(socket.AF_UNIX) as unix_socket:
            proc = Path(temp)
            lock = proc / ".X1-lock"
            server_socket = proc / "X1"
            unix_socket.bind(str(server_socket))
            lock.write_text(" 415\n")
            for pid, argv in (
                (415, b"termux-x11 com.termux.x11 :1 -legacy-drawing\0"),
                (732, b"xfce4-session\0"),
                (887, b"xfwm4\0"),
            ):
                directory = proc / str(pid)
                directory.mkdir()
                (directory / "cmdline").write_bytes(argv)
                (directory / "environ").write_bytes(b"DISPLAY=:1\0")
                (directory / "stat").write_text(f"{pid} (name with spaces) S " + "0 " * 18 + "12345\n")
            original = tiny.stable_snapshot(proc, lock, server_socket)
            self.assertIsNotNone(original)
            self.assertEqual(original[0], (415, 12345))
            stat_file = proc / "887/stat"
            stat_file.write_text(stat_file.read_text().replace("12345", "12346"))
            self.assertNotEqual(original, tiny.stable_snapshot(proc, lock, server_socket))
            (proc / "887/environ").write_bytes(b"DISPLAY=:3\0")
            self.assertIsNone(tiny.stable_snapshot(proc, lock, server_socket))


if __name__ == "__main__":
    unittest.main()
