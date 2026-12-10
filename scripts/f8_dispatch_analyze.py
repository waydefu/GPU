#!/usr/bin/env python3
"""Dispatch analysis: what each subagent configuration cost, and what the device carried while they ran.

Reads Claude Code subagent logs and the resource samples of f8-resource-sample.sh. Read-only, standard library only.
It reports measured values and the numbers they suggest for f8_dispatch_params.json; it changes nothing.
Unmeasurable values are null, never 0. Output holds no prompts, paths or session ids.

usage: f8_dispatch_analyze.py [--root DIR] [--since YYYY-MM-DD] [--resources FILE] [--ledger FILE] [--params FILE] [--json]
"""
import argparse
import collections
import datetime
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FAMILIES = ("haiku", "sonnet", "opus", "fable")
MIN_N = 10   # a configuration needs this many subagents before its medians are suggested as expectations


def epoch(ts):
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def records(path):
    with open(path, errors="replace") as f:
        for line in f:
            try:
                yield json.loads(line)
            except (ValueError, RecursionError):
                continue


def read_agent(log):
    """One subagent log -> dict, or None when it holds no model call."""
    try:
        with open(log[:-6] + ".meta.json") as f:
            kind = json.load(f).get("agentType")
    except (OSError, ValueError):
        kind = None
    t0 = t1 = model = effort = None
    out, tools, errs, handed, skills, aid = {}, 0, 0, False, [], None
    for r in records(log):
        t = epoch(r.get("timestamp"))
        if t is None:
            continue
        t0, t1 = t0 or t, t
        aid = aid or r.get("agentId")
        m = r.get("message") if isinstance(r.get("message"), dict) else {}
        blocks = m.get("content") if isinstance(m.get("content"), list) else []
        if r.get("type") == "assistant":
            if model is None:
                model = next((x for x in FAMILIES if x in (m.get("model") or "")), None)
                effort = r.get("effort")
            if m.get("id"):   # one API call is logged once per content block: keep its last usage
                out[m["id"]] = (m.get("usage") or {}).get("output_tokens") or 0
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    tools += 1
                    handed = handed or b.get("name") == "SubagentHandback"
                    if b.get("name") == "Skill" and isinstance(b.get("input"), dict):
                        sk = b["input"].get("skill") or b["input"].get("name")
                        if isinstance(sk, str):
                            skills.append(sk.rsplit(":", 1)[-1])
        elif r.get("type") == "user":
            errs += sum(1 for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"))
    if not out:
        return None
    return {"type": kind, "model": model, "effort": effort, "t0": t0, "t1": t1, "wall_s": t1 - t0, "calls": len(out),
            "out_tokens": sum(out.values()), "tools": tools, "tool_errors": errs, "handed_back": handed,
            "agent_id": aid or os.path.basename(log)[:-6].replace("agent-", "", 1), "skills_loaded": skills}


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def by_config(agents):
    """Per 'type|model|effort': count and cost."""
    groups = collections.defaultdict(list)
    for a in agents:
        groups[f"{a['type']}|{a['model']}|{a['effort']}"].append(a)
    rows = {}
    for k, v in groups.items():
        tools = sum(a["tools"] for a in v)
        rows[k] = {"n": len(v), "wall_s_p50": round(pct([a["wall_s"] for a in v], .5)),
                   "wall_s_p90": round(pct([a["wall_s"] for a in v], .9)),
                   "out_tokens_p50": pct([a["out_tokens"] for a in v], .5), "out_tokens_p90": pct([a["out_tokens"] for a in v], .9),
                   "tools_p50": pct([a["tools"] for a in v], .5),
                   "tool_error_rate": round(sum(a["tool_errors"] for a in v) / tools, 3) if tools else None}
    return dict(sorted(rows.items(), key=lambda kv: -kv[1]["n"]))


def fit(points):
    """Least squares y = a + b x over (x, y). None when x does not vary."""
    n = len(points)
    if n < 2:
        return None
    mx, my = sum(p[0] for p in points) / n, sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    if not sxx:
        return None
    b = sum((p[0] - mx) * (p[1] - my) for p in points) / sxx
    syy = sum((p[1] - my) ** 2 for p in points)
    r2 = (b * b * sxx / syy) if syy else None
    return {"intercept": my - b * mx, "slope": b, "r2": r2, "n": n}


def device(agents, samples, thermal, min_per_level=10):
    """Resource samples grouped by how many subagents were running at that moment."""
    spans = sorted((a["t0"], a["t1"]) for a in agents)
    lv = collections.defaultdict(list)
    for s in samples:
        running = sum(1 for a, b in spans if a <= s["ts"] <= b)
        lv[min(running, 4)].append(s)
    levels, pts = {}, []
    for n in sorted(lv):
        mem = [s["mem_available_kb"] // 1024 for s in lv[n] if s.get("mem_available_kb") is not None]
        cpu = [s["cpu_max_mc"] / 1000 for s in lv[n] if s.get("cpu_max_mc") is not None]
        levels["4+" if n == 4 else str(n)] = {"samples": len(lv[n]), "mem_mb_p10": pct(mem, .1), "mem_mb_p50": pct(mem, .5),
                                              "cpu_c_p50": pct(cpu, .5), "cpu_c_p90": pct(cpu, .9)}
        if len(mem) >= min_per_level:
            pts += [(n, m) for m in mem]
    f = fit(pts) if len({p[0] for p in pts}) >= 3 else None
    cpu_all = [s["cpu_max_mc"] / 1000 for s in samples if s.get("cpu_max_mc") is not None]
    mem_all = [s["mem_available_kb"] // 1024 for s in samples if s.get("mem_available_kb") is not None]
    return {"samples": len(samples), "by_running_subagents": levels,
            "mem_mb_per_running_subagent": None if f is None else {"mb": round(-f["slope"]), "r2": round(f["r2"], 3), "n": f["n"]},
            "mem_mb_min": min(mem_all) if mem_all else None, "cpu_c_max": max(cpu_all) if cpu_all else None,
            "frac_at_or_above_soft": round(sum(c >= thermal["soft_c"] for c in cpu_all) / len(cpu_all), 3) if cpu_all else None,
            "frac_at_or_above_hard": round(sum(c >= thermal["hard_c"] for c in cpu_all) / len(cpu_all), 3) if cpu_all else None}


def concurrency(agents):
    """Peak number of subagents alive at once, and the share of subagent wall time spent at each level."""
    ev = sorted([(a["t0"], 1) for a in agents] + [(a["t1"], -1) for a in agents])
    cur = peak = 0
    last, spent = None, collections.Counter()
    for t, d in ev:
        if last is not None and cur:
            spent[min(cur, 8)] += t - last
        cur += d
        peak, last = max(peak, cur), t
    tot = sum(spent.values())
    return {"peak": peak, "time_share_by_level": {str(k): round(v / tot, 3) for k, v in sorted(spent.items())} if tot else None}


def skills_summary(agents, ledger=None, since=0):
    """Skill tool calls per agent_id, read offline. With a ledger of f8-route rows: of the dispatches that got a skills line,
    how many loaded at least one skill (design 5.5, 14-day target). The rows are cut at the same `since` as the agents: an older
    dispatch has no agent here and would count as not loaded. No ids, prompts or paths in the result."""
    loaded = {a["agent_id"]: a["skills_loaded"] for a in agents}
    by_skill = collections.Counter(s for v in loaded.values() for s in v)
    out = {"agents_with_a_skill_call": sum(1 for v in loaded.values() if v), "by_skill": dict(sorted(by_skill.items())),
           "dispatches_with_line": None, "line_and_loaded": None, "line_loaded_frac": None}
    if ledger and os.path.exists(ledger):
        rows = [r for r in records(ledger) if isinstance(r, dict) and isinstance(r.get("id"), str)
                and isinstance(r.get("ts"), (int, float)) and r["ts"] >= since]
        agent_of = {r.get("id"): r.get("agent_id") for r in rows if r.get("ev") == "start" and isinstance(r.get("agent_id"), str)}
        lined = [r for r in rows if r.get("ev") == "decide" and r.get("skills_applied") is True and isinstance(r.get("skills"), list)]
        hit = sum(1 for r in lined if any(s in r["skills"] for s in loaded.get(agent_of.get(r["id"]), [])))
        out.update(dispatches_with_line=len(lined), line_and_loaded=hit, line_loaded_frac=round(hit / len(lined), 3) if lined else None)
    return out


def analyze(root, since, resources, params, ledger=None):
    agents = []
    for log in glob.glob(os.path.join(root, "*", "*", "subagents", "**", "*.jsonl"), recursive=True):
        a = read_agent(log)
        if a and a["t0"] >= since:
            agents.append(a)
    samples = []
    if resources and os.path.exists(resources):
        samples = [s for s in records(resources) if isinstance(s.get("ts"), (int, float)) and s["ts"] >= since]
    dev, cfg = device(agents, samples, params["thermal"]), by_config(agents)
    per = dev["mem_mb_per_running_subagent"]
    return {"since": datetime.datetime.fromtimestamp(since, datetime.timezone.utc).strftime("%Y-%m-%d"), "subagents": len(agents),
            "handed_back_frac": round(sum(a["handed_back"] for a in agents) / len(agents), 3) if agents else None,
            "skills": skills_summary(agents, ledger, since), "by_config": cfg, "concurrency": concurrency(agents), "device": dev,
            "suggest": {"per_agent_mb": per["mb"] if per and per["mb"] > 0 else None,
                        "note": "per_agent_mb is one number for every agent class: samples do not say which class was running",
                        "expected": {k: {"n": r["n"], "wall_s_p50": r["wall_s_p50"], "out_tokens_p50": r["out_tokens_p50"]}
                                     for k, r in cfg.items() if r["n"] >= MIN_N}}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--since", default="2026-12-05")
    ap.add_argument("--resources", default=os.path.expanduser("~/.local/share/f8-ledger/resources.jsonl"))
    ap.add_argument("--params", default=os.path.join(HERE, "f8_dispatch_params.json"))
    ap.add_argument("--ledger", default=os.path.expanduser("~/.local/share/f8-ledger/dispatch.jsonl"),
                    help="f8-route ledger, to join skills lines with the skills the agents loaded")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        since = datetime.datetime.strptime(a.since, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc).timestamp()
        with open(a.params) as f:
            params = json.load(f)
    except (OSError, ValueError) as e:
        print(f"f8_dispatch_analyze: {e}", file=sys.stderr)
        return 2
    out = analyze(a.root, since, a.resources, params, a.ledger)
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    print(f"since {out['since']}: {out['subagents']} subagents, handed back {out['handed_back_frac']}, "
          f"peak concurrency {out['concurrency']['peak']}")
    print("config | n | wall p50/p90 s | out tokens p50/p90 | tools p50 | tool err")
    for k, r in out["by_config"].items():
        print(f"{k} | {r['n']} | {r['wall_s_p50']}/{r['wall_s_p90']} | {r['out_tokens_p50']}/{r['out_tokens_p90']} | "
              f"{r['tools_p50']} | {r['tool_error_rate']}")
    print("running subagents | samples | MemAvailable MB p10/p50 | cpu C p50/p90")
    for k, r in out["device"]["by_running_subagents"].items():
        print(f"{k} | {r['samples']} | {r['mem_mb_p10']}/{r['mem_mb_p50']} | {r['cpu_c_p50']}/{r['cpu_c_p90']}")
    d = out["device"]
    print(f"MB per running subagent: {d['mem_mb_per_running_subagent']}; min MemAvailable {d['mem_mb_min']} MB; "
          f"cpu max {d['cpu_c_max']} C; >= soft {d['frac_at_or_above_soft']}, >= hard {d['frac_at_or_above_hard']}")
    print(f"time share by concurrency: {out['concurrency']['time_share_by_level']}")
    sk = out["skills"]
    print(f"skills: {sk['agents_with_a_skill_call']} agents called Skill {sk['by_skill']}; dispatches with a line {sk['dispatches_with_line']}, "
          f"loaded {sk['line_and_loaded']} ({sk['line_loaded_frac']})")
    print(f"suggest per_agent_mb: {out['suggest']['per_agent_mb']} ({out['suggest']['note']})")
    print("suggest expected (paste into f8_dispatch_params.json): " + json.dumps(out["suggest"]["expected"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
