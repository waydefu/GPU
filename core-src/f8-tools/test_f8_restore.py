#!/usr/bin/env python3
"""Tests for f8-restore: break a fake home, restore it, compare every byte."""
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local-bin", "f8-restore")
H = "/root"
DENY = '{"hookSpecificOutput": {"permissionDecision": "deny"}}'
FILES = {f"{H}/.claude/settings.json": (b'{"hooks": {"good": 1}}\n', 0o600),
         f"{H}/.claude/CLAUDE.md": (b"rules\n", 0o600),
         f"{H}/.claude/hooks/f8-redline.py": (f"print({DENY!r})\n".encode(), 0o600),
         f"{H}/.claude/hooks/bin/f8-redline": (f"#!/bin/sh\necho '{DENY}'\n".encode(), 0o755),
         f"{H}/.local/share/f8-git-hooks/pre-push": (b"#!/bin/sh\n", 0o755),
         f"{H}/.local/bin/f8-rules": (b'#!/bin/sh\nif grep -q good "$F8_RESTORE_ROOT/root/.claude/settings.json"; '
                                     b"then echo PASS x; else echo FAIL x; exit 1; fi\n", 0o755)}


class Restore(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = d.name
        for f, (data, mode) in FILES.items():
            self.write(f, data, mode)

    def write(self, f, data, mode=0o600):
        os.makedirs(os.path.dirname(self.root + f), exist_ok=True)
        with open(self.root + f, "wb") as fh:
            fh.write(data)
        os.chmod(self.root + f, mode)

    def read(self, f):
        with open(self.root + f, "rb") as fh:
            return fh.read()

    def run_tool(self, *args, root=None, **kw):
        env = {**os.environ, "F8_RESTORE_ROOT": self.root if root is None else root}
        return subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True, env=env,
                              stdin=subprocess.DEVNULL, start_new_session=True, **kw)

    def names(self):
        return self.run_tool("list").stdout.split()

    def assert_good(self):
        for f, (data, mode) in FILES.items():
            self.assertEqual(self.read(f), data, f)
            self.assertEqual(os.stat(self.root + f).st_mode & 0o777, mode, f)

    def break_it(self):
        self.write(f"{H}/.claude/settings.json", b"{broken")
        self.write(f"{H}/.claude/hooks/bin/f8-redline", b"garbage", 0o644)
        os.unlink(self.root + f"{H}/.claude/hooks/f8-redline.py")
        os.unlink(self.root + f"{H}/.local/bin/f8-rules")

    def test_break_then_restore_then_undo(self):
        self.assertEqual(self.run_tool("save").returncode, 0)
        self.break_it()
        r = self.run_tool("--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_good()
        undo = [n for n in self.names() if n.endswith("-before-restore")]
        self.assertEqual(len(undo), 1)
        # the printed undo command works: everything but the broken settings.json goes back
        self.run_tool("apply", undo[0], "--yes")
        self.assertEqual(self.read(f"{H}/.claude/hooks/bin/f8-redline"), b"garbage")
        self.assertEqual(self.read(f"{H}/.claude/settings.json"), FILES[f"{H}/.claude/settings.json"][0])

    def test_default_skips_undo_and_unchecked(self):
        self.run_tool("save")
        self.write(f"{H}/.claude/settings.json", b'{"hooks": {}}')
        r = self.run_tool("save")
        self.assertNotEqual(r.returncode, 0)  # check fails: refused
        self.assertEqual(self.run_tool("save", "--force").returncode, 0)
        self.assertEqual(self.run_tool("--yes").returncode, 0)
        self.write(f"{H}/.claude/settings.json", b'{"hooks": {}}')
        self.assertEqual(self.run_tool("--yes").returncode, 0)
        self.assert_good()

    def test_undo_restores_previous_state(self):
        self.run_tool("save")
        self.write(f"{H}/.claude/CLAUDE.md", b"newer good rules\n")
        self.run_tool("--yes")
        undo = next(n for n in self.names() if n.endswith("-before-restore"))
        self.run_tool("apply", undo, "--yes")
        self.assertEqual(self.read(f"{H}/.claude/CLAUDE.md"), b"newer good rules\n")

    def test_dry_run_and_no_terminal_change_nothing(self):
        self.run_tool("save")
        self.break_it()
        self.assertEqual(self.run_tool("--dry-run").returncode, 0)
        r = self.run_tool()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("needs a terminal", r.stderr)
        self.assertEqual(self.read(f"{H}/.claude/settings.json"), b"{broken")
        self.assertEqual(len(self.names()), 1)

    def test_yes_needs_test_root(self):
        self.assertIn("tests only", self.run_tool("--yes", root="").stderr)
        for real in ("/", "//", "/proc/self/root"):
            self.assertIn("must not be", self.run_tool("--dry-run", root=real).stderr, real)

    def test_damaged_snapshot_changes_nothing(self):
        self.run_tool("save")
        name = self.names()[0]
        self.break_it()
        self.write(f"{H}/.local/share/f8-restore/{name}/files{H}/.claude/CLAUDE.md", b"tampered")
        r = self.run_tool("--yes")
        self.assertIn("damaged", r.stderr)
        self.assertEqual(self.read(f"{H}/.claude/settings.json"), b"{broken")

    def test_dead_guard_is_not_a_good_state(self):
        for f in (f"{H}/.claude/hooks/bin/f8-redline", f"{H}/.claude/hooks/f8-redline.py"):
            for data in (b"", b"exit 0\n"):
                self.write(f, data, FILES[f][1])
                r = self.run_tool("save")
                self.assertIn(f, r.stderr)
                self.assertNotEqual(r.returncode, 0)
            self.write(f, *FILES[f])
        self.assertEqual(self.names(), [])

    def test_directory_in_the_way(self):
        self.run_tool("save")
        guard = f"{self.root}{H}/.claude/hooks/bin/f8-redline"
        os.unlink(guard)
        os.mkdir(guard)
        r = self.run_tool("--yes")
        self.assertIn("nothing changed", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual([n for n in os.listdir(f"{self.root}{H}/.local/share/f8-restore") if n.startswith(".")], [])

    def test_link_comes_back_as_link(self):
        link = f"{self.root}{H}/.local/share/f8-git-hooks/pre-commit"
        os.symlink("pre-push", link)
        self.run_tool("save")
        os.unlink(link)
        self.run_tool("--yes")
        self.assertEqual(os.readlink(link), "pre-push")

    def test_undo_holds_everything_overwritten(self):
        keep = {f"{H}/.claude/agents/sub/mine.md": b"mine", f"{H}/.claude/output-styles/a.bak.md": b"style"}
        for f, data in keep.items():
            self.write(f, data)
        self.write("/elsewhere.md", b"target")
        os.unlink(self.root + f"{H}/.claude/CLAUDE.md")
        os.symlink(self.root + "/elsewhere.md", self.root + f"{H}/.claude/CLAUDE.md")
        tar = self.tar({"claude/agents/sub/mine.md": b"old", "claude/output-styles/a.bak.md": b"old",
                        "claude/CLAUDE.md": b"old"})
        self.assertEqual(self.run_tool("apply", "--cloud", tar, "--yes").returncode, 0)
        self.assertEqual(self.read(f"{H}/.claude/CLAUDE.md"), b"old")
        self.assertEqual(self.read("/elsewhere.md"), b"target")
        self.run_tool("apply", self.names()[0], "--yes")
        for f, data in keep.items():
            self.assertEqual(self.read(f), data)
        self.assertEqual(self.read(f"{H}/.claude/CLAUDE.md"), b"target")

    def test_cloud_one_flipped_bit_changes_nothing(self):
        tar = self.tar({"claude/CLAUDE.md": os.urandom(3000)})
        # bytes before 40 are the gzip header (a file name): a flip there damages nothing
        with open(tar, "rb") as fh:
            good = fh.read()
        for at in range(40, len(good), len(good) // 15):
            bad = bytearray(good)
            bad[at] ^= 1
            self.write("/bad.tgz", bytes(bad))
            r = self.run_tool("apply", "--cloud", self.root + "/bad.tgz", "--yes")
            self.assertIn("nothing changed", r.stderr, at)
            self.assertEqual(self.read(f"{H}/.claude/CLAUDE.md"), FILES[f"{H}/.claude/CLAUDE.md"][0])

    def test_old_copies_are_not_saved(self):
        self.write(f"{H}/.claude/hooks/f8-redline.py.pre-v2-20261210", b"old")
        self.run_tool("save")
        with open(f"{self.root}{H}/.local/share/f8-restore/{self.names()[0]}/manifest.json", encoding="utf-8") as fh:
            self.assertEqual(set(json.load(fh)), set(FILES))

    def test_prune_keeps_ten_good_ones(self):
        for _ in range(12):
            self.run_tool("save")
        self.assertEqual(len(self.names()), 10)

    def tar(self, entries):
        path = self.root + "/backup.tar.gz"
        with tarfile.open(path, "w:gz") as t:
            for name, data in entries.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
        return path

    def test_cloud(self):
        mem = f"{H}/.claude/projects/-root-projects-waydefu-GPU/memory"
        self.write(f"{mem}/a.md", b"newer note")
        self.write(f"{H}/.claude/settings.json", b"{broken")
        tar = self.tar({"pack/claude/settings.json": FILES[f"{H}/.claude/settings.json"][0],
                        "pack/claude/memory/a.md": b"older note", "pack/claude/memory/b.md": b"lost note",
                        "pack/claude/agents/../../../evil": b"x", "pack/other.txt": b"x"})
        r = self.run_tool("apply", "--cloud", tar, "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_good()
        self.assertEqual(self.read(f"{mem}/a.md"), b"newer note")  # notes are only filled in, never rolled back
        self.assertEqual(self.read(f"{mem}/b.md"), b"lost note")
        self.assertFalse(os.path.exists(self.root + "/evil") or os.path.exists(self.root + f"{H}/evil"))

    def test_cloud_bad_file(self):
        self.write("/x.tar.gz", b"not a tar")
        self.assertIn("nothing changed", self.run_tool("apply", "--cloud", self.root + "/x.tar.gz", "--yes").stderr)


if __name__ == "__main__":
    unittest.main()
