#!/usr/bin/env python3
import copy
import importlib.util
import json
import os
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("d", os.path.join(os.path.dirname(__file__), "f8_dispatch.py"))
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
MB = 1024


class Dispatch(unittest.TestCase):
    def test_memory_tiers(self):
        got = [tuple(D.caps(mb * MB, br).values()) for mb, br in
               [(1499, False), (1500, False), (2999, False), (3000, False), (4099, False), (4100, False),
                (4499, False), (4500, False), (6000, True)]]
        self.assertEqual(got, [(0, 0, 0), (4, 1, 0), (4, 1, 0), (8, 3, 0), (8, 3, 0), (8, 3, 2),
                               (8, 3, 2), (12, 5, 2), (8, 3, 2)])

    def test_ladder_and_escalation(self):
        a = D.advise("implement", 0, 5000 * MB)
        self.assertEqual((a["model"], a["effort"], a["agent_type"], a["note"]), ("sonnet", "medium", "f8-implementer", None))
        self.assertEqual([(D.advise("implement", n, 5000 * MB)["model"], D.advise("implement", n, 5000 * MB)["effort"])
                          for n in (1, 2, 3)], [("sonnet", "high"), ("opus", "medium"), ("opus", "high")])
        a4 = D.advise("implement", 4, 5000 * MB)                     # level 6 (opus/xhigh) is reached after level 5 failed
        self.assertEqual((a4["level"], a4["model"], a4["effort"]), (6, "opus", "xhigh"))
        self.assertNotIn("take the work back", a4["note"])
        self.assertIn("take the work back", D.advise("implement", 5, 5000 * MB)["note"])
        self.assertEqual(D.advise("find", 0, 5000 * MB)["model"], "haiku")
        r = D.advise("review", 0, 5000 * MB)
        self.assertEqual((r["model"], r["effort"], r["agent_type"]), ("opus", "high", "f8-reviewer"))

    def test_low_memory_blocks(self):                       # the case that must be red
        self.assertEqual(D.main(["--kind", "review", "--mem-kb", str(1400 * MB)]), 1)
        self.assertEqual(D.main(["--kind", "review", "--mem-kb", str(2000 * MB)]), 0)
        self.assertFalse(D.advise("implement", 0, 1400 * MB)["may_dispatch"])

    def test_reads_meminfo(self):
        self.assertGreater(D.mem_available_kb(), 0)
        with self.assertRaises(SystemExit):
            D.main(["--kind", "nope"])

    def test_temperature_only_lowers(self):
        cool, warm, hot = (D.caps(5000 * MB, cpu_c=c) for c in (84.9, 85.0, 95.0))
        self.assertEqual((tuple(cool.values()), tuple(warm.values()), tuple(hot.values())), ((12, 5, 2), (6, 2, 1), (0, 0, 0)))
        self.assertEqual(tuple(D.caps(2000 * MB, cpu_c=90).values()), (2, 1, 0))     # a cap of 1 stays 1, a cap of 0 stays 0
        self.assertEqual(D.advise("review", 0, 5000 * MB, cpu_c=90)["limited_by"], ["thermal_soft"])
        self.assertEqual(D.main(["--kind", "review", "--mem-kb", str(5000 * MB), "--cpu-c", "96"]), 1)   # must be red
        self.assertEqual(D.caps(5000 * MB, cpu_c=None), cool)                        # unreadable temperature: no gate
        caps, limits = D.caps_explained(5000 * MB, cpu_c=None)                       # but it is named, or the stop fails unseen
        self.assertEqual((caps, limits), (cool, D.caps_explained(5000 * MB, cpu_c=84.9)[1] + ["thermal_unknown"]))

    def test_per_agent_mb_only_lowers(self):
        p = copy.deepcopy(D.P)
        p["per_agent_mb"]["external"] = 2600
        self.assertEqual(D.caps(4100 * MB, p=p)["external"], 1)          # (4100 - 1500) // 2600
        self.assertEqual(D.caps(9000 * MB, p=p)["external"], 2)          # never above the tier
        self.assertEqual(D.caps_explained(4100 * MB, p=p)[1], ["per_agent_mb:external", "thermal_unknown"])   # no cpu_c given

    def test_expected_and_params_file(self):
        self.assertEqual(D.advise("review", 0, 5000 * MB)["expected"], D.P["expected"]["f8-reviewer|opus|high"])
        self.assertIsNone(D.advise("find", 0, 5000 * MB)["expected"])    # not measured: null, not a guess
        bad = copy.deepcopy(D.P)
        bad["mem_tiers"].reverse()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(bad, f)
        self.addCleanup(os.unlink, f.name)
        self.assertEqual(D.main(["--kind", "review", "--params", f.name]), 2)       # must be red
        self.assertEqual(D.main(["--kind", "review", "--params", f.name + ".missing"]), 2)

    def test_reads_temperature(self):
        with tempfile.TemporaryDirectory() as d:
            for i, (ty, t) in enumerate([("cpu-0-0-0", "61000"), ("cpu-hw-trip-0", "95000"), ("gpuss-0", "70000"), ("cpullc-0", "63500")]):
                os.mkdir(os.path.join(d, f"thermal_zone{i}"))
                for name, val in (("type", ty), ("temp", t)):
                    with open(os.path.join(d, f"thermal_zone{i}", name), "w") as f:
                        f.write(val + "\n")
            self.assertEqual(D.cpu_max_c(d), 63.5)
            self.assertIsNone(D.cpu_max_c(os.path.join(d, "none")))


if __name__ == "__main__":
    unittest.main()
