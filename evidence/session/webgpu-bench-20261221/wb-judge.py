#!/usr/bin/env python3
"""WEBGPU-BENCH-01 judge: the rules frozen in WEBGPU-BENCH-01-FREEZE.md. Usage: wb-judge.py <run dir> [<run dir> ...]
Each variant is read from the LAST run dir that has it. Reads <run>/<variant>.runner.log and <run>/<variant>/cmd.out.
A row is valid when the page reports ok with an fps AND the page content area (window minus the top 100 px of browser
UI) has a picture: dominant < 0.95 and colors >= 16. A webgpu row is ON_ADRENO when it is valid and the adapter
vendor is qualcomm and not a fallback adapter."""
import json, re, sys, os
runs = sys.argv[1:]
VARIANTS = ["w-full", "w-noshim", "w-egl"]
WORK = ["webgl", "webgpu"]
rows, verdict = {}, {}
for v in VARIANTS:
    run = next((r for r in reversed(runs) if os.path.exists(os.path.join(r, v + ".runner.log"))), runs[0])
    log, cmd = os.path.join(run, v + ".runner.log"), os.path.join(run, v, "cmd.out")
    if not (os.path.exists(log) and os.path.exists(cmd)):
        print(f"VARIANT {v} NOT_RUN"); continue
    L = open(log, encoding="utf-8", errors="replace").read()
    if "CMD_CAPTURED" not in L:
        print(f"VARIANT {v} {'MEM_GUARD_ABORTED' if 'MEM_GUARD' in L else 'NOT_CAPTURED'}"); continue
    print(f"VARIANT {v} CMD_CAPTURED from {os.path.basename(os.path.normpath(run))}")
    for line in open(cmd, encoding="utf-8", errors="replace"):
        m = re.match(r"WORK (\S+)\.(free|cap) (\S+) nav=.* cpu=(\{.*?\}) window=(\{.*?\}|null) content=(\{.*?\}|null) result=(.*)$",
                     line.strip())
        if not m: continue
        _, mode, w, cpu, _win, ct, res = m.groups()
        cpu = json.loads(cpu); ct = None if ct == "null" else json.loads(ct)
        try: res = json.loads(res) or {}
        except ValueError: res = {}
        picture = bool(ct) and ct.get("dominant") is not None and ct["dominant"] < 0.95 and (ct.get("colors") or 0) >= 16
        valid = bool(res.get("ok")) and res.get("fps") is not None and picture
        ad = res.get("adapter") or {}
        adreno = valid and w == "webgpu" and "qualcomm" in str(ad.get("vendor", "")).lower() and not ad.get("fallback")
        note = res.get("note") or res.get("error") or ""
        if not picture: note = (note + " NO_PICTURE").strip()
        rows[(v, mode, w)] = dict(valid=valid, fps=res.get("fps") if valid else None, cores=cpu.get("cores_all"),
                                  dom=(ct or {}).get("dominant"), colors=(ct or {}).get("colors"), note=note,
                                  adapter=f"{ad.get('vendor')}/{ad.get('architecture')}/fb={ad.get('fallback')}" if ad else "-",
                                  adreno=adreno)
def f(x, d=1): return "null" if x is None else f"{x:.{d}f}"
print("\nmode   workload variant   valid   fps     cores_all dominant colors adapter                     note")
for mode in ("free", "cap"):
    for w in WORK:
        for v in VARIANTS:
            r = rows.get((v, mode, w))
            if r is None: print(f"{mode:6} {w:8} {v:9} NOT_RUN"); continue
            print(f"{mode:6} {w:8} {v:9} {str(r['valid']):7} {f(r['fps']):7} {f(r['cores'],3):9} {f(r['dom'],4):8} "
                  f"{str(r['colors']):6} {r['adapter']:27} {r['note'][:80]}")
print()
for v in VARIANTS:
    rs = [rows.get((v, m, "webgpu")) for m in ("free", "cap")]
    if all(r is None for r in rs): print(f"VERDICT {v} NOT_RUN"); continue
    print(f"VERDICT {v} " + ("WEBGPU_ON_ADRENO" if any(r and r["adreno"] for r in rs) else "WEBGPU_NOT_ON_ADRENO"))
print("\nRATIO free-mode webgpu fps / webgl fps, same variant (same 4096-cube scene)")
for v in VARIANTS:
    a, b = (rows.get((v, "free", "webgpu")) or {}).get("fps"), (rows.get((v, "free", "webgl")) or {}).get("fps")
    print(f"RATIO {v:9} " + (f"{a / b:.2f}x" if a and b else "null"))
