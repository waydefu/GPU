#!/usr/bin/env python3
"""Offline tests for f8-review-record.py (SubagentStop) with synthetic transcripts; includes red controls."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f8-review-record.py")
A, B = "a" * 40, "b" * 40


class Record(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = os.path.join(self.tmp.name, "ledger.jsonl")
        self.tp = os.path.join(self.tmp.name, "agent-x.jsonl")
        for sha in (A, B):
            self.append({"head_sha": sha, "url": f"u/{sha[0]}", "pr": 1, "status": "pending", "remote_url": "r"})

    def append(self, rec):
        with open(self.ledger, "a") as fh:
            fh.write(json.dumps(rec) + "\n")

    def transcript(self, prompt, report, handback=True):
        rows = [{"type": "user", "message": {"role": "user", "content": prompt}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "working"}]}}]
        if handback:
            rows.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "SubagentHandback", "input": {"message": report}}]}})
        else:
            rows.append({"type": "assistant", "message": {"content": [{"type": "text", "text": report}]}})
        with open(self.tp, "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows) + "\n")

    def hook(self, **payload):
        d = dict({"hook_event_name": "SubagentStop", "agent_id": "x", "agent_type": "f8-reviewer",
                  "agent_transcript_path": self.tp, "stop_hook_active": False, "last_assistant_message": "done"},
                 **payload)
        p = subprocess.run([sys.executable, HOOK], input=json.dumps(d), capture_output=True, text=True,
                           env=dict(os.environ, F8_SHIP_LEDGER=self.ledger))
        return p.returncode, p.stderr

    def statuses(self):
        state = {}
        with open(self.ledger) as fh:
            for line in fh:
                rec = json.loads(line)
                state.setdefault(rec["head_sha"], {}).update(rec)
        return {k: v["status"] for k, v in state.items()}

    def test_approve_and_block_recorded(self):
        self.transcript(f"Review u/a at {A}", f"## Result\nfine\n\nF8-REVIEW: APPROVE {A}")
        self.assertEqual(self.hook(), (0, ""))
        self.transcript(f"Review u/b at {B}", f"bad\n**F8-REVIEW: BLOCK {B}**\n")
        self.assertEqual(self.hook(), (0, ""))
        self.assertEqual(self.statuses(), {A: "approve", B: "block"})

    def test_plain_text_report(self):
        self.transcript(f"Review {A}", f"ok\nF8-REVIEW: APPROVE {A}", handback=False)
        self.assertEqual(self.hook()[0], 0)
        self.assertEqual(self.statuses()[A], "approve")

    def test_resumed_reviewer_asked_in_a_later_message(self):
        """A reviewer resumed with SendMessage for a new sha: the sha is in a later user message, not the first."""
        rows = [{"type": "user", "message": {"role": "user", "content": "Review commit 1234567 (no merge yet)"}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "content": f"log {B}"}]}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "first report"}]}},
                {"type": "user", "message": {"role": "user", "content": f"Final review: u/a at {A}"}},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "SubagentHandback",
                 "input": {"message": f"ok\nF8-REVIEW: APPROVE {A}\nF8-REVIEW: APPROVE {B}"}}]}}]
        with open(self.tp, "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows) + "\n")
        self.assertEqual(self.hook(), (0, ""))
        self.assertEqual(self.statuses(), {A: "approve", B: "pending"})  # B only appeared in a tool result

    def test_only_f8_reviewer_counts(self):
        """Red control: the same report from another agent type records nothing."""
        self.transcript(f"Review {A}", f"F8-REVIEW: APPROVE {A}")
        for t in ("general-purpose", "f8-implementer", ""):
            self.assertEqual(self.hook(agent_type=t)[0], 0)
        self.assertEqual(self.statuses()[A], "pending")

    def test_type_from_meta_file(self):
        self.transcript(f"Review {A}", f"F8-REVIEW: APPROVE {A}")
        with open(self.tp.replace(".jsonl", ".meta.json"), "w") as fh:
            json.dump({"agentType": "f8-reviewer"}, fh)
        self.assertEqual(self.hook(agent_type=None)[0], 0)
        self.assertEqual(self.statuses()[A], "approve")

    def test_verdict_only_for_the_sha_it_was_asked(self):
        self.transcript(f"Review {A}", f"F8-REVIEW: APPROVE {A}\nF8-REVIEW: APPROVE {B}")
        self.assertEqual(self.hook()[0], 0)
        self.assertEqual(self.statuses(), {A: "approve", B: "pending"})

    def test_missing_line_sends_reviewer_back_once(self):
        self.transcript(f"Review u/a at {A}", "looks fine")
        code, err = self.hook()
        self.assertEqual(code, 2)
        self.assertIn(f"F8-REVIEW: APPROVE <sha>", err)
        self.assertIn(A, err)
        self.assertEqual(self.hook(stop_hook_active=True), (0, ""))  # no loop
        self.assertEqual(self.statuses()[A], "pending")

    def test_not_a_merge_review(self):
        self.transcript("Review the diff of branch feat", "F8-REVIEW: APPROVE " + "c" * 40)
        self.assertEqual(self.hook(), (0, ""))
        self.append({"head_sha": A, "status": "approve"})
        self.transcript(f"Review {A}", "no line")  # already decided: not pending any more
        self.assertEqual(self.hook(), (0, ""))

    def test_prose_mention_is_not_a_verdict(self):
        self.transcript(f"Review {A}", f"Do not write `F8-REVIEW: APPROVE {A}` unless sure. It is broken.\n"
                        f"Once fixed it would be F8-REVIEW: APPROVE {A}")
        self.assertEqual(self.hook()[0], 2)
        self.assertEqual(self.statuses()[A], "pending")

    def test_last_line_wins(self):
        self.transcript(f"Review {A}", f"F8-REVIEW: APPROVE {A}\non second thought\nF8-REVIEW: BLOCK {A}")
        self.hook()
        self.assertEqual(self.statuses()[A], "block")

    def test_garbage_never_breaks_the_session(self):
        for raw in ("", "[1]", "{oops"):
            p = subprocess.run([sys.executable, HOOK], input=raw, capture_output=True, text=True,
                               env=dict(os.environ, F8_SHIP_LEDGER=self.ledger))
            self.assertEqual(p.returncode, 0)
        self.assertEqual(self.hook(agent_transcript_path="/nonexistent")[0], 0)
        with open(self.ledger, "a") as fh:
            fh.write("{oops\n")
        self.transcript(f"Review {A}", f"F8-REVIEW: APPROVE {A}")
        code, err = self.hook()
        self.assertEqual(code, 0)
        self.assertIn("f8-review-record:", err)


if __name__ == "__main__":
    unittest.main()
