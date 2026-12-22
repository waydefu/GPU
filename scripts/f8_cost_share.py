#!/usr/bin/env python3
"""f8_cost_share.py: how much of this machine's Claude Code spend goes to the agent system itself.

VISION.md, principle 10: keeping the system running costs at most 15% of all spend in the long run; the build-out may
exceed that, but it ends on a date (2027-01-31, HANDOFF.md). This script is the one definition of that number, so two
people (or two sessions) asking the question get the same answer.

Definition, frozen 2026-12-15:

  share = cost(system sessions) / cost(all sessions), over whole days in Asia/Taipei.

- A session is a transcript `<root>/<project>/**/*.jsonl` (subagent transcripts included); root is
  ~/.claude/projects. It is a system session when <project>, with a `--claude-worktrees-...` suffix removed, contains
  one of the SYSTEM names (letter case ignored): the two repositories that hold the agent system, and the
  workstation's own research folder and its worktrees (`/root/projects/GPU加速`, stored as `-root-projects-GPU--`,
  and `/root/projects/gpu-*`): work on the machine itself, not on a product. Everything else is the other part of
  the denominator, whatever it is (products, other projects, plain chat).
- The cost of one assistant message is its tokens at list price (PRICES, dollars per million tokens):
  input + 5-minute cache writes at 1.25x input + 1-hour cache writes at 2x input + cache reads + output.
  List price, not the bill: under a subscription it is the unit that makes models comparable.
- One response is stored once per content block, and again in resumed and forked sessions: a
  (message id, request id) pair counts once, in the first file that has it (files are read in sorted order).
- A message of a model that is not in PRICES is not guessed: it is left out of both sides and reported as unpriced.

Usage:
  f8_cost_share.py                      the last 7 whole days
  f8_cost_share.py --days 5 --trend 3   three consecutive 5-day windows, oldest first
  f8_cost_share.py --from 2026-12-11 --to 2026-12-15 [--json]

Only Claude Code is measured: other clients (Codex, Hermes, AGY) keep no comparable record on this machine.
"""
import argparse
import collections
import datetime
import json
import os
import re
import sys

TAIPEI = datetime.timezone(datetime.timedelta(hours=8))
LIMIT = 0.15
BUILD_OUT_ENDS = "2027-01-31"
SYSTEM = ("waydefu-GPU", "agent-skills", "-projects-gpu-")
PRICES_AS_OF = "2026-12-22"
# Dollars per million tokens: (input, output, cache read). Source: platform.claude.com/docs/en/about-claude/pricing, read
# 2026-12-22. `big` applies when the prompt (input + cache) is over 100K tokens.
PRICES = {
    "claude-fable-5-2": {"base": (8.0, 40.0, 0.20)},
    "claude-mythos-5-2": {"base": (8.0, 40.0, 0.20)},
    "claude-opus-5-6": {"base": (4.0, 20.0, 0.20)},
    "claude-opus-5-5": {"base": (4.0, 20.0, 0.20)},
    "claude-sonnet-5-6": {"base": (2.0, 10.0, 0.10)},
    "claude-sonnet-5-5": {"base": (2.0, 10.0, 0.10)},
    "claude-haiku-5-5": {"base": (0.10, 0.50, 0.01), "big": (0.50, 2.50, 0.05)},
}
WRITE_5M, WRITE_1H = 1.25, 2.0
WORKTREE = re.compile(r"--claude-worktrees-.*$")


def price(model):
    """The PRICES entry for a model id (a dated id like claude-opus-5-5-20261101 matches its family), or None."""
    for name, p in PRICES.items():
        if model == name or model.startswith(name + "-"):
            return p
    return None


def cost(model, usage):
    """Dollars for one message, or None when the model has no price."""
    p = price(model or "")
    if p is None:
        return None
    n = lambda k: usage.get(k) or 0  # noqa: E731
    inp, out, read, write = n("input_tokens"), n("output_tokens"), n("cache_read_input_tokens"), n("cache_creation_input_tokens")
    split = usage.get("cache_creation") or {}
    w1h = split.get("ephemeral_1h_input_tokens") or 0
    w5m = write - w1h  # with no split, the API default (5 minutes)
    p_in, p_out, p_read = p["big"] if "big" in p and inp + read + write > 100_000 else p["base"]
    return (inp * p_in + w5m * p_in * WRITE_5M + w1h * p_in * WRITE_1H + read * p_read + out * p_out) / 1e6


def project_of(root, path):
    return WORKTREE.sub("", os.path.relpath(path, root).split(os.sep)[0])


def is_system(project, system=SYSTEM):
    project = project.lower()
    return any(s.lower() in project for s in system)


def day_of(ts):
    """The Asia/Taipei date of an ISO timestamp, or None."""
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TAIPEI).date()
    except (AttributeError, ValueError):
        return None


