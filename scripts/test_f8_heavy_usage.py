#!/usr/bin/env python3
"""Tests for f8_heavy_usage.py."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f8_heavy_usage as u  # noqa: E402


def line(end, secs, need, m0, low, busy, cmd, rc=0):
    return "\t".join(str(x) for x in (end, rc, secs, need, m0, low, m0 - low, busy, cmd)) + "\n"


class Kinds(unittest.TestCase):
    def test_kind_of(self):
        cases = {
            "ffmpeg -hide_banner -nostdin -y -i in.mp4 out.mp4": "ffmpeg and video build scripts",
            "bash build_final_2k_card.sh": "ffmpeg and video build scripts",
            "timeout 400 node play.mjs land": "node scripts",
            "pnpm exec playwright test a.spec.ts": "browser named in the command",
            "node_modules/.bin/vitest run a.test.ts": "vitest",
            "claude plugin test core-src/claude-mods/f8-route": "claude plugin test",
            "nice -n 10 /root/.cargo/bin/cargo build --release -j 4": "cargo",
            "node_modules/.bin/tsc -p tsconfig.json": "tsc and eslint",
            "python3 -I f8-redline-monotone.py 500": "redline guard tests",
            "python3 -m unittest tests/test_reel.py": "python unit tests",
            "python3 -B core-src/f8-tools/test_f8_ffmpeg.py": "python unit tests",
            "pnpm run lint": "pnpm and npm scripts",
            "node scripts/gen.mjs": "node scripts",
            "FOO=1 bash test.sh": "shell scripts (other)",
            "env A=b timeout 30 sh -c 'true'": "shell scripts (other)",
            "python3 tools/report.py": "python (other)",
            "true": "other",
        }
        for cmd, want in cases.items():
            self.assertEqual(u.kind_of(cmd), want, cmd)

    def test_a_script_named_like_a_tool_is_not_that_tool(self):
        # `vitest` only as a whole word; `cargo` inside another word is not cargo
        self.assertEqual(u.kind_of("bash run-supercargo.sh"), "shell scripts (other)")


class Numbers(unittest.TestCase):
    def test_pct_is_nearest_rank(self):
        v = list(range(1, 21))                      # 1..20
        self.assertEqual(u.pct(v, 0.5), 10)
        self.assertEqual(u.pct(v, 0.95), 19)
        self.assertEqual(u.pct(v, 1.0), 20)
        self.assertEqual(u.pct([7], 0.95), 7)
        self.assertEqual(u.pct([], 0.95), 0)

    def test_suggest_rounds_up_and_needs_enough_jobs(self):
        self.assertIsNone(u.suggest([500] * 19, 20))
        self.assertEqual(u.suggest([500] * 19 + [732], 20), 500)     # p95 of 20 is the 19th value
        self.assertEqual(u.suggest([501] * 20, 20), 600)
        self.assertEqual(u.suggest([10] * 20, 20), 300)              # never below 300

    def test_overlapped_counts_both_jobs_of_a_pair(self):
        rows = [{"end": 100, "secs": 50}, {"end": 120, "secs": 30}, {"end": 300, "secs": 10}, {"end": 310, "secs": 10}]
        self.assertEqual(u.overlapped(rows), 2)      # 50-100 and 90-120 overlap; 290-300 and 300-310 only touch

    def test_overlapped_sees_a_long_job_over_many_short_ones(self):
        # one hour-long job and twelve 10 s jobs inside it: every one of the thirteen ran while another ran
        rows = [{"end": 3600, "secs": 3600}] + [{"end": 100 * k + 10, "secs": 10} for k in range(1, 13)]
        self.assertEqual(u.overlapped(rows), 13)
        self.assertEqual(u.overlapped(rows + [{"end": 9000, "secs": 10}]), 13)


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "usage.tsv")

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = u.main(["--usage", self.path, *args])
        return rc, out.getvalue()

    def test_table(self):
        with open(self.path, "wb") as f:
            for i in range(20):                      # alone: drops 100, 200, ... 2000
                f.write(line(1000 + i * 100, 10, 1500, 5000, 5000 - (i + 1) * 100, 0, "node a.mjs").encode())
            f.write(line(5000, 10, 1500, 5000, 1000, 1, "node b.mjs").encode())   # not alone: drop 4000, left out
            f.write(line(6000, 5, 3000, 5000, 5200, 0, "bash x.sh").encode())      # rose: drop counts as 0
            f.write(b"6100\t0\t5\t1500\t5000\t4900\t100\t0\tffmpeg -i /root/\xe8\x8e\n")   # cut inside a character
            f.write(b"garbage line\n1\t2\t3\n")
        rc, out = self.run_main()
        self.assertEqual(rc, 0)
        rows = {x[:32].strip(): x[32:].split() for x in out.split("\n")[2:] if x.strip()}
        self.assertIn("23 jobs over", out.split("\n")[0])
        # node: 21 jobs, 20 alone, p50 1000, p90 1800, p95 1900, max 2000, six jobs over their need of 1500 (the five
        # alone ones that dropped 1600 to 2000, and the 4000 drop that is not alone but still counts), suggested 1900
        self.assertEqual(rows["node scripts"], ["21", "1500x21", "20", "1000", "1800", "1900", "2000", "6", "1900"])
        self.assertEqual(rows["shell scripts (other)"][:8], ["1", "3000x1", "1", "0", "0", "0", "0", "0"])
        self.assertIn("under 20 jobs alone", out)
        self.assertIn("ffmpeg and video build scripts", rows)

    def test_min_n(self):
        with open(self.path, "w") as f:
            for i in range(3):
                f.write(line(1000 + i * 100, 10, 1500, 5000, 4500, 0, "cargo build"))
        rc, out = self.run_main("--min-n", "3")
        self.assertEqual([x for x in out.split("\n") if x.startswith("cargo")][0].split()[-1], "500")

    def test_missing_file_is_exit_2_and_empty_is_0(self):
        rc, out = self.run_main()
        self.assertEqual(rc, 2)
        self.assertIn("cannot read", out)
        open(self.path, "w").close()
        self.assertEqual(self.run_main(), (0, "no usage lines\n"))


if __name__ == "__main__":
    unittest.main()
