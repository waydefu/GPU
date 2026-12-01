#!/usr/bin/env python3
"""Offline tests for dp01-judge.py with synthetic jobs (CLOUD/no device). Includes RED cases that must NOT yield a positive claim."""
import json, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
def build(d, R=1.67, sig=0.01, fonly=True, burn_up=1.3, rB=0.7, rF=0.7, wB=1.0, wF=1.0, idleB=1.0, pos=1.4, red=1.2,
          spin=(0.54, 0.54), nat_sig=0.03, nat_shift=1.0, seed=1, u0=1.0):
    rnd = random.Random(seed)
    shutil.copy(os.path.join(HERE, "dp01-FREEZE.s4b.template.md"), os.path.join(d, "FREEZE.md"))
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
print("FAILS:", fails); sys.exit(1 if fails else 0)
