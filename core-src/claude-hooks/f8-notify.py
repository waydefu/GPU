#!/usr/bin/env python3
"""Claude Code Notification hook: forward the notice to the Android notification shade (termux-notification).

Fires when Claude Code wants the user (a permission prompt, a question, an idle wait, a finished agent). The phone
shows one notification per session, replaced by the next one (--id), so a long run never stacks dozens.

Prints nothing and always exits 0: a notice that cannot be shown must never change what the session does.
termux-notification talks to the Termux:API app and can take a second or more, so it runs detached.

Environment (tests):
  F8_NOTIFY_CMD   notifier to run (default: Termux's termux-notification); missing or not executable: skip
  F8_NOTIFY_SKIP  comma-separated notification types not to forward, `x*` = prefix (default below); empty: forward all
"""
import json
import os
import subprocess
import sys

CMD = "/data/data/com.termux/files/usr/bin/termux-notification"
# Not about the user being needed: sign-in success and computer-use state changes.
SKIP = "auth_success,computer_use_enter,computer_use_exit,quota_auto*"  # "x*" = prefix
MAX = 300


def main():
    try:
        d = json.loads(sys.stdin.read(1 << 20))
    except Exception:
        return
    if not isinstance(d, dict):
        return
    kind = d.get("notification_type") if isinstance(d.get("notification_type"), str) else ""
    skip = os.environ.get("F8_NOTIFY_SKIP", SKIP)
    for w in filter(None, skip.split(",")):
        if kind and (kind == w or (w.endswith("*") and kind.startswith(w[:-1]))):
            return
    cmd = os.environ.get("F8_NOTIFY_CMD", CMD)
    if not (os.path.isfile(cmd) and os.access(cmd, os.X_OK)):
        return
    msg = d.get("message") if isinstance(d.get("message"), str) else ""
    msg = " ".join(msg.split())[:MAX] or "(no message)"  # never empty: an empty --content makes it wait 3 s on stdin
    cwd = d.get("cwd") if isinstance(d.get("cwd"), str) else ""
    title = "Claude Code" + (f" · {os.path.basename(cwd.rstrip('/'))}" if cwd.strip("/") else "")
    sid = d.get("session_id") if isinstance(d.get("session_id"), str) else ""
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
