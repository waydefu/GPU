#!/usr/bin/env python3
"""Claude Code Notification / Stop / StopFailure hook: tell the Android notification shade (termux-notification).

Notification: Claude Code wants the user (a permission prompt, a question, an idle wait, a finished agent); its
message is forwarded. The desktop app was never seen raising it (2026-12-10: 129 turn ends, 76 followed by more than
90 s of silence, no Notification event), so the end of a turn is reported from Stop and StopFailure instead.
Stop / StopFailure: the main session ended its turn. A turn that ended less than MIN_TURN_S after the user's prompt is
not reported: the user is still looking at the screen. The prompt time comes from the resource ledger
f8-resource-sample.sh writes on UserPromptSubmit (its rows can be up to ~3 s late); no row for the session in the
ledger tail means a long turn, which is reported.

What the notification says (user's request, 2026-12-15: "which chat, about what"):
  title    the chat's name: the last `custom-title` record in the tail of transcript_path (Claude Code re-appends it
           every few dozen KiB); without one, the project folder (a linked worktree shows its repository's name).
  content  Stop: the first sentence of the reply that ended the turn (last_assistant_message); when that reply ends
           with a question, "等你決定：" and the question instead. Without a reply, a fixed phrase. Then the number of
           background tasks still running. StopFailure: a fixed phrase and the error type.
  The reply's first sentence therefore shows on the notification shade and the lock screen. F8_NOTIFY_PLAIN=1 turns
  that off for every event: folder title, fixed phrases, nothing read from the transcript, the reply or the message
  of a Notification (it can name a command or quote a question).
The phone shows one notification per session, replaced by the next one (--id), so a long run never stacks dozens.

Prints nothing and always exits 0: a notice that cannot be shown must never change what the session does.
termux-notification talks to the Termux:API app and can take a second or more, so it runs detached.

Environment (tests):
  F8_NOTIFY_CMD   notifier to run (default: Termux's termux-notification); missing or not executable: skip
  F8_NOTIFY_SKIP  comma-separated notification types not to forward, `x*` = prefix (default below); empty: forward all
  F8_NOTIFY_MIN_TURN_S  shortest turn (seconds) whose end is reported (default 15); 0: report every turn end
  F8_NOTIFY_PLAIN 1: folder title and fixed phrases only (see above)
  F8_LEDGER_DIR   directory of resources.jsonl (same variable as f8-resource-sample.sh)
"""
import json
import os
import re
import subprocess
import sys
import time

CMD = "/data/data/com.termux/files/usr/bin/termux-notification"
# Not about the user being needed: sign-in success and computer-use state changes.
SKIP = "auth_success,computer_use_enter,computer_use_exit,quota_auto*"  # "x*" = prefix
MAX = 300
SUMMARY = 80  # characters of the reply shown
HEAD, END = 8000, 2000  # characters of a long reply looked at: its start (first sentence) and its end (question)
TITLE = 40  # characters of the chat name shown
MIN_TURN_S = 15
LEDGER_DIR = "/root/.local/share/f8-ledger"
TAIL = 256 << 10  # bytes searched at the end of the ledger (about 1000 rows) and of the transcript
CLIPPED = re.compile(r"\s*…\s*\[\+\d+ chars\]\s*$")  # how Claude Code marks a clipped hook value (not seen on this field)
SENTENCE_END = "。！？!?"
# What a Notification says in plain mode, by notification_type; any other type gets PLAIN_OTHER.
PLAIN_TEXT = {"permission_prompt": "等你同意一個動作", "idle_prompt": "在等你回覆", "elicitation_dialog": "等你回答一個問題",
              "agent_needs_input": "在等你回覆", "agent_completed": "背景工作結束了"}
PLAIN_OTHER = "有事要你看一下"


def tail_lines(path):
    """The lines in the last TAIL bytes of a file, newest last; [] when it cannot be read."""
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - TAIL))
            return fh.read().split(b"\n")
    except OSError:
        return []


def turn_seconds(sid):
    """Seconds since this session's last UserPromptSubmit row in the ledger tail; None when unknown."""
    for raw in reversed(tail_lines(os.path.join(os.environ.get("F8_LEDGER_DIR", LEDGER_DIR), "resources.jsonl"))):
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


