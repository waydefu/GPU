#!/usr/bin/env python3
import importlib.util
import os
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
        self.assertIn("fable", D.advise("implement", 4, 5000 * MB)["note"])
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


if __name__ == "__main__":
    unittest.main()
