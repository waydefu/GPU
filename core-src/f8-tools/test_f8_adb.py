"""Offline tests for local-bin/f8-adb: python3 -B core-src/f8-tools/test_f8_adb.py"""
import fcntl
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "local-bin", "f8-adb")

# Fake adb: logs argv (and the adb env vars it sees); `devices` lists the `dev` file; `connect` answers
# "already connected" for a listed serial, else succeeds only for the `good` port; FAKE_CONNECT_SLEEP delays connect.
FAKE_ADB = r'''#!/usr/bin/env python3
import os, sys, time
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
open(d + "/adb.log", "a").write(" ".join(a) + "\n")
for k in ("ANDROID_ADB_SERVER_ADDRESS", "ANDROID_ADB_SERVER_PORT", "ADB_SERVER_SOCKET", "ANDROID_SERIAL"):
    if k in os.environ:
        open(d + "/env.log", "a").write(k + "\n")
open(d + "/fwmark.log", "a").write(os.environ.get("ANDROID_NO_USE_FWMARK_CLIENT", "unset") + "\n")
open(d + "/home.log", "a").write(os.environ.get("HOME", "unset") + "\n")
rest = a[2:] if a[:1] == ["-P"] else a
if rest[:1] == ["-s"]:
    rest = rest[2:]
if rest[:1] == ["devices"]:
    print("List of devices attached")
    if os.path.exists(d + "/dev"):
        print(open(d + "/dev").read().strip())
    sys.exit(int(os.environ.get("FAKE_DEVICES_RC", "0")))
elif rest[:1] == ["connect"]:
    time.sleep(float(os.environ.get("FAKE_CONNECT_SLEEP", "0")))
    port = rest[1].split(":")[1]
    if os.path.exists(d + "/connect_out"):
        print(open(d + "/connect_out").read().strip())
        sys.exit(1)
    listed = open(d + "/dev").read() if os.path.exists(d + "/dev") else ""
    if rest[1] + "\t" in listed:
        print("already connected to " + rest[1])
    elif port == open(d + "/good").read().strip() and "FAKE_HANDSHAKE" in os.environ:
        # like adb: the serial is listed while the handshake runs, and a disconnect in that time breaks it
        open(d + "/dev", "w").write("127.0.0.1:%s\tconnecting" % port)
        time.sleep(float(os.environ["FAKE_HANDSHAKE"]))
        if rest[1] + "\t" in open(d + "/dev").read():
            open(d + "/dev", "w").write("127.0.0.1:%s\tdevice" % port)
            print("connected to " + rest[1])
        else:
            print("failed to connect to " + rest[1])
    elif port == open(d + "/good").read().strip():
        st = open(d + "/connect_state").read().strip() if os.path.exists(d + "/connect_state") else "device"
        open(d + "/dev", "w").write("127.0.0.1:%s\t%s" % (port, st))
        print("connected to " + rest[1])
    else:
        print("failed to connect to " + rest[1])
elif rest[:1] == ["disconnect"]:
    if os.path.exists(d + "/dev"):
        keep = [l for l in open(d + "/dev").read().splitlines() if not l.startswith(rest[1] + "\t")]
        open(d + "/dev", "w").write("\n".join(keep))
    print("disconnected " + rest[1])
elif rest[:1] == ["kill-server"]:
    pass
else:
    open(d + "/pgrp", "w").write(str(os.getpgrp()))
    open(d + "/pid", "w").write(str(os.getpid()))
    time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
    print("OUT:" + " ".join(rest))
    sys.exit(int(os.environ.get("FAKE_RC", "0")))
'''
FAKE_PROBE = r'''#!/usr/bin/env python3
import os, sys
d = os.environ["FAKE_DIR"]
open(d + "/probe.log", "a").write("x\n")
p = open(d + "/probe").read().strip()
if not p:
    sys.exit(1)
print(p)
sys.exit(int(os.environ.get("FAKE_PROBE_RC", "0")))
'''


def alive(pid):
    try:
        return open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


