#!/usr/bin/env python3
"""Compare the extractor's task boundaries with LABELS.tsv (FREEZE.md acceptance 3). Each session is parsed alone."""
import collections, glob, importlib.util, os, sys
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ledger", os.path.join(here, "../../../../scripts/f8_task_ledger.py"))
L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
labels = collections.defaultdict(dict)
for line in open(os.path.join(here, "LABELS.tsv")):
    if not line.startswith("#"):
        s, i, y = line.split(); labels[s][int(i)] = y == "Y"
tp = fp = fn = 0
for s, want in sorted(labels.items()):
    path, = glob.glob(os.path.join(sys.argv[1] if len(sys.argv) > 1 else "/root/.claude/projects", "*", s + "*.jsonl"))
    tasks = L.build_tasks(s, L.parse_session(path))
    got = {t["first_turn"] for t in tasks} - {1}
    a, b, c = (sum(1 for i, y in want.items() if y and i in got), sum(1 for i, y in want.items() if not y and i in got),
               sum(1 for i, y in want.items() if y and i not in got))
    print(f"{s} turns={len(want)+1} labelled_Y={sum(want.values())} program={len(got)} tp={a} fp={b} fn={c}")
    tp, fp, fn = tp + a, fp + b, fn + c
p, r = (tp / (tp + fp) if tp + fp else None), (tp / (tp + fn) if tp + fn else None)
verdict = "INVALID" if tp + fn < 10 else "PASS" if p is not None and p >= 0.8 and r >= 0.8 else "FAIL"
print(f"TOTAL tp={tp} fp={fp} fn={fn} precision={p} recall={r} verdict={verdict}")
