#!/usr/bin/env python3
"""Scoreboard: per-interval agent-work indicators from session transcripts, resource samples and PR outcomes.

Reuses the parsers of f8_task_ledger.py. Read-only; standard library only. Unmeasurable values are null, never 0.
A task is counted in the interval of its start time (UTC); intervals are ISO weeks (Monday start) with --weeks.

usage: f8_scoreboard.py [--root DIR] [--since D] [--until D] [--weeks N] [--resources FILE] [--outcomes FILE] [--json]
"""
import argparse
import collections
import datetime
import glob
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("f8_task_ledger", os.path.join(HERE, "f8_task_ledger.py"))
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)
DAY = datetime.timedelta(days=1)


def day_of(iso):
    try:
        return datetime.date.fromisoformat(iso[:10])
    except (TypeError, ValueError):
        return None


def tasks_for(paths, dedupe=True):
    """Same as L.ledger(), plus the dedupe switch (used by the red-control test)."""
    seen_msgs, seen_turns, tasks = set(), set(), []
    for p in sorted(paths, key=os.path.getmtime, reverse=True):
        tasks += L.build_tasks(os.path.basename(p)[:-6], L.parse_session(p, seen_msgs, seen_turns, dedupe))
    return tasks


def ratio(a, b):
    return None if not b else round(a / b, 4)


def read_jsonl(path):
    try:
        return list(L.records(path)) if path else []
    except OSError:
        return []


def stat(vals, fn):
    vals = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return fn(vals) if vals else None


def interval(tasks, samples, prs):
    """One column of metrics. tasks/samples/prs: already filtered to the interval (prs None = no outcomes file)."""
    side = {k: L.new_usage() for k in ("usage", "subagent_usage")}
    mix = collections.Counter()
    for t in tasks:
        for k, acc in side.items():
            for f in acc:
                acc[f] += t[k][f]
        mix.update(t["model_effort_calls"])
    m = {}
    for name, k in (("main", "usage"), ("sub", "subagent_usage")):
        u = side[k]
        ctx = u["input"] + u["cache_write"] + u["cache_read"]
        m[f"calls_{name}"] = u["api_calls"] if tasks else None
        m[f"avg_ctx_{name}"] = ratio(ctx, u["api_calls"])
        m[f"cache_read_frac_{name}"] = ratio(u["cache_read"], ctx)
    turns = sum(t["interventions"] for t in tasks)
    m["human_turns"] = turns if tasks else None
    m["approval_frac"] = ratio(sum(t["approval_only"] for t in tasks), turns)
    m["tool_err_rate"] = ratio(sum(t["tool_errors"] for t in tasks), sum(t["tool_calls"] for t in tasks))
    # model|effort counts cover main and subagent calls together: the ledger does not keep them apart
    m["model_effort_top8"] = dict(mix.most_common(8)) if mix else None
    m["mem_avail_min_kb"] = stat([s.get("mem_available_kb") for s in samples], min)
    m["cpu_max_mc"] = stat([s.get("cpu_max_mc") for s in samples], max)
    m["battery_min"] = stat([s.get("battery") for s in samples], min)
    m["res_samples"] = len(samples) if samples else None
    if prs is None:
        m["pr_merged"] = m["pr_ci_clean_frac"] = m["pr_reverted"] = None
    else:
        merged = [p for p in prs if p.get("merged")]
        known = [p for p in merged if p.get("ci_never_failed") is not None]
        m["pr_merged"] = len(merged) if prs else None
        m["pr_ci_clean_frac"] = ratio(sum(bool(p["ci_never_failed"]) for p in known), len(known))
        m["pr_reverted"] = sum(p.get("reverted") is True for p in merged) if merged else None
    return m


def build(args, dedupe=True):
    today = datetime.date.today()
    until = datetime.date.fromisoformat(args.until) if args.until else None
    since = datetime.date.fromisoformat(args.since) if args.since else None
    if args.weeks:
        end = (until or today)
        mon = end - datetime.timedelta(days=end.weekday())
        cols = [(mon - datetime.timedelta(weeks=i), mon - datetime.timedelta(weeks=i) + 7 * DAY)
                for i in range(args.weeks - 1, -1, -1)]
        cols = [(max(a, since) if since else a, min(b, until + DAY) if until else b) for a, b in cols]
    else:
        cols = [(since or datetime.date.min, (until + DAY) if until else datetime.date.max)]
    paths = glob.glob(os.path.join(args.root, "*", "*.jsonl"))
    tasks = [(day_of(t["start"]), t) for t in tasks_for(paths, dedupe)]
    samples = [(datetime.datetime.fromtimestamp(s["ts"], datetime.timezone.utc).date(), s)
               for s in read_jsonl(args.resources) if isinstance(s.get("ts"), (int, float))]
    prs = [(day_of(r.get("first_seen")), r) for r in read_jsonl(args.outcomes)] if args.outcomes else None
    inside = lambda rows, a, b: [x for d, x in rows if d and a <= d < b]
    out = {}
    for a, b in cols:
        label = f"{a}" if args.weeks else f"{a if since else 'start'}..{until or 'now'}"
        out[label] = interval(inside(tasks, a, b), inside(samples, a, b), None if prs is None else inside(prs, a, b))
    return out


def table(data):
    labels = list(data)
    keys = list(next(iter(data.values())))
    cell = lambda v: "null" if v is None else (json.dumps(v) if isinstance(v, dict) else str(v))
    w0 = max(len(k) for k in keys)
    lines = ["  ".join(["metric".ljust(w0)] + labels)]
    for k in keys:
        lines.append("  ".join([k.ljust(w0)] + [cell(data[c][k]).rjust(len(c)) for c in labels]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--weeks", type=int)
    ap.add_argument("--resources", default=os.path.expanduser("~/.local/share/f8-ledger/resources.jsonl"))
    ap.add_argument("--outcomes")
    ap.add_argument("--json", action="store_true")
    data = build(ap.parse_args(argv))
    print(json.dumps(data, indent=1) if "--json" in (argv or sys.argv) else table(data))


if __name__ == "__main__":
    main()
