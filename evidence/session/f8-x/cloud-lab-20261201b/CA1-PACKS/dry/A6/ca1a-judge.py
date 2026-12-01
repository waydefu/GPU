#!/usr/bin/env python3
"""ca1a-judge.py <job dir> — ET-07 判讀（只讀 FREEZE.md 的門檻；規則寫死，看資料後不得改）。
輸出 judge.json。狀態：INVALID／CHOREO_DOMINANT／HANDOFF_DOMINANT／MIXED（＋ANDROID_AM_PATH 旗標）。
五段缺一 → 該樣本 INVALID；有效樣本不足、紅色對照沒紅、時間戳擾動超門檻、牆鐘跳動 → 整包 INVALID。"""
import csv, json, os, re, statistics as st, sys
J = sys.argv[1]
fz = open(f"{J}/FREEZE.md").read()
def num(k): return float(re.search(rf"^{k}=([0-9.]+)", fz, re.M).group(1))
need = ("S1", "S2", "S3", "S4", "S5")
def load_ts(p):
    d = {}
    for l in open(p, errors="replace"):
        f = l.split()
        if len(f) == 2 and f[0] in need + ("SD", "SE"): d.setdefault(f[0], float(f[1]))
        elif len(f) == 2 and f[0] == "VIA": d["VIA"] = f[1]
    return d
walls = {}
for r in csv.reader(open(f"{J}/ca1a/walls.csv")):
    tag, arm, i, s, e = r; walls[(tag, arm, int(i))] = (float(s), float(e))
clock_bad = set()
if os.path.exists(f"{J}/ca1a/clock.tsv"):
    for l in open(f"{J}/ca1a/clock.tsv"):
        tag, drift = l.split()[:2]
        if abs(float(drift)) > num("CLOCK_STEP_MAX_MS"): clock_bad.add(tag)
rows, invalid = [], 0
for (tag, arm, i), (s, e) in sorted(walls.items()):
    if arm != "v1i": continue
    ts = load_ts(f"{J}/ca1a/{tag}-{arm}-{i}.ts")
    if tag in clock_bad or not all(k in ts for k in need) or not (ts["S1"] <= ts["S2"] <= ts["S3"] <= ts["S4"] <= ts["S5"]):
        invalid += 1; continue
    rows.append({"tag": tag, "i": i, "S": ts, "a": (ts["S2"] - ts["S1"]) * 1e3, "b": (ts["S3"] - ts["S2"]) * 1e3,
                 "c": (ts["S4"] - ts["S3"]) * 1e3, "d": (ts["S5"] - ts["S4"]) * 1e3, "tot": (ts["S5"] - ts["S1"]) * 1e3,
                 "wall": (e - s) * 1e3, "via": ts.get("VIA")})
out = {"valid_samples": len(rows), "invalid_samples": invalid}
red = json.load(open(f"{J}/ca1a/redcontrol.json")) if os.path.exists(f"{J}/ca1a/redcontrol.json") else None
v = None
if red is None or red.get("valid_of_red", 1) != 0 or red.get("n_red", 0) < 1:
    v = "INVALID (red control: the arm with S3 stamp removed must yield 0 valid samples)"
elif len(rows) < num("CA1A_MIN_VALID"):
    v = f"INVALID (valid samples {len(rows)} < CA1A_MIN_VALID)"
if v is None:
    med = lambda k: st.median([r[k] for r in rows])
    plain = [(e - s) * 1e3 for (tag, arm, i), (s, e) in walls.items() if arm == "v1p" and tag not in clock_bad]
    inst = [r["wall"] for r in rows]
    ovh = st.median(inst) - st.median(plain) if plain else None
    out.update({k + "_p50_ms": round(med(k), 2) for k in ("a", "b", "c", "d", "tot", "wall")})
    out["stamp_overhead_ms"] = None if ovh is None else round(ovh, 2)
    am = sum(1 for r in rows if r["via"] and r["via"].startswith("am")) / len(rows)
    out["am_path_share"] = round(am, 3)
    if ovh is None or abs(ovh) > num("STAMP_OVERHEAD_MAX_MS"):
        v = f"INVALID (stamp overhead {ovh} ms > STAMP_OVERHEAD_MAX_MS)"
    else:
        tot = med("tot"); sa, sb = (med("a") + med("d")) / tot, med("b") / tot
        out["share_choreo"] = round(sa, 3); out["share_handoff"] = round(sb, 3)
        if sb >= num("HANDOFF_FRAC") and am >= num("AM_SHARE_MIN"):
            v = "HANDOFF_DOMINANT+ANDROID_AM_PATH (turn D1 to the Android-specific item; v2 does not enter V3)"
        elif sb >= num("HANDOFF_FRAC"):
            v = "HANDOFF_DOMINANT (daemon/tracer start dominates; v2 still enters V3 but its direct fork must remove it)"
        elif sa >= num("CHOREO_FRAC"):
            v = "CHOREO_DOMINANT (v2 enters V3)"
        else:
            v = "MIXED (v2 enters V3; no single segment dominates)"
stops = f"{J}/ca1a/stops.json"
if os.path.exists(stops):
    s = json.load(open(stops)); out["interface_tracer_stops_per_cmd_median"] = {a: sorted(x)[len(x)//2] for a, x in s.items() if x}
out["verdict"] = v
json.dump(out, open(f"{J}/ca1a-judge.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False)); print("VERDICT:", v)
