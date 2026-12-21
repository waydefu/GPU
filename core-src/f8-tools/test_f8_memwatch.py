#!/usr/bin/env python3
"""Tests for f8-memwatch: a fake meminfo file and a fake /proc tree; nothing here reads the machine's own memory."""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local-bin", "f8-memwatch")
PAGE = os.sysconf("SC_PAGE_SIZE")


def meminfo(avail, free=100, swap=9000, afile=700, ifile=300, aanon=2000, ianon=1000):
    mb = 1024
    return (f"MemTotal:       15447664 kB\nMemFree: {free * mb} kB\nMemAvailable:   {avail * mb} kB\n"
            f"Active(anon): {aanon * mb} kB\nInactive(anon): {ianon * mb} kB\nActive(file): {afile * mb} kB\n"
            f"Inactive(file): {ifile * mb} kB\nSwapTotal: 16777212 kB\nSwapFree: {swap * mb} kB\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "state")
        self.mem = os.path.join(self.tmp.name, "meminfo")
        self.proc = os.path.join(self.tmp.name, "proc")
        os.mkdir(self.proc)
        with open(self.mem, "w") as f:
            f.write(meminfo(4000))
        self.env = dict(os.environ, F8_MEMWATCH_DIR=self.dir, F8_MEMWATCH_MEMINFO=self.mem,
                        F8_MEMWATCH_PROC=self.proc, F8_MEMWATCH_INTERVAL="0.02", F8_MEMWATCH_TOP_EVERY="0")
        self.addCleanup(self.tmp.cleanup)

    def tool(self, *args, **env):
        return subprocess.run([sys.executable, TOOL, *args], env=dict(self.env, **env), capture_output=True,
                              text=True, timeout=60)

    def fake_proc(self, pid, comm, rss_mb):
        d = os.path.join(self.proc, str(pid))
        os.mkdir(d)
        with open(os.path.join(d, "statm"), "w") as f:
            f.write(f"99999 {rss_mb * 1024 * 1024 // PAGE} 10 1 0 5 0\n")
        with open(os.path.join(d, "comm"), "w") as f:
            f.write(comm + "\n")

    def lines(self, name="samples.tsv"):
        with open(os.path.join(self.dir, name)) as f:
            return f.read().split("\n")[:-1]

    def write_log(self, text, name="samples.tsv"):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(text)


class Run(Base):
    def test_sample_line_has_meminfo_values_in_mb(self):
        r = self.tool("run", "--count", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.lines()
        self.assertRegex(got[0], r"^# start \d+ pid \d+ interval 0\.02$")
        self.assertRegex(got[-1], r"^# stop \d+$")
        self.assertEqual(len(got), 5)
        f = got[1].split("\t")
        self.assertEqual(len(f), 7)
        self.assertLess(abs(int(f[0]) - time.time()), 60)
        # MemAvailable, MemFree, SwapFree, file LRU = 700 + 300, anon LRU = 2000 + 1000
        self.assertEqual(f[1:6], ["4000", "100", "9000", "1000", "3000"])
        self.assertTrue(f[6].isdigit())

    def test_unreadable_value_is_dash_not_zero(self):
        with open(self.mem, "w") as f:
            f.write("MemAvailable: 2048000 kB\nSwapFree: junk kB\nActive(file): 1024 kB\n")
        self.tool("run", "--count", "1")
        f = self.lines()[1].split("\t")
        self.assertEqual(f[1:6], ["2000", "-", "-", "-", "-"])  # file LRU needs both halves

    def test_missing_meminfo_still_records_a_line(self):
        os.unlink(self.mem)
        r = self.tool("run", "--count", "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.lines()[1].split("\t")[1:6], ["-"] * 5)

    def test_top_processes_every_nth_sample(self):
        self.fake_proc(11, "small", 10)
        self.fake_proc(12, "ffmpeg", 900)
        self.fake_proc(13, "node", 300)
        self.fake_proc(14, "bash", 50)
        os.mkdir(os.path.join(self.proc, "self"))        # not a pid
        os.mkdir(os.path.join(self.proc, "15"))          # a pid that vanished: no statm
        self.tool("run", "--count", "5", F8_MEMWATCH_TOP_EVERY="2")
        rows = [x.split("\t") for x in self.lines()[1:-1]]
        self.assertEqual([len(r) for r in rows], [11, 7, 11, 7, 11])
        self.assertEqual(rows[0][7:], ["1260", "ffmpeg:12:900", "node:13:300", "bash:14:50"])

    def test_fewer_than_three_processes_pads_with_dash(self):
        self.fake_proc(7, "only one", 20)
        self.tool("run", "--count", "1", F8_MEMWATCH_TOP_EVERY="1")
        self.assertEqual(self.lines()[1].split("\t")[7:], ["20", "only one:7:20", "-", "-"])

    def test_rotates_and_keeps_one_old_file(self):
        self.tool("run", "--count", "60", F8_MEMWATCH_MAX_MB="0.001")   # about 1 KiB: a rotation every ~30 lines
        self.assertEqual(sorted(os.listdir(self.dir)), ["lock", "samples.1.tsv", "samples.tsv"])
        self.assertLess(os.path.getsize(os.path.join(self.dir, "samples.1.tsv")), 1400)
        both = self.lines("samples.1.tsv") + self.lines()
        epochs = [int(x.split("\t")[0]) for x in both if not x.startswith("#")]
        self.assertEqual(epochs, sorted(epochs))
        self.assertEqual(both[-1][:6], "# stop")
        # the run went through several rotations: neither file has its `# start` any more, both open with `# cont`
        self.assertRegex(self.lines("samples.1.tsv")[0], r"^# cont \d+ pid \d+$")
        self.assertRegex(self.lines()[0], r"^# cont \d+ pid \d+$")
        self.assertFalse([x for x in both if x.startswith("# start")])

    def test_kill_after_two_rotations_is_still_an_unclean_end(self):
        env = dict(self.env, F8_MEMWATCH_MAX_MB="0.001")
        p = subprocess.Popen([sys.executable, TOOL, "run"], env=env)
        end = time.time() + 30
        while time.time() < end:   # until the `# start` of this run has been rotated out of both files
            try:
                if self.lines("samples.1.tsv")[0].startswith("# cont") and len(self.lines()) > 3:
                    break
            except (OSError, IndexError):
                pass
            time.sleep(0.02)
        else:
            p.kill()
            self.fail("no second rotation")
        p.send_signal(signal.SIGKILL)
        p.wait(timeout=20)
        self.assertEqual(self.tool("run", "--count", "2", F8_MEMWATCH_MAX_MB="1").returncode, 0)
        r = self.tool("report")
        self.assertEqual(len([x for x in r.stdout.split("\n") if x.startswith("== before")]), 1, r.stdout)
        self.assertIn(" 1 unclean ends", self.tool("rules").stdout)

    def test_clean_stop_after_rotations_is_not_an_unclean_end(self):
        self.tool("run", "--count", "70", F8_MEMWATCH_MAX_MB="0.001")
        self.tool("run", "--count", "2", F8_MEMWATCH_MAX_MB="1")
        self.assertIn("no unclean end", self.tool("report").stdout)

    def test_failing_recorder_says_so_and_is_not_counted_as_a_kill(self):
        os.makedirs(os.path.join(self.dir, "samples.1.tsv", "in the way"))   # the rotation cannot replace this
        r = self.tool("run", "--count", "200", F8_MEMWATCH_MAX_MB="0.001")
        self.assertEqual(r.returncode, 1)
        self.assertRegex(self.lines()[-1], r"^# stop \d+ error \w+$")
        os.rmdir(os.path.join(self.dir, "samples.1.tsv", "in the way"))
        os.rmdir(os.path.join(self.dir, "samples.1.tsv"))
        self.tool("run", "--count", "2", F8_MEMWATCH_MAX_MB="1")
        self.assertIn("no unclean end", self.tool("report").stdout)

    def test_run_starts_on_its_own_line_after_half_a_line(self):
        # a file size limit stands in for a full disk: the line that does not fit is cut, and no `# stop` fits either
        import resource
        with open(self.mem, "w") as f:
            f.write(meminfo(4500))
        p = subprocess.Popen([sys.executable, TOOL, "run", "--count", "400"], env=dict(self.env, F8_MEMWATCH_MAX_MB="1"),
                             stderr=subprocess.DEVNULL,
                             preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (2000, 2000)))
        self.assertEqual(p.wait(timeout=60), 1)
        self.assertEqual(os.path.getsize(os.path.join(self.dir, "samples.tsv")), 2000)
        self.assertFalse([x for x in self.lines() if x.startswith("# stop")])
        with open(self.mem, "w") as f:
            f.write(meminfo(2400))
        self.assertEqual(self.tool("run", "--count", "3", F8_MEMWATCH_MAX_MB="1").returncode, 0)
        self.assertEqual(sum(1 for x in self.lines() if x.startswith("# start")), 2)
        out = self.tool("rules").stdout
        self.assertIn(" 1 unclean ends", out)            # the run that could not write its stop reads as one
        row = [x.split() for x in out.split("\n") if x.startswith("fall>=2000/60s")][0]
        self.assertEqual(row[3], "0")                    # and 4500 -> 2400 across the two runs is not a fall

    def test_half_a_line_does_not_swallow_the_next_start(self):
        self.write_log("# start 10 pid 1 interval 1\n" + sample(10, 4500) + "17978")
        self.assertEqual(self.tool("run", "--count", "2").returncode, 0)
        got = self.lines()
        self.assertEqual(got[2], "17978")
        self.assertRegex(got[3], r"^# start \d+ pid \d+ interval 0\.02$")
        self.assertIn(" 1 unclean ends", self.tool("rules").stdout)

    def test_process_sum_is_not_rounded_per_process(self):
        for pid in (21, 22, 23, 24):                     # four processes of 1.5 MB: 6 MB, not 4
            d = os.path.join(self.proc, str(pid))
            os.mkdir(d)
            with open(os.path.join(d, "statm"), "w") as f:
                f.write(f"9 {3 * 1024 * 1024 // 2 // PAGE} 1 1 0 1 0\n")
        self.tool("run", "--count", "1", F8_MEMWATCH_TOP_EVERY="1")
        self.assertEqual(self.lines()[1].split("\t")[7], "6")

    def test_no_readable_process_is_dash_not_zero(self):
        os.mkdir(os.path.join(self.proc, "42"))   # pids without a readable statm
        os.mkdir(os.path.join(self.proc, "43"))
        self.tool("run", "--count", "1", F8_MEMWATCH_TOP_EVERY="1")
        self.assertEqual(self.lines()[1].split("\t")[7:], ["-"] * 4)

    def test_second_recorder_exits_zero_and_writes_nothing(self):
        p = subprocess.Popen([sys.executable, TOOL, "run"], env=self.env, stdout=subprocess.DEVNULL)
        try:
            self.wait_for_samples(2)
            r = self.tool("run", "--count", "5")
            self.assertEqual(r.returncode, 0)
            self.assertIn("already running", r.stdout)
            self.assertEqual(sum(1 for x in self.lines() if x.startswith("# start")), 1)
        finally:
            p.send_signal(signal.SIGTERM)
            p.wait(timeout=20)

    def wait_for_samples(self, n):
        end = time.time() + 20
        while time.time() < end:
            try:
                if len(self.lines()) > n:
                    return
            except OSError:
                pass
            time.sleep(0.02)
        self.fail("recorder wrote no samples")

    def test_term_writes_stop_and_kill_does_not(self):
        for sig, stopped in ((signal.SIGTERM, True), (signal.SIGINT, True), (signal.SIGHUP, True),
                             (signal.SIGKILL, False)):
            p = subprocess.Popen([sys.executable, TOOL, "run"], env=self.env)
            self.wait_for_samples(3)
            before = len(self.lines())
            p.send_signal(sig)
            p.wait(timeout=20)
            got = self.lines()
            self.assertEqual(got[-1].startswith("# stop"), stopped, sig)
            self.assertGreaterEqual(len(got), before)   # a killed recorder loses nothing it had written
            self.assertEqual(p.returncode, 0 if stopped else -signal.SIGKILL)
            os.unlink(os.path.join(self.dir, "samples.tsv"))

    def test_bad_variable_is_exit_2(self):
        for name, value in (("F8_MEMWATCH_INTERVAL", "0"), ("F8_MEMWATCH_INTERVAL", "fast"),
                            ("F8_MEMWATCH_MAX_MB", "-1"), ("F8_MEMWATCH_INTERVAL", "nan"),
                            ("F8_MEMWATCH_MAX_MB", "nan"), ("F8_MEMWATCH_MAX_MB", "inf"),
                            ("F8_MEMWATCH_TOP_EVERY", "inf")):
            r = self.tool("run", "--count", "1", **{name: value})
            self.assertEqual(r.returncode, 2, (name, value))
            self.assertIn(name, r.stderr)
            self.assertFalse(os.path.exists(os.path.join(self.dir, "samples.tsv")), (name, value))   # no half run

    def test_bad_argument_is_exit_2(self):
        self.assertEqual(self.tool("erase").returncode, 2)
        self.assertEqual(self.tool("run", "--count").returncode, 2)
        self.assertEqual(self.tool("report", "--before", "yesterday").returncode, 2)
        self.assertEqual(self.tool().returncode, 2)
        self.assertEqual(self.tool("--help").returncode, 0)


def sample(t, avail, free=100, swap=9000, file=1000, anon=3000, late=0, top=None):
    row = [t, avail, free, swap, file, anon, late] + (top or [])
    return "\t".join(str(x) for x in row) + "\n"


class Reports(Base):
    """A log with three runs: killed at 1100 (unclean), stopped at 2050 (clean), still going."""

    def setUp(self):
        super().setUp()
        text = "# start 1000 pid 1 interval 1\n"
        for t in range(1000, 1101):                       # falls 4000 -> 1500 in the last 25 s, wakes late at the end
            avail = 4000 if t < 1075 else 4000 - (t - 1075) * 100
            text += sample(t, avail, swap=9000 if t < 1080 else 9000 - (t - 1080) * 60,
                           late=3000 if t == 1100 else 0, top=["5000", "ffmpeg:9:2600", "node:8:300", "x:7:9"] if t % 10 == 0 else None)
        text += "# start 2000 pid 2 interval 1\n"
        for t in range(2000, 2051):                       # dips under 3000 once, recovers, stops cleanly
            text += sample(t, 2800 if 2020 <= t < 2030 else 4200)
        text += "# stop 2050\n# start 3000 pid 3 interval 1\n"
        for t in range(3000, 3011):
            text += sample(t, 4100)
        self.write_log(text)

    def test_unclean_end_is_the_killed_run_only(self):
        r = self.tool("report")
        self.assertEqual(r.returncode, 0, r.stderr)
        heads = [x for x in r.stdout.split("\n") if x.startswith("== before")]
        self.assertEqual(len(heads), 1)
        self.assertIn(time.strftime("%F %T", time.localtime(1100)), heads[0])
        self.assertIn("101 samples in 120 s", heads[0])
        self.assertIn("MemAvailable MB: first 4000, lowest 1500, last 1500", r.stdout)
        last = [x for x in r.stdout.split("\n") if x.strip()][-1].split()
        self.assertEqual(last[:7], ["0", "1500", "100", "7800", "1000", "3000", "3000"])
        self.assertIn("ffmpeg:9:2600", r.stdout)

    def test_report_before_a_given_time(self):
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(2029))
        r = self.tool("report", "--before", when, "--secs", "5")
        self.assertIn("6 samples in 5 s", r.stdout)
        self.assertIn("lowest 2800", r.stdout)

    def test_report_without_unclean_end_says_so(self):
        self.write_log("# start 10 pid 1 interval 1\n" + sample(10, 4000) + "# stop 11\n")
        r = self.tool("report")
        self.assertIn("no unclean end in 1 samples", r.stdout)

    def test_no_files_is_not_an_error(self):
        os.unlink(os.path.join(self.dir, "samples.tsv"))
        for cmd in ("report", "rules"):
            r = self.tool(cmd)
            self.assertEqual(r.returncode, 0)
            self.assertIn("no samples", r.stdout)

    def test_rules_count_hits_before_the_end_and_elsewhere(self):
        r = self.tool("rules")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 unclean ends", r.stdout)
        got = {}
        for line in r.stdout.split("\n")[2:]:
            w = line.split()
            if len(w) == 4:
                got[w[0]] = (w[1], w[2], w[3])
        # avail < 3000: first true at t=1086 (2900), 14 s before the end; once more in the clean run (the false alarm)
        self.assertEqual(got["avail<3000"], ("1/1", "14", "1"))
        self.assertEqual(got["avail<2000"], ("1/1", "4", "0"))
        self.assertEqual(got["avail<1500"], ("0/1", "-", "0"))                 # 1500 is not below 1500
        # a 1500 MB fall inside 30 s: first true at t=1090; never in the clean run (its dip is 1400 MB)
        self.assertEqual(got["fall>=1500/30s"], ("1/1", "10", "0"))
        self.assertEqual(got["fall>=1000/10s"], ("1/1", "15", "1"))
        self.assertEqual(got["swapout>=500/10s"], ("1/1", "11", "0"))
        self.assertEqual(got["late>=2000ms"], ("1/1", "0", "0"))
        self.assertEqual(got["file-lru<600"], ("0/1", "-", "0"))

    def test_rules_do_not_compare_across_a_restart(self):
        # 4500 at the end of one run and 2400 at the start of the next, 40 s later, is inside the 60 s window of
        # the rule but is not a fall anybody watched: the recorder was not running in between
        self.write_log("# start 100 pid 1 interval 1\n" + sample(100, 4500) + sample(101, 4500) + "# stop 102\n"
                       "# start 141 pid 2 interval 1\n" + sample(141, 2400) + sample(142, 2400) + "# stop 143\n")
        r = self.tool("rules")
        row = [x.split() for x in r.stdout.split("\n") if x.startswith("fall>=2000/60s")][0]
        self.assertEqual(row[1:], ["0/0", "-", "0"])
        # and a level that still holds after the restart is a new episode
        row = [x.split() for x in r.stdout.split("\n") if x.startswith("avail<2500")][0]
        self.assertEqual(row[1:], ["0/0", "-", "1"])

    def test_rules_do_not_compare_across_a_quick_restart(self):
        # the same fall with only 9 s between the runs: still two runs, still nothing anybody watched
        self.write_log("# start 100 pid 1 interval 1\n" + sample(100, 4500) + sample(101, 4500) + "# stop 102\n"
                       "# start 111 pid 2 interval 1\n" + sample(111, 2400) + sample(112, 2400) + "# stop 113\n")
        out = self.tool("rules").stdout
        for name in ("fall>=1500/30s", "fall>=2000/60s"):
            row = [x.split() for x in out.split("\n") if x.startswith(name)][0]
            self.assertEqual(row[1:], ["0/0", "-", "0"], name)
        # one run that took no sample for 40 s (the phone was suspended): not a fall anybody watched either
        self.write_log("# start 100 pid 1 interval 1\n" + sample(100, 4500) + sample(101, 4500)
                       + sample(141, 2400) + sample(142, 2400) + "# stop 143\n")
        row = [x.split() for x in self.tool("rules").stdout.split("\n") if x.startswith("fall>=2000/60s")][0]
        self.assertEqual(row[1:], ["0/0", "-", "0"])
        # nor is a clock that was set back by more than the gap inside one run
        self.write_log("# start 100 pid 1 interval 1\n" + "".join(sample(t, 4500) for t in range(100, 106))
                       + "".join(sample(t, 2400) for t in range(60, 66)) + "# stop 66\n")
        row = [x.split() for x in self.tool("rules").stdout.split("\n") if x.startswith("fall>=2000/60s")][0]
        self.assertEqual(row[1:], ["0/0", "-", "0"])
        # a rotation is not a restart: the same fall across a `# cont` is one run and counts
        self.write_log("# start 100 pid 1 interval 1\n" + sample(100, 4500) + sample(101, 4500),
                       name="samples.1.tsv")
        self.write_log("# cont 102 pid 1\n" + sample(102, 2400) + sample(103, 2400) + "# stop 104\n")
        row = [x.split() for x in self.tool("rules").stdout.split("\n") if x.startswith("fall>=2000/60s")][0]
        self.assertEqual(row[1:], ["0/0", "-", "1"])

    def test_run_whose_start_was_rotated_away_is_still_open(self):
        # two rotations into a run: samples.1.tsv opens with `# cont`, not `# start`; then the kill and a new run
        old = "# cont 499 pid 9\n" + "".join(sample(t, 4000 - (t - 500) * 80) for t in range(500, 531))
        self.write_log(old, name="samples.1.tsv")
        self.write_log("# cont 531 pid 9\n" + sample(531, 1500) + "# start 900 pid 10 interval 1\n" + sample(900, 4200))
        r = self.tool("report")
        heads = [x for x in r.stdout.split("\n") if x.startswith("== before")]
        self.assertEqual(len(heads), 1, r.stdout)
        self.assertIn(time.strftime("%F %T", time.localtime(531)), heads[0])
        out = self.tool("rules").stdout
        self.assertIn(" 1 unclean ends", out)
        row = [x.split() for x in out.split("\n") if x.startswith("avail<2000")][0]
        self.assertEqual(row[1:], ["1/1", "5", "0"])   # first under 2000 at t=526 (1920)

    def test_field_that_only_looks_like_a_number_is_unread(self):
        self.write_log("# start 10 pid 1 interval 1\n" + sample(10, "10\u00b2") + sample(11, 3000) + "# stop 12\n")
        r = self.tool("report", "--before", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(11)), "--secs", "5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MemAvailable MB: first 3000, lowest 3000, last 3000", r.stdout)
        self.assertEqual(self.tool("rules").returncode, 0)
        self.write_log("# start 10 pid 1 interval 1\n" + sample(10, "9" * 20) + sample(11, 3000) + "# stop 12\n")
        for cmd in ("report", "rules"):                  # too long for an integer column
            self.assertEqual(self.tool(cmd).returncode, 0, cmd)

    def test_report_leaves_out_the_run_before(self):
        self.write_log("# start 10 pid 1 interval 1\n" + sample(10, 6000) + sample(11, 6000) + "# stop 12\n"
                       "# start 100 pid 2 interval 1\n" + "".join(sample(t, 1500) for t in range(100, 111))
                       + "# start 200 pid 3 interval 1\n" + sample(200, 4000))
        r = self.tool("report")
        self.assertIn("11 samples in 120 s", r.stdout)
        self.assertIn("MemAvailable MB: first 1500, lowest 1500, last 1500", r.stdout)

    def test_old_file_is_read_before_the_current_one(self):
        self.write_log("# start 500 pid 9 interval 1\n" + sample(500, 3900) + sample(501, 3800), name="samples.1.tsv")
        r = self.tool("report")   # the run in samples.1.tsv has no stop and the current file opens with a start
        heads = [x for x in r.stdout.split("\n") if x.startswith("== before")]
        self.assertEqual(len(heads), 2)
        self.assertIn(time.strftime("%F %T", time.localtime(501)), heads[0])


if __name__ == "__main__":
    unittest.main()
