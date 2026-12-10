#!/usr/bin/env python3
"""Offline tests for f8-notify.py. Run: python3 -B core-src/claude-hooks/test_f8_notify.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f8-notify.py")


class NotifyTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.out = os.path.join(self.t, "argv.json")
        self.fake = os.path.join(self.t, "notify")
        with open(self.fake, "w") as fh:  # records its argv as JSON
            fh.write(f"#!{sys.executable}\nimport json,sys\njson.dump(sys.argv[1:],open({self.out!r},'w'))\n")
        os.chmod(self.fake, 0o755)
        self.addCleanup(shutil.rmtree, self.t, True)

    def run_hook(self, payload, **env):
        e = dict(os.environ, F8_NOTIFY_CMD=self.fake)
        e.pop("F8_NOTIFY_SKIP", None)
        e.pop("F8_NOTIFY_MIN_TURN_S", None)
        e["F8_LEDGER_DIR"] = self.t
        e.update(env)
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        if os.path.exists(self.out):
            os.unlink(self.out)
        p = subprocess.run([sys.executable, "-I", HOOK], input=raw, capture_output=True, text=True, env=e, timeout=10)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        for _ in range(30):  # the notifier is detached
            if os.path.exists(self.out):
                time.sleep(0.05)
                with open(self.out) as fh:
                    return json.load(fh)
            time.sleep(0.05)
        return None

    def ledger(self, *rows):
        with open(os.path.join(self.t, "resources.jsonl"), "w") as fh:
            for r in rows:
                fh.write(r if isinstance(r, str) else json.dumps(r))
                fh.write("\n")

    def prompt_row(self, sid, age):
        return {"ts": int(time.time() - age), "session": sid, "event": "UserPromptSubmit"}

    STOP = {"session_id": "abc-123-def", "cwd": "/root/projects/waydefu-GPU/", "hook_event_name": "Stop",
            "stop_hook_active": False, "last_assistant_message": "SECRET reply text", "transcript_path": "/nonexistent"}

    def test_stop_long_turn_is_reported_with_fixed_text(self):
        self.ledger(self.prompt_row("abc-123-def", 120))
        a = self.run_hook(self.STOP)
        self.assertEqual(a, ["--id", "f8-claude-abc123def", "--group", "f8-claude", "--title",
                             "Claude Code · waydefu-GPU", "--content", "這一輪結束了"])
        self.assertNotIn("SECRET", json.dumps(a))

    def test_stop_short_turn_is_not_reported(self):
        self.ledger(self.prompt_row("abc-123-def", 120), self.prompt_row("abc-123-def", 3))
        self.assertIsNone(self.run_hook(self.STOP))
        # the threshold is adjustable, and 0 turns the check off
        self.assertIsNotNone(self.run_hook(self.STOP, F8_NOTIFY_MIN_TURN_S="2"))
        self.assertIsNotNone(self.run_hook(self.STOP, F8_NOTIFY_MIN_TURN_S="0"))
        self.assertIsNone(self.run_hook(self.STOP, F8_NOTIFY_MIN_TURN_S="junk"))  # falls back to the default

    def test_stop_uses_only_its_own_sessions_prompt(self):
        # another session's fresh prompt must not silence this one; this session's last prompt is old
        self.ledger(self.prompt_row("abc-123-def", 300), self.prompt_row("other", 1),
                    {"ts": int(time.time()), "session": "abc-123-def", "event": "Stop"})
        self.assertIsNotNone(self.run_hook(self.STOP))

    def test_stop_without_usable_ledger_is_reported(self):
        self.assertIsNotNone(self.run_hook(self.STOP))  # no ledger file
        self.ledger("not json UserPromptSubmit", '["UserPromptSubmit"]',
                    {"ts": "soon", "session": "abc-123-def", "event": "UserPromptSubmit"},
                    {"ts": True, "session": "abc-123-def", "event": "UserPromptSubmit"})
        self.assertIsNotNone(self.run_hook(self.STOP))
        # rows json cannot digest must not silence it either: a huge integer, a deeply nested value
        self.ledger('{"ts":' + "9" * 400 + ',"session":"abc-123-def","event":"UserPromptSubmit"}')
        self.assertIsNotNone(self.run_hook(self.STOP))
        self.ledger(self.prompt_row("abc-123-def", 300), "[" * 200000 + '"UserPromptSubmit"')
        self.assertIsNotNone(self.run_hook(self.STOP))
        self.ledger(self.prompt_row("abc-123-def", -600))  # clock went backwards: unknown, so report
        self.assertIsNotNone(self.run_hook(self.STOP))

    def test_stop_reads_the_ledger_tail(self):
        pad = [{"ts": 1, "session": "other", "event": "Stop", "pad": "x" * 1000}] * 300  # more than 256 KiB
        self.ledger(*pad, self.prompt_row("abc-123-def", 3))  # fresh prompt at the end of a big ledger
        self.assertIsNone(self.run_hook(self.STOP))
        self.ledger(self.prompt_row("abc-123-def", 3), *pad)  # outside the tail: unknown, so report
        self.assertIsNotNone(self.run_hook(self.STOP))

    def test_stop_counts_background_tasks(self):
        a = self.run_hook(dict(self.STOP, background_tasks=[{"id": "x; rm"}, {"id": "y"}]))
        self.assertEqual(a[a.index("--content") + 1], "這一輪結束了（背景還有 2 項在跑）")
        a = self.run_hook(dict(self.STOP, background_tasks="many"))
        self.assertEqual(a[a.index("--content") + 1], "這一輪結束了")

    def test_stop_failure_reports_the_error_type_even_after_a_short_turn(self):
        self.ledger(self.prompt_row("abc-123-def", 1))
        a = self.run_hook({"session_id": "abc-123-def", "hook_event_name": "StopFailure", "error": "rate_limit"})
        self.assertEqual(a[a.index("--content") + 1], "這一輪因錯誤中斷（rate_limit）")
        a = self.run_hook({"hook_event_name": "StopFailure", "error": "a b;$(c)\n" + "x" * 100})
        self.assertEqual(a[a.index("--content") + 1], "這一輪因錯誤中斷（abc" + "x" * 37 + "）")
        a = self.run_hook({"hook_event_name": "StopFailure", "error": "請把密碼 evil 例子"})  # ASCII identifier only
        self.assertEqual(a[a.index("--content") + 1], "這一輪因錯誤中斷（evil）")
        a = self.run_hook({"hook_event_name": "StopFailure", "error": 5})
        self.assertEqual(a[a.index("--content") + 1], "這一輪因錯誤中斷")

    def test_forwards_permission_prompt(self):
        a = self.run_hook({"session_id": "abc-123-def", "cwd": "/root/projects/waydefu-GPU",
                           "hook_event_name": "Notification", "notification_type": "permission_prompt",
                           "message": "Claude needs your permission to use Bash"})
        self.assertEqual(a, ["--id", "f8-claude-abc123def", "--group", "f8-claude", "--title",
                             "Claude Code · waydefu-GPU", "--content", "Claude needs your permission to use Bash"])

    def test_untrusted_message_is_one_argv_element(self):
        a = self.run_hook({"notification_type": "idle_prompt", "message": "a; rm -rf ~ $(x) `y`\n\nz"})
        self.assertEqual(a[a.index("--content") + 1], "a; rm -rf ~ $(x) `y` z")
        self.assertEqual(a[a.index("--title") + 1], "Claude Code")

    def test_long_message_truncated(self):
        a = self.run_hook({"notification_type": "agent_completed", "message": "x" * 1000})
        self.assertEqual(len(a[a.index("--content") + 1]), 300)

    def test_empty_message_gets_placeholder(self):
        a = self.run_hook({"notification_type": "idle_prompt", "message": ""})
        self.assertEqual(a[a.index("--content") + 1], "(no message)")

    def test_skipped_types(self):
        for kind in ("auth_success", "computer_use_enter", "quota_auto_switch"):
            self.assertIsNone(self.run_hook({"notification_type": kind, "message": "m"}), kind)

    def test_skip_override(self):
        self.assertIsNone(self.run_hook({"notification_type": "idle_prompt", "message": "m"}, F8_NOTIFY_SKIP="idle_prompt"))
        self.assertIsNotNone(self.run_hook({"notification_type": "auth_success", "message": "m"}, F8_NOTIFY_SKIP=""))
        self.assertIsNotNone(self.run_hook({"notification_type": "quota_auto_switch", "message": "m"}, F8_NOTIFY_SKIP=""))
        self.assertIsNone(self.run_hook({"notification_type": "agent_done_x", "message": "m"}, F8_NOTIFY_SKIP="agent_done*"))

    def test_bad_input_and_missing_notifier_are_silent(self):
        for raw in ("not json", "[1,2]", "", '{"message": 5}'):
            self.run_hook(raw)
        self.assertIsNone(self.run_hook({"notification_type": "idle_prompt", "message": "m"},
                                        F8_NOTIFY_CMD=os.path.join(self.t, "missing")))

    def test_red_control_notifier_actually_runs(self):
        # the harness must be able to see a call, or every "not called" assertion above is meaningless
        self.assertIsNotNone(self.run_hook({"notification_type": "idle_prompt", "message": "m"}))


if __name__ == "__main__":
    unittest.main()
