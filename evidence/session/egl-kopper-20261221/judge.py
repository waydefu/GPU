#!/usr/bin/env python3
"""Apply EGL-KOPPER-01-FREEZE.md to one run dir. Usage: judge.py <run-dir> <runner.log>"""
import json, re, sys
from pathlib import Path

R, runner = Path(sys.argv[1]), Path(sys.argv[2]).read_text()
CLIENT = {0x0080ff, 0xff8000}
cmd = (R / "cmd.out").read_text()

def seg(name):
    m = re.search(rf"^SEG {name} rc=(\S+)", cmd, re.M)
    px = [int(l.split()[2], 16) & 0xffffff for l in (R / f"{name}.px.txt").read_text().splitlines() if l.startswith("PX ")]
    pc = json.loads((R / f"{name}.present.jsonl").read_text().splitlines()[0])
    log = (R / f"{name}.log").read_text()
    return {"rc": m.group(1) if m else None, "px": px, "client_px": any(v in CLIENT for v in px), "pc": pc, "log": log}

s = {n: seg(n) for n in ("vk", "egl-base", "egl-kopper")}
for n, d in s.items():
    keys = ("dri3_open", "pixmap_from_buffer", "pixmap_from_buffers", "present_pixmap", "put_image", "shm_put_image")
    print(f"{n:10s} rc={d['rc']} px={[hex(v) for v in d['px']]} client_px={d['client_px']} "
          + " ".join(f"{k}={d['pc'][k]}" for k in keys))

v0 = "CMD_CAPTURED" in runner and s["vk"]["rc"] == "0" and s["vk"]["pc"]["present_pixmap"] > 0 and s["vk"]["client_px"]
print(f"\nV0 {'VALID' if v0 else 'EGL_KOPPER_INVALID'}")
if not v0:
    sys.exit(0)

b = s["egl-base"]
a_ok = "failed to setup EGLDevice" in b["log"]
b_ok = all(b["pc"][k] == 0 for k in ("present_pixmap", "pixmap_from_buffer", "pixmap_from_buffers", "put_image", "shm_put_image"))
c_ok = len(b["px"]) == 4 and not b["client_px"]
h1 = ("H1_CONFIRMED" if a_ok and b_ok and c_ok else
      "H1_NOT_CONFIRMED_BLACK_OTHER_CAUSE" if b_ok and c_ok else "EGL_BASE_PRESENTS")
print(f"H1 a={a_ok} b={b_ok} c={c_ok} -> {h1}")

k = s["egl-kopper"]
fix = (k["rc"] == "0" and (k["pc"]["present_pixmap"] > 0 or k["pc"]["pixmap_from_buffers"] > 0) and k["client_px"])
print(f"FIX -> {'KOPPER_DRI2_FIX_WORKS' if fix else 'KOPPER_DRI2_FIX_FAILS'}")
