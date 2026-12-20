#!/usr/bin/env python3
"""Tests for f8_guard_report.py: which rows count, labels, and the way back to the denied command."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("f8_guard_report", os.path.join(here, "f8_guard_report.py"))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)

SHA = {n: n * 12 for n in "abcdef"}


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log, self.labels = self.tmp.name + "/log.jsonl", self.tmp.name + "/labels.tsv"
        os.makedirs(self.tmp.name + "/root/p/subagents")
        self.write(self.log, [self.row("a"), self.row("b", "kill"), self.row("c"), self.row("a", decision="allow-by-pass"),
                              self.row("d", via="direct"), self.row("e", via=None), self.row("f", ts=1)])
        self.write(self.tmp.name + "/root/p/s.jsonl", self.call("a", "first command"))
        self.write(self.tmp.name + "/root/p/subagents/agent-1.jsonl", self.call("b", "second command"))

    def row(self, name, rid="ship", decision="deny", via="hook", ts=None):
        rec = {"ts": ts or int(time.time()), "id": rid, "cmd_sha": SHA[name], "decision": decision}
        return dict(rec, via=via) if via else rec

    def call(self, name, command, error=True):
        text = f"PreToolUse:Bash hook error: F8 redline: some\nreason [ship sha={SHA[name]}]"
        return [{"message": {"content": [{"type": "tool_use", "id": "t" + name, "input": {"command": command}}]}},
                {"message": {"content": [{"type": "tool_result", "tool_use_id": "t" + name, "is_error": error,
                                          "content": text}]}}]

    def write(self, path, recs):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("not json\n" + "".join(json.dumps(r) + "\n" for r in recs))

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            M.main([*args, "--log", self.log, "--root", self.tmp.name + "/root", "--labels", self.labels])
        return out.getvalue()

    def table(self):
        lines = [x.split("\t") for x in self.run_it().split("\n\n")[0].splitlines()]
        return {x[0]: dict(zip(lines[0][1:], map(int, x[1:]))) for x in lines[1:]}

    def test_only_hook_rows_of_the_window_count(self):
        t = self.table()
        self.assertEqual((t["ship"]["denied"], t["kill"]["denied"], t["total"]["denied"]), (2, 1, 3))
        self.assertEqual((t["ship"]["lifted"], t["total"]["lifted"]), (1, 1))
        self.assertIn("1 rows of tests that ran the guard by hand (via=direct), 1 rows from before", self.run_it())

    def test_subagents_and_denies_without_a_transcript(self):
        t = self.table()
        self.assertEqual((t["ship"]["subagent"], t["kill"]["subagent"]), (0, 1))
        self.assertEqual((t["ship"]["no match"], t["kill"]["no match"]), (1, 0))

    def test_labels(self):
        with open(self.labels, "w") as fh:
            fh.write(f"{SHA['a']}\treal\ta push\n{SHA['b']}\ttest\ttried it\n{SHA['a']}\tfalse\tonly a read\n")
        t = self.table()
        self.assertEqual([t["ship"][n] for n in ("real", "false", "test", "unlabelled")], [0, 1, 0, 1])
        self.assertEqual(t["kill"]["test"], 1)
        listed = self.run_it("--list")
        self.assertIn(SHA["c"] + "\tno match", listed)
        self.assertNotIn(SHA["a"], listed)

    def test_rows_it_cannot_read_and_passes_that_lifted_nothing_are_left_out(self):
        now = int(time.time())
        with open(self.log, "a", encoding="utf-8") as fh:
            for rec in ({"ts": now, "via": "hook", "id": "kill", "cmd_sha": SHA["b"]},
                        {"ts": "2026-12-20T00:00:00+08:00", "via": "hook", "id": "kill", "cmd_sha": SHA["b"], "decision": "deny"},
                        self.row("f", decision="allow-by-pass")):
                fh.write(json.dumps(rec) + "\n")
        t = self.table()
        self.assertEqual((t["total"]["denied"], t["total"]["lifted"]), (3, 1))
        os.remove(self.log)
        with self.assertRaises(SystemExit) as caught:
            self.run_it()
        self.assertIn("no decision log", str(caught.exception))

    def test_a_label_that_is_not_utf8_still_reads(self):
        with open(self.labels, "wb") as fh:
            fh.write(SHA["a"].encode() + b"\treal\tcaf\xe9\n")
        self.assertEqual(self.table()["ship"]["real"], 1)

    def test_a_bad_label_is_an_error(self):
        for line in (SHA["a"] + "\tmaybe\tx\n", SHA["a"] + "\treal\n", SHA["a"] + "\treal\t \n"):
            with open(self.labels, "w") as fh:
                fh.write(line)
            with self.assertRaises(SystemExit) as caught:
                self.run_it()
            self.assertIn("labels.tsv:1", str(caught.exception))

    def test_show_gives_the_command_and_list_does_not(self):
        self.assertIn("first command", self.run_it("--show", SHA["a"]))
        self.assertNotIn("command", self.run_it("--list"))
        with self.assertRaises(SystemExit):
            self.run_it("--show", SHA["c"])

    def test_output_that_only_quotes_a_deny_is_not_one(self):
        self.write(self.tmp.name + "/root/p/s.jsonl", self.call("a", "cat README", error=False))
        self.assertEqual(self.table()["ship"]["no match"], 2)


if __name__ == "__main__":
    unittest.main()