def messages(root, first_day):
    """(day, project, model, usage) for every distinct assistant message in transcripts touched since first_day."""
    floor = datetime.datetime.combine(first_day, datetime.time(), TAIPEI).timestamp()
    files = []
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            if f.endswith(".jsonl"):
                p = os.path.join(dp, f)
                try:
                    if os.path.getmtime(p) >= floor:
                        files.append(p)
                except OSError:
                    pass
    seen = set()
    for p in sorted(files):
        proj = project_of(root, p)
        try:
            fh = open(p, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for n, line in enumerate(fh):
                if '"usage"' not in line:
                    continue
                try:
                    m = json.loads(line)
                    msg = m.get("message") or {}
                    usage = msg.get("usage")
                except (ValueError, AttributeError):
                    continue
                if not isinstance(usage, dict) or msg.get("role") != "assistant":
                    continue
                key = (msg.get("id"), m.get("requestId")) if msg.get("id") else (p, n)
                if key in seen:
                    continue
                seen.add(key)
                day = day_of(m.get("timestamp"))
                if day is not None:
                    yield day, proj, msg.get("model") or "?", usage


def windows(last_day, days, trend):
    """[(first, last)] for `trend` consecutive windows of `days` days ending on last_day, oldest first."""
    out = []
    for k in range(trend - 1, -1, -1):
        end = last_day - datetime.timedelta(days=k * days)
        out.append((end - datetime.timedelta(days=days - 1), end))
    return out


def measure(root, wins, system=SYSTEM):
    """One result per window: system and other dollars, share (None when nothing was spent), per-project dollars and
    unpriced message counts by model."""
    res = [{"from": a.isoformat(), "to": b.isoformat(), "system": 0.0, "other": 0.0,
            "projects": collections.defaultdict(float), "unpriced": collections.Counter()} for a, b in wins]
    if not wins or not os.path.isdir(root):
        raise SystemExit(f"f8_cost_share: no transcripts directory at {root}")
    for day, proj, model, usage in messages(root, wins[0][0]):
        for (a, b), r in zip(wins, res):
            if a <= day <= b:
                c = cost(model, usage)
                if c is None:
                    r["unpriced"][model] += 1
                else:
                    r["system" if is_system(proj, system) else "other"] += c
                    r["projects"][proj] += c
                break
    for r in res:
        total = r["system"] + r["other"]
        r["total"] = total
        r["share"] = r["system"] / total if total > 0 else None  # nothing measured is not 0%
        r["projects"] = dict(sorted(r["projects"].items(), key=lambda kv: -kv[1]))
        r["unpriced"] = dict(r["unpriced"])
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Share of Claude Code spend that goes to the agent system itself.")
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--days", type=int, default=7, help="window length in whole days (default 7)")
    ap.add_argument("--trend", type=int, default=1, help="number of consecutive windows (default 1)")
    ap.add_argument("--from", dest="first", help="first day, YYYY-MM-DD (Asia/Taipei); needs --to")
    ap.add_argument("--to", dest="last", help="last day, YYYY-MM-DD; default yesterday")
    ap.add_argument("--system", action="append", help="project name part that marks a system session (repeatable)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        last = (datetime.date.fromisoformat(a.last) if a.last
                else datetime.datetime.now(TAIPEI).date() - datetime.timedelta(days=1))
        if a.first:
            if not a.last:
                ap.error("--from needs --to")
            first = datetime.date.fromisoformat(a.first)
            if first > last:
                ap.error("--from is after --to")
            a.days = (last - first).days + 1
    except ValueError as error:
        ap.error(str(error))
    if a.days < 1 or a.trend < 1:
        ap.error("--days and --trend must be at least 1")
    system = tuple(a.system) if a.system else SYSTEM
    res = measure(a.root, windows(last, a.days, a.trend), system)
    if a.json:
        json.dump({"limit": LIMIT, "build_out_ends": BUILD_OUT_ENDS, "prices_as_of": PRICES_AS_OF,
                   "system": list(system), "windows": res}, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0
    print(f"system = projects containing {', '.join(system)}; list prices of {PRICES_AS_OF}; days in Asia/Taipei")
    print(f"limit {LIMIT:.0%} (VISION.md principle 10); the build-out ends {BUILD_OUT_ENDS}")
    for r in res:
        share = "n/a (nothing measured)" if r["share"] is None else f"{r['share']:.1%}"
        print(f"\n{r['from']}..{r['to']}  system ${r['system']:,.0f}  other ${r['other']:,.0f}  "
              f"total ${r['total']:,.0f}  share {share}")
        for proj, c in list(r["projects"].items())[:6]:
            print(f"    ${c:>9,.0f}  {'system' if is_system(proj, system) else 'other ':6s}  {proj}")
        if r["unpriced"]:
            print("    unpriced, left out of both sides: " + ", ".join(f"{m} x{n}" for m, n in sorted(r["unpriced"].items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
