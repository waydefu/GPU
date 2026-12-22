#!/usr/bin/env python3
"""Tests for f8_night_usage.py: transcripts as the desktop app writes them for a session that a schedule opened."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f8_night_usage.py")
DAY = "2026-12-23"


def call(mid, read, out=10):
    return {"type": "assistant", "message": {"id": mid, "model": "claude-x", "usage": {
        "input_tokens": 1, "cache_creation_input_tokens": 9, "cache_read_input_tokens": read, "output_tokens": out}}}


class Usage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.relay = os.path.join(self.home, "night", "relay.jsonl")
        self.write(self.relay)

    def write(self, path, *rows):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)

    def shift(self, session, job, *rows, day=DAY, origin="scheduled"):
        self.write(self.relay, {"ts": f"{day}T01:00:00+08:00", "session": session, "job": job})
        if rows:
            self.write(self.log(f"{session}.jsonl"), {"type": "user", "turnOrigin": origin, "uuid": session}, *rows)

    def log(self, name):
        return os.path.join(self.home, ".claude", "projects", "-p", name)

    def usage(self, *args):
        env = {**os.environ, "HOME": self.home, "F8_NIGHT_DIR": os.path.dirname(self.relay)}
        p = subprocess.run([sys.executable, "-B", TOOL, *(args or [DAY])], env=env, text=True, capture_output=True)
        return p.returncode, p.stdout + p.stderr

    def test_a_scheduled_session_is_measured(self):
        self.shift("s1", "20261223-a", call("m1", 90), call("m1", 90), call("m2", 290))  # m1 streamed in two lines
        self.write(self.log("s1/subagents/agent-1.jsonl"), call("m3", 990))
        self.write(self.log("s1/subagents/workflows/w/agent-2.jsonl"), call("m4", 990))
        rc, out = self.usage()
        self.assertEqual(rc, 0, out)
        self.assertIn("s1 20261223-a：主對話呼叫 2，平均上下文 200，總 token 2440\n", out)
        self.assertIn("整晚：主對話平均上下文 200，總 token 2440\n", out)

    def test_who_opened_the_session_does_not_matter(self):
        self.shift("s1", "a", call("m1", 90))
        self.shift("s2", "a", call("m2", 90), origin="human")
        self.assertIn("合計 a：總 token 220\n", self.usage()[1])

    def test_an_idle_shift_counts_in_the_total_only(self):
        self.shift("s1", "a", call("m1", 90))
        self.shift("s2", None, call("m2", 990))
        rc, out = self.usage()
        self.assertEqual(rc, 0, out)
        self.assertIn("s2 空跑：主對話呼叫 1", out)
        self.assertIn("整晚：主對話平均上下文 100，總 token 1120\n", out)

    def test_not_measured_is_not_zero(self):
        self.shift("s1", "a", call("m1", 90))
        self.shift("s2", "a")                    # no transcript
        self.shift("s3", "a", {"type": "system"})  # no model call in it
        rc, out = self.usage()
        self.assertEqual(rc, 1, out)
        self.assertIn("s2 a：量不到", out)
        self.assertIn("s3 a：量不到", out)
        self.assertIn("總 token 110（少算了 2 個量不到的對話）", out)

    def test_nothing_measured_at_all(self):
        self.shift("s1", "a")
        rc, out = self.usage()
        self.assertEqual(rc, 1, out)
        self.assertIn("整晚：主對話平均上下文 量不到，總 token 量不到", out)

    def test_a_line_that_names_no_session_makes_the_sum_too_low(self):
        for line in ('{"ts": "等'.encode()[:-1], b"[]", b'{"ts": "2026-12-23T01:00:00+08:00", "sess',
                     b'{"ts": "2026-12-23T01:00:00+08:00", "session": "", "job": null}'):
            with self.subTest(line=line):
                with open(self.relay, "wb") as f:
                    f.write(line + b"\n")
                self.shift("s1", "a", call("m1", 90))
                rc, out = self.usage()
                self.assertEqual(rc, 1, out)
                self.assertIn("relay.jsonl 有 1 行看不出是哪個對話", out)

    def test_a_cut_line_of_another_day_does_not_matter(self):
        with open(self.relay, "wb") as f:
            f.write(b'{"ts": "2026-12-22T01:00:00+08:00", "sess\n')
        self.shift("s1", "a", call("m1", 90))
        rc, out = self.usage()
        self.assertEqual((rc, out.splitlines()[0]), (0, "2026-12-23：1 個對話"), out)

    def test_the_stop_at_the_end_does_not_make_a_shift_idle(self):
        self.shift("s1", "a", call("m1", 90))
        self.shift("s1", None)
        rc, out = self.usage()
        self.assertEqual(rc, 0, out)
        self.assertIn("合計 a：總 token 110\n", out)
        self.assertNotIn("空跑", out)

    def test_a_call_in_both_logs_counts_once(self):
        self.shift("s1", "a", call("m1", 90))
        self.write(self.log("s1/subagents/agent-1.jsonl"), call("m1", 90), call("m2", 90))
        self.assertIn("合計 a：總 token 220\n", self.usage()[1])

    def test_a_session_a_person_opened_is_counted_whole(self):
        self.shift("s1", "a", {**call("m1", 90), "timestamp": "2026-12-23T00:00:05.000Z"}, origin=None)
        self.write(self.log("s2.jsonl"), *({"type": "user", "turnOrigin": "human", "timestamp": f"2026-12-23T00:{m}:00.000Z"}
                                           for m in ("00", "10")),
                   {**call("m2", 90), "timestamp": "2026-12-23T00:10:05.000Z"})
        self.shift("s2", "a")
        rc, out = self.usage()
        self.assertEqual(rc, 0, out)
        self.assertIn("合計 a：總 token 220\n", out)

    def test_what_a_person_asks_in_the_morning_is_left_out(self):
        at = lambda rec, ts: {**rec, "timestamp": f"2026-12-23T{ts}Z"}
        turn = lambda origin, ts: at({"type": "user", "turnOrigin": origin}, ts)
        self.write(self.relay, {"ts": f"{DAY}T01:00:00+08:00", "session": "s1", "job": "a"})
        self.write(self.log("s1.jsonl"), turn("scheduled", "00:00:00.000"), at(call("m1", 90), "00:00:05.000"),
                   turn("human", "00:30:00.000"), at(call("m2", 9990), "00:30:05.000"))
        self.write(self.log("s1/subagents/agent-1.jsonl"), at(call("m3", 90), "00:00:06.000"),
                   at(call("m4", 9990), "00:31:00.000"))
        rc, out = self.usage()
        self.assertEqual(rc, 0, out)
        self.assertIn("主對話呼叫 1，平均上下文 100，總 token 220（12-23 08:30 起有人在裡面說話，之後的不算）\n", out)

    def test_a_person_who_speaks_while_the_shift_still_works(self):
        at = lambda rec, ts: {**rec, "timestamp": f"2026-12-22T{ts}:00.000Z"}
        self.write(self.log("s1.jsonl"), at({"type": "user", "turnOrigin": "scheduled"}, "17:00"), at(call("m1", 90), "17:01"),
                   at({"type": "user", "turnOrigin": "human"}, "17:20"), at(call("m2", 90), "17:21"))
        self.write(self.relay, {"ts": f"{DAY}T01:19:00+08:00", "session": "s1", "job": "a"})
        self.assertEqual(self.usage()[0], 0)
        self.write(self.relay, {"ts": f"{DAY}T01:30:00+08:00", "session": "s1", "job": "a"})
        rc, out = self.usage()
        self.assertEqual(rc, 1, out)
        self.assertIn("總 token 110（12-23 01:20 起有人在裡面說話，之後的不算；那時這一棒還在做事，數字可能少算）", out)

    def test_the_end_of_a_shift_says_whether_it_still_worked(self):
        at = lambda rec, ts: {**rec, "timestamp": f"2026-12-22T{ts}:00.000Z"}
        for end, later, rc in (("01:30", None, 1), ("01:10", "09:00", 0)):  # asked again in the morning: it had ended
            with self.subTest(end=end):
                self.doCleanups(), self.setUp()
                self.write(self.log("s1.jsonl"), at({"type": "user", "turnOrigin": "scheduled"}, "17:00"),
                           at(call("m1", 90), "17:01"), at({"type": "user", "turnOrigin": "human"}, "17:20"))
                self.write(self.relay, {"ts": f"{DAY}T01:00:00+08:00", "session": "s1", "job": "a", "verdict": "GO"},
                           {"ts": f"{DAY}T{end}:00+08:00", "session": "s1", "job": "a", "verdict": "END"},
                           *([{"ts": f"{DAY}T{later}:00+08:00", "session": "s1", "job": None, "verdict": "STOP"}] if later else []))
                got, out = self.usage()
                self.assertEqual((got, "可能少算" in out), (rc, bool(rc)), out)

    def test_turns_of_the_app_itself_are_no_person(self):
        at = lambda rec, m: {**rec, "timestamp": f"2026-12-22T17:0{m}:00.000Z"}
        self.write(self.log("s1.jsonl"), *(at({"type": "user", "turnOrigin": origin}, m) for m, origin in
                                           enumerate(("scheduled", "auto_continuation", "task_notification"))), at(call("m1", 90), 5))
        self.shift("s1", "a")
        rc, out = self.usage()
        self.assertEqual((rc, "有人在裡面說話" in out, "總 token 110" in out), (0, False, True), out)

    def test_a_call_without_a_time_is_counted(self):
        self.write(self.log("s1.jsonl"), *({"type": "user", "turnOrigin": o, "timestamp": f"2026-12-22T17:{m}:00.000Z"}
                                           for o, m in (("scheduled", "00"), ("human", "30"))), call("m1", 90))
        self.shift("s1", "a")
        self.assertIn("總 token 110", self.usage()[1])

    def test_only_the_day_asked_for(self):
        self.shift("s1", "a", call("m1", 90), day="2026-12-22")
        self.assertEqual(self.usage(), (1, f"{DAY} 沒有過夜接力的紀錄\n"))

    def test_usage_errors(self):
        for args in (["tomorrow"], [DAY, DAY]):
            self.assertEqual(self.usage(*args)[0], 2)
        os.remove(self.relay)
        self.assertEqual(self.usage()[0], 1)


if __name__ == "__main__":
    unittest.main()
