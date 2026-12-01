#!/usr/bin/env python3
"""Offline tests for dp01-judge.py with synthetic jobs (CLOUD/no device). Includes RED cases that must NOT yield a positive claim."""
import json, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b")   # tests run against the PATCHED copy
def build(d, R=1.67, sig=0.01, fonly=True, burn_up=1.3, rB=0.7, rF=0.7, wB=1.0, wF=1.0, idleB=1.0, pos=1.4, red=1.2,
          spin=(0.54, 0.54), nat_sig=0.03, nat_shift=1.0, seed=1, u0=1.0, pilot_ref=True):
    rnd = random.Random(seed)
    t = open(os.path.join(HERE, "dp01-FREEZE.template.md")).read()
    t = t.replace("<先導 job 目錄名／編號>", "pilot-A0").replace("PILOT_SHA256=<64 hex>", "PILOT_SHA256=" + "ab" * 32)
    if not pilot_ref: t = t.replace("PILOT_JOB=pilot-A0", "PILOT_JOB=")
    open(os.path.join(d, "FREEZE.md"), "w").write(t)
    cells, nat = [], []
    def put(r, name, ms, f2=2000000, f3=2000000):
        cells.append((f"wl-r{r}-{name}", "ok"))
        json.dump({"res": {"git_status": {"median_ms": ms}}}, open(f"{d}/wl-r{r}-{name}.json", "w"))
        for ph in ("pre", "run", "run", "post"):
            open(f"{d}/freq.tsv", "a").write(f"1\twl-r{r}-{name}\t{ph}\t2\t{int(f2)}\n1\twl-r{r}-{name}\t{ph}\t3\t{int(f3)}\n")
    def idle(cell, rate):
        for ph, t, u in (("pre", 0, 0), ("post", 10_000_000, int(rate * 10))):
            for c in (2, 3): open(f"{d}/idle.tsv", "a").write(f"{t}\t{cell}\t{ph}\t{c}\t1\tC1\t{u}\t0\n")
    def mech(fn, rows): open(f"{d}/{fn}", "w").write("\n".join(f"{m:<17} mean= 1 ns  p50= {p}  p95=1 p99=1 max=1 ops=1 err=0 mism=0" for m, p in rows) + "\n")
    open(f"{d}/freq.tsv", "w").close(); open(f"{d}/idle.tsv", "w").close()
    for r in range(1, 5):
        j = lambda: 1 + rnd.gauss(0, sig)
        U = 500 * j(); put(r, "U", U); put(r, "U2", 500 * j()); S2 = U / R; put(r, "S2", S2, 3000000, 3000000)
        put(r, "X23", 480 * j(), 2000000, 2000000)
        put(r, "U0", U * u0); put(r, "X26", U * red); put(r, "POSB", S2 * pos, 3000000, 3000000)
        put(r, "X23B", 480 * rB, 2000000 * burn_up, 2000000 * burn_up)
        if fonly: put(r, "X23F", 480 * rF, 2000000 * burn_up, 2000000 * burn_up)
        idle(f"wl-r{r}-X23", 5000); idle(f"wl-r{r}-X23B", 5000 * idleB)
        for pl in ("2_3", "2_6"): mech(f"mech-r{r}-{pl}.txt", [("ptrace-secc", 30000), ("ptrace-secc-spin", int(30000 * spin[0 if pl == "2_3" else 1]))])
        mech(f"pw-r{r}-0.txt", [("pipepp", 12000)]); mech(f"pw-r{r}-B.txt", [("pipepp", int(12000 * wB))]); mech(f"pw-r{r}-F.txt", [("pipepp", int(12000 * wF))])
    for i in range(18):
        for p, m in (("-", 1.0), ("2", nat_shift), ("6", 1.0)): nat.append(f"native place={p} us={int(25000 * m * (1 + rnd.gauss(0, nat_sig)))}")
    open(f"{d}/native-control.txt", "w").write("\n".join(nat) + "\n")
    open(f"{d}/cells.tsv", "w").write("".join(f"{a}\t{b}\t\n" for a, b in cells))
    if not fonly: open(f"{d}/cells.tsv", "a").write("wl-x23f\tNOT_RUN\ttopology\n")
def judge(**kw):
    d = tempfile.mkdtemp(prefix="dp01test-"); build(d, **kw)
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "dp01-judge.py"), d], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    v = json.load(open(f"{d}/verdict.json")); shutil.rmtree(d); return v
fails = 0
def check(name, cond, extra=""):
    global fails; print(("PASS " if cond else "FAIL ") + name, extra); fails += (not cond)
