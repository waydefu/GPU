#!/usr/bin/env python3
"""Tests for f8-night-gate: a temporary folder of work orders, a throw-away clone and a fixed clock."""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "f8-night-gate")
ACCEPT = "#!/bin/sh\nexit 1\n"
SHA = hashlib.sha256(ACCEPT.encode()).hexdigest()
NIGHT = "2026-12-23T01:30:00+08:00"


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "night")
        self.main = os.path.join(self.tmp.name, "main")
        self.clone = os.path.join(self.tmp.name, "worktree")
        for cmd in (["init", "-q"], ["remote", "add", "origin", "https://github.com/Waydefu/GPU.git"],
                    ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "x"],
                    ["update-ref", "refs/remotes/origin/main", "HEAD"], ["update-ref", "refs/remotes/origin/release/2.0", "HEAD"],
                    ["worktree", "add", "-q", "--detach", self.clone]):
            os.makedirs(self.main, exist_ok=True)
            subprocess.run(["git", *cmd], cwd=self.main, check=True, capture_output=True)

    def order(self, name="20261223-a", accept=ACCEPT, files=(), **head):
        head = {"repo": "waydefu/GPU", "expires": "2026-12-23T08:00+08:00", "accept_sha256": SHA, **head}
        path = os.path.join(self.root, name)
        os.makedirs(path)
        with open(os.path.join(path, "JOB.md"), "w") as f:
            f.write("---\n" + "".join(f"{k}: {v}\n" for k, v in head.items() if v is not None) + "---\n# order\n\n### 步驟 1：x\n")
        if accept is not None:
            with open(os.path.join(path, "accept.sh"), "w") as f:
                f.write(accept)
        for n in files:
            open(os.path.join(path, n), "w").close()
        return path

    def gate(self, *args, at=NIGHT, session="s1", cwd=None):
        env = {**os.environ, "F8_NIGHT_DIR": self.root, "F8_NIGHT_NOW": at, "CLAUDE_CODE_SESSION_ID": session}
        if session is None:
            del env["CLAUDE_CODE_SESSION_ID"]
        p = subprocess.run([sys.executable, TOOL, *args], cwd=cwd or self.clone, env=env, text=True, capture_output=True)
        return p.returncode, p.stdout + p.stderr

    def log(self):
        with open(os.path.join(self.root, "relay.jsonl")) as f:
            return [json.loads(line) for line in f]

    def stops(self, word, **kw):
        rc, out = self.gate(**kw)
        self.assertEqual(rc, 3, out)
        self.assertTrue(out.startswith("STOP "), out)
        self.assertIn(word, out)
        self.assertEqual(self.log()[-1]["verdict"], "STOP")

    def goes(self, name, **kw):
        rc, out = self.gate(**kw)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.splitlines()[0], f"GO {name}")
        return out

    def test_go_names_the_order(self):
        path = self.order()
        out = self.goes("20261223-a")
        self.assertIn(f"job={path}\nbranch=night/20261223-a\nbase=main\nno-new-step-after=2026-12-23 02:30 (Taiwan)\n", out)
        rec = self.log()[0]
        self.assertEqual((rec["verdict"], rec["job"], rec["session"], rec["why"]), ("GO", "20261223-a", "s1", None))

    def test_window_edges(self):
        self.order(expires="2026-12-25T00:00+08:00")
        self.goes("20261223-a", at="2026-12-23T00:00:00+08:00", session="a")
        out = self.goes("20261223-a", at="2026-12-22T23:59:59+00:00", session="b")  # 07:59:59 in Taiwan
        self.assertIn("no-new-step-after=2026-12-23 08:00", out)
        self.stops("outside 00:00-08:00", at="2026-12-23T08:00:00+08:00", session="c")
        self.stops("outside 00:00-08:00", at="2026-12-23T14:00:00+08:00", session="d")

    def test_a_daytime_window_for_a_trial(self):
        self.order(window="10:00-24:00", expires="2026-12-24T00:00+08:00")
        self.goes("20261223-a", at="2026-12-23T23:59:00+08:00", session="a")
        self.stops("outside 10:00-24:00", at="2026-12-23T09:59:00+08:00", session="b")

    def test_nothing_to_do(self):
        self.stops("no work order")
        os.makedirs(os.path.join(self.root, "20261211-old"))  # a folder from before the relay: no header
        with open(os.path.join(self.root, "20261211-old", "JOB.md"), "w") as f:
            f.write("# old order\n")
        self.stops("no work order")

    def test_the_deadline_is_the_first_limit_reached(self):
        self.order(expires="2026-12-23T02:00+08:00")
        self.assertIn("no-new-step-after=2026-12-23 02:00", self.goes("20261223-a"))

    def test_the_base_is_the_one_in_the_order(self):
        self.order(base="release/2.0")
        self.assertIn("\nbase=release/2.0\n", self.goes("20261223-a"))

    def test_a_base_that_origin_does_not_have(self):
        for name, base in (("20261223-a", "mian"), ("20261223-b", '"main"'), ("20261223-c", "main  # default"),
                           ("20261223-d", ""), ("20261223-e", "release")):
            self.order(name, base=base)
            self.assertIn(f"{name}: base: origin has no branch {base!r}", self.gate("--list")[1])
        self.stops("base: origin has no branch")

    def test_the_steps_must_be_numbered(self):
        for name, text in (("20261223-a", "## 步驟\n"), ("20261223-b", "### 步驟 1：a\n### 步驟 3：b\n"),
                           ("20261223-c", "### 步驟 2：a\n### 步驟 1：b\n"), ("20261223-d", "### 步驟 1：a\n### 步驟 1：b\n")):
            self.rewrite(self.order(name), lambda t: t.replace("### 步驟 1：x\n", text))
            self.assertIn(f"{name}: JOB.md needs its steps headed", self.gate("--list")[1])
        self.order("20261223-e", handoff_after="2")
        self.assertIn("20261223-e: handoff_after is not the number of a step", self.gate("--list")[1])
        self.order("20261223-f", handoff_after="1")
        self.goes("20261223-f")

    def test_a_step_is_read_to_its_end(self):
        """A comment or a heading in a fenced block is text; a block that is never closed hides the rest."""
        step = "### 步驟 1：x\n\n```bash\n# a comment\n### 步驟 9：no\n```\n- 完成條件：y\n### 步驟 2：z\n```one line```\n\n## PR\n\nt\n"
        path = os.path.join(self.order("20261223-a"), "JOB.md")
        self.rewrite(os.path.dirname(path), lambda t: t.replace("### 步驟 1：x\n", step))
        loader = importlib.machinery.SourceFileLoader("gate", TOOL)
        gate = importlib.util.module_from_spec(importlib.util.spec_from_loader("gate", loader))
        loader.exec_module(gate)
        found = gate.steps(path)
        self.assertEqual(list(found), [1, 2])
        self.assertTrue(found[1].startswith("步驟 1：x\n") and found[1].endswith("- 完成條件：y"), found[1])
        self.assertIn("# a comment", found[1])
        self.assertEqual(found[2], "步驟 2：z\n```one line```")
        self.rewrite(os.path.dirname(path), lambda t: t.replace("```\n- 完成", "- 完成"))
        self.assertIn("every ``` block closed", self.gate("--list")[1])

    def test_a_block_that_opens_on_the_line_of_a_list(self):
        step = "### 步驟 1：x\n\n- ```bash\n  # a\n  ```\n1. ~~~\n   ### 步驟 7：no\n   ~~~\n### 步驟 2：z\n\n- ```\n  - ```\n### 步驟 8：no\n  ```\n"
        path = self.order("20261223-a")
        self.rewrite(path, lambda t: t.replace("### 步驟 1：x\n", step + "### 步驟 3：w\n"))
        self.goes("20261223-a")
        loader = importlib.machinery.SourceFileLoader("gate", TOOL)
        gate = importlib.util.module_from_spec(importlib.util.spec_from_loader("gate", loader))
        loader.exec_module(gate)
        self.assertEqual(list(gate.steps(os.path.join(path, "JOB.md"))), [1, 2, 3])

    def test_an_order_that_a_later_session_took_is_no_longer_ours(self):
        self.order()
        self.goes("20261223-a", session="s1")
        self.goes("20261223-a", session="s2")
        self.goes("20261223-a", session="s2")
        rc, out = self.gate(session="s1")
        self.assertEqual(rc, 3)
        self.assertIn("a later session has taken this order over", out)
        self.goes("20261223-a", session="s2")

    def test_the_first_order_by_name_wins(self):
        names = [f"20261223-{c}" for c in "qazwsxedcrfvtgb"]
        for name in names:
            self.order(name)
        self.assertEqual([ln.split(":")[0] for ln in self.gate("--list")[1].splitlines()], sorted(names))
        self.goes("20261223-a")

    def test_the_hours_of_today_have_yet_to_open(self):
        self.order(window="08:00-24:00", expires="2026-12-23T12:00+08:00")
        self.assertEqual(self.gate("--list", at="2026-12-23T07:00:00+08:00")[1], "20261223-a: outside 08:00-24:00\n")

    def test_the_deadline_is_told_in_taiwan_time(self):
        self.order(expires="2026-12-22T18:00+00:00")
        self.assertIn("no-new-step-after=2026-12-23 02:00 (Taiwan)", self.goes("20261223-a"))

    def test_the_evening_list_shows_what_would_stop_the_night(self):
        """--list is the only check before bed: only a good order may show nothing but the hours."""
        self.order("20261223-a")
        self.order("20261223-b", accept="#!/bin/sh\nexit 0\n")
        self.order("20261223-c", accept_sha256="<sha256>")
        self.order("20261223-d", accept=None)
        self.order("20261223-e", expires="2026-12-22T23:30+08:00")
        self.order("20261223-f", expires="2026-12-23T00:00+08:00")
        self.order("20261223-g", window="8:00-9:00")
        self.assertEqual(self.gate("--list", at="2026-12-22T21:00:00+08:00")[1].splitlines(), [
            "20261223-a: outside 00:00-08:00",
            "20261223-b: accept.sh is not the one named in JOB.md",
            "20261223-c: accept.sh is not the one named in JOB.md",
            "20261223-d: no accept.sh",
            "20261223-e: outside 00:00-08:00, and it expires before that opens",
            "20261223-f: outside 00:00-08:00, and it expires before that opens",
            "20261223-g: window is not HH:MM-HH:MM"])

    def test_a_header_line_that_is_not_understood_is_named(self):
        """Falling back to the default would open the pull request on main, or work outside the hours asked for."""
        for name, line in (("20261223-a", "base\uff1arelease"), ("20261223-b", "Window: 00:00-03:00"),
                           ("20261223-c", "windows: 00:00-03:00"), ("20261223-d", "repo: waydefu/other")):
            self.rewrite(self.order(name), lambda text: text.replace("---\n# order", line + "\n\n---\n# order"))
            self.assertRegex(self.gate("--list")[1], f"(?m)^{name}: JOB.md header: .* line '{line}'$")
        self.stops("JOB.md header")

    def test_a_job_that_is_not_utf8_stops_only_itself(self):
        with open(os.path.join(self.order("20261223-a"), "JOB.md"), "ab") as f:
            f.write(b"\xa4\xa4")
        self.order("20261223-b")
        self.assertIn("20261223-a: JOB.md is not UTF-8\n", self.gate("--list")[1])
        self.goes("20261223-b")

    def test_expired(self):
        self.order(expires="2026-12-23T01:30+08:00")
        self.stops("expired at 2026-12-23T01:30+08:00")

    def test_finished_and_blocked_orders_give_way_to_the_next(self):
        self.order("20261223-a", files=["DONE"])
        self.order("20261223-b", files=["BLOCKED"])
        self.order("20261223-c")
        self.goes("20261223-c")

    def test_a_changed_judge_is_not_taken(self):
        self.order(accept="#!/bin/sh\nexit 0\n")
        self.stops("accept.sh is not the one named in JOB.md")

    def test_mistakes_in_an_order_are_named(self):
        for name, head, word in (("20261223-a", {"expires": None}, "lacks expires"),
                                 ("20261223-b", {"expires": "2026-12-23T08:00"}, "with an offset"),
                                 ("20261223-c", {"expires": "tomorrow"}, "with an offset"),
                                 ("20261223-d", {"window": "23:00-07:00"}, "start before it ends"),
                                 ("20261223-e", {"window": "0-8"}, "HH:MM-HH:MM"),
                                 ("20261223-f", {"repo": "waydefu/other"}, "for waydefu/other"),
                                 ("night one", {}, "folder name")):
            self.order(name, **head)
            rc, out = self.gate("--list")
            self.assertEqual(rc, 0)
            self.assertRegex(out, f"(?m)^{name}: .*{word}")
        self.order("20261223-g", accept=None)
        self.stops("20261223-g: no accept.sh")

    def test_one_order_a_shift(self):
        a = self.order("20261223-a")
        self.order("20261223-b")
        self.goes("20261223-a")
        open(os.path.join(a, "DONE"), "w").close()
        self.stops("20261223-a: DONE", at="2026-12-23T01:40:00+08:00")
        self.goes("20261223-b", session="s2", at="2026-12-23T02:00:00+08:00")

    def test_an_hour_a_shift_and_the_next_one_goes_on(self):
        self.order()
        self.goes("20261223-a")
        out = self.goes("20261223-a", at="2026-12-23T02:29:00+08:00")
        self.assertIn("no-new-step-after=2026-12-23 02:30", out)
        self.stops("60 minutes", at="2026-12-23T02:30:00+08:00")
        self.goes("20261223-a", session="s2", at="2026-12-23T02:30:00+08:00")

    def test_the_hour_starts_at_go_not_at_an_earlier_stop(self):
        self.order()
        self.stops("outside", at="2026-12-22T23:59:00+08:00")
        self.goes("20261223-a", at="2026-12-23T00:30:00+08:00")
        self.goes("20261223-a", at="2026-12-23T01:20:00+08:00")
        self.stops("60 minutes", at="2026-12-23T01:30:00+08:00")

    def test_a_cut_log_line_is_skipped(self):
        self.order()
        with open(os.path.join(self.root, "relay.jsonl"), "w") as f:
            f.write('{"ts": "2026-12-23T00:\n[]\n')
        self.goes("20261223-a")

    def test_a_cut_last_line_does_not_swallow_the_next(self):
        """The 60 minutes run from the first GO, also when a killed shift left half a line (here half a character too)."""
        self.order()
        with open(os.path.join(self.root, "relay.jsonl"), "wb") as f:
            f.write('{"ts": "2026-12-23T00:00:00+08:00", "why": "等'.encode()[:-1])
        self.goes("20261223-a")
        self.goes("20261223-a", at="2026-12-23T02:25:00+08:00")
        rc, out = self.gate(at="2026-12-23T02:30:00+08:00")
        self.assertEqual((rc, out), (3, "STOP 20261223-a: this shift has run for 60 minutes\n"))
        with open(os.path.join(self.root, "relay.jsonl"), "rb") as f:
            self.assertEqual([json.loads(line)["verdict"] for line in f.read().splitlines()[1:]], ["GO", "GO", "STOP"])

    def test_no_session_id_is_an_error(self):
        self.order()
        for session in (None, ""):
            rc, out = self.gate(session=session)
            self.assertEqual(rc, 2, out)
            self.assertIn("CLAUDE_CODE_SESSION_ID is not set", out)
            self.assertEqual((self.log()[-1]["verdict"], self.log()[-1]["session"]), ("ERROR", ""))
        self.assertEqual(self.gate("--list", session=None), (0, "20261223-a: can be taken now\n"))

    def rewrite(self, path, change):
        with open(os.path.join(path, "JOB.md"), encoding="utf-8") as f:
            text = change(f.read())
        with open(os.path.join(path, "JOB.md"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_a_header_that_is_not_closed_is_named(self):
        self.rewrite(self.order(), lambda text: text.replace("---\n# order", "# order"))
        self.assertIn("20261223-a: the header of JOB.md has no closing ---", self.gate("--list")[1])
        self.stops("no closing ---")

    def test_a_byte_order_mark_or_blank_line_before_the_header(self):
        self.rewrite(self.order("20261223-a"), lambda text: "\ufeff" + text)
        self.rewrite(self.order("20261223-b"), lambda text: "\n" + text)
        self.assertEqual(self.gate("--list")[1], "20261223-a: can be taken now\n20261223-b: can be taken now\n")

    def test_list_names_the_folders_it_skips(self):
        self.order()
        self.rewrite(self.order("20261211-old"), lambda text: "# old order\n")
        os.makedirs(os.path.join(self.root, "20261224-empty"))
        self.assertEqual(self.gate("--list")[1], "20261223-a: can be taken now\n"
                         "skipped, no JOB.md that opens with ---: 20261211-old, 20261224-empty\n")

    def test_list_writes_nothing(self):
        self.order()
        self.assertEqual(self.gate("--list"), (0, "20261223-a: can be taken now\n"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "relay.jsonl")))

    def test_errors_are_not_go(self):
        rc, out = self.gate(cwd=self.tmp.name)
        self.assertEqual(rc, 2, out)
        self.assertIn("not a clone", out)
        self.assertEqual((self.log()[0]["verdict"], self.log()[0]["session"], self.log()[0]["job"]), ("ERROR", "s1", None))
        self.assertEqual(self.gate("--go")[0], 2)
        self.assertEqual(self.gate("--list", cwd=self.tmp.name)[0], 2)
        self.assertEqual(len(self.log()), 1)

    def test_the_shared_clone_is_not_a_place_to_work(self):
        self.order()
        rc, out = self.gate(cwd=self.main)
        self.assertEqual(rc, 2, out)
        self.assertIn("turn on Worktree", out)
        self.assertEqual(self.gate("--list", cwd=self.main)[0], 0)

    def test_the_trial_order_names_its_judge(self):
        with open(os.path.join(HERE, "trial", "JOB.md"), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(HERE, "trial", "accept.sh"), encoding="utf-8") as f:
            path = self.order(accept=f.read())
        with open(os.path.join(path, "JOB.md"), "w", encoding="utf-8") as f:
            f.write(text.replace("<試跑當天的日期>", "2026-12-23"))
        self.goes("20261223-a", at="2026-12-23T14:00:00+08:00")

    def test_the_template_header_is_complete(self):
        """JOB.template.md filled in as it says is an order the gate takes."""
        with open(os.path.join(HERE, "JOB.template.md"), encoding="utf-8") as f:
            text = f.read()
        path = self.order()
        filled = text.replace("<倉庫擁有者>/<倉庫名>", "waydefu/GPU").replace("<到期日>", "2026-12-23").replace("<sha256>", SHA)
        with open(os.path.join(path, "JOB.md"), "w", encoding="utf-8") as f:
            f.write(filled)
        self.goes("20261223-a")


if __name__ == "__main__":
    unittest.main()
