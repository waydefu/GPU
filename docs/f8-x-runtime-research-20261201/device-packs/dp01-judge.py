#!/usr/bin/env python3
"""dp01-judge.py <job dir> — OFFLINE verdict for DP-01 (S4b). Reads FREEZE.md thresholds; never run on the device.
Writes verdict.json and prints a text summary. Deterministic (bootstrap uses BOOT_SEED). Stdlib only: run with `python3 -I`.
Verdict: GO | INCONCLUSIVE | NO | INVALID  (plus diagnostics; see FREEZE sections B-G)."""
import json, math, os, random, re, statistics as st, sys

PILOT = "--pilot" in sys.argv[1:]          # S4c: pilot attempt (sigma / n_needed only; never a D3 verdict)
J = [a for a in sys.argv[1:] if a != "--pilot"][0]
def rd(n): return open(os.path.join(J, n)).read()
def has(n): return os.path.exists(os.path.join(J, n))

F = {}
for l in rd("FREEZE.md").splitlines():
    m = re.match(r"^([A-Z0-9_]+)=([0-9][0-9.]*)", l)
    if m: F[m.group(1)] = float(m.group(2))
def K(k):
    if k not in F: sys.exit(f"FREEZE.md lacks {k}")
    return F[k]
ROUNDS = int(K("ROUNDS"))
cells = {}
if has("cells.tsv"):
    for l in rd("cells.tsv").splitlines():
        p = l.split("\t")
        if len(p) >= 2: cells[p[0]] = p[1]
def ok(c): return cells.get(c) == "ok"
def wall(r, name):
    c = f"wl-r{r}-{name}"
    if not ok(c): return None
    try: return float(json.load(open(os.path.join(J, c + ".json")))["res"]["git_status"]["median_ms"])
    except Exception: return None

# freq / idle / mech readers --------------------------------------------------------------------------------------
def freq_mean(cell, cpus):
    v = []
    if not has("freq.tsv"): return None
    for l in rd("freq.tsv").splitlines():
        p = l.split("\t")
        if len(p) == 5 and p[1] == cell and p[2] == "run" and int(p[3]) in cpus and p[4] != "null": v.append(float(p[4]))
    return st.mean(v) if v else None
def idle_rate(cell, cpus):
    """cpuidle entries per second (all states >0) from pre/post usage deltas; None if unreadable."""
    if not has("idle.tsv"): return None
    rows = {"pre": {}, "post": {}}; ts = {}
    for l in rd("idle.tsv").splitlines():
        p = l.split("\t")
        if len(p) != 8 or p[1] != cell or p[2] not in rows or int(p[3]) not in cpus: continue
        ts.setdefault(p[2], []).append(int(p[0]))
        if p[6] == "null": return None
        if p[4] != "0": rows[p[2]][(int(p[3]), p[4])] = int(p[6])
    if not rows["pre"] or set(rows["pre"]) != set(rows["post"]): return None
    d = sum(rows["post"][k] - rows["pre"][k] for k in rows["pre"])
    dt = (max(ts["post"]) - min(ts["pre"])) / 1e6
    return d / dt if dt > 0 else None
def mech_p50(fn, mode):
    if not has(fn): return None
    for l in rd(fn).splitlines():
        m = re.match(rf"^{re.escape(mode)}\s+mean=\s*[\d.]+ ns\s+p50=\s*(\d+)", l)
        if m and "err=0 mism=0" in l: return int(m.group(1))
    return None
def sd(x): return st.stdev(x) if len(x) > 1 else None

def _sigmas():
    nat = {}
    if has("native-control.txt"):
        for l in rd("native-control.txt").splitlines():
            m = re.match(r"native place=(\S+) us=(\d+)", l)
            if m: nat.setdefault(m.group(1), []).append(int(m.group(2)))
    sn = sd([math.log(x) for x in nat.get("-", [])]) if len(nat.get("-", [])) > 2 else None
    return nat, sn

