#!/usr/bin/env python3
"""WEBGPU-DIAG-01 judge: the rules frozen in WEBGPU-DIAG-01-FREEZE.md. Usage: d-judge.py <run dir> [<run dir> ...]
Each variant is read from the LAST run dir that has it. Reads <run>/<v>.runner.log, <run>/<v>/cmd.out, <run>/<v>/<v>.mem.tsv.
Per sample, per process kind (browser, gpu, renderer, utility, zygote, other, x3): summed VmRSS + VmSwap in MB.
  growth(kind)  = value at the last sample - value at the first sample (whole session)
  verdict       = GROWS_<KIND> for the kind with the largest growth when it is >= 300 MB;
                  else GROWTH_OUTSIDE_TREE when MemAvailable fell >= 500 MB or swap used rose >= 500 MB;
                  else NO_GROWTH
  submit link   = Pearson r between the gpu kind's MB and shim_submit over samples where both exist (>= 10 samples):
                  SUBMIT_LINKED when r >= 0.9, NOT_SUBMIT_LINKED when r < 0.9, null with fewer samples or no shim."""
import os, re, sys
runs = sys.argv[1:]
VARIANTS = ["d-noshim", "d-shim", "d-noshim-free", "d-shim-free", "d-noshim-webgpu", "d-shim-webgpu"]   # *-free: amendment 1; *-webgpu: amendment 2
KINDS = ["browser", "gpu", "renderer", "utility", "zygote", "other", "x3"]
def pearson(a, b):
    n = len(a); ma, mb = sum(a) / n, sum(b) / n
    sa = sum((x - ma) ** 2 for x in a) ** .5; sb = sum((y - mb) ** 2 for y in b) ** .5
    return None if sa == 0 or sb == 0 else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)
for v in VARIANTS:
    run = next((r for r in reversed(runs) if os.path.exists(os.path.join(r, v + ".runner.log"))), runs[0])
    log, cmd, tsv = (os.path.join(run, v + ".runner.log"), os.path.join(run, v, "cmd.out"), os.path.join(run, v, v + ".mem.tsv"))
    if not os.path.exists(log): print(f"VARIANT {v} NOT_RUN\n"); continue
    L = open(log, encoding="utf-8", errors="replace").read()
    state = "CMD_CAPTURED" if "CMD_CAPTURED" in L else ("MEM_GUARD_ABORTED" if "MEM_GUARD" in L else "NOT_CAPTURED")
    C = open(cmd, encoding="utf-8", errors="replace").read() if os.path.exists(cmd) else ""
    stop = re.search(r"SELF_STOP .*", C); gone = re.search(r"PHASE \S+ browser_gone.*", C)
    print(f"VARIANT {v} {state} from {os.path.basename(os.path.normpath(run))}"
          + (f" | {stop.group(0)}" if stop else "") + (f" | {gone.group(0)}" if gone else ""))
    if v.endswith("-webgpu"):   # amendment 2: the WEBGPU-BENCH-01 rule for the webgpu workload
        import json
        rm = re.search(r"^RES \S+ (.*)$", C, re.M); cm = re.search(r"^CONTENT \S+ (.*)$", C, re.M)
        try: res = json.loads(rm.group(1)) if rm else {}
        except ValueError: res = {}
        try: ct = json.loads(cm.group(1)) if cm and cm.group(1) != "null" else None
        except ValueError: ct = None
        res = res or {}; ad = res.get("adapter") or {}
        pic = bool(ct) and ct.get("dominant") is not None and ct["dominant"] < 0.95 and (ct.get("colors") or 0) >= 16
        valid = bool(res.get("ok")) and res.get("fps") is not None and pic
        on = valid and "qualcomm" in str(ad.get("vendor", "")).lower() and not ad.get("fallback")
        print(f"WEBGPU {v} {'WEBGPU_ON_ADRENO' if on else 'WEBGPU_NOT_ON_ADRENO'} valid={valid} fps={res.get('fps')} "
              f"adapter={ad.get('vendor')}/{ad.get('architecture')}/fb={ad.get('fallback')} content={ct and (ct.get('dominant'), ct.get('colors'))} "
              f"note={(res.get('note') or res.get('error') or '')[:90]}")
    if not os.path.exists(tsv): print(f"VERDICT {v} null (no samples)\n"); continue
    rows = []
    for line in open(tsv, encoding="utf-8", errors="replace"):
        f = line.split()
        if len(f) < 5: continue
        t, ph, ma, sw = float(f[0]), f[1], int(f[2]), int(f[3])
        mb = {k: 0.0 for k in KINDS}; fds = {k: 0 for k in KINDS}; sub = None
        for x in f[4:]:
            if x.startswith("shim_submit="): s = x.split("=", 1)[1]; sub = None if s == "null" else int(s); continue
            k, _pid, r, s, fd = x.split(":"); mb[k] = mb.get(k, 0) + (int(r) + int(s)) / 1024; fds[k] = fds.get(k, 0) + int(fd)
        rows.append(dict(t=t, ph=ph, ma=ma, sw=sw, mb=mb, fds=fds, sub=sub))
    if len(rows) < 2: print(f"VERDICT {v} null (fewer than 2 samples)\n"); continue
    a, z = rows[0], rows[-1]
    print(f"SAMPLES {v} n={len(rows)} span_s={z['t'] - a['t']:.1f} phases={','.join(sorted(set(r['ph'] for r in rows)))}")
    print(f"SYSTEM {v} mem_available_mb {a['ma']} -> {z['ma']} ({z['ma'] - a['ma']:+d})  swap_used_mb {a['sw']} -> {z['sw']} ({z['sw'] - a['sw']:+d})")
    gr = {}
    for k in KINDS:
        gr[k] = z["mb"][k] - a["mb"][k]
        if a["mb"][k] or z["mb"][k]:
            print(f"KIND {v} {k:9} mb {a['mb'][k]:8.1f} -> {z['mb'][k]:8.1f} ({gr[k]:+8.1f})  fds {a['fds'][k]} -> {z['fds'][k]}")
    for ph in ("blank", "webgl"):
        p = [r for r in rows if r["ph"] == ph]
        if len(p) >= 2:
            print(f"PHASE {v} {ph:5} n={len(p)} gpu_mb {p[0]['mb']['gpu']:.1f} -> {p[-1]['mb']['gpu']:.1f}  swap_used {p[0]['sw']} -> {p[-1]['sw']}"
                  + (f"  submits {p[0]['sub']} -> {p[-1]['sub']}" if p[0]['sub'] is not None and p[-1]['sub'] is not None else ""))
    top = max(KINDS, key=lambda k: gr[k])
    if gr[top] >= 300: verdict = f"GROWS_{top.upper()}"
    elif a["ma"] - z["ma"] >= 500 or z["sw"] - a["sw"] >= 500: verdict = "GROWTH_OUTSIDE_TREE"
    else: verdict = "NO_GROWTH"
    pts = [(r["mb"]["gpu"], r["sub"]) for r in rows if r["sub"] is not None and r["mb"]["gpu"] > 0]
    r = pearson([x for x, _ in pts], [y for _, y in pts]) if len(pts) >= 10 else None
    link = "null" if r is None else ("SUBMIT_LINKED" if r >= 0.9 else "NOT_SUBMIT_LINKED")
    print(f"VERDICT {v} {verdict} top={top} {gr[top]:+.1f}MB  submit_link={link}" + (f" r={r:.3f} n={len(pts)}" if r is not None else "") + "\n")
