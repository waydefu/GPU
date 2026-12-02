#!/usr/bin/env python3
"""dp-fcng-judge.py <job> — DP-FCNG verdict from fcng.tsv, compat-A.txt, compat-B.txt and FREEZE.md thresholds.
Rules are fixed here and in the FREEZE template; thresholds are read from FREEZE.md only.
  INVALID           any timed cell of A failed (rc != 0), or a workload's OUT differs between A and B, or
                    fewer than FCNG_ROUNDS_MIN complete rounds, or a guard abort (cells.tsv INVALID).
  NO-GO-COMPAT      B could not run W1 or W2 at all, or a compat check that passes under A fails under B
                    (listed; a difference only in uname/proc_self text is recorded, not counted).
  PROMISING         median B/A ratio of W2 AND W3 <= FCNG_PROMISING_MAX, and no NO-GO-COMPAT.
  NOT-PROMISING     median B/A ratio of W2 AND W3 >= FCNG_NOT_PROMISING_MIN.
  INCONCLUSIVE      otherwise.
W1, W4, W5 ratios are reported, not judged. A verdict is a research result only."""
import re, sys, statistics as st
J = sys.argv[1]
fz = open(f"{J}/FREEZE.md").read()
num = lambda k: float(re.search(rf"^{k}=([0-9.]+)", fz, re.M).group(1))
rows = [l.rstrip("\n").split("\t") for l in open(f"{J}/fcng.tsv")][1:]
cells = [l.rstrip("\n").split("\t") for l in open(f"{J}/cells.tsv")] if __import__("os").path.exists(f"{J}/cells.tsv") else []
def compat(arm):
    d = {}
    for l in open(f"{J}/compat-{arm}.txt", errors="replace"):
        m = re.match(r"C_(\w+)=rc(\d+):(.*)", l.rstrip("\n"))
        if m: d[m.group(1)] = (int(m.group(2)), m.group(3).strip())
    return d
ca, cb = compat("A"), compat("B")
reasons = []
if any(c[1] == "INVALID" for c in cells if len(c) > 1 and not c[0].startswith("compat-B")):
    reasons.append("guard or cell INVALID: " + ", ".join(c[0] for c in cells if len(c) > 1 and c[1] == "INVALID"))
work = {}
for r, a, w, ms, rc, out in rows:
    work.setdefault(w, {}).setdefault(a, []).append((int(r), int(ms), int(rc), out))
rounds = {int(r) for r, *_ in rows}
if len(rounds) < num("FCNG_ROUNDS_MIN"):
    reasons.append(f"only {len(rounds)} rounds")
for w, arms in sorted(work.items()):
    if any(rc != 0 for _, _, rc, _ in arms.get("A", [])):
        reasons.append(f"{w}: a cell of A failed")
    outs_a = {o for *_, o in arms.get("A", []) if o != "null"}
    outs_b = {o for _, _, rc, o in arms.get("B", []) if rc == 0 and o != "null"}
    if w != "W1" and outs_b and outs_a != outs_b:
        reasons.append(f"{w}: OUT differs A={sorted(outs_a)} B={sorted(outs_b)}")
def ratio(w):
    a, b = work.get(w, {}).get("A", []), work.get(w, {}).get("B", [])
    if not a or not b or any(rc != 0 for _, _, rc, _ in b): return None
    ra = {}
    for r, ms, _, _ in a: ra.setdefault(r, []).append(ms)
    rb = {}
    for r, ms, _, _ in b: rb.setdefault(r, []).append(ms)
    vals = [st.mean(rb[r]) / st.mean(ra[r]) for r in sorted(set(ra) & set(rb)) if st.mean(ra[r]) > 0]
    return round(st.median(vals), 3) if vals else None
ratios = {w: ratio(w) for w in ("W1", "W2", "W3", "W4", "W5")}
compat_fail = [k for k, (rc, out) in ca.items() if rc == 0 and k not in ("uname", "proc_self") and cb.get(k, (1, ""))[0] != 0]
compat_text = [k for k, v in ca.items() if k in cb and cb[k][0] == 0 and v[1] != cb[k][1]]
print("ratios B/A (median over rounds):", ratios)
print("compat: A pass, B fail:", compat_fail or "none", "| text differs:", compat_text or "none")
if reasons:
    v = "INVALID (" + "; ".join(reasons) + ")"
elif ratios["W1"] is None or ratios["W2"] is None:
    v = "NO-GO-COMPAT (fake-chroot-ng could not run W1/W2 in every round)"
elif compat_fail:
    v = "NO-GO-COMPAT (" + ", ".join(compat_fail) + ")"
elif ratios["W3"] is not None and max(ratios["W2"], ratios["W3"]) <= num("FCNG_PROMISING_MAX"):
    v = f"PROMISING (W2 {ratios['W2']}, W3 {ratios['W3']} <= {num('FCNG_PROMISING_MAX')})"
elif ratios["W3"] is not None and min(ratios["W2"], ratios["W3"]) >= num("FCNG_NOT_PROMISING_MIN"):
    v = f"NOT-PROMISING (W2 {ratios['W2']}, W3 {ratios['W3']} >= {num('FCNG_NOT_PROMISING_MIN')})"
else:
    v = f"INCONCLUSIVE (W2 {ratios['W2']}, W3 {ratios['W3']})"
print("VERDICT:", v)