if PILOT:
    # The pilot must be blind to the decision quantity: refuse any job that contains S2/S6/C23/X23*/POSB/X26 or mech/pipepp material.
    bad = [c for c in cells if not re.fullmatch(r"wl-r\d+-(U|U0|U2)", c)]
    bad += [f for f in os.listdir(J) if re.match(r"(mech|pw)-r\d+", f) or (re.match(r"wl-r\d+-", f) and not re.fullmatch(r"wl-r\d+-(U|U0|U2)\.(json|log)", f))]
    if int(K("PILOT")) != 1: bad.append("FREEZE.md has PILOT!=1")
    if bad:
        print("REFUSED: not a clean pilot job (the pilot must not see the decision quantity):", sorted(set(bad))); sys.exit(2)
    rows, aa = [], []
    for r in range(1, ROUNDS + 1):
        U, U2, U0 = wall(r, "U"), wall(r, "U2"), wall(r, "U0")
        if U and U2: aa.append(math.log(U / U2))
        rows.append({"round": r, "U": U, "U2": U2, "U0": U0})
    _, sig_nat = _sigmas(); sig_aa = sd(aa)
    ab = [abs(math.log(r["U"] / r["U0"])) for r in rows if r["U"] and r["U0"]]
    h = math.log(K("E2E_GAIN_MIN") / K("E2E_GRAY_LOW")) / 2
    P = {"rounds_run": ROUNDS, "valid_AA_rounds": len(aa), "sigma_AA": sig_aa, "sigma_NAT": sig_nat, "h": h, "d3_verdict": None,
         "sampler_ab_median_abs_ln_U_over_U0": round(st.median(ab), 4) if ab else None, "rounds": rows}
    sig = max([x for x in (sig_aa, sig_nat) if x is not None], default=None)
    P["sigma_used"] = sig
    if len(aa) < 3 or sig_aa is None or sig_nat is None:
        P["status"] = "INSUFFICIENT_PILOT"; P["message"] = "先導樣本不足（有效 U/U2 輪數 <3 或原生對照缺）：不產生 ROUNDS 建議；需新的先導 attempt"
    elif sig_nat > K("SIGMA_NAT_MAX"):
        P["status"] = "NOISY_ENV"; P["message"] = f"σ_NAT={sig_nat:.3f} > SIGMA_NAT_MAX：環境太吵，先導 INVALID（不是 FAIL）；D3 維持預設關閉"
    else:
        n_needed = math.ceil((1.96 * sig / h) ** 2); P["n_needed"] = n_needed
        if n_needed > K("ROUNDS_CAP"):
            P["status"] = "UNDERPOWERED"; P["message"] = "DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測"
        else:
            P["status"] = "OK"; P["recommended_rounds"] = max(4, n_needed)
            P["message"] = f"建議正式 attempt ROUNDS={max(4, n_needed)}（n_needed={n_needed}，ROUNDS_CAP={int(K('ROUNDS_CAP'))}）；寫入正式 FREEZE 的 ROUNDS 與 PILOT_ROUNDS_REC，並記錄本先導 job 編號與其 sha256sums.txt 的雜湊"
    if ab and st.median(ab) > K("SAMPLER_EFFECT_MAX"): P["message"] += "；注意：取樣器 A/B 擾動超限（正式 attempt 的 GO/NO 會被降為 INCONCLUSIVE）"
    P["note"] = "先導 attempt 本身不產生 D3 判決"
    json.dump(P, open(os.path.join(J, "pilot.json"), "w"), indent=1, default=str)
    print(P["status"], "|", P["message"], "| sigma_AA", sig_aa, "sigma_NAT", sig_nat, "| no D3 verdict"); sys.exit(0)
if int(K("PILOT")) != 0: sys.exit("FREEZE.md has PILOT=1: run with --pilot (a pilot job has no D3 verdict)")
_txt = rd("FREEZE.md")
pj = re.search(r"^PILOT_JOB=([A-Za-z0-9._-]+)", _txt, re.M); ps = re.search(r"^PILOT_SHA256=([0-9a-f]{64})", _txt, re.M)

