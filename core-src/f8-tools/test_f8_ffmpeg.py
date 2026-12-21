#!/usr/bin/env python3
"""Tests for f8-ffmpeg: a stub "real ffmpeg" reports the limit, arguments and streams it got; no real ffmpeg is needed."""
import ctypes
import fcntl
import glob
import json
import os
import resource
import signal
import subprocess
import sys
import tempfile
import time
import unittest

TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local-bin", "f8-ffmpeg")
MiB = 1024 * 1024
OOM_LINE = b"[vist#0:0/h264] Error retrieving a packet from demuxer: Cannot allocate memory\n"

# Behaviour by environment: STUB_SLEEP s, STUB_EXIT code, STUB_STDOUT/STUB_STDERR hex bytes, STUB_STDIN=1 records stdin,
# STUB_ALLOC_MB allocates and records MemoryError. Every run leaves STUB_OUT/<pid>.json (at start, rewritten at the end).
STUB = r'''#!%s
import json, os, resource, sys, time
rec = {"pid": os.getpid(), "args": sys.argv[1:], "rlimit": list(resource.getrlimit(resource.RLIMIT_DATA)), "start": time.time()}
path = os.path.join(os.environ["STUB_OUT"], "%%d.json" %% os.getpid())
def save():
    with open(path + ".tmp", "w") as f:
        json.dump(rec, f)
    os.replace(path + ".tmp", path)
save()
if os.environ.get("STUB_STDIN"):
    rec["stdin"] = sys.stdin.buffer.read().hex()
if os.environ.get("STUB_ALLOC_MB"):
    try:
        b = bytearray(int(os.environ["STUB_ALLOC_MB"]) * 1024 * 1024)
        rec["memerror"] = False
    except MemoryError:
        rec["memerror"] = True
time.sleep(float(os.environ.get("STUB_SLEEP", "0")))
sys.stdout.buffer.write(bytes.fromhex(os.environ.get("STUB_STDOUT", "")))
sys.stdout.flush()
sys.stderr.buffer.write(bytes.fromhex(os.environ.get("STUB_STDERR", "")))
sys.stderr.flush()
rec["end"] = time.time()
save()
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
''' % sys.executable


