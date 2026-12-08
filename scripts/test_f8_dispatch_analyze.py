#!/usr/bin/env python3
import importlib.util
import json
import os
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("a", os.path.join(os.path.dirname(__file__), "f8_dispatch_analyze.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
T = {"soft_c": 85, "hard_c": 95, "soft_factor": 0.5}


def line(ts, kind, content, mid=None, out=0, model="claude-sonnet-5-5", effort="medium"):
    msg = {"content": content}
    if kind == "assistant":
        msg.update(id=mid, model=model, usage={"output_tokens": out})
    return json.dumps({"timestamp": ts, "type": kind, "effort": effort, "message": msg}) + "\n"


class Analyze(unittest.TestCase):
    def test_read_agent(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "agent-x.jsonl")
            with open(log, "w") as f:
                f.write("not json\n")
                f.write(line("2026-12-06T00:00:00Z", "user", "go"))
                # one API call logged as two blocks: its output tokens count once
                f.write(line("2026-12-06T00:00:10Z", "assistant", [{"type": "text", "text": "a"}], "m1", 40))
                f.write(line("2026-12-06T00:00:11Z", "assistant", [{"type": "tool_use", "name": "Bash"}], "m1", 50))
                f.write(line("2026-12-06T00:00:20Z", "user", [{"type": "tool_result", "is_error": True}]))
                f.write(line("2026-12-06T00:01:40Z", "assistant", [{"type": "tool_use", "name": "SubagentHandback"}], "m2", 7))
            with open(os.path.join(d, "agent-x.meta.json"), "w") as f:
                json.dump({"agentType": "f8-scout"}, f)
            a = A.read_agent(log)
            self.assertEqual((a["type"], a["model"], a["effort"], a["calls"], a["out_tokens"], a["tools"], a["tool_errors"],
                              a["handed_back"], a["wall_s"]), ("f8-scout", "sonnet", "medium", 2, 57, 2, 1, True, 100.0))
            empty = os.path.join(d, "agent-y.jsonl")
            with open(empty, "w") as f:
                f.write(line("2026-12-06T00:00:00Z", "user", "go"))
            self.assertIsNone(A.read_agent(empty))          # no model call: not a dispatch

    def test_fit_and_null(self):
        f = A.fit([(0, 4000), (1, 3700), (2, 3400), (3, 3100)])
        self.assertEqual((round(f["slope"]), round(f["intercept"]), round(f["r2"], 3)), (-300, 4000, 1.0))
        self.assertIsNone(A.fit([(2, 1), (2, 5)]))          # x does not vary: null, never 0
        self.assertIsNone(A.fit([(1, 1)]))

    def test_device_and_concurrency(self):
        agents = [{"t0": 100, "t1": 200}, {"t0": 150, "t1": 300}]
        samples = [{"ts": t, "mem_available_kb": m * 1024, "cpu_max_mc": c and c * 1000} for t, m, c in
                   [(50, 4000, 50), (120, 3700, 60), (160, 3400, 86), (250, 3700, 96), (400, 4000, None)]]
        d = A.device(agents, samples, T, min_per_level=1)
        self.assertEqual({k: v["samples"] for k, v in d["by_running_subagents"].items()}, {"0": 2, "1": 2, "2": 1})
        self.assertEqual(d["mem_mb_per_running_subagent"], {"mb": 300, "r2": 1.0, "n": 5})
        self.assertEqual((d["mem_mb_min"], d["cpu_c_max"], d["frac_at_or_above_soft"], d["frac_at_or_above_hard"]),
                         (3400, 96.0, 0.5, 0.25))
        self.assertIsNone(A.device(agents, samples, T)["mem_mb_per_running_subagent"])   # too few samples per level
        none = A.device([], [], T)
        self.assertEqual((none["mem_mb_min"], none["cpu_c_max"], none["frac_at_or_above_soft"]), (None, None, None))
        c = A.concurrency(agents)
        self.assertEqual((c["peak"], c["time_share_by_level"]), (2, {"1": 0.75, "2": 0.25}))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(A.main(["--root", d, "--resources", os.path.join(d, "none"), "--json"]), 0)
            self.assertEqual(A.main(["--root", d, "--params", os.path.join(d, "none")]), 2)   # must be red
            self.assertEqual(A.main(["--root", d, "--since", "yesterday"]), 2)


if __name__ == "__main__":
    unittest.main()
