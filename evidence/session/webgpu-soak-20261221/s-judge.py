#!/usr/bin/env python3
"""WEBGPU-SOAK-01 judge: the rules frozen in WEBGPU-SOAK-01-FREEZE.md. Usage: s-judge.py <run dir> [variant]
Reads <run>/<v>.runner.log, <run>/<v>/cmd.out, <run>/<v>/<v>.mem.tsv, <run>/<v>/<v>.probe.tsv (variant default s-shim-game).
Time axis: t = seconds since the first sample of phase `game`.
  warm-up   0 <= t < 300            (not judged)
  early     300 <= t < 1500         (20 min)
  late      1500 <= t <= 2700       (20 min, the judged window)
Per sample: gpu = the gpu-process kind's VmRSS+VmSwap MB; tree = all kinds but x3, MB; fds = the gpu kind's open fds.
Slopes are ordinary least squares over the samples of a window, per minute.
  COVERAGE  INCOMPLETE when the last game sample is before t = 2670 or the late window has < 600 samples
  LOAD      LOAD_OK when every 300 s block of the late window (4 blocks) has submits rising >= 10 per second;
            INVALID_NO_LOAD otherwise (also when a block has no submit counter)
  GPU_MEM   late gpu slope < 0.5 MB/min PLATEAU; < 2.0 SLOW_GROWTH; else LINEAR_GROWTH
  TREE_MEM  late tree slope < 1.0 MB/min PLATEAU; < 4.0 SLOW_GROWTH; else LINEAR_GROWTH
  GPU_FDS   late gpu fd slope < 0.5 per min FD_FLAT; else FD_GROWTH
  SYSTEM    late MemAvailable slope <= -10 MB/min SYSTEM_DRIFT; else SYSTEM_STEADY (secondary: the phone runs other work)
  memory verdicts are printed only with COVERAGE ok and LOAD_OK; otherwise they are null
  WEBGPU    WEBGPU_ON_ADRENO when the ADAPTER line has vendor containing "qualcomm" and fallback false, the `end` picture has
            dominant < 0.95 and colors >= 16, and the median of the #fps numbers read in the late window is >= 30;
            else WEBGPU_NOT_ON_ADRENO
  values    median gpu / tree MB over the last 300 s, and over 240 <= t < 300 (end of warm-up)"""
import json, os, re, sys
run = sys.argv[1]; v = sys.argv[2] if len(sys.argv) > 2 else "s-shim-game"
WARM, MID, END = 300, 1500, 2700
def ols(pts):
    n = len(pts)
    if n < 2: return None
    mx = sum(x for x, _ in pts) / n; my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    return None if sxx == 0 else sum((x - mx) * (y - my) for x, y in pts) / sxx * 60.0
