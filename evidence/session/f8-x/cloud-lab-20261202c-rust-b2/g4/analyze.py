# analyze.py — G4 summary per FREEZE.md (cloud-lab-20261202c-rust-b2).
import glob, re, subprocess, collections
def sh(c): return subprocess.run(c, shell=True, capture_output=True, text=True, errors="replace")
def classify(binp, f):
    t = sh(f"{binp} {f} 2>&1").stdout
    if "FZ IDENTITY BYPASS" in t: return "IDENTITY-BYPASS"
    m = re.search(r"panicked at ([^\n]*)\n([^\n]*)", t)
    if m: return "panic: " + m.group(2)[:70]
    if "ERROR: libFuzzer" in t: return "libFuzzer: " + (re.search(r"ERROR: libFuzzer: ([^\n]*)", t).group(1)[:60])
    return "no-report"
def red(tag, binp, want):
    found = 0
    for s in (1, 2, 3):
        fs = sorted(glob.glob(f"artifacts/{tag}-s{s}/crash-*")); c = collections.Counter(classify(binp, f) for f in fs)
        el = re.search(r"elapsed=([\d.]+)", open(f"logs/{tag}-s{s}.log").read())
        ok = any(want(k) for k in c); found += ok
        print(f"{tag}-s{s}: crash files={len(fs)} elapsed={el.group(1) if el else '?'}s -> {'found' if ok else 'NOT found'}")
        for k, v in c.most_common(4): print(f"    {v} x {k}")
    return found
def green(tag, seeds, need_reach):
    ok = True
    for s in seeds:
        t = open(f"logs/{tag}-s{s}.log", errors="replace").read()
        errs = len(re.findall(r"panicked|ERROR: libFuzzer|deadly signal", t))
        art = sum(len(glob.glob(f"artifacts/{tag}-s{s}/{p}-*")) for p in ("crash", "timeout", "oom", "leak", "slow-unit"))
        fz = re.search(r"FZ_STATS calls=(\d+) reached_end=(\d+)", t); el = re.search(r"elapsed=([\d.]+)", t)
        ex = re.search(r"stat::number_of_executed_units: (\d+)", t); cov = re.findall(r"cov: (\d+) ft: (\d+)", t)
        reach = int(fz.group(2)) if fz else -1
        good = errs == 0 and art == 0 and (reach >= 1000 if need_reach else True)
        ok &= good
        print(f"{tag}-s{s}: errors={errs} crash/timeout/oom files={art} execs={ex.group(1) if ex else '?'} {fz.group(0) if fz else 'FZ_STATS missing'} last_cov={cov[-1] if cov else '?'} elapsed={el.group(1) if el else '?'}s -> {'ok' if good else 'FAIL'}")
    return ok
print("== red_unanchored (identity oracle red control)"); n_u = red("red_unanchored", "./pipeline-red_unanchored", lambda k: k == "IDENTITY-BYPASS")
print(f"red_unanchored: {n_u}/3 seeds -> {'MET' if n_u == 3 else ('PARTIAL' if n_u else 'NOT MET')}")
print("== red_naive (unchecked-index red control)"); n_n = red("red_naive", "./pipeline-red_naive", lambda k: k.startswith("panic: range end index") or "out of range" in k)
print(f"red_naive: {n_n}/3 seeds -> {'MET' if n_n == 3 else 'NOT MET (G4 INVALID)'}")
print("== pipeline (green)"); g = green("pipeline", (1, 2, 3), True)
print("== rcacc / options (green)"); r = green("rcacc", (1, 2, 3), False); o = green("options", (1, 2, 3), False)
t = open("logs/wrongexe-s1.log", errors="replace").read(); w = re.search(r"reached_end=(\d+)", t)
print(f"== wrongexe: {w.group(0) if w else 'missing'} -> {'MET' if w and w.group(1) == '0' else 'NOT MET'}")
inval = n_n != 3
print("VERDICT G4:", "INVALID (red_naive control not met)" if inval else ("PASS" if g and r and o and w and w.group(1) == "0" else "FAIL"),
      f"[identity oracle {'MET' if n_u == 3 else ('PARTIAL' if n_u else 'NOT MET')}]")
