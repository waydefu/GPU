#!/usr/bin/env python3
"""EGL-BENCH-01 judge: the rules frozen in EGL-BENCH-01-FREEZE.md. Usage: eb-judge.py <run dir> [<run dir> ...]
Amendment 1: with several run dirs, each variant is read from the LAST dir that has it (run-02 replaces only c-swiftshader).
Reads <run>/<variant>.runner.log and <run>/<variant>/cmd.out; prints one row per variant/mode/workload and the ratios."""
import json, re, sys, os
runs = sys.argv[1:]
VARIANTS = ["c-cpu", "c-swiftshader", "g-egl", "g-vk"]
WORK = ["webgl", "canvas", "scroll"]
rows = {}
for v in VARIANTS:
    run = next((r for r in reversed(runs) if os.path.exists(os.path.join(r, v + ".runner.log"))), runs[0])
    log, cmd = os.path.join(run, v + ".runner.log"), os.path.join(run, v, "cmd.out")
    if not (os.path.exists(log) and os.path.exists(cmd)):
        print(f"VARIANT {v} NOT_RUN"); continue
    L = open(log, encoding="utf-8", errors="replace").read()
    if "CMD_CAPTURED" not in L:
        why = "MEM_GUARD_ABORTED" if "MEM_GUARD" in L else "NOT_CAPTURED"
        print(f"VARIANT {v} {why}"); continue
    print(f"VARIANT {v} CMD_CAPTURED from {os.path.basename(os.path.normpath(run))}")
    for line in open(cmd, encoding="utf-8", errors="replace"):
        m = re.match(r"WORK (\S+)\.(free|cap) (\S+) nav=.* cpu=(\{.*?\}) window=(\{.*?\}|null) result=(.*)$", line.strip())
        if not m: continue
        _, mode, w, cpu, win, res = m.groups()
        cpu = json.loads(cpu); win = None if win == "null" else json.loads(win)
        try: res = json.loads(res)
        except ValueError: res = None
        res = res or {}
        picture = bool(win) and win.get("rect") is not None and win.get("dominant") is not None \
            and win["dominant"] < 0.95 and (win.get("colors") or 0) >= 16
        valid = bool(res.get("ok")) and res.get("fps") is not None and picture
        rows[(v, mode, w)] = dict(valid=valid, fps=res.get("fps") if valid else None, cores=cpu.get("cores_all"),
                                  x3=cpu.get("cores_x3"), note=res.get("note") or ("" if picture else "NO_PICTURE"),
                                  dom=(win or {}).get("dominant"), colors=(win or {}).get("colors"))
def f(x, d=1): return "null" if x is None else f"{x:.{d}f}"
print("\nmode   workload variant         valid   fps     cores_all cores_x3 dominant colors note")
for mode in ("free", "cap"):
    for w in WORK:
        for v in VARIANTS:
            r = rows.get((v, mode, w))
            if r is None: print(f"{mode:6} {w:8} {v:15} NOT_RUN"); continue
            print(f"{mode:6} {w:8} {v:15} {str(r['valid']):7} {f(r['fps']):7} {f(r['cores'],3):9} {f(r['x3'],3):8} "
                  f"{f(r['dom'],4):8} {r['colors']} {r['note']}")
print("\nRATIO free-mode fps, GPU variant / CPU baseline (canvas, scroll: c-cpu; webgl: c-swiftshader)")
for w in WORK:
    base = "c-swiftshader" if w == "webgl" else "c-cpu"
    b = (rows.get((base, "free", w)) or {}).get("fps")
    for v in ("g-egl", "g-vk"):
        g = (rows.get((v, "free", w)) or {}).get("fps")
        print(f"RATIO {w:7} {v:6} vs {base:14} " + (f"{g / b:.2f}x" if g and b else "null"))
print("\nCAP cap-mode cores_all per valid row is the CPU cost at normal frame pacing (see table)")
