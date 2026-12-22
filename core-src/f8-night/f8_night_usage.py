#!/usr/bin/env python3
"""Tokens the overnight relay used on one day (waydefu/GPU#306). Read-only; run it in a clone of waydefu/GPU.

usage: python3 core-src/f8-night/f8_night_usage.py YYYY-MM-DD     the day in Taiwan, as in relay.jsonl

It takes the sessions of that day from $F8_NIGHT_DIR/relay.jsonl and adds up every model call in their transcripts. The
fields and the count are those of scripts/f8_task_ledger.py (avg_ctx_main of f8_scoreboard.py), but not its turns: a turn
there starts with a message from a person, and a session that a schedule opened has none.
Calls after a person first spoke in a session that a schedule opened are left out: they are not the night's. When that
shift ended only later (its END line, or its last line when it has none), it was still at work: the sums are too low.
A session without a model call to read is printed as not measured, never as 0. Exit 1: something the relay noted was not
measured, so the sums are too low; also when the day has no session. Exit 2: usage. A shift that never reached the gate
left no note: compare the number of sessions with the History of the schedule.
"""
import datetime
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
import f8_task_ledger as ledger  # noqa: E402


def sessions(log, day):
    """({session: (work order or None, time it ended: of its first END line, else of its last line)}, lines of that
    day, or of no known day, that name no session)."""
    found, ended, lost = {}, {}, 0
    with open(log, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
                if not rec["ts"].startswith(day):
                    continue
                if rec["session"]:
                    job, last = found.get(rec["session"], (None, ""))
                    found[rec["session"]] = job or rec["job"], max(last, rec["ts"])
                    if rec.get("verdict") == "END":
                        ended.setdefault(rec["session"], rec["ts"])
                else:
                    lost += 1
            except (ValueError, KeyError, TypeError, AttributeError):  # a line cut short by a killed shift
                ts = re.search(r'"ts": "([0-9]{4}-[0-9]{2}-[0-9]{2})', line)
                lost += not ts or ts[1] == day
    return {s: (job, ended.get(s, last)) for s, (job, last) in found.items()}, lost


def measure(projects, session):
    """(main, subagents, spoke): the summed usage of one session up to `spoke`, the time a person first spoke in it
    after its opening message, or None."""
    logs = [[rec for path in sorted(glob.glob(os.path.join(glob.escape(projects), "*", pattern), recursive=True))
             for rec in ledger.records(path) if isinstance(rec, dict)]
            for pattern in (f"{session}.jsonl", f"{session}/subagents/**/*.jsonl")]
    turns = sorted((r["timestamp"], r["turnOrigin"]) for r in logs[0]
                   if r.get("type") == "user" and r.get("turnOrigin") and r.get("timestamp"))
    spoke = next((ts for ts, origin in turns if origin == "human"), None) if turns and turns[0][1] != "human" else None
    seen, sums = set(), []
    for log in logs:
        total = ledger.new_usage()
        for rec in log:
            if rec.get("type") == "assistant" and not (spoke and (rec.get("timestamp") or "") >= spoke):
                ledger.add_usage(total, ledger.collections.Counter(), rec, seen)
        sums.append(total)
    return *sums, spoke


def context(usage):
    return usage["input"] + usage["cache_write"] + usage["cache_read"]


def moment(ts):
    return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def clock(ts):
    return moment(ts).astimezone(datetime.timezone(datetime.timedelta(hours=8))).strftime("%m-%d %H:%M")


def main(argv):
    try:
        day = datetime.date.fromisoformat(argv[0]).isoformat() if len(argv) == 1 else None
    except ValueError:
        day = None
    if not day:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    root = os.environ.get("F8_NIGHT_DIR") or os.path.expanduser("~/.local/state/f8-night")
    found, lost = sessions(os.path.join(root, "relay.jsonl"), day)
    if lost:
        print(f"relay.jsonl 有 {lost} 行看不出是哪個對話，下面的數字可能少算")
    if not found:
        print(f"{day} 沒有過夜接力的紀錄")
        return 1
    print(f"{day}：{len(found)} 個對話")
    calls = read = missing = cut = 0
    jobs = {}
    for session, (job, end) in found.items():
        name = job or "空跑"
        main_use, sub_use, spoke = measure(os.path.expanduser("~/.claude/projects"), session)
        if not main_use["api_calls"]:
            missing += 1
            print(f"{session[:8]} {name}：量不到（找不到對話紀錄，或紀錄裡沒有模型呼叫）")
            continue
        working = spoke and moment(end) > moment(spoke)
        cut += bool(working)
        total = sum(context(u) + u["output"] for u in (main_use, sub_use))
        jobs[name] = jobs.get(name, 0) + total
        print(f"{session[:8]} {name}：主對話呼叫 {main_use['api_calls']}，平均上下文 "
              f"{round(context(main_use) / main_use['api_calls'])}，總 token {total}"
              + (f"（{clock(spoke)} 起有人在裡面說話，之後的不算" + ("；那時這一棒還在做事，數字可能少算" if working else "") + "）"
                 if spoke else ""))
        if job:
            calls, read = calls + main_use["api_calls"], read + context(main_use)
    for name, total in jobs.items():
        print(f"合計 {name}：總 token {total}")
    print(f"整晚：主對話平均上下文 {round(read / calls) if calls else '量不到'}，"
          f"總 token {sum(jobs.values()) if jobs else '量不到'}"
          + (f"（少算了 {missing} 個量不到的對話）" if missing else ""))
    return 1 if missing or lost or cut else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except OSError as error:
        print(f"f8_night_usage: {error}", file=sys.stderr)
        sys.exit(1)
