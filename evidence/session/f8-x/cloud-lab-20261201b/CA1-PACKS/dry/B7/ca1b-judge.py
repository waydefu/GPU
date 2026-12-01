#!/usr/bin/env python3
"""ca1b-judge.py <job dir> — ET-08／V3 判讀。門檻只從 FREEZE.md 讀；規則寫死。
狀態優先序：INVALID > ELIMINATED_NATIVE_DAEMON > V15_PREFERRED > GO > CONDITIONAL_V15 > NOT_GO。"""
import csv, json, os, re, statistics as st, sys
J = sys.argv[1]
fz = open(f"{J}/FREEZE.md").read()
def num(k): return float(re.search(rf"^{k}=([0-9.]+)", fz, re.M).group(1))
rows = [r for r in csv.reader(open(f"{J}/ca1b/abba.csv"))]
d = {}
clock_bad = set(l.split()[0] for l in open(f"{J}/ca1b/clock.tsv") if abs(float(l.split()[1])) > num("CLOCK_STEP_MAX_MS")) if os.path.exists(f"{J}/ca1b/clock.tsv") else set()
for tag, arm, i, pos, s, e, rc in rows:
    if tag in clock_bad: continue
    d.setdefault(arm, []).append((float(e) - float(s)) * 1e3 if rc == "0" else None)
bad_rc = {a: sum(1 for x in v if x is None) for a, v in d.items()}
d = {a: [x for x in v if x is not None] for a, v in d.items()}
out = {"n": {a: len(v) for a, v in d.items()}, "nonzero_rc_samples": bad_rc}
inv = []
for a in ("v1", "v1b", "v15", "v2"):
    if len(d.get(a, [])) < num("CA1B_MIN_SAMPLES"): inv.append(f"too few samples for {a}")
if bad_rc.get("v2", 0) or bad_rc.get("v1", 0): inv.append("non-zero rc samples in timing cells")
sem = [l.rstrip("\n").split("\t") for l in open(f"{J}/ca1b/semantic.tsv")] if os.path.exists(f"{J}/ca1b/semantic.tsv") else []
S = {}
for a, t, c, s_, det in (x + [""] * (5 - len(x)) for x in sem): S.setdefault(a, {})[t] = (c, s_, det)
# 應紅對照：v2x（客戶端把 rc 0 改成 1）在 G 類至少有一個 FAIL，否則語意測試是瞎的
red_fail = [t for t, (c, s_, _) in S.get("v2x", {}).items() if c == "G" and s_ == "FAIL"]
if not red_fail: inv.append("red control: v2x (broken rc) produced no FAIL in the semantic list")
for a in ("v1", "v15", "v2"):
    if any(s_ == "INVALID" for (c, s_, _) in S.get(a, {}).values() if c == "G"): inv.append(f"semantic INVALID cells in {a}")
v1, v1b = st.median(d["v1"]) if d.get("v1") else None, st.median(d["v1b"]) if d.get("v1b") else None
if v1 and v1b and abs(v1 / v1b - 1) > num("AA_TOL"): inv.append(f"A/A control out of tolerance: v1/v1b={v1/v1b:.3f}")
stops = json.load(open(f"{J}/ca1b/stops.json")) if os.path.exists(f"{J}/ca1b/stops.json") else {}
med = lambda a: st.median(stops[a]) if stops.get(a) else None
if not (med("v1") and med("v2")): inv.append("interface-tracer stop counts missing")
deaths = int(open(f"{J}/ca1b/daemon-deaths.txt").read().split()[0]) if os.path.exists(f"{J}/ca1b/daemon-deaths.txt") else None
if deaths is None: inv.append("daemon death count missing")
if inv:
    out["verdict"] = "INVALID (" + "; ".join(inv) + ")"
else:
    p = {a: st.median(d[a]) for a in ("v1", "v15", "v2")}; r = p["v2"] / p["v1"]; sr = med("v2") / med("v1")
    out.update({"p50_ms": {a: round(x, 2) for a, x in p.items()}, "p50_ratio_v2_over_v1": round(r, 3), "stops_ratio_v2_over_v1": round(sr, 3),
                "stops_median": {a: med(a) for a in ("v1", "v15", "v2") if med(a)}, "v15_over_v2": round(p["v15"] / p["v2"], 2),
                "daemon_deaths_per_100": deaths})
    gfail = {a: [t for t, (c, s_, _) in S.get(a, {}).items() if c == "G" and s_ == "FAIL"] for a in ("v1", "v15", "v2")}
    out["semantic_G_fail"] = gfail
    dup = [t for t in gfail["v2"] if t in ("exactly-once", "daemon-absent-fallback")]
    if r > num("COND_P50_MAX") or deaths > num("DAEMON_DEATH_MAX") or dup:
        v = "ELIMINATED_NATIVE_DAEMON (p50 ratio > COND_P50_MAX, or daemon deaths > DAEMON_DEATH_MAX, or duplicate/mis-fallback)"
    elif p["v15"] <= num("V15_VS_V2_MAX") * p["v2"]:
        v = "V15_PREFERRED (v1.5 within V15_VS_V2_MAX of v2: choose v1.5, no new native parser)"
    elif r <= num("GO_P50_MAX") and sr <= num("GO_STOPS_MAX") and not gfail["v2"]:
        v = "GO (v2 meets p50, stop-count and semantic gates)"
    elif r <= num("COND_P50_MAX") and r > num("GO_P50_MAX"):
        v = "CONDITIONAL_V15 (p50 between GO and ELIMINATE thresholds: adopt v1.5)"
    else:
        v = "NOT_GO (p50 ok but stop-count or semantic gate failed: fix first)"
    out["verdict"] = v
rec = {a: {t: det for t, (c, s_, det) in S.get(a, {}).items() if c == "R"} for a in S}
out["records_for_user_decision"] = rec
json.dump(out, open(f"{J}/ca1b-judge.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False)); print("VERDICT:", out["verdict"])
# tampered
