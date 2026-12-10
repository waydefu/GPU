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
FILES = {f"{H}/.claude/settings.json": (b'{"hooks": {"good": 1}}\n', 0o600),
         f"{H}/.claude/CLAUDE.md": (b"rules\n", 0o600),
         f"{H}/.claude/hooks/f8-redline.py": (b"guard py\n", 0o600),
         f"{H}/.claude/hooks/bin/f8-redline": (b"\x7fELF\x00good", 0o755),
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
        # the broken settings.json is kept in the undo copy but refused as a source
        r = self.run_tool("apply", undo[0], "--yes")
        self.assertIn("not valid JSON", r.stderr)
        self.assert_good()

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
        self.assertIn("must not be /", self.run_tool("--yes", root="/").stderr)

    def test_damaged_snapshot_changes_nothing(self):
        self.run_tool("save")
        name = self.names()[0]
        self.break_it()
        self.write(f"{H}/.local/share/f8-restore/{name}/files{H}/.claude/CLAUDE.md", b"tampered")
        r = self.run_tool("--yes")
        self.assertIn("damaged", r.stderr)
        self.assertEqual(self.read(f"{H}/.claude/settings.json"), b"{broken")

    def test_old_copies_and_links_are_not_saved(self):
        self.write(f"{H}/.claude/hooks/f8-redline.py.pre-v2-20261210", b"old")
        os.symlink("f8-redline.py", self.root + f"{H}/.claude/hooks/link")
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
