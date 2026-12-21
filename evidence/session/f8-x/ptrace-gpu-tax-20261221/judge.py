#!/usr/bin/env python3
"""Apply PTRACE-GPU-TAX-01-FREEZE.md to run-01/*.out and chain.log. Usage: judge.py <run-dir>"""
import re, statistics as st, sys
from pathlib import Path

R = Path(sys.argv[1])
chain = (R / "chain.log").read_text()
res, info, valid = {}, {}, {}
for c in "ABC":
    for r in range(1, 6):
        L = f"{c}{r}"
        txt = (R / f"{L}.out").read_text() if (R / f"{L}.out").exists() else ""
        rc = (R / f"{L}.rc").read_text().strip() if (R / f"{L}.rc").exists() else "missing"
        tp = re.search(r"TracerPid:\s*(\d+)", txt)
        tp = int(tp.group(1)) if tp else None
        end = re.search(rf"^{L} end .* therm_after=(\d+)", chain, re.M)
        beg = re.search(rf"^{L} start .* therm_before=(\d+)", chain, re.M)
        therm = max(int(beg.group(1)), int(end.group(1))) if beg and end else None
        why = []
        if rc != "0": why.append(f"rc={rc}")
        if f"DONE label={L}" not in txt: why.append("no DONE")
        if 'device="Adreno (TM) 840"' not in txt or 'driver="turnip Mesa driver"' not in txt: why.append("device")
        if tp is None or (c == "A") != (tp == 0): why.append(f"TracerPid={tp}")
        if therm is None or therm >= 80000: why.append(f"therm={therm}")
        valid[L] = why
        d = {}
        for m in re.finditer(r"RESULT label=\S+ test=(\S+) n=\d+ (?:median_us=([\d.]+)|per_submit_us=([\d.]+))", txt):
            d[m.group(1)] = float(m.group(2) or m.group(3))
        res[L] = d
        info[L] = (tp, therm)
        print(f"{L} rc={rc} tracer={tp} therm_max={therm} {'VALID' if not why else 'INVALID ' + ','.join(why)} " +
              " ".join(f"{k}={v:.1f}" for k, v in d.items()))

rounds = [r for r in range(1, 6) if not valid[f"A{r}"] and not valid[f"B{r}"]]
print(f"\nvalid A/B rounds: {rounds}")
if len(rounds) < 3:
    print("VERDICT PTRACE_GPU_TAX_INVALID (fewer than 3 valid rounds)"); sys.exit(0)

def med(c, t, rs): return st.median(res[f"{c}{r}"][t] for r in rs)
ctl = [res[f"B{r}"]["ctl_open_close"] / res[f"A{r}"]["ctl_open_close"] for r in rounds]
print("J0 ctl_open_close B/A per round:", [f"{x:.2f}" for x in ctl], "median", f"{st.median(ctl):.2f}")
if st.median(ctl) < 2.0:
    print("VERDICT TOOL_CANNOT_SEE_TRACER -> attempt INVALID"); sys.exit(0)
print("J0 TOOL_VALID")

for t in ["ctl_open_close", "submit_empty", "submit_fill", "alloc_free", "pipelined"]:
    a, b = med("A", t, rounds), med("B", t, rounds)
    cs = [r for r in rounds if not valid[f"C{r}"]]
    c = med("C", t, cs) if cs else float("nan")
    spread = {k: max(res[f"{k}{r}"][t] for r in rounds) / min(res[f"{k}{r}"][t] for r in rounds) for k in "AB"}
    noisy = [k for k, s in spread.items() if s > 1.5]
    print(f"{t:15s} A={a:9.2f} B={b:9.2f} C={c:9.2f} us  tax(B-A)={b-a:+9.2f} us  B/A={b/a:5.2f}  C/A={c/a:5.2f}"
          f"  spread A={spread['A']:.2f} B={spread['B']:.2f}{'  NOISY:' + ','.join(noisy) if noisy else ''}")

a, b = med("A", "pipelined", rounds), med("B", "pipelined", rounds)
tax = b - a
pct = tax / 8333.0 * 100
j1 = ("PTRACE_GPU_TAX_NEGLIGIBLE" if tax <= 0 or pct < 1 else
      "PTRACE_GPU_TAX_MODERATE" if pct < 10 else "PTRACE_GPU_TAX_LARGE")
j2 = "SPROUT_CLAIM_CONSISTENT_ON_SUBMIT_PATH" if b / a >= 5 else "SPROUT_CLAIM_NOT_REPRODUCED_ON_SUBMIT_PATH"
print(f"\nJ1 pipelined tax={tax:+.2f} us = {pct:+.3f}% of 8333 us -> {j1}")
print(f"J2 pipelined B/A={b/a:.3f} -> {j2}")
