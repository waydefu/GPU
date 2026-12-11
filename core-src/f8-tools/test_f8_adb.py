"""Offline tests for local-bin/f8-adb: python3 -B core-src/f8-tools/test_f8_adb.py"""
import os
import socket
import subprocess
import sys
import tempfile
import threading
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
rest = a[2:] if a[:1] == ["-P"] else a
if rest[:1] == ["-s"]:
    rest = rest[2:]
if rest[:1] == ["devices"]:
    print("List of devices attached")
    if os.path.exists(d + "/dev"):
        print(open(d + "/dev").read().strip())
elif rest[:1] == ["connect"]:
    time.sleep(float(os.environ.get("FAKE_CONNECT_SLEEP", "0")))
    port = rest[1].split(":")[1]
    listed = open(d + "/dev").read() if os.path.exists(d + "/dev") else ""
    if rest[1] + "\t" in listed:
        print("already connected to " + rest[1])
    elif port == open(d + "/good").read().strip():
        open(d + "/dev", "w").write("127.0.0.1:%s\tdevice" % port)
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
'''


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

    def run_tool(self, *args, **env):
        e = dict(os.environ, FAKE_DIR=self.d,
                 F8_ADB_BIN=os.path.join(self.d, "fake-adb"),
                 F8_ADB_PORT_BIN=os.path.join(self.d, "fake-probe"),
                 F8_ADB_CACHE=os.path.join(self.d, "cache"))
        e.pop("ANDROID_ADB_SERVER_PORT", None)
        e.update(env)
        r = subprocess.run([sys.executable, "-B", TOOL, *args], env=e, capture_output=True, text=True, timeout=60)
        for l in self.log("adb.log"):
            self.assertNotIn("5037", l)
            t = l.split()
            self.assertEqual(t[:2], ["-P", "5038"], l)
            self.assertEqual([x for x in t if x.startswith("-P")], ["-P"], l)
        return r

    def listener(self, payload):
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
                c.sendall(b"OKAY" + b"%04x" % len(body) + body)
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
        r = self.run_tool("shell", "id", FAKE_CONNECT_SLEEP="3", F8_ADB_SHORT_TIMEOUT="0.5")
        self.assertEqual(r.returncode, 1)
        self.assertIn("timed out", r.stderr)
        self.assertNotIn("pair", r.stderr)

    def test_status_endpoint_from_serial_without_cache(self):  # review item 8
        addr = self.listener("127.0.0.1:40000\tdevice\n")
        r = self.run_tool("--status", F8_ADB_STATUS_ADDR=addr)
        self.assertIn("endpoint=127.0.0.1:40000 ", r.stdout)

    def test_help(self):
        r = self.run_tool("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--done", r.stdout)
        self.assertIn("guard hook judges `f8-adb` like `adb -P 5038`", r.stdout)
        self.assertNotIn("Do not install", r.stdout)
        self.assertEqual(self.log("adb.log"), [])


if __name__ == "__main__":
    unittest.main()
