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

    def transcript(self, *rows, name="t.jsonl"):
        p = os.path.join(self.t, name)
        with open(p, "w") as fh:
            for r in rows:
                fh.write(r if isinstance(r, str) else json.dumps(r, ensure_ascii=False))
                fh.write("\n")
        return p

    @staticmethod
    def titled(name):
        return {"type": "custom-title", "customTitle": name, "sessionId": "abc-123-def"}

    @staticmethod
    def content(a):
        return a[a.index("--content") + 1]

    @staticmethod
    def title(a):
        return a[a.index("--title") + 1]

    def test_stop_long_turn_is_reported_with_the_reply(self):
        self.ledger(self.prompt_row("abc-123-def", 120))
        a = self.run_hook(self.STOP)
        self.assertEqual(a, ["--id", "f8-claude-abc123def", "--group", "f8-claude", "--title",
                             "Claude Code · waydefu-GPU", "--content", "SECRET reply text"])

    def test_plain_mode_never_forwards_the_reply_or_reads_the_transcript(self):
        p = self.transcript(self.titled("待辦事項清單"))
        a = self.run_hook(dict(self.STOP, transcript_path=p, cwd="/r/GPU/.claude/worktrees/w1"), F8_NOTIFY_PLAIN="1")
        self.assertEqual((self.title(a), self.content(a)), ("Claude Code · w1", "這一輪結束了"))
        self.assertNotIn("SECRET", json.dumps(a))
        self.assertNotIn("待辦", json.dumps(a, ensure_ascii=False))
        a = self.run_hook(dict(self.STOP, transcript_path=p), F8_NOTIFY_PLAIN="yes")  # only "1" switches it on
        self.assertEqual(self.title(a), "Claude Code · 待辦事項清單")

    def test_title_is_the_chat_name_from_the_transcript_tail(self):
        p = self.transcript({"type": "user", "message": "x"}, self.titled("舊名字"), {"type": "assistant"},
                            self.titled("待辦事項清單"), {"type": "assistant", "customTitle": "not a title record"})
        a = self.run_hook(dict(self.STOP, transcript_path=p))
        self.assertEqual(self.title(a), "Claude Code · 待辦事項清單")
        # the name is untrusted: one line, printable, capped
        p = self.transcript(self.titled("a\nb\x1b[31m\t" + "長" * 100))
        t = self.title(self.run_hook(dict(self.STOP, transcript_path=p)))
        self.assertTrue(t.startswith("Claude Code · a b [31m 長"), t)
        self.assertEqual(len(t), len("Claude Code · ") + 40)
        self.assertTrue(t.endswith("…"))

    def test_title_falls_back_to_the_folder(self):
        for rows in ([], ["not json \"custom-title\"", '{"type": "custom-title", "customTitle": 5}',
                          {"type": "custom-title", "customTitle": " \n "}]):
            p = self.transcript(*rows)
            self.assertEqual(self.title(self.run_hook(dict(self.STOP, transcript_path=p))), "Claude Code · waydefu-GPU")
        # a missing file, a path that is not a transcript, a linked worktree
        a = self.run_hook(dict(self.STOP, transcript_path=os.path.join(self.t, "gone.jsonl")))
        self.assertEqual(self.title(a), "Claude Code · waydefu-GPU")
        p = self.transcript(self.titled("x"), name="t.txt")
        self.assertEqual(self.title(self.run_hook(dict(self.STOP, transcript_path=p))), "Claude Code · waydefu-GPU")
        a = self.run_hook(dict(self.STOP, cwd="/root/projects/waydefu-GPU/.claude/worktrees/vibrant-lehmann-393d71"))
        self.assertEqual(self.title(a), "Claude Code · waydefu-GPU")

    def test_title_record_outside_the_tail_is_not_found(self):
        pad = [{"type": "assistant", "pad": "x" * 1000}] * 300  # more than 256 KiB
        p = self.transcript(self.titled("遠方"), *pad)
        self.assertEqual(self.title(self.run_hook(dict(self.STOP, transcript_path=p))), "Claude Code · waydefu-GPU")
        p = self.transcript(*pad, self.titled("近處"))
        self.assertEqual(self.title(self.run_hook(dict(self.STOP, transcript_path=p))), "Claude Code · 近處")

    def test_title_on_notification_and_failure_too(self):
        p = self.transcript(self.titled("待辦事項清單"))
        a = self.run_hook({"notification_type": "idle_prompt", "message": "m", "transcript_path": p})
        self.assertEqual(self.title(a), "Claude Code · 待辦事項清單")
        a = self.run_hook({"hook_event_name": "StopFailure", "error": "rate_limit", "transcript_path": p,
                           "last_assistant_message": "SECRET"})
        self.assertEqual((self.title(a), self.content(a)), ("Claude Code · 待辦事項清單", "這一輪因錯誤中斷（rate_limit）"))

    def reply(self, text, **env):
        return self.content(self.run_hook(dict(self.STOP, last_assistant_message=text), **env))

    def test_reply_first_sentence(self):
        self.assertEqual(self.reply("PR #225 已合併。接著部署兩個檔。\n\n細節如下"), "PR #225 已合併。")
        self.assertEqual(self.reply("## 結論\n\n**已部署**，[PR](https://x/1) 的 `f8-ship` 改好了！後面"),
                         "已部署，PR 的 f8-ship 改好了！")
        self.assertEqual(self.reply("```bash\nrm -rf x\n```\n| a | b |\n|---|---|\n---\n- 第一點；第二點"), "第一點；第二點")
        self.assertEqual(self.reply("沒有句號的一行\n第二行"), "沒有句號的一行")
        self.assertEqual(self.reply("# 只有標題\n## 也是標題"), "這一輪結束了")
        s = self.reply("長" * 200)
        self.assertEqual((len(s), s[-1]), (80, "…"))
        self.assertEqual(self.reply("a\x1b[2J\x07b。"), "a [2J b。")

    def test_reply_ending_with_a_question_waits_for_the_user(self):
        self.assertEqual(self.reply("PR #225 已合併。\n\n要部署新的 f8-ship 嗎？"), "等你決定：要部署新的 f8-ship 嗎？")
        self.assertEqual(self.reply("Done.\n\n**Ship it?**"), "等你決定：Ship it?")
        q = self.reply("結論。\n" + "問" * 200 + "？")
        self.assertTrue(q.startswith("等你決定：問") and q.endswith("…") and len(q) == 80, q)
        # a capped field may have lost its real ending: no question is assumed
        self.assertEqual(self.reply("結論。\n要嗎？… [+120 chars]"), "結論。")
        # a question in the middle is not the end of the turn
        self.assertEqual(self.reply("要嗎？我先做了。\n\n做完了"), "要嗎？")

    def test_long_hostile_reply_stays_fast(self):
        # last_assistant_message is not capped; unclosed brackets and whitespace runs made the regexes quadratic
        # (review of 325bbcb: 30 000 `[` took 4 s, 100 000 took 40 s, past the 5 s hook timeout)
        for text in ("[" * 100000, " " * 100000 + "…", "a" + " " * 100000 + "… [+5 chars]", "[" * 100000 + "？"):
            t = time.monotonic()
            self.assertIsNotNone(self.run_hook(dict(self.STOP, last_assistant_message=text)))
            self.assertLess(time.monotonic() - t, 2.5, text[:3])

    def test_long_reply_keeps_its_first_sentence_and_its_closing_question(self):
        body = "\n".join(["細節" * 50] * 300)  # about 30 000 characters
        self.assertEqual(self.reply("開頭結論。\n" + body), "開頭結論。")
        self.assertEqual(self.reply("開頭結論。\n" + body + "\n\n要合併嗎？"), "等你決定：要合併嗎？")
        q = self.reply("結論。\n" + "問" * 1000 + "？")  # a question line longer than the 400 characters kept
        self.assertTrue(q.startswith("等你決定：問") and len(q) == 80, q)

    def test_reply_with_background_tasks_and_without_text(self):
        a = self.run_hook(dict(self.STOP, last_assistant_message="完成。", background_tasks=[{}, {}]))
        self.assertEqual(self.content(a), "完成。（背景還有 2 項在跑）")
        for missing in ("", "```\ncode\n```", "   \n---\n", 5, None):
            self.assertEqual(self.reply(missing), "這一輪結束了", missing)
        a = self.run_hook({k: v for k, v in self.STOP.items() if k != "last_assistant_message"})
        self.assertEqual(self.content(a), "這一輪結束了")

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
        a = self.run_hook(dict(self.STOP, background_tasks=[{"id": "x; rm"}, {"id": "y"}]), F8_NOTIFY_PLAIN="1")
        self.assertEqual(a[a.index("--content") + 1], "這一輪結束了（背景還有 2 項在跑）")
        a = self.run_hook(dict(self.STOP, background_tasks="many"), F8_NOTIFY_PLAIN="1")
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

    def test_plain_mode_never_forwards_a_notification_message(self):
        want = {"permission_prompt": "等你同意一個動作", "idle_prompt": "在等你回覆", "elicitation_dialog": "等你回答一個問題",
                "agent_needs_input": "在等你回覆", "agent_completed": "背景工作結束了",
                "some_new_type": "有事要你看一下", "": "有事要你看一下"}
        p = self.transcript(self.titled("SECRET chat"))
        for kind, text in want.items():
            d = {"hook_event_name": "Notification", "notification_type": kind, "message": "SECRET rm -rf x",
                 "transcript_path": p, "cwd": "/r/GPU"}
            a = self.run_hook(d, F8_NOTIFY_PLAIN="1")
            self.assertEqual((self.title(a), self.content(a)), ("Claude Code · GPU", text), kind)
            self.assertNotIn("SECRET", " ".join(a))
            self.assertIn("SECRET rm -rf x", self.run_hook(d))  # without it the message is forwarded as before
        self.assertIsNone(self.run_hook({"notification_type": "auth_success", "message": "m"}, F8_NOTIFY_PLAIN="1"))
        a = self.run_hook({"notification_type": 5, "message": "SECRET"}, F8_NOTIFY_PLAIN="1")
        self.assertEqual(self.content(a), "有事要你看一下")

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
