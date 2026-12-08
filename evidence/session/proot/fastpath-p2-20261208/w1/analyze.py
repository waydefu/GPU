#!/usr/bin/env python3
"""W1 verdict from runs.jsonl, exactly as FREEZE-W1.md defines it (written before any W1 data, 2026-12-08).

usage: analyze.py <runs.jsonl> [<rounds expected>]
Prints per-command lines to stderr-free stdout as JSON summary; exit 0 = W1 PASS and correctness PASS.
"""
import json, math, statistics, sys

recs, excluded = [], {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    if "excluded" in r:
        excluded[r["i"]] = r["excluded"]
    else:
        recs.append(r)
by = {}
for r in recs:
    if r["i"] in excluded:
        continue
    by.setdefault(r["i"], {"A": [], "B": []})[r["arm"]].append(r)

ratios, unstable, mismatch, missing = {}, [], [], []
for i, d in sorted(by.items()):
    A, B = d["A"], d["B"]
    if not A or not B:
        missing.append(i)
        continue
    sig = lambda x: (x["out"], x["err"], x["rc"], x["status"])
    a_sigs = {sig(x) for x in A}
    if len(a_sigs) == 1:
        (a,) = a_sigs
        bad = [x for x in B if sig(x) != a]
        if bad:
            mismatch.append({"i": i, "n_bad": len(bad), "a": a, "b": sig(bad[0])})
    else:
        unstable.append(i)
    ratios[i] = statistics.median(x["dt"] for x in B) / statistics.median(x["dt"] for x in A)

rs = sorted(ratios.values())
n = len(rs)
med = statistics.median(rs) if rs else None
p95 = rs[math.ceil(0.95 * n) - 1] if rs else None
w1 = med is not None and med <= 0.90 and p95 <= 1.05
out = {
    "commands_timed": n, "excluded": excluded, "unstable_not_compared": unstable, "missing_arm": missing,
    "runs_per_arm": sorted({(len(d["A"]), len(d["B"])) for d in by.values()}),
    "median_ratio": med, "p95_ratio": p95, "W1": "PASS" if w1 else "NOT MET",
    "correctness_mismatches": mismatch, "correctness": "PASS" if not mismatch else "FAIL",
    "worst5": sorted(ratios.items(), key=lambda kv: -kv[1])[:5],
    "best5": sorted(ratios.items(), key=lambda kv: kv[1])[:5],
}
print(json.dumps(out, indent=1, default=str))
sys.exit(0 if w1 and not mismatch else 1)
