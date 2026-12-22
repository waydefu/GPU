#!/usr/bin/env python3
"""Offline tests for f8_scoreboard.py on synthetic transcripts."""
import importlib.util
import json
import os
import tempfile
import types
import unittest

spec = importlib.util.spec_from_file_location("sb", os.path.join(os.path.dirname(__file__), "f8_scoreboard.py"))
S = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)


def session(root, name, day, mids, tool_error=False):
    rows = [{"type": "user", "turnOrigin": "human", "uuid": f"{name}-u", "timestamp": f"{day}T10:00:00Z",
             "cwd": "/w", "message": {"content": "do the thing please"}}]
    for mid in mids:
        rows.append({"type": "assistant", "timestamp": f"{day}T10:00:01Z", "effort": "high",
                     "message": {"id": mid, "model": "m", "stop_reason": "end_turn",
                                 "content": [{"type": "tool_use", "id": "t" + mid, "name": "Bash", "input": {}}],
                                 "usage": {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 1}}})
    if tool_error:
        rows.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "t" + mids[0], "is_error": True}]}})
    os.makedirs(os.path.join(root, "p"), exist_ok=True)
    with open(os.path.join(root, "p", name + ".jsonl"), "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)


def args(root, **kw):
    d = dict(root=root, since=None, until="2026-12-06", weeks=2, resources=os.path.join(root, "none.jsonl"), outcomes=None)
    d.update(kw)
    return types.SimpleNamespace(**d)


class Scoreboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        session(self.root, "a", "2026-11-25", ["m1"])                    # week of 2026-11-23
        session(self.root, "b", "2026-12-02", ["m2", "m3"], tool_error=True)   # week of 2026-11-30
        session(self.root, "c", "2026-12-03", ["m3"])                    # same message.id as b: counted once

    def tearDown(self):
        self.tmp.cleanup()

    def test_weeks_and_dedupe(self):
        d = S.build(args(self.root))
        self.assertEqual(list(d), ["2026-11-23", "2026-11-30"])
        self.assertEqual(d["2026-11-23"]["calls_main"], 1)
        self.assertEqual(d["2026-11-30"]["calls_main"], 2)
        self.assertEqual(d["2026-11-30"]["avg_ctx_main"], 100.0)
        self.assertEqual(d["2026-11-30"]["cache_read_frac_main"], 0.9)
        self.assertEqual(d["2026-11-30"]["tool_err_rate"], 0.3333)  # 1 error / 3 tool_use blocks (ledger counts tool_use even in a deduped message)

    def test_red_control_without_dedupe_counts_more(self):
        self.assertGreater(S.build(args(self.root), dedupe=False)["2026-11-30"]["calls_main"], 2)

    def test_missing_resources_and_outcomes_are_null(self):
        m = S.build(args(self.root))["2026-11-30"]
        for k in ("mem_avail_min_kb", "cpu_max_mc", "battery_min", "res_samples", "pr_merged", "pr_reverted"):
            self.assertIsNone(m[k], k)
        self.assertEqual(m["calls_sub"], 0)  # a real count of zero
        self.assertIsNone(m["avg_ctx_sub"])  # but the average over zero calls is unmeasurable

    def test_resources_and_outcomes(self):
        res, out = os.path.join(self.root, "r.jsonl"), os.path.join(self.root, "o.jsonl")
        with open(res, "w") as f:   # 1480000000 is 2016: outside both columns
            f.write('{"ts":1796200000,"mem_available_kb":5000,"cpu_max_mc":41000,"battery":80}\n'
                    '{"ts":1796200100,"mem_available_kb":3000,"cpu_max_mc":45000,"battery":null}\n'
                    '{"ts":1480000000,"mem_available_kb":1}\n')
        with open(out, "w") as f:
            f.write('{"first_seen":"2026-12-02T00:00:00Z","merged":true,"ci_never_failed":true,"reverted":false}\n'
                    '{"first_seen":"2026-12-03T00:00:00Z","merged":true,"ci_never_failed":false,"reverted":true}\n')
        m = S.build(args(self.root, resources=res, outcomes=out))["2026-11-30"]
        self.assertEqual((m["mem_avail_min_kb"], m["cpu_max_mc"], m["battery_min"], m["res_samples"]), (3000, 45000, 80, 2))
        self.assertEqual((m["pr_merged"], m["pr_ci_clean_frac"], m["pr_reverted"]), (2, 0.5, 1))

    def test_json_output_parses(self):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            S.main(["--root", self.root, "--weeks", "2", "--until", "2026-12-06", "--json",
                    "--resources", os.path.join(self.root, "none.jsonl")])
        self.assertIn("2026-11-30", json.loads(buf.getvalue()))

    def test_table_has_one_column_per_interval(self):
        lines = S.table(S.build(args(self.root))).splitlines()
        self.assertTrue(lines[0].startswith("metric") and lines[0].endswith("2026-11-30"))
        self.assertIn("2026-11-23", lines[0])

    def test_dispatch_ladder(self):
        v = S.ladder_verdict
        self.assertEqual([v("f8-reviewer", "opus", "high"), v("f8-reviewer", "opus", "medium"),   # 2nd must be red
                          v("f8-implementer", "sonnet", "medium"), v("f8-implementer", "opus", "high"),
                          v("f8-analyst", "haiku", "high"), v("f8-analyst", "opus", "high"), v("f8-analyst", "opus", "medium"),
                          v("f8-scout", "opus", "medium"), v("f8-scout", "haiku", "xhigh"),
                          v("general-purpose", "sonnet", "medium"), v("f8-scout", "haiku", None), v("Explore", "haiku", "medium")],
                         ["ok", "under", "ok", "escalated", "ok", "ok", "under", "over", "over", "full_tools", "unknown", "unknown"])
        sub = os.path.join(self.root, "p", "b", "subagents")
        os.makedirs(sub)
        for i, (kind, model, effort) in enumerate([("f8-reviewer", "claude-opus-5-5", "medium"),
                                                   ("f8-implementer", "claude-sonnet-5-5", "medium"), (None, "claude-haiku-5-5", None)]):
            with open(os.path.join(sub, f"agent-{i}.jsonl"), "w") as f:
                f.write(json.dumps({"type": "user", "timestamp": "2026-12-02T10:00:00Z"}) + "\n")
                f.write(json.dumps({"type": "assistant", "effort": effort, "message": {"model": model}}) + "\n")
            if kind:
                with open(os.path.join(sub, f"agent-{i}.meta.json"), "w") as f:
                    json.dump({"agentType": kind}, f)
        d = S.build(args(self.root))
        self.assertEqual(d["2026-11-30"]["ultra_dispatches"], 0)
        with open(os.path.join(self.root, "p", "b.jsonl"), "a") as f:      # ultracode on at 11:00, off at 12:00
            for t, kind in (("11:00", "ultra_effort_enter"), ("12:00", "ultra_effort_exit")):
                f.write(json.dumps({"type": "attachment", "timestamp": f"2026-12-02T{t}:00Z", "attachment": {"type": kind}}) + "\n")
        for name, t in (("in", "11:30"), ("after", "12:30")):
            with open(os.path.join(sub, f"agent-{name}.jsonl"), "w") as f:
                f.write(json.dumps({"type": "assistant", "timestamp": f"2026-12-02T{t}:00Z", "effort": "xhigh",
                                    "message": {"model": "claude-opus-5-5"}}) + "\n")
        u = S.build(args(self.root))["2026-11-30"]
        self.assertEqual((u["ultra_dispatches"], u["ultra_top8"], u["dispatches"], u["ladder"]["over"]),
                         (1, {"None|opus|xhigh": 1}, 4, 1))
        self.assertIsNone(d["2026-11-23"]["dispatches"])
        self.assertIsNone(d["2026-11-23"]["ladder_fit_frac"])
        m = d["2026-11-30"]
        self.assertEqual((m["dispatches"], m["ladder"], m["ladder_fit_frac"]), (3, {"under": 1, "ok": 1, "unknown": 1}, 0.5))
        self.assertEqual(m["dispatch_top8"]["f8-reviewer|opus|medium"], 1)


if __name__ == "__main__":
    unittest.main()
