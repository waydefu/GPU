#!/usr/bin/env python3
"""F8-GPU-KOPPER-01 judge: implements the rules frozen in F8-GPU-KOPPER-01-FREEZE.md. Usage: judge.py <run-dir> <runner.log>"""
import json, re, sys
run, rlog = sys.argv[1], sys.argv[2]
CLIENT = {0x0080ff, 0xff8000}
cmd = open(f"{run}/cmd.out", encoding="utf-8").read()
captured = "CMD_CAPTURED" in open(rlog, encoding="utf-8").read()
def seg(name):
    rc = re.search(rf"^SEG {re.escape(name)} rc=(\d+)", cmd, re.M)
    rows = [json.loads(l) for l in open(f"{run}/{name}.present.jsonl") if l.strip()]
    last = rows[-1] if rows else {}
    sent = sum(last.get(k, 0) or 0 for k in ("present_pixmap", "pixmap_from_buffers", "put_image", "shm_put_image"))
    px = [int(w.split()[2], 16) & 0xffffff for w in open(f"{run}/{name}.px.txt") if len(w.split()) >= 3]
    hits = sum(p in CLIENT for p in px)
    ok = bool(rc) and rc.group(1) == "0" and sent > 0 and hits >= 1
    print(f"SEG {name} rc={rc.group(1) if rc else None} sent={sent} client_px={hits}/{len(px)} presents={ok}")
    return ok
r = {n: seg(n) for n in ("vk", "egl", "glx-old", "glx-new")}
if not (captured and r["vk"]):
    print("V0 F8_GPU_CHECK_INVALID"); sys.exit(0)
print("V0 VALID")
print("EGL", "F8_GPU_EGL_PRESENTS" if r["egl"] else "F8_GPU_EGL_BLACK")
if not r["glx-old"]: print("GLX F8_GPU_GLX_OLD_NO_PRESENT")
else: print("GLX", "F8_GPU_GLX_NOT_WORSE" if r["glx-new"] else "F8_GPU_GLX_REGRESSED")