def gone(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            return any(line.startswith("State:") and "Z" in line.split()[1] for line in f)
    except OSError:
        return True


class F8Ffmpeg(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.out = os.path.join(self.d, "out")
        os.mkdir(self.out)
        self.stub = os.path.join(self.d, "ffmpeg-real")
        with open(self.stub, "w") as f:
            f.write(STUB)
        os.chmod(self.stub, 0o755)
        self.lock = os.path.join(self.d, "lock")
        self.usage = os.path.join(self.d, "state", "usage.tsv")
        self.meminfo(5000)

    def meminfo(self, avail_mb):
        self.mem = os.path.join(self.d, "meminfo")
        with open(self.mem, "w") as f:
            f.write(f"MemTotal:       16000000 kB\nMemFree:          100000 kB\nMemAvailable:   {avail_mb * 1024} kB\n")

    def env(self, **kw):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("F8_FFMPEG_", "STUB_"))}
        e.update(F8_FFMPEG_REAL=self.stub, F8_FFMPEG_LOCK=self.lock, F8_FFMPEG_USAGE=self.usage,
                 F8_FFMPEG_MEMINFO=self.mem, STUB_OUT=self.out)
        e.update({k: str(v) for k, v in kw.items()})
        return e

    def start(self, args, stdin=subprocess.DEVNULL, **kw):
        return subprocess.Popen([sys.executable, "-B", TOOL] + args, env=self.env(**kw), stdin=stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def run_tool(self, args, input=None, **kw):
        p = self.start(args, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL, **kw)
        out, err = p.communicate(input, timeout=30)
        return p.returncode, out, err

    def runs(self):
        recs = []
        for path in glob.glob(os.path.join(self.out, "*.json")):
            with open(path) as f:
                recs.append(json.load(f))
        return sorted(recs, key=lambda r: r["start"])

    def one_run(self):
        recs = self.runs()
        self.assertEqual(len(recs), 1, recs)
        return recs[0]

    def usage_rows(self):
        if not os.path.exists(self.usage):
            return []
        with open(self.usage) as f:
            return [line.rstrip("\n").split("\t") for line in f]

    def hold_lock(self, info="4242 -i held.mp4 by someone else"):
        fd = os.open(self.lock, os.O_RDWR | os.O_CREAT, 0o666)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with open(self.lock + ".info", "w") as f:
            f.write(info)

    def wait_started(self, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            recs = self.runs()
            if recs:
                return recs[0]["pid"]
            time.sleep(0.05)
        self.fail("the stub never started")

    # --- pass-through ------------------------------------------------------------------------------------------------
    def test_no_input_passes_through(self):
        rc, _, _ = self.run_tool(["-version", "x\ty"], STUB_EXIT=5)
        self.assertEqual(rc, 5)
        r = self.one_run()
        self.assertEqual(r["args"], ["-version", "x\ty"])
        self.assertEqual(tuple(r["rlimit"]), resource.getrlimit(resource.RLIMIT_DATA))
        self.assertEqual(self.usage_rows(), [])

    def test_off_passes_through(self):
        rc, _, _ = self.run_tool(["-i", "in.mp4", "out.mp4"], F8_FFMPEG_OFF=1, STUB_EXIT=4)
        self.assertEqual(rc, 4)
        r = self.one_run()
        self.assertEqual(r["args"], ["-i", "in.mp4", "out.mp4"])
        self.assertEqual(tuple(r["rlimit"]), resource.getrlimit(resource.RLIMIT_DATA))
        self.assertEqual(self.usage_rows(), [])

    # --- cap ---------------------------------------------------------------------------------------------------------
    def cap_of_run(self, **kw):
        rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], **kw)
        self.assertEqual(rc, 0, err)
        return self.one_run()["rlimit"]

    def test_cap_is_available_minus_reserve(self):
        self.assertEqual(self.cap_of_run(), [3000 * MiB, 3000 * MiB])

    def test_cap_clamped_to_max(self):
        self.assertEqual(self.cap_of_run(F8_FFMPEG_MAX_MB=2500), [2500 * MiB, 2500 * MiB])

    def test_fixed_cap_wins(self):
        self.meminfo(100)  # would wait for memory without the fixed cap
        self.assertEqual(self.cap_of_run(F8_FFMPEG_CAP_MB=1234, F8_FFMPEG_WAIT=1), [1234 * MiB, 1234 * MiB])

    def test_unreadable_meminfo_gives_max(self):
        os.remove(self.mem)
        self.assertEqual(self.cap_of_run(F8_FFMPEG_MAX_MB=2222), [2222 * MiB, 2222 * MiB])

    def test_low_memory_times_out_without_running(self):
        self.meminfo(2500)
        rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], F8_FFMPEG_WAIT=1)
        self.assertEqual(rc, 75)
        self.assertIn(b"f8-ffmpeg: not enough memory: MemAvailable 2500 MB, need 3000 MB", err)
        self.assertEqual(self.runs(), [])

    def test_kernel_enforces_the_cap(self):
        try:
            soft, hard = resource.getrlimit(resource.RLIMIT_DATA)
            subprocess.run([sys.executable, "-c", "import resource as r; r.setrlimit(r.RLIMIT_DATA, (%d, %d))"
                            % (300 * MiB, 300 * MiB)], check=True)
        except (ValueError, OSError, subprocess.CalledProcessError) as e:
            self.skipTest(f"RLIMIT_DATA cannot be set here: {e}")
        rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], F8_FFMPEG_CAP_MB=300, STUB_ALLOC_MB=1200)
        r = self.one_run()
        self.assertEqual(r["rlimit"], [300 * MiB, 300 * MiB])
        self.assertTrue(r["memerror"], "a 1200 MB allocation succeeded under a 300 MB RLIMIT_DATA")

    # --- lock --------------------------------------------------------------------------------------------------------
    def two_at_once(self, **kw):
        ps = [self.start(["-i", f"in{i}.mp4", f"out{i}.mp4"], STUB_SLEEP=1, **kw) for i in (1, 2)]
        for p in ps:
            p.communicate(timeout=30)
            self.assertEqual(p.returncode, 0)
        a, b = self.runs()
        return a, b

    def test_lock_runs_one_at_a_time(self):
        a, b = self.two_at_once()
        self.assertLessEqual(a["end"], b["start"])
        with open(self.lock + ".info") as f:
            self.assertEqual(f.read(), "")  # emptied by the last holder

    def test_nolock_runs_together(self):
        a, b = self.two_at_once(F8_FFMPEG_NOLOCK=1)
        self.assertLess(b["start"], a["end"])

    def test_held_lock_times_out_and_names_holder(self):
        self.hold_lock()
        rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], F8_FFMPEG_WAIT=1)
        self.assertEqual(rc, 75)
        self.assertIn(b"f8-ffmpeg: waiting for 4242 -i held.mp4 by someone else", err)
        self.assertIn(b"f8-ffmpeg: another ffmpeg holds the lock for more than 1 s: 4242 -i held.mp4 by someone else", err)
        self.assertEqual(self.runs(), [])
        with open(self.lock + ".info") as f:
            self.assertEqual(f.read(), "4242 -i held.mp4 by someone else")  # a waiter never empties the holder's info

    def test_pipe_input_skips_lock(self):
        self.hold_lock()
        rc, _, err = self.run_tool(["-f", "s16le", "-i", "-", "out.wav"], input=b"pcm", F8_FFMPEG_WAIT=1)
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(self.usage_rows()[0][9], "nolock")

    def test_null_output_to_pipe_takes_lock(self):
        self.hold_lock()
        rc, _, err = self.run_tool(["-i", "in.mp4", "-af", "ebur128", "-f", "null", "-"], F8_FFMPEG_WAIT=1)
        self.assertEqual(rc, 75, err)
        self.assertEqual(self.runs(), [])

    def test_pipe_output_skips_lock(self):
        self.hold_lock()
        rc, _, err = self.run_tool(["-i", "in.mp4", "-f", "mpegts", "-"], F8_FFMPEG_WAIT=1)
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(self.runs()), 1)

    # --- result ------------------------------------------------------------------------------------------------------
    def test_oom_with_exit_0_fails_70(self):
        stub_err = b"frame=  1\rframe=  2\r\xff raw\n" + OOM_LINE
        rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], STUB_STDERR=stub_err.hex())
        self.assertEqual(rc, 70)
        self.assertTrue(err.startswith(stub_err), err)
        last = err.rstrip(b"\n").split(b"\n")[-1]
        self.assertTrue(last.startswith(b"f8-ffmpeg: memory cap of 3000 MB reached"), err)
        self.assertEqual(self.usage_rows()[0][8], "1")

    def test_oom_with_own_exit_keeps_it(self):
        rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], STUB_STDERR=OOM_LINE.hex(), STUB_EXIT=187)
        self.assertEqual(rc, 187)
        self.assertIn(b"f8-ffmpeg: memory cap of", err)

    def test_normal_run_passes_streams_and_code(self):
        payload = bytes(range(256)) * 3
        rc, out, err = self.run_tool(["-i", "-", "out.mp4"], input=b"in\x00put", STUB_STDIN=1,
                                     STUB_STDOUT=payload.hex(), STUB_EXIT=3)
        self.assertEqual(rc, 3)
        self.assertEqual(out, payload)
        self.assertEqual(err, b"")
        self.assertEqual(self.one_run()["stdin"], b"in\x00put".hex())

    def test_usage_line(self):
        rc, _, _ = self.run_tool(["-i", "in\tx.mp4", "out.mp4"], STUB_EXIT=1)
        self.assertEqual(rc, 1)
        rows = self.usage_rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(len(row), 11, row)
        self.assertEqual((row[1], row[3], row[4], row[8], row[9]), ("1", "3000", "5000", "0", "lock"))
        self.assertEqual(row[10], "-i in x.mp4 out.mp4")

    # --- signals -----------------------------------------------------------------------------------------------------
    def test_sigterm_is_forwarded(self):
        p = self.start(["-i", "in.mp4", "out.mp4"], STUB_SLEEP=10)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        pid = self.wait_started()
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=3)
        self.assertEqual(p.returncode, 143)
        self.assertTrue(gone(pid))

    def test_sigkill_kills_child(self):
        try:
            ctypes.CDLL(None).prctl
        except (OSError, AttributeError) as e:
            self.skipTest(f"prctl not available: {e}")
        p = self.start(["-i", "in.mp4", "out.mp4"], STUB_SLEEP=10)
        pid = self.wait_started()
        self.addCleanup(lambda: gone(pid) or os.kill(pid, signal.SIGKILL))
        p.kill()
        p.communicate(timeout=3)
        end = time.time() + 3
        while not gone(pid) and time.time() < end:
            time.sleep(0.05)
        self.assertTrue(gone(pid), f"stub {pid} outlived a SIGKILLed wrapper")

    # --- setup errors ------------------------------------------------------------------------------------------------
    def test_real_pointing_at_wrapper(self):
        link = os.path.join(self.d, "ffmpeg")
        os.symlink(TOOL, link)
        for real in (TOOL, link):
            rc, _, err = self.run_tool(["-i", "in.mp4", "out.mp4"], F8_FFMPEG_REAL=real)
            self.assertEqual(rc, 2)
            self.assertIn(b"f8-ffmpeg: F8_FFMPEG_REAL points at the wrapper", err)


if __name__ == "__main__":
    unittest.main()