v = judge(); check("GO (R=1.67)", v["verdict"] == "GO", v["verdict"])
v = judge(R=1.18); check("INCONCLUSIVE gray (R=1.18)", v["verdict"] == "INCONCLUSIVE", v["verdict"])
v = judge(R=1.02); check("NO (R=1.02)", v["verdict"] == "NO", v["verdict"])
v = judge(R=1.40, sig=0.20, seed=3); check("NOISY downgrades a would-be GO", v["verdict"] == "INCONCLUSIVE" and "n_needed" in str(v.get("reasons")), str(v.get("reasons")))
v = judge(u0=1.15); check("RED: sampler perturbs measurement -> would-be GO becomes INCONCLUSIVE", v["verdict"] == "INCONCLUSIVE" and "sampler" in str(v.get("reasons")), str(v.get("reasons")))
v = judge(pos=1.0); check("RED: positive control does not slow -> INVALID", v["verdict"] == "INVALID", str(v.get("reasons")))
v = judge(red=0.8); check("RED: cross-cluster not red -> INVALID", v["verdict"] == "INVALID", str(v.get("reasons")))
v = judge(nat_shift=1.3); check("native control shifted -> INCONCLUSIVE", v["verdict"] == "INCONCLUSIVE", str(v.get("reasons")))
v = judge(nat_sig=0.5); check("sigma_NAT too high -> INVALID", v["verdict"] == "INVALID", str(v.get("reasons")))
# H-FREQ / H-IDLE table
v = judge(); c = v["diagnostics"]["freq_idle"]["conclusion"]; check("H-FREQ", c == "H-FREQ", c)
v = judge(rF=1.0, wB=0.3, wF=1.0, idleB=0.05); c = v["diagnostics"]["freq_idle"]["conclusion"]; check("H-IDLE", c == "H-IDLE", c)
v = judge(wB=0.3, wF=1.0, idleB=0.05); c = v["diagnostics"]["freq_idle"]["conclusion"]; check("mixed", c.startswith("mixed"), c)
v = judge(fonly=False); c = v["diagnostics"]["freq_idle"]["conclusion"]; check("freq-only NOT_RUN -> indistinguishable", c.startswith("indistinguishable"), c)
v = judge(rB=1.0, rF=1.0); c = v["diagnostics"]["freq_idle"]["conclusion"]; check("burn raised freq, no recovery -> neither", c.startswith("neither"), c)
v = judge(burn_up=1.0, rB=1.0, rF=1.0); c = v["diagnostics"]["freq_idle"]["conclusion"]; check("RED: burn without uplift must be no-information, NOT 'neither' (cannot reject H-FREQ)", c.startswith("no-information"), c)
v = judge(); check("spin DroidDeck-like", v["diagnostics"]["spin"]["type"] == "DroidDeck-like", v["diagnostics"]["spin"]["type"])
v = judge(spin=(1.0, 0.98)); check("spin SPIN-01-like", v["diagnostics"]["spin"]["type"] == "SPIN-01-like", v["diagnostics"]["spin"]["type"])
v = judge(spin=(0.54, 1.0)); check("spin mixed by placement", v["diagnostics"]["spin"]["type"].startswith("mixed"), v["diagnostics"]["spin"]["type"])

# ---------------- S4c: pilot ----------------
def build_pilot(d, sig_aa=0.02, sig_nat=0.03, rounds=6, extra=None, pilot_flag=1, seed=2):
    rnd = random.Random(seed)
    t = open(os.path.join(HERE, "dp01-FREEZE.template.md")).read().replace("PILOT=0 ", f"PILOT={pilot_flag} ", 1).replace("ROUNDS=4 ", f"ROUNDS={rounds} ", 1)
    open(os.path.join(d, "FREEZE.md"), "w").write(t); cells = []
    for r in range(1, rounds + 1):
        u = 500 * (1 + rnd.gauss(0, sig_aa)); 
        for n, ms in (("U", u), ("U2", 500 * (1 + rnd.gauss(0, sig_aa))), ("U0", u * 1.01)):
            cells.append((f"wl-r{r}-{n}", "ok")); json.dump({"res": {"git_status": {"median_ms": ms}}}, open(f"{d}/wl-r{r}-{n}.json", "w"))
    for e in (extra or []):
        if e.endswith(".json") or e.endswith(".txt"): open(f"{d}/{e}", "w").write("x")
        else: cells.append((e, "ok"))
    open(f"{d}/cells.tsv", "w").write("".join(f"{a}\t{b}\t\n" for a, b in cells))
    open(f"{d}/native-control.txt", "w").write("\n".join(f"native place=- us={int(25000 * (1 + rnd.gauss(0, sig_nat)))}" for _ in range(18)) + "\n"); open(f"{d}/pilot.marker", "w").write("1")