V = {"attempt_notes": [], "diagnostics": {}}
V["pilot_ref"] = {"job": pj.group(1) if pj else None, "sha256sums_hash": ps.group(1) if ps else None, "rounds_rec": F.get("PILOT_ROUNDS_REC")}
# 1. per-round ratios (only rounds where U, U2, S2 are all valid and not thermally cut) ------------------------------
base_s2 = freq_mean("wl-r1-S2", {2})
R, rows, thermal = {}, [], []
for r in range(1, ROUNDS + 1):
    U, U2, S2 = wall(r, "U"), wall(r, "U2"), wall(r, "S2")
    f = freq_mean(f"wl-r{r}-S2", {2})
    cut = base_s2 is not None and f is not None and f / base_s2 < K("FREQ_CUT_MIN")
    if cut: thermal.append(r)
    if None in (U, U2, S2) or cut: rows.append({"round": r, "valid": False, "thermal_cut": cut}); continue
    R[r] = U / S2
    rows.append({"round": r, "valid": True, "U": U, "U2": U2, "S2": S2, "R": round(U / S2, 4), "AA": round(math.log(U / U2), 4)})
V["rounds"] = rows
# 2. controls ---------------------------------------------------------------------------------------------------------
pos = [r for r in range(1, ROUNDS + 1) if wall(r, "POSB") and wall(r, "S2") and wall(r, "POSB") / wall(r, "S2") >= K("POS_BURN_SLOWDOWN_MIN")]
red = [r for r in range(1, ROUNDS + 1) if wall(r, "X26") and wall(r, "U") and wall(r, "X26") / wall(r, "U") >= K("CROSS_CLUSTER_RED_MIN")]
V["pos_control_valid_rounds"], V["red_control_valid_rounds"] = pos, red
nat = {}
if has("native-control.txt"):
    for l in rd("native-control.txt").splitlines():
        m = re.match(r"native place=(\S+) us=(\d+)", l)
        if m: nat.setdefault(m.group(1), []).append(int(m.group(2)))
sig_nat = sd([math.log(x) for x in nat.get("-", [])]) if len(nat.get("-", [])) > 2 else None
aa = [row["AA"] for row in rows if row["valid"]]
sig_aa = sd(aa)
sig = max([s for s in (sig_aa, sig_nat) if s is not None], default=None)
h = math.log(K("E2E_GAIN_MIN") / K("E2E_GRAY_LOW")) / 2
n_needed = math.ceil((1.96 * sig / h) ** 2) if sig is not None else None
V["sigma"] = {"AA": sig_aa, "NAT": sig_nat, "used": sig, "n_needed": n_needed, "rounds_run": ROUNDS}
nat_flag = None
if nat.get("-") and nat.get("2"):
    rnd = random.Random(int(K("BOOT_SEED"))); a, b = nat["-"], nat["2"]
    rs = sorted(st.median(rnd.choices(b, k=len(b))) / st.median(rnd.choices(a, k=len(a))) for _ in range(int(K("BOOT_N"))))
    lo, hi = rs[int(0.025 * len(rs))], rs[int(0.975 * len(rs)) - 1]
    nat_flag = {"ratio_2_over_unpinned_ci95": [round(lo, 3), round(hi, 3)],
                "shifted": bool(abs(lo - 1) > K("NATIVE_CONTROL_TOLERANCE") or abs(hi - 1) > K("NATIVE_CONTROL_TOLERANCE"))}