def one_line(s, limit):
    """Printable text on one line, at most limit characters (an ellipsis marks a cut)."""
    s = " ".join("".join(c if c.isprintable() else " " for c in s).split())
    return s if len(s) <= limit else s[:limit - 1] + "…"


def chat_title(path):
    """The chat's name from the transcript tail, or "" when there is none."""
    if not path.endswith(".jsonl"):
        return ""
    for raw in reversed(tail_lines(path)):
        if b'"custom-title"' not in raw:
            continue
        try:
            r = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict) and r.get("type") == "custom-title" and isinstance(r.get("customTitle"), str):
            t = one_line(r["customTitle"], TITLE)
            if t:
                return t
    return ""


def folder_name(cwd):
    """The project folder; a linked worktree (<repo>/.claude/worktrees/<name>) shows <repo>."""
    cwd = cwd.rstrip("/")
    head, sep, _ = cwd.partition("/.claude/worktrees/")
    return os.path.basename(head if sep else cwd)


def plain_markdown(line):
    """A Markdown line as plain text: no list or quote marker, emphasis, code ticks or link targets."""
    line = re.sub(r"^\s*([-*+>]\s+|\d+[.)]\s+)+", "", line)
    line = re.sub(r"\[([^\]\n]*)\]\([^)\n]*\)", r"\1", line)
    return line.replace("**", "").replace("__", "").replace("`", "").strip()


def reply_summary(text):
    """What the reply says, for the notification: its question when it ends with one, else its first sentence."""
    if len(text) > HEAD + END:  # the reply is not capped: keep the regexes below on bounded text
        text = text[:HEAD] + "\n" + text[-END:]
    end = CLIPPED.search(text[-64:])  # the marker is short: searching only the end keeps this linear
    clipped = end is not None
    if clipped:
        text = text[:len(text) - 64 + end.start()] if len(text) > 64 else text[:end.start()]
    lines, fenced = [], False
    for raw in text.split("\n"):
        s = raw.strip()
        if s.startswith("```") or s.startswith("~~~"):
            fenced = not fenced
            continue
        if fenced or not s or s.startswith("|") or re.fullmatch(r"[-*_=\s]{3,}", s) or re.match(r"#{1,6}\s", s):
            continue  # code, tables, rules and headings say little on their own
        asks = s.rstrip("*_` ").endswith(("？", "?"))  # judged before the cut below
        s = plain_markdown(s[:400])  # the link regex is quadratic on unclosed brackets: bounded line
        if s:
            lines.append((s, asks))
    if not lines:
        return "", False
    last, asks = lines[-1]
    if not clipped and asks:
        return one_line(last, SUMMARY - 5), True
    first = lines[0][0]
    cut = min((first.find(c) for c in SENTENCE_END if c in first), default=-1)
    return one_line(first[:cut + 1] if cut >= 0 else first, SUMMARY), False


def stop_text(d, event, sid, plain):
    """The text for a turn end, or None when it is not worth a notification."""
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
    more = f"（背景還有 {n} 項在跑）" if n else ""
    reply = d.get("last_assistant_message")
    said, asks = ("", False) if plain or not isinstance(reply, str) else reply_summary(reply)
    if not said:
        return "這一輪結束了" + more
    return ("等你決定：" if asks else "") + said + more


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
    plain = os.environ.get("F8_NOTIFY_PLAIN", "") == "1"
    event = d.get("hook_event_name") if isinstance(d.get("hook_event_name"), str) else ""
    sid = d.get("session_id") if isinstance(d.get("session_id"), str) else ""
    if event in ("Stop", "StopFailure"):
        msg = stop_text(d, event, sid, plain)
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
        if plain:
            msg = PLAIN_TEXT.get(kind, PLAIN_OTHER)
    cwd = d.get("cwd") if isinstance(d.get("cwd"), str) else ""
    path = d.get("transcript_path") if isinstance(d.get("transcript_path"), str) else ""
    name = ("" if plain else chat_title(path)) or (folder_name(cwd) if cwd.strip("/") else "")
    if plain and cwd.strip("/"):
        name = os.path.basename(cwd.rstrip("/"))
    title = "Claude Code" + (f" · {name}" if name else "")
    nid = "f8-claude-" + ("".join(c for c in sid if c.isalnum())[:12] or "0")
    # argv only, no shell: the message is untrusted text
    subprocess.Popen([cmd, "--id", nid, "--group", "f8-claude", "--title", title, "--content", msg[:MAX]],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
