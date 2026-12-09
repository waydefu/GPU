"""Offline tests for local-bin/f8-adb: python3 -B core-src/f8-tools/test_f8_adb.py"""
import os
import socket
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "local-bin", "f8-adb")

# Fake adb: logs argv; `devices` lists $FAKE_DEV (file); `connect` succeeds only for $FAKE_GOOD port.
FAKE_ADB = r'''#!/usr/bin/env python3
import os, sys
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
open(d + "/adb.log", "a").write(" ".join(a) + "\n")
rest = a[2:] if a[:1] == ["-P"] else a
if rest[:1] == ["-s"]:
    rest = rest[2:]
if rest[:1] == ["devices"]:
    print("List of devices attached")
    if os.path.exists(d + "/dev"):
        print(open(d + "/dev").read().strip())
elif rest[:1] == ["connect"]:
    port = rest[1].split(":")[1]
    if port == open(d + "/good").read().strip():
        open(d + "/dev", "w").write("127.0.0.1:%s\tdevice" % port)
        print("connected to " + rest[1])
    else:
        print("failed to connect to " + rest[1])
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
        return r

    def test_already_connected(self):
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
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", 5038))
        except OSError:
            self.skipTest("5038 in use on this machine")
        s.close()  # nothing listens now
        r = self.run_tool("--status")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.log("adb.log"), [])
        self.assertIn("connected=no", r.stdout)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)

    def test_status_connected(self):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", 5038))
        except OSError:
            self.skipTest("5038 in use on this machine")
        s.listen(1)
        try:
            self.w("dev", "127.0.0.1:40000\tdevice")
            r = self.run_tool("--status")
        finally:
            s.close()
        self.assertEqual(r.returncode, 0)
        self.assertIn("serial=127.0.0.1:40000 connected=yes", r.stdout)

    def test_foreign_port_rejected(self):
        for args, env in ((("-P", "5037", "devices"), {}), (("-L", "tcp:5038", "devices"), {}),
                          (("devices",), {"ANDROID_ADB_SERVER_PORT": "5037"})):
            r = self.run_tool(*args, **env)
            self.assertEqual(r.returncode, 2)
            self.assertIn("5038", r.stderr)
            self.assertEqual(self.log("adb.log"), [])
            self.assertEqual(self.log("probe.log"), [])

    def test_help(self):
        r = self.run_tool("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--done", r.stdout)
        self.assertEqual(self.log("adb.log"), [])


if __name__ == "__main__":
    unittest.main()
