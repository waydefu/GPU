#!/usr/bin/env python3
"""aggregate_matrix.py — combine the researchers' matrix.json scores into one table.

Usage: python3 aggregate_matrix.py [reports dir] > matrix-aggregate.md

Rules (from the round-3 brief):
- perf_ceiling, evidence, reversibility: higher is better.
- compat_risk, impl_cost, maint_cost: higher is WORSE.
- null means "could not rate" and is excluded from the median; it is never
  counted as 0. The n column shows how many raters actually scored.
"""
import glob
import json
import os
import statistics
import sys

DIMS = ["perf_ceiling", "evidence", "reversibility", "compat_risk", "impl_cost", "maint_cost"]


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    raters = {}
    for f in sorted(glob.glob(os.path.join(d, "R0*-matrix.json"))):
        with open(f) as fh:
            data = json.load(fh)
        raters[data.get("rater", os.path.basename(f)[:3])] = data.get("scores", {})
    cands = sorted({c for s in raters.values() for c in s})
    print(f"raters: {', '.join(sorted(raters))}\n")
    print("| candidate | " + " | ".join(f"{k} (median, n)" for k in DIMS) + " | needs_device (yes/no) |")
    print("|---|" + "---|" * (len(DIMS) + 1))
    for c in cands:
        cells = []
        for k in DIMS:
            vals = [s[c][k] for s in raters.values()
                    if c in s and isinstance(s[c].get(k), (int, float)) and not isinstance(s[c].get(k), bool)]
            cells.append(f"{statistics.median(vals):g} ({len(vals)})" if vals else "null (0)")
        nd = [s[c].get("needs_device") for s in raters.values() if c in s]
        yes = sum(1 for v in nd if v is True)
        no = sum(1 for v in nd if v is False)
        print(f"| {c} | " + " | ".join(cells) + f" | {yes}/{no} |")
    print("\nper-rater perf_ceiling (higher better) / evidence:\n")
    print("| candidate | " + " | ".join(sorted(raters)) + " |")
    print("|---|" + "---|" * len(raters))
    for c in cands:
        row = []
        for r in sorted(raters):
            s = raters[r].get(c)
            if not s:
                row.append("—")
                continue
            row.append(f"{s.get('perf_ceiling')}/{s.get('evidence')}")
        print(f"| {c} | " + " | ".join(row) + " |")


if __name__ == "__main__":
    main()