V["native_control"] = nat_flag
# 3. verdict ----------------------------------------------------------------------------------------------------------
why = []
if not pj or not ps: why.append("formal attempt does not record the pilot job id and sha256 (FREEZE PILOT_JOB / PILOT_SHA256)")
if "PILOT_ROUNDS_REC" not in F: why.append("FREEZE lacks PILOT_ROUNDS_REC")
elif ROUNDS < F["PILOT_ROUNDS_REC"] or F["PILOT_ROUNDS_REC"] > K("ROUNDS_CAP"): why.append("ROUNDS below the pilot recommendation or recommendation above ROUNDS_CAP")
if len(pos) < K("POS_ROUNDS_MIN"): why.append("positive control not seen in enough rounds: harness cannot see a regression")
if len(red) < K("RED_ROUNDS_MIN"): why.append("cross-cluster red control not red: pinning may not have taken effect")
if sig_nat is None: why.append("native control missing")
elif sig_nat > K("SIGMA_NAT_MAX"): why.append(f"sigma_NAT {sig_nat:.3f} > SIGMA_NAT_MAX: environment too noisy")
if len(R) < int(K("ROUNDS_PASS_MIN")): why.append("fewer valid rounds than ROUNDS_PASS_MIN")
if why: V["verdict"] = "INVALID"; V["reasons"] = why
else:
    hi_n = sum(1 for x in R.values() if x >= K("E2E_GAIN_MIN"))
    lo_n = sum(1 for x in R.values() if x < K("E2E_GRAY_LOW"))
    V["hi_rounds"], V["lo_rounds"] = hi_n, lo_n
    v = "GO" if hi_n >= K("ROUNDS_PASS_MIN") else "NO" if lo_n >= K("ROUNDS_PASS_MIN") else "INCONCLUSIVE"
    if v in ("GO", "NO") and n_needed is not None and n_needed > ROUNDS:
        v = "INCONCLUSIVE"; V["reasons"] = [f"NOISY: sigma needs n_needed={n_needed} rounds > {ROUNDS}; next attempt must use n>={n_needed}"]
    if v in ("GO", "NO") and nat_flag and nat_flag["shifted"]:
        v = "INCONCLUSIVE"; V["reasons"] = ["native control shifted by pinning: cannot attribute"]
    V["verdict"] = v
ab = [abs(math.log(wall(r, "U") / wall(r, "U0"))) for r in range(1, ROUNDS + 1) if wall(r, "U") and wall(r, "U0")]
V["sampler_ab"] = {"median_abs_ln_U_over_U0": round(st.median(ab), 4) if ab else None}
if ab and st.median(ab) > K("SAMPLER_EFFECT_MAX") and V["verdict"] in ("GO", "NO"):
    V["verdict"] = "INCONCLUSIVE"; V["reasons"] = ["sampler perturbs the decision quantity (U vs U0)"]
V["scope"] = "tool-layer wall clock of git status on the experiment copy; NOT end-to-end; GUI latency and 5-min thermal are NOT_MEASURED (DP-E2E)"

# 4. diagnostics ------------------------------------------------------------------------------------------------------
D = V["diagnostics"]
# F3 spin, per placement
spin = {}
for pl in ("2,3", "2,6"):
    rr = []
    for r in range(1, ROUNDS + 1):
        a = mech_p50(f"mech-r{r}-{pl.replace(',', '_')}.txt", "ptrace-secc"); b = mech_p50(f"mech-r{r}-{pl.replace(',', '_')}.txt", "ptrace-secc-spin")
        if a and b: rr.append(b / a)
    eff = sum(1 for x in rr if x <= K("SPIN_EFFECTIVE_MAX")); ine = sum(1 for x in rr if x >= K("SPIN_INEFFECTIVE_MIN"))
    n = int(K("ROUNDS_PASS_MIN"))
    spin[pl] = {"r_spin": [round(x, 3) for x in rr], "class": ("effective" if eff >= n else "ineffective" if ine >= n else "partial") if rr else "null"}
