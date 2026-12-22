#!/usr/bin/env python3
"""Tests for f8-handoff-check.py: python3 -B core-src/claude-hooks/test_f8_handoff_check.py

Every case runs the hook as the host does: JSON on stdin, a transcript file, a real git worktree."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "f8-handoff-check.py")
ROUTE = os.path.join(HERE, "..", "..", "scripts", "f8_route.py")
T1, T2 = "python3 -B test_a.py", "python3 -B test_b.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HC = load("f8_handoff_check", HOOK)


def handoff(commit, checks=(T1, T2), not_run="none", above="Done.\n\n"):
    lines = ["F8-HANDOFF", "understood: change a", f"commit: {commit}"]
    lines += [f"check: `{c}` => exit 0" for c in checks] + [f"not-run: {not_run}"]
    return above + "\n".join(lines) + "\n"


class HandoffCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp()
        cls.repo = cls.top + "/repo"
        os.mkdir(cls.repo)
        for args in (["init", "-q"], ["config", "user.email", "t@example.invalid"], ["config", "user.name", "t"],
                     ["commit", "-q", "--allow-empty", "-m", "a"]):
            subprocess.run(["git", "-C", cls.repo, *args], check=True)
        cls.sha = subprocess.run(["git", "-C", cls.repo, "rev-parse", "HEAD"], check=True, capture_output=True,
                                 text=True).stdout.strip()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.top)

    def setUp(self):
        self.d = tempfile.mkdtemp(dir=self.top)
        self.brief = f"Goal: change a\nWorktree: {self.repo} (branch x)\nCheck: `{T1}` and\n```bash\n{T2}\n```\nOutput: short, see `notes.md`\n"
        self.n = 0

    # one transcript record per call: tool(...) is a call and its result
    def tool(self, name, inp, error=False, result=True):
        self.n += 1
        out = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{self.n}", "name": name, "input": inp}]}}]
        if result:
            block = {"type": "tool_result", "tool_use_id": f"t{self.n}", "content": "x"}
            out.append({"type": "user", "message": {"content": [dict(block, is_error=True) if error else block]}})
        return out

    def bash(self, command, **kw):
        return self.tool("Bash", {"command": command}, **kw)

    def edit(self, name="Edit", path=None, **kw):
        return self.tool(name, {"file_path": path or self.repo + "/a.py"}, **kw)

    def good(self):
        return self.edit() + self.bash(f"cd {self.repo} && python3  -B test_a.py 2>&1 | tail -3") + self.bash(T2)

    def run_hook(self, report, events=None, args=(), meta=None, transcript=True, handback=True, env=None, **payload):
        """(exit code, stderr, the row written or None)"""
        path = self.d + "/agent-x.jsonl"
        recs = [{"type": "user", "message": {"content": self.brief}}] + (self.good() if events is None else events)
        if handback and report is not None:
            recs += self.tool("SubagentHandback", {"message": report})
            recs.append({"type": "assistant", "message": {"content": [{"type": "text", "text": "Handed back."}]}})
        if os.path.exists(path):
            os.remove(path)
        if transcript:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("not json\n" + "".join(json.dumps(r) + "\n" for r in recs))
        with open(self.d + "/agent-x.meta.json", "w", encoding="utf-8") as fh:
            json.dump(meta or {}, fh)
        d = {"agent_type": "f8-implementer", "agent_id": "x", "agent_transcript_path": path,
             "last_assistant_message": "Handed back." if handback else report}
        d.update(payload)
        rows = self.d + "/handoffs.jsonl"
        if os.path.exists(rows):
            os.remove(rows)
        r = subprocess.run([sys.executable, "-I", HOOK, *args], input=json.dumps(d), capture_output=True, text=True, timeout=60,
                           env={**os.environ, "F8_SHIP_LEDGER": self.d + "/ledger.jsonl", **(env or {})})
        self.assertEqual(r.stdout, "")
        row = None
        if os.path.exists(rows):
            with open(rows, encoding="utf-8") as fh:
                written = [json.loads(ln) for ln in fh]
            self.assertEqual(len(written), 1)
            row = written[0]
        return r.returncode, r.stderr, row

    def gaps(self, report, events=None, unknown=(), **kw):
        code, err, row = self.run_hook(report, events, **kw)
        self.assertEqual((code, err), (0, ""))  # it only records: never an exit code, never a line
        self.assertEqual(row["unknown"], list(unknown))
        return row["gaps"]

    def dirty(self):
        path = self.repo + "/left.txt"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("x")
        self.addCleanup(os.remove, path)

    def test_a_correct_hand_off_has_no_gap(self):
        code, err, row = self.run_hook(handoff(self.sha))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(list(row), ["ts", "agent_id", "commit", "checks", "gaps", "unknown", "unclear"])
        ran = {"ran": True, "after_last_edit": True, "ok": True}
        self.assertEqual((row["agent_id"], row["commit"], row["gaps"], row["unknown"], row["unclear"]), ("x", self.sha, [], [], False))
        self.assertEqual(row["checks"], [dict(ran, command=T1), dict(ran, command=T2)])

    def test_no_handoff(self):
        good = handoff(self.sha)
        self.assertEqual(self.gaps(good), [])
        for bad in ("All done, tests pass.", good + "\nThanks!", good.replace("F8-HANDOFF", "## F8-HANDOFF"),
                    good.replace("F8-HANDOFF", "F8-HANDOFF:"), "F8-HANDOFF", "Done.\nF8-BRIEF: UNCLEAR\n1. Which?"):
            with self.subTest(bad):
                self.assertEqual(self.gaps(bad, unknown="bcd"), ["no-handoff"])

    def test_unclear_is_a_hand_off_and_nothing_else_is_compared(self):
        self.dirty()
        for report in ("F8-BRIEF: UNCLEAR\n1. Which file?", "\n  \nF8-BRIEF: UNCLEAR \n1. Which file?"):
            _, _, row = self.run_hook(report)
            self.assertEqual((row["unclear"], row["gaps"], row["checks"], row["commit"]), (True, [], [], None))

    def test_commit_missing(self):
        for commit in ("0" * 40, self.sha[:12], "", "x" + self.sha):
            with self.subTest(commit):
                self.assertEqual(self.gaps(handoff(commit)), ["commit-missing"])
        self.assertEqual(self.gaps(handoff(self.sha).replace(f"commit: {self.sha}\n", "")), ["commit-missing"])
        self.assertEqual(self.gaps(handoff(f"`{self.sha}`")), [])

    def test_worktree_dirty(self):
        self.assertEqual(self.gaps(handoff("none")), [])
        self.dirty()
        self.assertEqual(self.gaps(handoff("none")), ["worktree-dirty"])
        self.assertEqual(self.gaps(handoff(self.sha)), ["worktree-dirty"])
        self.assertEqual(self.gaps(handoff("0" * 40)), ["commit-missing", "worktree-dirty"])

    def test_check_unlisted(self):
        self.assertEqual(self.gaps(handoff(self.sha, [T1])), ["check-unlisted"])
        self.assertEqual(self.gaps(handoff(self.sha, [T1], f"`{T2}` | no such module here")), [])
        self.assertEqual(self.gaps(handoff(self.sha, [T1], f"`{T2}` | ")), ["check-unlisted"])  # no reason is no answer
        self.assertEqual(self.gaps(handoff(self.sha, [T1, "python3  -B   test_b.py"])), [])  # runs of spaces are one space

    def test_check_not_run(self):
        self.assertEqual(self.gaps(handoff(self.sha), self.edit() + self.bash(T1)), ["check-not-run"])
        named = self.edit() + self.bash(T1) + self.tool("Read", {"file_path": T2, "command": T2})
        self.assertEqual(self.gaps(handoff(self.sha), named), ["check-not-run"])  # only a Bash call runs something

    def test_check_stale(self):
        for name in ("Edit", "Write"):
            self.assertEqual(self.gaps(handoff(self.sha), self.bash(T1) + self.edit(name) + self.bash(T2)), ["check-stale"])
        again = self.bash(T1) + self.edit() + self.bash(T2) + self.bash(T1)
        self.assertEqual(self.gaps(handoff(self.sha), again), [])
        self.assertEqual(self.gaps(handoff(self.sha), self.bash(T1) + self.bash(T2)), [])  # no edit at all

    def test_an_edit_that_changed_nothing_here_makes_no_check_stale(self):
        for later in (self.edit("Write", self.d + "/msg.txt"), self.edit(error=True), self.edit("Write", self.repo + "-other/a.py")):
            self.assertEqual(self.gaps(handoff(self.sha), self.good() + later), [])
        self.assertEqual(self.gaps(handoff(self.sha), self.good() + self.edit("Write", "a.py")), ["check-stale"])

    def test_a_summary_after_a_compaction_is_no_brief(self):
        for start, want in ((HC.COMPACTED + " that ran out of context.", []), ("One more thing.", ["check-unlisted"])):
            text = start + "\nCheck: `make x`\nFiles: `a.py`"
            again = self.good() + [{"type": "user", "message": {"content": text}}]
            self.assertEqual(self.gaps(handoff(self.sha), again), want)

    def test_the_worktree_by_another_name(self):
        """RED: an edit after the checks is seen whichever way the brief or the call spells the path."""
        link = self.d + "/link"
        os.symlink(self.repo, link)
        for path in (link, self.d + "/../repo", self.repo):
            self.brief = f"Worktree: {path}\nCheck: `{T1}`\n"
            for edited in (self.repo, link):
                self.assertEqual(self.gaps(handoff(self.sha, [T1]), self.bash(T1) + self.edit(path=edited + "/a.py")), ["check-stale"])
        self.brief = f"Worktree: {self.repo}、x\nCheck: `{T1}`\n"  # no worktree there: b is unknown, and no edit is let off
        self.assertEqual(self.gaps(handoff(self.sha, [T1]), self.bash(T1) + self.edit(), unknown="b"), ["check-stale"])

    def test_slow_git_makes_no_edit_count_that_would_not(self):
        """RED: with git timed out, item b is unknown, but the path is still the one of the brief."""
        later = self.good() + self.edit("Write", self.d + "/msg.txt")
        stub = self.d + "/bin"
        os.mkdir(stub)
        with open(stub + "/git", "w") as fh:
            fh.write("#!/bin/sh\nexec sleep 30\n")
        os.chmod(stub + "/git", 0o755)
        with unittest.mock.patch.dict(os.environ, PATH=stub + ":" + os.environ["PATH"]), \
                unittest.mock.patch.object(HC, "GIT_TIMEOUT", 0.2):
            path = self.d + "/t.jsonl"
            with open(path, "w") as fh:
                fh.write("\n".join(json.dumps(r) for r in [{"type": "user", "message": {"content": self.brief}}] + later))
            row = HC.judge({"last_assistant_message": handoff(self.sha)}, path)
        self.assertEqual((row["gaps"], row["unknown"]), ([], ["b"]))

    def test_paths_are_resolved_once_and_may_be_odd(self):
        many = [{"name": "Edit", "error": None, "path": f"/nowhere/{i}"} for i in range(3000)]
        with unittest.mock.patch.object(HC.os.path, "realpath", side_effect=os.path.realpath) as real:
            self.assertEqual(HC.last_edit(many, self.repo), -1)
        self.assertEqual(real.call_count, 3001)
        for odd in (self.repo + "/\ud800", self.repo + "/\0a"):
            self.assertEqual(self.gaps(handoff(self.sha), self.good() + self.edit(path=odd)), ["check-stale"])

    def test_a_run_the_host_moved_to_the_background(self):
        """Every wording in the transcripts of 2026-12-22; most follow what the command had printed by then."""
        tail = " Output is being written to: /tmp/x/b1.output. You will be notified."
        host = ["Command running in background with ID: b1.", "Command was moved to the background (ID: b1) after running for 600s.",
                "Command was moved to the background (ID: b1) after running for 600s, the maximum foreground time.",
                "Command was moved to the background (ID: b1) so that a message can reach you; it was not interrupted.",
                "Command did not complete within its 120s timeout and was moved to the background (ID: b1).",
                "Command was manually backgrounded by user with ID: b1."]
        for said in [h + tail for h in host] + ["..F..\n" + h + tail for h in host] + ["the log: " + host[1] + tail, "Command moved to the background"]:
            for content in (said, [{"type": "text", "text": said}]):
                run = self.bash(T1)
                run[1]["message"]["content"][0]["content"] = content
                want = "d" if tail in said and not said.startswith("the log") else ""
                self.assertEqual(self.gaps(handoff(self.sha), self.edit() + run + self.bash(T2), unknown=want), [])

    def test_a_background_run_is_not_known_to_have_passed(self):
        run = self.edit() + self.tool("Bash", {"command": T1, "run_in_background": True}) + self.bash(T2)
        self.assertEqual(self.gaps(handoff(self.sha), run, unknown="d"), [])

    def test_a_check_line_in_another_form(self):
        for end in (" (12 tests), OK", ".", "通過", "，通過", " passed"):
            self.assertEqual(self.gaps(handoff(self.sha).replace("exit 0", "exit 0" + end)), [])
        for end in ("x", ".5"):  # no exit code
            self.assertEqual(self.gaps(handoff(self.sha).replace("exit 0", "exit 0" + end), unknown="d"), ["check-unlisted"])
        self.brief = f"Worktree: {self.repo}\nCheck: none: a text change\n"
        self.assertEqual(self.gaps(handoff(self.sha, [T1]).replace("=> exit 0", "passed"), unknown="cd"), [])

    def test_odd_and_hostile_text(self):
        self.brief = f"Worktree: {self.repo}（branch x）\nCheck: `{T1}`\n" + "```x\n" * 40000
        start = time.monotonic()
        self.assertEqual(self.gaps(handoff(self.sha, [T1])), [])
        self.assertLess(time.monotonic() - start, 5)
        odd = self.good() + [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": ["x"], "name": "Read", "input": {}}]}}]
        _, err, row = self.run_hook(handoff(self.sha, [T1, "x \ud800"]), odd)
        self.assertEqual((err, row["gaps"]), ("", ["check-not-run"]))

    def test_check_failed(self):
        red = self.edit() + self.bash(T1, error=True) + self.bash(T2)
        self.assertEqual(self.gaps(handoff(self.sha), red), ["check-failed"])
        self.assertEqual(self.gaps(handoff(self.sha), red + self.bash(T1)), [])
        early = self.bash(T1) + self.edit() + self.bash(T1, error=True) + self.bash(T2)
        self.assertEqual(self.gaps(handoff(self.sha), early), ["check-failed"])  # green before the edit proves nothing

    def test_what_cannot_be_judged_is_no_gap(self):
        good = handoff(self.sha)
        # git does not answer in time: a `git` that sleeps, found first, and a hook with a short limit
        slow = self.d + "/bin"
        os.mkdir(slow)
        with open(slow + "/git", "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\nexec sleep 5\n")
        os.chmod(slow + "/git", 0o755)
        old, HC.GIT_TIMEOUT = HC.GIT_TIMEOUT, 0.2
        path, os.environ["PATH"] = os.environ["PATH"], slow + ":" + os.environ["PATH"]
        try:
            self.assertEqual(HC.compare_commit("0" * 40, self.repo), ([], False, self.repo))
        finally:
            HC.GIT_TIMEOUT, os.environ["PATH"] = old, path
        self.assertEqual(HC.compare_commit("0" * 40, self.repo), (["commit-missing"], True, self.repo))
        # no result for the call
        self.assertEqual(self.gaps(good, self.edit() + self.bash(T1, result=False) + self.bash(T2), unknown="d"), [])
        # no path, a path that is no worktree, a Check: without a command
        brief = self.brief
        for new in ("the one I named", self.d + "/nowhere"):
            self.brief = brief.replace(self.repo, new)
            self.assertEqual(self.gaps(handoff("0" * 40), unknown="b"), [], new)
        for check in ("none: a text change, see `x`", "the tests pass"):
            self.brief = f"Worktree: `{self.repo}`\nCheck: {check}\n"
            self.assertEqual(self.gaps(handoff(self.sha, [T1]), unknown="c"), [], check)
        # no transcript: the hand-back cannot be read, so a report without the section is not judged either
        _, _, row = self.run_hook(good, transcript=False, handback=False)
        self.assertEqual((row["gaps"], row["unknown"]), ([], ["b", "c", "d"]))
        self.assertEqual(row["checks"][0], {"command": T1, "ran": None, "after_last_edit": None, "ok": None})
        _, _, row = self.run_hook("Handed back.", transcript=False, handback=False)
        self.assertEqual((row["gaps"], row["unknown"]), ([], ["a", "b", "c", "d"]))

    def test_the_report_is_the_hand_back_else_the_last_text(self):
        self.assertEqual(self.gaps(handoff(self.sha), last_assistant_message="closing words"), [])
        self.assertEqual(self.gaps(handoff(self.sha), handback=False), [])

    def test_a_resumed_agent_is_compared_with_its_new_brief(self):
        again = self.good() + [{"type": "user", "message": {"content": [{"type": "text", "text": "Check: `make c`"}]}}] + self.bash("make c")
        self.assertEqual(self.gaps(handoff(self.sha, ["make c"]), again), [])
        self.assertEqual(self.gaps(handoff(self.sha), again), ["check-unlisted"])

    def test_who_is_checked(self):
        bad = "All done."
        for name in ("f8-route:f8-implementer-high", "f8-route:f8-implementer-xhigh"):
            self.assertEqual(self.gaps(bad, unknown="bcd", agent_type=name), ["no-handoff"], name)
        self.assertEqual(self.gaps(bad, unknown="bcd", agent_type=None, meta={"agentType": "f8-implementer"}), ["no-handoff"])
        for kw in ({"agent_type": "f8-reviewer"}, {"agent_type": "wu-implementer"}, {"meta": {"inWorkflowRun": True}}):
            self.assertEqual(self.run_hook(bad, args=["--enforce"], **kw), (0, "", None), kw)

    def test_enforce_sends_back_once(self):
        code, err, row = self.run_hook(handoff("0" * 40, [T1]), args=["--enforce"])
        self.assertEqual((code, row["gaps"]), (2, ["commit-missing", "check-unlisted"]))
        for gap in row["gaps"]:
            self.assertIn(f"- {gap}: ", err)
        code, err, row = self.run_hook(handoff("0" * 40, [T1]), args=["--enforce"], stop_hook_active=True)
        self.assertEqual((code, err, row["gaps"]), (0, "", ["commit-missing", "check-unlisted"]))
        self.assertEqual(self.run_hook(handoff(self.sha), args=["--enforce"])[:2], (0, ""))

    def test_every_gap_has_its_sentence(self):
        self.assertEqual(sorted(HC.WHY), sorted(["no-handoff", "commit-missing", "worktree-dirty", "check-unlisted",
                                                 "check-not-run", "check-stale", "check-failed"]))

    def test_an_exception_never_holds_the_agent(self):
        for text in ("not json", "[]", "{}"):
            r = subprocess.run([sys.executable, "-I", HOOK, "--enforce"], input=text, capture_output=True, text=True, timeout=30)
            self.assertEqual((r.returncode, r.stdout), (0, ""), text)
        code, err, _ = self.run_hook("All done.", args=["--enforce"], env={"F8_SHIP_LEDGER": HOOK + "/x/ledger.jsonl"})
        self.assertEqual(code, 0)
        self.assertEqual(len(err.strip().split("\n")), 1)

    def test_the_label_lines_are_those_of_f8_route(self):
        self.assertEqual((HC.LABEL_RE.pattern, HC.LABEL_RE.flags), (lambda r: (r.pattern, r.flags))(load("f8_route", ROUTE).LABEL_RE))

    def test_the_definition_names_the_section_as_it_is_read(self):
        with open(os.path.join(HERE, "..", "claude-agents", "f8-implementer.md"), encoding="utf-8") as fh:
            text = fh.read()
        for line in ("F8-HANDOFF", "understood: <", "commit: <", "check: `<", "not-run: `<", "not-run: none"):
            self.assertIn(line, text)


if __name__ == "__main__":
    unittest.main()
