"""Offline tests for termux-shortcuts/"F8 工作站": python3 -B core-src/f8-tools/test_f8_workstation_widget.py"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WIDGET = os.path.join(HERE, "termux-shortcuts", "F8 工作站")

# Every fake tool appends its own name to calls.log; termux-dialog prints the JSON in $FAKE_DIALOG and exits
# with $FAKE_DIALOG_RC; f8-pulse-restart exits with $FAKE_PULSE_RC.
FAKE = '#!/bin/bash\necho "$(basename "$0") $*" >> "$FAKE_DIR/calls.log"\n'


class WidgetTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="f8-widget-")
        self.bin = os.path.join(self.d, "bin")
        self.proc = os.path.join(self.d, "proc")
        os.makedirs(self.bin)
        os.makedirs(self.proc)
        for name in ("f8-auto", "f8desk", "f8stop", "termux-toast"):
            self.tool(name, FAKE)
        self.tool("f8-pulse-restart", FAKE + 'exit "${FAKE_PULSE_RC:-0}"\n')
        self.tool("termux-dialog", FAKE + 'printf "%s" "$FAKE_DIALOG"\nexit "${FAKE_DIALOG_RC:-0}"\n')
        os.symlink(shutil.which("jq"), os.path.join(self.bin, "jq"))

    def tearDown(self):
        shutil.rmtree(self.d)

    def tool(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, 0o755)

    def process(self, pid, comm):
        os.makedirs(os.path.join(self.proc, str(pid)))
        with open(os.path.join(self.proc, str(pid), "comm"), "w") as f:
            f.write(comm + "\n")

    def run_widget(self, dialog="", dialog_rc=0, pulse_rc=0):
        env = dict(os.environ, F8_BIN=self.bin, F8_PROC=self.proc, FAKE_DIR=self.d, FAKE_DIALOG=dialog,
                   FAKE_DIALOG_RC=str(dialog_rc), FAKE_PULSE_RC=str(pulse_rc))
        r = subprocess.run(["bash", WIDGET], env=env, capture_output=True, text=True, timeout=20)
        self.stderr = r.stderr
        log = os.path.join(self.d, "calls.log")
        calls = []
        if os.path.exists(log):
            with open(log) as f:
                calls = f.read().split("\n")[:-1]
        return r.returncode, [c.split(" ")[0] for c in calls], calls

    def test_not_running_opens_through_f8_auto(self):
        self.process(100, "bash")
        self.assertEqual(self.run_widget()[1], ["f8-auto"])

    def test_truncated_name_is_not_the_session(self):
        # "xfce4-s" is what Termux pgrep shows; only the exact comm counts as running.
        self.process(100, "xfce4-s")
        self.assertEqual(self.run_widget()[1], ["f8-auto"])

    def test_process_that_just_ended_prints_nothing(self):
        # A comm file that the glob lists but cannot be opened: what a process ending mid-scan looks like.
        os.makedirs(os.path.join(self.proc, "100"))
        os.symlink("/nonexistent/comm", os.path.join(self.proc, "100", "comm"))
        self.process(200, "xfce4-session")
        r = self.run_widget('{"code":0,"index":1}')
        self.assertEqual((r[1], self.stderr), (["termux-dialog", "f8stop"], ""))

    def test_running_offers_three_choices(self):
        self.process(100, "xfce4-session")
        _, names, calls = self.run_widget('{"code":0,"index":0}')
        self.assertEqual(names, ["termux-dialog", "f8desk"])
        self.assertIn("切到桌面,關閉桌面,重啟音訊", calls[0])

    def test_running_close(self):
        self.process(100, "xfce4-session")
        self.assertEqual(self.run_widget('{"code":0,"index":1}')[1], ["termux-dialog", "f8stop"])

    def test_running_restart_audio_ok(self):
        self.process(100, "xfce4-session")
        rc, names, calls = self.run_widget('{"code":0,"index":2}')
        self.assertEqual((rc, names), (0, ["termux-dialog", "f8-pulse-restart", "termux-toast"]))
        self.assertIn("音訊已重啟", calls[-1])

    def test_running_restart_audio_failure_is_reported(self):
        self.process(100, "xfce4-session")
        rc, names, calls = self.run_widget('{"code":0,"index":2}', pulse_rc=1)
        self.assertEqual((rc, names), (1, ["termux-dialog", "f8-pulse-restart", "termux-toast"]))
        self.assertIn("音訊重啟失敗", calls[-1])

    def test_running_cancel_does_nothing(self):
        self.process(100, "xfce4-session")
        # Cancelled, cancelled with a stale index, an index past the last choice, and termux-dialog failing.
        for dialog, rc in (('{"code":-2,"index":-1}', 0), ('{"code":-2,"index":1}', 0), ('{"code":0,"index":3}', 0),
                           ("", 1)):
            with self.subTest(dialog=dialog):
                if os.path.exists(os.path.join(self.d, "calls.log")):
                    os.remove(os.path.join(self.d, "calls.log"))
                code, names, _ = self.run_widget(dialog, dialog_rc=rc)
                self.assertEqual((code, names), (0, ["termux-dialog"]))


if __name__ == "__main__":
    unittest.main()