cl = {v["class"] for v in spin.values()}
spin["type"] = ("DroidDeck-like" if cl == {"effective"} else "SPIN-01-like" if cl == {"ineffective"} else "mixed/partial/null")
D["spin"] = spin
# F4 H-FREQ / H-IDLE
def med(x): return st.median(x) if x else None
rf, rb, rF, wb, wf, up_b, up_F, ib = [], [], [], [], [], [], [], []
for r in range(1, ROUNDS + 1):
    fS2, fX, fB, fF = freq_mean(f"wl-r{r}-S2", {2}), freq_mean(f"wl-r{r}-X23", {2, 3}), freq_mean(f"wl-r{r}-X23B", {2, 3}), freq_mean(f"wl-r{r}-X23F", {2, 3})
    if fS2 and fX: rf.append(fS2 / fX)
    if fB and fX: up_b.append(fB / fX)
    if fF and fX: up_F.append(fF / fX)
    X, B, Fw = wall(r, "X23"), wall(r, "X23B"), wall(r, "X23F")
    if X and B: rb.append((B / X, (fB / fX) if fB and fX else None))
    if X and Fw: rF.append((Fw / X, (fF / fX) if fF and fX else None))
    p0, pB, pF = (mech_p50(f"pw-r{r}-{s}.txt", "pipepp") for s in "0BF")
    if p0 and pB: wb.append(pB / p0)
    if p0 and pF: wf.append(pF / p0)
    iX, iB = idle_rate(f"wl-r{r}-X23", {2, 3}), idle_rate(f"wl-r{r}-X23B", {2, 3})
    if iX and iB is not None: ib.append(iB / iX)
U = K("FREQ_RATIO_MIN")
rb_valid = [x for x, u in rb if u is not None and u >= U]       # uplift check (H2S4-3): burn cell without uplift carries no information
rF_valid = [x for x, u in rF if u is not None and u >= U]
n = int(K("ROUNDS_PASS_MIN")); RC, NR = K("BURN_RECOVER_MAX"), K("BURN_NORECOVER_MIN")
Bw = len(rb_valid) >= n and sum(1 for x in rb_valid if x <= RC) >= n
Bn = len(rb_valid) >= n and sum(1 for x in rb_valid if x >= NR) >= n
F_run = any(cells.get(f"wl-r{r}-X23F") for r in range(1, ROUNDS + 1))
Fw = F_run and len(rF_valid) >= n and sum(1 for x in rF_valid if x <= RC) >= n
Fn = F_run and len(rF_valid) >= n and sum(1 for x in rF_valid if x >= NR) >= n
Wb = len(wb) >= n and sum(1 for x in wb if x <= K("W_DROP_MAX")) >= n
Wf = len(wf) >= n and sum(1 for x in wf if x <= K("W_DROP_MAX")) >= n
Ib = len(ib) >= n and sum(1 for x in ib if x <= K("IDLE_SUPPRESS_MAX")) >= n
if len(rb_valid) < n: concl = "no-information (burn cell did not raise frequency by FREQ_RATIO_MIN in enough rounds, or invalid)"
elif Bn: concl = "neither H-FREQ nor H-IDLE supported (burn raised frequency, no recovery)"
elif Bw and not F_run: concl = "indistinguishable (FREQ or IDLE): freq-only control NOT_RUN"
elif Bw and Fw and Wb and not Wf: concl = "mixed (H-FREQ and H-IDLE)"
elif Bw and Fw and not (Wb and not Wf): concl = "H-FREQ"
elif Bw and Fn and Wb and not Wf and Ib: concl = "H-IDLE"
else: concl = "no-information / other combination"
D["freq_idle"] = {"r_freq_S2_over_X23": round(med(rf), 3) if rf else None, "r_burn": [round(x, 3) for x, _ in rb], "uplift_B": [round(x, 3) for x in up_b],
                  "r_F": [round(x, 3) for x, _ in rF], "uplift_F": [round(x, 3) for x in up_F], "W_burn_ratio": [round(x, 3) for x in wb],
                  "W_freqonly_ratio": [round(x, 3) for x in wf], "idle_rate_ratio_B_over_X23": [round(x, 3) for x in ib],
                  "freq_only_control": "run" if F_run else "NOT_RUN", "conclusion": concl}
D["not_measured"] = ["GUI latency regression (>5%)", "5-minute sustained single-core thermal"]
json.dump(V, open(os.path.join(J, "verdict.json"), "w"), indent=1, default=str)
print(json.dumps({k: V[k] for k in ("verdict",) if k in V}), "|", V.get("reasons", ""), "|", "H-FREQ/IDLE:", concl, "| spin:", spin["type"])