def median(a):
    a = sorted(a); n = len(a)
    return None if n == 0 else (a[n // 2] if n % 2 else (a[n // 2 - 1] + a[n // 2]) / 2)
def f(x, d=2): return "null" if x is None else f"{x:.{d}f}"
log, cmd = os.path.join(run, v + ".runner.log"), os.path.join(run, v, "cmd.out")
tsv, ptsv = os.path.join(run, v, v + ".mem.tsv"), os.path.join(run, v, v + ".probe.tsv")
if not os.path.exists(log): print(f"VARIANT {v} NOT_RUN"); sys.exit(0)
L = open(log, encoding="utf-8", errors="replace").read()
state = "CMD_CAPTURED" if "CMD_CAPTURED" in L else ("MEM_GUARD_ABORTED" if "MEM_GUARD" in L else "NOT_CAPTURED")
C = open(cmd, encoding="utf-8", errors="replace").read() if os.path.exists(cmd) else ""
stop = re.search(r"SELF_STOP .*", C); gone = re.search(r"PHASE \S+ browser_gone.*", C)
print(f"VARIANT {v} {state} from {os.path.basename(os.path.normpath(run))}" + (f" | {stop.group(0)}" if stop else "") + (f" | {gone.group(0)}" if gone else ""))
rows = []
if os.path.exists(tsv):
    for line in open(tsv, encoding="utf-8", errors="replace"):
        p = line.split()
        if len(p) < 5: continue
        gpu = tree = 0.0; fds = 0; sub = None
        for x in p[4:]:
            if x.startswith("shim_submit="): s = x.split("=", 1)[1]; sub = None if s == "null" else int(s); continue
            k, _pid, r, s, fd = x.split(":"); mb = (int(r) + int(s)) / 1024
            if k == "gpu": gpu += mb; fds += int(fd)
            if k != "x3": tree += mb
        rows.append(dict(t=float(p[0]), ph=p[1], ma=int(p[2]), sw=int(p[3]), gpu=gpu, tree=tree, fds=fds, sub=sub))
g = [r for r in rows if r["ph"] == "game"]
if not g: print(f"VERDICT {v} null (no game samples)"); sys.exit(0)
t0 = g[0]["t"]
for r in g: r["x"] = r["t"] - t0
late = [r for r in g if MID <= r["x"] <= END]; early = [r for r in g if WARM <= r["x"] < MID]
last = g[-1]["x"]
print(f"SAMPLES {v} game n={len(g)} span_s={last:.1f} early_n={len(early)} late_n={len(late)}")
cover = last >= END - 30 and len(late) >= 600
blocks = []
for b in range(4):
    lo, hi = MID + 300 * b, MID + 300 * (b + 1)
    s = [r for r in late if lo <= r["x"] <= hi and r["sub"] is not None]
    rate = (s[-1]["sub"] - s[0]["sub"]) / (s[-1]["x"] - s[0]["x"]) if len(s) >= 2 and s[-1]["x"] > s[0]["x"] else None
    blocks.append(rate)
load = all(b is not None and b >= 10 for b in blocks)
print(f"COVERAGE {v} {'ok' if cover else 'INCOMPLETE'} last_t={last:.1f}")
print(f"LOAD {v} {'LOAD_OK' if load else 'INVALID_NO_LOAD'} submits_per_s_by_block={[None if b is None else round(b, 1) for b in blocks]}")
sl = {k: (ols([(r["x"], r[k]) for r in early]), ols([(r["x"], r[k]) for r in late])) for k in ("gpu", "tree", "fds", "ma", "sw")}
for k, (e, l) in sl.items(): print(f"SLOPE {v} {k:4} per_min early={f(e)} late={f(l)}")
def band(x, lo, hi): return None if x is None else ("PLATEAU" if x < lo else ("SLOW_GROWTH" if x < hi else "LINEAR_GROWTH"))
ok = cover and load
gv = band(sl["gpu"][1], 0.5, 2.0) if ok else None
tv = band(sl["tree"][1], 1.0, 4.0) if ok else None
fv = (None if sl["fds"][1] is None else ("FD_FLAT" if sl["fds"][1] < 0.5 else "FD_GROWTH")) if ok else None
sv = (None if sl["ma"][1] is None else ("SYSTEM_DRIFT" if sl["ma"][1] <= -10 else "SYSTEM_STEADY")) if ok else None
w = [r for r in g if 240 <= r["x"] < WARM]; z = [r for r in g if r["x"] >= last - 300]
print(f"VALUES {v} gpu_mb warmup_end={f(median([r['gpu'] for r in w]), 1)} last_300s={f(median([r['gpu'] for r in z]), 1)}"
      f"  tree_mb warmup_end={f(median([r['tree'] for r in w]), 1)} last_300s={f(median([r['tree'] for r in z]), 1)}"
      f"  gpu_fds {g[0]['fds']} -> {g[-1]['fds']}  mem_available_mb {g[0]['ma']} -> {g[-1]['ma']}  swap_used_mb {g[0]['sw']} -> {g[-1]['sw']}"
      f"  submits {g[0]['sub']} -> {g[-1]['sub']}")
print(f"VERDICT {v} GPU_MEM={gv} TREE_MEM={tv} GPU_FDS={fv} SYSTEM={sv}")
am = re.search(r"^ADAPTER \S+ (.*)$", C, re.M)
try: ad = json.loads(am.group(1)) if am else {}
except ValueError: ad = {}
ad = ad or {}
cm = re.search(r"^CONTENT \S+ end (.*)$", C, re.M)
try: ct = json.loads(cm.group(1)) if cm and cm.group(1) != "null" else None
except ValueError: ct = None
fps = []
if os.path.exists(ptsv):
    for line in open(ptsv, encoding="utf-8", errors="replace"):
        e, _, js = line.partition(" ")
        try: ep = float(e); d = json.loads(js)
        except ValueError: continue
        m = re.search(r"\d+(?:\.\d+)?", str(d.get("fps") or ""))
        if m and MID <= ep - t0 <= END: fps.append(float(m.group(0)))
fm = median(fps)
pic = bool(ct) and ct.get("dominant") is not None and ct["dominant"] < 0.95 and (ct.get("colors") or 0) >= 16
on = "qualcomm" in str(ad.get("vendor", "")).lower() and ad.get("fallback") is False and pic and fm is not None and fm >= 30
print(f"WEBGPU {v} {'WEBGPU_ON_ADRENO' if on else 'WEBGPU_NOT_ON_ADRENO'} adapter={ad.get('vendor')}/{ad.get('architecture')}/fb={ad.get('fallback')}"
      f" end_picture={ct and (ct.get('dominant'), ct.get('colors'))} late_fps_median={f(fm, 1)} late_fps_n={len(fps)}"
      + (f" adapter_error={ad.get('error')}" if ad.get("error") else ""))
