#!/usr/bin/env python3
"""Claude Code Notification / Stop / StopFailure hook: tell the Android notification shade (termux-notification).

Notification: Claude Code wants the user (a permission prompt, a question, an idle wait, a finished agent); its
message is forwarded. The desktop app was never seen raising it (2026-12-10: 129 turn ends, 76 followed by more than
90 s of silence, no Notification event), so the end of a turn is reported from Stop and StopFailure instead.
Stop / StopFailure: the main session ended its turn. The text is a fixed phrase (plus the number of background tasks
still running, or the error type); the transcript and the last reply are never read or forwarded. A turn that ended
less than MIN_TURN_S after the user's prompt is not reported: the user is still looking at the screen. The prompt time
comes from the resource ledger f8-resource-sample.sh writes on UserPromptSubmit (its rows can be up to ~3 s late);
no row for the session in the ledger tail means a long turn, which is reported.
The phone shows one notification per session, replaced by the next one (--id), so a long run never stacks dozens.

Prints nothing and always exits 0: a notice that cannot be shown must never change what the session does.
termux-notification talks to the Termux:API app and can take a second or more, so it runs detached.

Environment (tests):
  F8_NOTIFY_CMD   notifier to run (default: Termux's termux-notification); missing or not executable: skip
  F8_NOTIFY_SKIP  comma-separated notification types not to forward, `x*` = prefix (default below); empty: forward all
  F8_NOTIFY_MIN_TURN_S  shortest turn (seconds) whose end is reported (default 15); 0: report every turn end
  F8_LEDGER_DIR   directory of resources.jsonl (same variable as f8-resource-sample.sh)
"""
import json
import os
import subprocess
import sys
import time

CMD = "/data/data/com.termux/files/usr/bin/termux-notification"
# Not about the user being needed: sign-in success and computer-use state changes.
SKIP = "auth_success,computer_use_enter,computer_use_exit,quota_auto*"  # "x*" = prefix
MAX = 300
MIN_TURN_S = 15
LEDGER_DIR = "/root/.local/share/f8-ledger"
TAIL = 256 << 10  # ledger bytes searched for the session's last prompt (about 1000 rows)


def turn_seconds(sid):
    """Seconds since this session's last UserPromptSubmit row in the ledger tail; None when unknown."""
    try:
        with open(os.path.join(os.environ.get("F8_LEDGER_DIR", LEDGER_DIR), "resources.jsonl"), "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - TAIL))
            lines = fh.read().split(b"\n")
    except OSError:
        return None
    for raw in reversed(lines):
        if b"UserPromptSubmit" not in raw:
            continue
        try:
            r = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict) and r.get("event") == "UserPromptSubmit" and r.get("session") == sid:
            ts = r.get("ts")
            if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not 0 < ts < 1e11:
                return None
            return time.time() - ts
    return None


def stop_text(d, event, sid):
    """Fixed text for a turn end, or None when it is not worth a notification."""
    if event == "StopFailure":
        err = d.get("error") if isinstance(d.get("error"), str) else ""
        err = "".join(c for c in err if c.isascii() and (c.isalnum() or c in "_.:-"))[:40]
        return "這一輪因錯誤中斷" + (f"（{err}）" if err else "")
    try:
        least = float(os.environ.get("F8_NOTIFY_MIN_TURN_S", MIN_TURN_S))
    except ValueError:
        least = MIN_TURN_S
    if least > 0:
        took = turn_seconds(sid)
        if took is not None and 0 <= took < least:
            return None
    bg = d.get("background_tasks")
    n = len(bg) if isinstance(bg, list) else 0
    return "這一輪結束了" + (f"（背景還有 {n} 項在跑）" if n else "")


def main():
    try:
        d = json.loads(sys.stdin.read(1 << 20))
    except Exception:
        return
    if not isinstance(d, dict):
        return
    cmd = os.environ.get("F8_NOTIFY_CMD", CMD)
    if not (os.path.isfile(cmd) and os.access(cmd, os.X_OK)):
        return
    event = d.get("hook_event_name") if isinstance(d.get("hook_event_name"), str) else ""
    sid = d.get("session_id") if isinstance(d.get("session_id"), str) else ""
    if event in ("Stop", "StopFailure"):
        msg = stop_text(d, event, sid)
        if msg is None:
            return
    else:
        kind = d.get("notification_type") if isinstance(d.get("notification_type"), str) else ""
        skip = os.environ.get("F8_NOTIFY_SKIP", SKIP)
        for w in filter(None, skip.split(",")):
            if kind and (kind == w or (w.endswith("*") and kind.startswith(w[:-1]))):
                return
        msg = d.get("message") if isinstance(d.get("message"), str) else ""
        msg = " ".join(msg.split())[:MAX] or "(no message)"  # never empty: an empty --content makes it wait 3 s on stdin
    cwd = d.get("cwd") if isinstance(d.get("cwd"), str) else ""
    title = "Claude Code" + (f" · {os.path.basename(cwd.rstrip('/'))}" if cwd.strip("/") else "")
    nid = "f8-claude-" + ("".join(c for c in sid if c.isalnum())[:12] or "0")
    # argv only, no shell: the message is untrusted text
    subprocess.Popen([cmd, "--id", nid, "--group", "f8-claude", "--title", title, "--content", msg],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