def pilot(**kw):
    d = tempfile.mkdtemp(prefix="dp01pilot-"); build_pilot(d, **kw)
    out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "dp01-judge.py"), "--pilot", d], capture_output=True, text=True)
    pj = json.load(open(f"{d}/pilot.json")) if os.path.exists(f"{d}/pilot.json") else None; shutil.rmtree(d); return out, pj
out, p = pilot(); check("pilot: quiet -> OK, recommended ROUNDS=max(4,n_needed)=4", p and p["status"] == "OK" and p["recommended_rounds"] == 4 and p["d3_verdict"] is None, str(p and (p["status"], p.get("n_needed"), p.get("recommended_rounds"))))
out, p = pilot(sig_aa=0.08, sig_nat=0.08, seed=5); check("pilot: sigma~0.08 -> n_needed in (4..12], recommended = n_needed", p and p["status"] == "OK" and p["recommended_rounds"] == max(4, p["n_needed"]) and 4 < p["n_needed"] <= 12, str(p and (p["status"], p.get("n_needed"))))
out, p = pilot(sig_aa=0.2, sig_nat=0.2, seed=7); check("pilot: sigma~0.2 -> n_needed > ROUNDS_CAP -> UNDERPOWERED + exact message", p and p["status"] == "UNDERPOWERED" and "DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測" in p["message"] and "recommended_rounds" not in p, str(p and (p["status"], p.get("n_needed"))))
out, p = pilot(sig_nat=0.5); check("pilot: sigma_NAT too high -> NOISY_ENV (pilot INVALID, no recommendation)", p and p["status"] == "NOISY_ENV" and "recommended_rounds" not in p, str(p and p["status"]))
out, p = pilot(rounds=2); check("pilot: <3 valid rounds -> INSUFFICIENT_PILOT", p and p["status"] == "INSUFFICIENT_PILOT", str(p and p["status"]))
for bad in ("wl-r1-S2.json", "wl-r1-S2", "wl-r1-X23B", "wl-r1-POSB", "wl-r1-X26", "mech-r1-2_3.txt", "pw-r1-0.txt"):
    out, p = pilot(extra=[bad]); check(f"RED: pilot job containing '{bad}' is REFUSED (pilot must be blind to S2/mech)", out.returncode == 2 and "REFUSED" in out.stdout and p is None, out.stdout.strip()[:80])
out, p = pilot(pilot_flag=0); check("RED: --pilot on a PILOT=0 job is REFUSED", out.returncode == 2 and p is None)
# formal judge: needs pilot linkage; PILOT=1 job without --pilot is rejected
v = judge(pilot_ref=False); check("formal without PILOT_JOB/PILOT_SHA256 -> INVALID", v["verdict"] == "INVALID" and "pilot job id" in str(v.get("reasons")), str(v.get("reasons")))
v = judge(); check("formal with pilot reference recorded -> GO still works", v["verdict"] == "GO" and v["pilot_ref"]["job"] == "pilot-A0", str(v.get("pilot_ref")))
d = tempfile.mkdtemp(prefix="dp01pilot-"); build_pilot(d)
out = subprocess.run([sys.executable, "-I", os.path.join(HERE, "dp01-judge.py"), d], capture_output=True, text=True); check("RED: formal judge on a PILOT=1 job refuses (a pilot has no D3 verdict)", out.returncode != 0 and "no D3 verdict" in (out.stderr + out.stdout), (out.stderr + out.stdout).strip()[:90]); shutil.rmtree(d)
# static checks of the runner: the pilot branch cannot reach S2/mech cells
run = open(os.path.join(HERE, "dp01-run.sh")).read()
import re as _re
check("runner: PILOT_WL is exactly 'U U0 U2'", 'PILOT_WL="U U0 U2"' in run)
check("runner: pilot WL override present and wl_cell refuses non-pilot cells", '[ "$PILOT" = 1 ] && WL="$PILOT_WL"' in run and 'die 3 "pilot must not run cell $name"' in run)
m = _re.search(r'  if \[ "\$PILOT" = 0 \]; then\n  # ---- mech ----.*?\n  fi\n  # ---- workloads', run, _re.S); check("runner: mech/pipepp section is inside `if PILOT = 0`", bool(m))
check("runner: build/probe/selftest and freq-only topology are inside `if PILOT = 0`", _re.search(r'if \[ "\$PILOT" = 0 \]; then\nlog "build".*?mech-selftest.*?\nfi', run, _re.S) is not None and _re.search(r'FONLY=""\nif \[ "\$PILOT" = 0 \]; then', run) is not None)
print("FAILS:", fails); sys.exit(1 if fails else 0)