class T(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.d = self.td.name
        for n, c in (("adb", FAKE_ADB), ("probe", FAKE_PROBE)):
            p = os.path.join(self.d, "fake-" + n)
            open(p, "w").write(c)
            os.chmod(p, 0o755)
        self.w("good", "40000")
        self.w("probe", "40000")

    def tearDown(self):
        self.td.cleanup()

    def w(self, name, text):
        open(os.path.join(self.d, name), "w").write(text)

    def log(self, name):
        try:
            return open(os.path.join(self.d, name)).read().splitlines()
        except OSError:
            return []

    def tool_env(self, **env):
        e = dict(os.environ, FAKE_DIR=self.d, F8_ADB_SETTLE="0.3",
                 F8_ADB_BIN=os.path.join(self.d, "fake-adb"),
                 F8_ADB_PORT_BIN=os.path.join(self.d, "fake-probe"),
                 F8_ADB_CACHE=os.path.join(self.d, "cache"))
        e.pop("ANDROID_ADB_SERVER_PORT", None)
        e.update(env)
        return e

    def run_tool(self, *args, **env):
        e = self.tool_env(**env)
        r = subprocess.run([sys.executable, "-B", TOOL, *args], env=e, capture_output=True, text=True, timeout=60)
        for l in self.log("adb.log"):
            self.assertNotIn("5037", l)
            t = l.split()
            self.assertEqual(t[:2], ["-P", "5038"], l)
            self.assertEqual([x for x in t if x.startswith("-P")], ["-P"], l)
        return r

    def listener(self, payload, status=b"OKAY"):
        """Fake adb server on an ephemeral port: answers one smart-socket request; returns its address."""
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        self.requests = []

        def serve():
            c, _ = srv.accept()
            with c:
                n = int(c.recv(4), 16)
                self.requests.append(c.recv(n))
                body = payload.encode()
                c.sendall(status + b"%04x" % len(body) + body)
        th = threading.Thread(target=serve, daemon=True)
        th.start()
        self.addCleanup(th.join, 5)
        return "127.0.0.1:%d" % srv.getsockname()[1]

    def free_addr(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        a = "127.0.0.1:%d" % s.getsockname()[1]
        s.close()  # nothing listens there now
        return a

    def test_already_connected(self):
        self.w("cache", "40000\n")
        self.w("dev", "127.0.0.1:40000\tdevice")
        r = self.run_tool("shell", "getprop", "x")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "OUT:shell getprop x")
        self.assertEqual(self.log("adb.log"),
                         ["-P 5038 devices", "-P 5038 -s 127.0.0.1:40000 shell getprop x"])
        self.assertEqual(self.log("probe.log"), [])

    def test_not_connected_connects(self):
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log("adb.log")[-2:], ["-P 5038 devices", "-P 5038 -s 127.0.0.1:40000 shell id"])
        self.assertIn("-P 5038 connect 127.0.0.1:40000", self.log("adb.log"))
        self.assertEqual(len(self.log("probe.log")), 1)
        self.assertEqual(open(os.path.join(self.d, "cache")).read().strip(), "40000")
        self.assertEqual(set(self.log("fwmark.log")), {"1"})

    def test_stale_cache_reprobes_once(self):
        self.w("cache", "39999\n")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.log("probe.log")), 1)
        self.assertEqual(self.log("adb.log").count("-P 5038 connect 127.0.0.1:39999"), 1)
        self.assertEqual(self.log("adb.log").count("-P 5038 connect 127.0.0.1:40000"), 1)

    def test_no_endpoint(self):
        self.w("probe", "")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.startswith("f8-adb:"))
        self.assertIn("no endpoint", r.stderr)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1)

    def test_connect_refused(self):
        self.w("good", "1")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.startswith("f8-adb:"))
        self.assertIn("refused", r.stderr)
        self.assertEqual(len(self.log("probe.log")), 1)

    def test_unauthorized(self):
        self.w("dev", "127.0.0.1:40000\tunauthorized")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertIn("unauthorized", r.stderr)

    def test_exit_code_passthrough(self):
        self.w("dev", "127.0.0.1:40000\tdevice")
        r = self.run_tool("shell", "false", FAKE_RC="7")
        self.assertEqual(r.returncode, 7)
        self.assertIn("OUT:shell false", r.stdout)

    def test_done(self):
        r = self.run_tool("--done")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.log("adb.log"), ["-P 5038 kill-server"])

    def test_status_does_not_start_server(self):
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=self.free_addr())
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.log("adb.log"), [])
        self.assertIn("connected=no", r.stdout)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)

    def test_status_connected(self):
        addr = self.listener("emulator-5554\tdevice\n127.0.0.1:40000\tdevice\n")
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=addr)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "endpoint=127.0.0.1:40000 serial=127.0.0.1:40000 connected=yes")
        self.assertEqual(self.requests, [b"host:devices"])
        self.assertEqual(self.log("adb.log"), [])

    def test_foreign_port_rejected(self):
        for args, env in ((("-P", "5037", "devices"), {}), (("-L", "tcp:5038", "devices"), {}),
                          (("devices",), {"ANDROID_ADB_SERVER_PORT": "5037"})):
            r = self.run_tool(*args, **env)
            self.assertEqual(r.returncode, 2)
            self.assertIn("5038", r.stderr)
            self.assertEqual(self.log("adb.log"), [])
            self.assertEqual(self.log("probe.log"), [])

    def test_global_options_prefix_rejected(self):  # review item 1
        self.w("dev", "127.0.0.1:40000\tdevice")
        for args in (("-s", "fixture-serial", "-P", "15039", "shell", "id"), ("-P5037", "devices"),
                     ("-sSERIAL", "shell", "id"), ("--exit-on-write-error", "-H", "192.0.2.10", "devices"),
                     ("-t", "3", "shell", "id"), ("-d", "shell", "id"), ("-e", "shell", "id"), ("-a", "devices"),
                     ("--one-device", "x", "shell", "id"), ("-L", "tcp:5037", "devices")):
            r = self.run_tool(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertIn("5038", r.stderr)
            self.assertIn("picks the server", r.stderr)
            self.assertEqual(self.log("adb.log"), [], args)
            self.assertEqual(self.log("probe.log"), [])
        r = self.run_tool("shell", "ls", "-L")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_tool("--exit-on-write-error", "logcat", "-s", "TAG")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-P 5038 -s 127.0.0.1:40000 shell ls -L", self.log("adb.log"))
        self.assertIn("-P 5038 -s 127.0.0.1:40000 --exit-on-write-error logcat -s TAG", self.log("adb.log"))

    def test_env_scrubbed_done_local(self):  # review item 2
        env = {"ANDROID_ADB_SERVER_ADDRESS": "192.0.2.10", "ADB_SERVER_SOCKET": "tcp:192.0.2.10:5037",
               "ANDROID_SERIAL": "emulator-5554", "ANDROID_ADB_SERVER_PORT": "5038"}
        r = self.run_tool("--done", **env)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.log("adb.log"), ["-P 5038 kill-server"])
        self.w("dev", "127.0.0.1:40000\tdevice")
        r = self.run_tool("shell", "id", **env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log("env.log"), [])
        self.assertNotIn("192.0.2.10", " ".join(self.log("adb.log")))

    def test_never_falls_back_to_other_device(self):  # review item 4
        self.w("dev", "127.0.0.1:39999\toffline\nemulator-5554\tdevice")
        r = self.run_tool("shell", "getprop", "ro.product.device")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log("adb.log")[-1], "-P 5038 -s 127.0.0.1:40000 shell getprop ro.product.device")
        self.assertEqual(len(self.log("probe.log")), 1)
        # endpoint unreachable: exit 1, the emulator is never used
        open(os.path.join(self.d, "adb.log"), "w").close()
        self.w("dev", "127.0.0.1:39999\toffline\nemulator-5554\tdevice")
        self.w("good", "1")
        os.remove(os.path.join(self.d, "cache"))
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("emulator-5554", " ".join(self.log("adb.log")))

    def test_already_connected_but_offline_reprobes(self):  # review item 5
        self.w("cache", "39999\n")
        self.w("dev", "127.0.0.1:39999\toffline")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 0, r.stderr)
        log = self.log("adb.log")
        self.assertIn("-P 5038 disconnect 127.0.0.1:39999", log)
        self.assertIn("-P 5038 connect 127.0.0.1:40000", log)
        self.assertEqual(log[-1], "-P 5038 -s 127.0.0.1:40000 shell id")
        self.assertEqual(len(self.log("probe.log")), 1)
        self.assertEqual(open(os.path.join(self.d, "cache")).read().strip(), "40000")

    def test_already_connected_offline_one_round_only(self):  # review item 5
        self.w("cache", "39999\n")
        self.w("probe", "39999")
        self.w("dev", "127.0.0.1:39999\toffline")
        self.w("good", "1")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(self.log("probe.log")), 1)
        self.assertEqual(self.log("adb.log").count("-P 5038 disconnect 127.0.0.1:39999"), 1)

    def test_connect_timeout_no_pairing_hint(self):  # review item 7
        r = self.run_tool("shell", "id", FAKE_CONNECT_SLEEP="30", F8_ADB_SHORT_TIMEOUT="4")
        self.assertEqual(r.returncode, 1)
        self.assertIn("timed out", r.stderr)
        self.assertNotIn("pair", r.stderr)

    def test_status_endpoint_from_serial_without_cache(self):  # review item 8
        addr = self.listener("127.0.0.1:40000\tdevice\n")
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=addr)
        self.assertIn("endpoint=127.0.0.1:40000 ", r.stdout)

    def test_devices_error_exit_is_not_connected(self):
        self.w("dev", "127.0.0.1:40000\tdevice")
        r = self.run_tool("shell", "id", FAKE_DEVICES_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("OUT:", r.stdout)

    def test_probe_error_exit_means_no_endpoint(self):
        r = self.run_tool("shell", "id", FAKE_PROBE_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no endpoint", r.stderr)
        self.assertEqual(self.log("adb.log"), [])

    def test_probe_non_number_means_no_endpoint(self):
        self.w("probe", "not-a-port")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no endpoint", r.stderr)
        self.assertFalse([l for l in self.log("adb.log") if "connect" in l])

    def test_probe_noise_before_port(self):
        self.w("probe", "scanning...\n40000")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("-P 5038 connect 127.0.0.1:40000", self.log("adb.log"))

    def test_cached_unauthorized_not_connected_again(self):
        self.w("cache", "40000\n")
        self.w("dev", "127.0.0.1:40000\tunauthorized")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertIn("needs re-pairing", r.stderr)
        self.assertFalse([l for l in self.log("adb.log") if "connect" in l])

    def test_unauthorized_after_connect(self):
        self.w("connect_state", "unauthorized")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertIn("needs re-pairing", r.stderr)
        self.assertEqual(len(self.log("probe.log")), 1)

    def test_other_connect_failure_not_blamed_on_pairing(self):
        self.w("connect_out", "error: protocol fault")
        r = self.run_tool("shell", "id")
        self.assertEqual(r.returncode, 1)
        self.assertIn("failed", r.stderr)
        self.assertNotIn("pair", r.stderr)

    def test_status_server_error_answer(self):
        addr = self.listener("127.0.0.1:40000\tdevice\n", status=b"FAIL")
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=addr)
        self.assertEqual(r.returncode, 1)
        self.assertIn("connected=no", r.stdout)

    def test_status_offline_phone(self):
        addr = self.listener("127.0.0.1:40000\toffline\n")
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=addr)
        self.assertEqual(r.returncode, 1)
        self.assertIn("connected=no", r.stdout)

    def test_status_ignores_other_local_port(self):
        self.w("cache", "40000\n")
        addr = self.listener("127.0.0.1:41111\tdevice\n")
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=addr)
        self.assertEqual(r.returncode, 1)
        self.assertIn("serial=none connected=no", r.stdout)

    def test_passthrough_timeout_exit_124(self):
        self.w("dev", "127.0.0.1:40000\tdevice")
        r = self.run_tool("shell", "sleep", F8_ADB_TIMEOUT="0.5", FAKE_SLEEP="5")
        self.assertEqual(r.returncode, 124)

    def together(self, *offsets, **env):
        """Start one `shell id` per offset (seconds); returns their (exit code, stderr)."""
        ps = []
        for o in offsets:
            time.sleep(o)
            ps.append(subprocess.Popen([sys.executable, "-B", TOOL, "shell", "id"], env=self.tool_env(**env),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
        return [(p.returncode, err) for p, (_, err) in [(p, p.communicate(timeout=60)) for p in ps]]

    def test_sessions_starting_together_all_connect(self):  # review of #188, M1
        for cache in (None, "40000\n", "39999\n"):
            for name in ("dev", "cache", "adb.log"):
                if os.path.exists(os.path.join(self.d, name)):
                    os.remove(os.path.join(self.d, name))
            if cache:
                self.w("cache", cache)
            res = self.together(0, 0.4, 0.1, FAKE_HANDSHAKE="1")
            self.assertEqual([c for c, _ in res], [0, 0, 0], (cache, res))
            self.assertEqual(self.log("adb.log").count("-P 5038 connect 127.0.0.1:40000"), 1, cache)
            self.assertFalse([l for l in self.log("adb.log") if "disconnect" in l], cache)

    def test_pending_connection_of_plain_adb_is_waited_for(self):  # review of #188, M1
        self.w("cache", "40000\n")
        self.w("dev", "127.0.0.1:40000\tconnecting")
        t = threading.Timer(1, self.w, ("dev", "127.0.0.1:40000\tdevice"))
        t.start()
        self.addCleanup(t.join)
        r = self.run_tool("shell", "id", F8_ADB_SETTLE="20")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse([l for l in self.log("adb.log") if "disconnect" in l])

    def test_no_answer_from_devices_changes_nothing(self):  # review of #188, M1
        self.w("cache", "40000\n")
        self.w("dev", "127.0.0.1:40000\tdevice")
        r = self.run_tool("shell", "id", FAKE_DEVICES_RC="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no answer", r.stderr)
        self.assertFalse([l for l in self.log("adb.log") if "connect" in l])

    def test_lock_wait_is_bounded(self):
        with open(os.path.join(self.d, "cache.lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            r = self.run_tool("shell", "id", F8_ADB_LOCK_WAIT="0.3")
            self.assertEqual(r.returncode, 1)
            self.assertIn("another f8-adb", r.stderr)
            self.assertEqual(self.log("adb.log"), [])
            self.w("cache", "40000\n")  # already connected: no lock needed
            self.w("dev", "127.0.0.1:40000\tdevice")
            self.assertEqual(self.run_tool("shell", "id", F8_ADB_LOCK_WAIT="0.3").returncode, 0)

    def test_signal_ends_adb_too(self):  # review of #188, M2
        self.w("cache", "40000\n")
        self.w("dev", "127.0.0.1:40000\tdevice")
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            p = subprocess.Popen([sys.executable, "-B", TOOL, "logcat"], env=self.tool_env(FAKE_SLEEP="60"),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            pid = os.path.join(self.d, "pid")
            end = time.time() + 30
            while not (os.path.exists(pid) and open(pid).read()) and time.time() < end:
                time.sleep(0.05)
            child = int(open(pid).read())
            os.remove(pid)
            p.send_signal(sig)
            self.assertNotEqual(p.wait(timeout=30), 0)
            end = time.time() + 10
            while alive(child) and time.time() < end:
                time.sleep(0.05)
            self.assertFalse(alive(child), sig)

    def test_command_keeps_default_signals(self):  # review of #188, N1: `f8-adb logcat | head -1` must end
        fake = os.path.join(self.d, "sh-adb")  # not Python, which ignores SIGPIPE itself
        self.w("sh-adb", '#!/bin/sh\n[ "$3" = devices ] && printf "127.0.0.1:40000\\tdevice\\n" && exit\n'
                         'grep SigIgn /proc/self/status\n')
        os.chmod(fake, 0o755)
        self.w("cache", "40000\n")
        r = self.run_tool("logcat", F8_ADB_BIN=fake)
        self.assertEqual(r.returncode, 0, r.stderr)
        ignored = int(r.stdout.split()[1], 16)
        for n in (signal.SIGPIPE, signal.SIGXFSZ):
            self.assertFalse(ignored >> (n - 1) & 1, n)

    def test_command_stays_in_the_foreground_group(self):  # an interactive `shell` needs the terminal
        self.w("dev", "127.0.0.1:40000\tdevice")
        self.assertEqual(self.run_tool("shell").returncode, 0)
        self.assertEqual(int(open(os.path.join(self.d, "pgrp")).read()), os.getpgrp())

    def test_server_words_and_unknown_options_refused(self):  # review of #188, m1
        for args in (("nodaemon", "-P", "15039", "shell", "id"), ("server", "-H", "192.0.2.10"), ("fork-server", "x"),
                     ("--reply-fd", "1", "-s", "other", "shell", "id"), ("--exit-on-write-error", "nodaemon", "-P", "1")):
            r = self.run_tool(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertEqual(self.log("adb.log"), [], args)

    def test_corrupt_cache_is_probed_again(self):  # review of #188, m4
        for bad in (b"\xff\xfe", b"abc\n", b""):
            with open(os.path.join(self.d, "cache"), "wb") as f:
                f.write(bad)
            r = self.run_tool("shell", "id")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(open(os.path.join(self.d, "cache")).read().strip(), "40000")

    def test_done_says_when_it_failed(self):  # review of #188, m3
        r = self.run_tool("--done", F8_ADB_BIN=os.path.join(self.d, "nope"))
        self.assertEqual(r.returncode, 1)

    def test_key_home_and_default_status_server(self):  # review of #188, m5
        self.run_tool("shell", "id")
        home = "/data/data/com.termux/files/home"
        self.assertEqual(set(self.log("home.log")), {home if os.path.isdir(home) else os.environ["HOME"]})
        e = self.tool_env()
        e.pop("F8_ADB_STATUS_ADDR", None)
        code = "import runpy, sys; print(runpy.run_path(sys.argv[1])['STATUS_ADDR'])"
        r = subprocess.run([sys.executable, "-B", "-c", code, TOOL], env=e, capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "127.0.0.1:5038")

    def test_missing_adb_is_one_line_error(self):
        r = self.run_tool("shell", "id", F8_ADB_BIN=os.path.join(self.d, "nope"))
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.startswith("f8-adb: cannot run"), r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_help(self):
        r = self.run_tool("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--done", r.stdout)
        self.assertIn("guard hook judges `f8-adb` like `adb -P 5038`", r.stdout)
        self.assertNotIn("Do not install", r.stdout)
        self.assertEqual(self.log("adb.log"), [])


if __name__ == "__main__":
    unittest.main()
