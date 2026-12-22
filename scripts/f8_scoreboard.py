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


LEVEL = {("haiku", "medium"): 1, ("sonnet", "medium"): 2, ("sonnet", "high"): 3, ("opus", "medium"): 4, ("opus", "high"): 5}


def ladder_verdict(agent_type, model, effort):
    """Does one subagent dispatch fit the model ladder of the global dispatch rules? The work category is not in the
    logs, so the agent type stands in for it: ok / escalated (above the type's start level; whether the acceptance
    failure that justifies it happened is not checkable) / over / under / full_tools / unknown."""
    if not model or not effort:
        return "unknown"
    if model == "fable" or effort in ("xhigh", "max"):
        return "over"
    lv = LEVEL.get((model, effort))
    if agent_type in ("general-purpose", "claude"):
        return "full_tools"
    if agent_type in ("f8-reviewer", "f8-visual-qa"):
        return "ok" if lv == 5 else "under"
    if agent_type == "f8-analyst":  # its kinds start at different models (haiku to opus), always at effort high
        return "ok" if effort == "high" else "under"
    if agent_type == "f8-implementer":
        return "under" if lv in (None, 1) else "ok" if lv == 2 else "escalated"
    if agent_type == "f8-scout":
        return "over" if model == "opus" else "ok"
    return "unknown"


def ultra_spans(session_log):
    """[start, end) timestamp pairs during which ultracode applied in one session: between the ultra_effort_enter and
    ultra_effort_exit attachments, and from a workflow_keyword_request (keyword typed in one turn) to the next human turn."""
    spans, on, kw = [], None, None
    try:
        for r in L.records(session_log):
            ts, kind = r.get("timestamp"), (r.get("attachment") or {}).get("type")
            if not ts:
                continue
            if kind == "ultra_effort_enter":
                on = on or ts
            elif kind == "ultra_effort_exit" and on:
                spans.append((on, ts))
                on = None
            elif kind == "workflow_keyword_request":
                kw = kw or ts
            elif kw and r.get("type") == "user" and r.get("turnOrigin") == "human":
                spans.append((kw, ts))
                kw = None
    except OSError:
        pass
    return spans + [(t, "9999") for t in (on, kw) if t]


def dispatches(root):
    """One row per subagent log: (day, (agent type, model family, effort, under ultracode)); values the log lacks are None."""
    rows, spans = [], {}
    for log in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "*.jsonl"), recursive=True):
        try:
            with open(log[:-6] + ".meta.json") as f:
                kind = json.load(f).get("agentType")
        except (OSError, ValueError):
            kind = None
        ts = model = effort = None
        try:
            for r in L.records(log):
                ts = ts or r.get("timestamp")
                if r.get("type") == "assistant":
                    name = (r.get("message") or {}).get("model") or ""
                    model = next((m for m in ("haiku", "sonnet", "opus", "fable") if m in name), None)
                    effort = r.get("effort")
                    break
        except OSError:
            continue
        session = log.split(os.sep + "subagents" + os.sep)[0] + ".jsonl"
        if session not in spans:
            spans[session] = ultra_spans(session)
        ultra = bool(ts) and any(a <= ts < b for a, b in spans[session])
        rows.append((day_of(ts), (kind, model, effort, ultra)))
    return rows


def interval(tasks, samples, prs, subs=()):
    """One column of metrics. tasks/samples/prs/subs: already filtered to the interval (prs None = no outcomes file)."""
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
    # ultracode has its own rules (xhigh allowed, workflow agents): counted apart, not judged against the ladder
    top8 = lambda rows: dict(collections.Counter("|".join(str(x) for x in d[:3]) for d in rows).most_common(8)) or None
    ultra = [d for d in subs if d[3]]
    plain = [d for d in subs if not d[3]]
    verdicts = collections.Counter(ladder_verdict(*d[:3]) for d in plain)
    known = len(plain) - verdicts["unknown"]
    m["dispatches"] = len(plain) if subs else None
    m["dispatch_top8"] = top8(plain)
    m["ultra_dispatches"] = len(ultra) if subs else None
    m["ultra_top8"] = top8(ultra)
    m["ladder"] = dict(verdicts) or None
    m["ladder_fit_frac"] = ratio(verdicts["ok"] + verdicts["escalated"], known)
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
    subs = dispatches(args.root)
    inside = lambda rows, a, b: [x for d, x in rows if d and a <= d < b]
    out = {}
    for a, b in cols:
        label = f"{a}" if args.weeks else f"{a if since else 'start'}..{until or 'now'}"
        out[label] = interval(inside(tasks, a, b), inside(samples, a, b), None if prs is None else inside(prs, a, b),
                              inside(subs, a, b))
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
