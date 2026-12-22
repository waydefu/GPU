#!/usr/bin/env python3
"""Tokens the overnight relay used on one day (waydefu/GPU#306). Read-only; run it in a clone of waydefu/GPU.

usage: python3 core-src/f8-night/f8_night_usage.py YYYY-MM-DD     the day in Taiwan, as in relay.jsonl

It takes the sessions of that day from $F8_NIGHT_DIR/relay.jsonl and adds up every model call in their transcripts. The
fields and the count are those of scripts/f8_task_ledger.py (avg_ctx_main of f8_scoreboard.py), but not its turns: a turn
there starts with a message from a person, and a session that a schedule opened has none.
A session without a model call to read is printed as not measured, never as 0. Exit 1: something was not measured, so the
sums are too low; also when the day has no session. Exit 2: usage.
"""
import datetime
import glob
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import f8_task_ledger as ledger  # noqa: E402


def sessions(log, day):
    """({session: work order or None}, lines that cannot be read)."""
    found, bad = {}, 0
    with open(log, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
                if rec["ts"].startswith(day) and rec["session"]:
                    found[rec["session"]] = found.get(rec["session"]) or rec["job"]
            except (ValueError, KeyError, TypeError, AttributeError):  # a line cut short by a killed shift
                bad += 1
    return found, bad


def measure(projects, session):
    """(main, subagents): the summed usage of one session."""
    seen, sums = set(), []
    for pattern in (f"{session}.jsonl", f"{session}/subagents/**/*.jsonl"):
        total = ledger.new_usage()
        for path in sorted(glob.glob(os.path.join(glob.escape(projects), "*", pattern), recursive=True)):
            for rec in ledger.records(path):
                if isinstance(rec, dict) and rec.get("type") == "assistant":
                    ledger.add_usage(total, ledger.collections.Counter(), rec, seen)
        sums.append(total)
    return sums


def context(usage):
    return usage["input"] + usage["cache_write"] + usage["cache_read"]


def main(argv):
    try:
        day = datetime.date.fromisoformat(argv[0]).isoformat() if len(argv) == 1 else None
    except ValueError:
        day = None
    if not day:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    root = os.environ.get("F8_NIGHT_DIR") or os.path.expanduser("~/.local/state/f8-night")
    found, bad = sessions(os.path.join(root, "relay.jsonl"), day)
    if bad:
        print(f"relay.jsonl 有 {bad} 行讀不出來，已略過")
    if not found:
        print(f"{day} 沒有過夜接力的紀錄")
        return 1
    calls = read = missing = 0
    jobs = {}
    for session, job in found.items():
        name = job or "空跑"
        main_use, sub_use = measure(os.path.expanduser("~/.claude/projects"), session)
        if not main_use["api_calls"]:
            missing += 1
            print(f"{session[:8]} {name}：量不到（找不到對話紀錄，或紀錄裡沒有模型呼叫）")
            continue
        total = sum(context(u) + u["output"] for u in (main_use, sub_use))
        jobs[name] = jobs.get(name, 0) + total
        print(f"{session[:8]} {name}：主對話呼叫 {main_use['api_calls']}，平均上下文 "
              f"{round(context(main_use) / main_use['api_calls'])}，總 token {total}")
        if job:
            calls, read = calls + main_use["api_calls"], read + context(main_use)
    for name, total in jobs.items():
        print(f"合計 {name}：總 token {total}")
    print(f"整晚：主對話平均上下文 {round(read / calls) if calls else '量不到'}，"
          f"總 token {sum(jobs.values()) if jobs else '量不到'}"
          + (f"（少算了 {missing} 個量不到的對話）" if missing else ""))
    return 1 if missing else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except OSError as error:
        print(f"f8_night_usage: {error}", file=sys.stderr)
        sys.exit(1)
