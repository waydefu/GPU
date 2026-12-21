#!/usr/bin/env python3
"""Apply EGL-KOPPER-03-FREEZE.md. Usage: judge.py <run-01 dir> (holds <variant>/ and <variant>.runner.log)"""
import json, re, sys
from pathlib import Path

R = Path(sys.argv[1])
VARIANTS = ("c0-sw", "v1-egl", "v1k-egl-kopper", "c2-vk")


def read(v):
    d = {"name": v, "captured": False, "mem_guard": False, "info": None, "gpu_pid": None, "stats": None}
    log = R / f"{v}.runner.log"
    if log.exists():
        t = log.read_text(errors="replace")
        d["captured"] = bool(re.search(r"^CMD_CAPTURED", t, re.M))
        d["mem_guard"] = "OPSTREAM_ABORTED_MEM_GUARD" in t
    cmd = R / v / "cmd.out"
    if cmd.exists():
        t = cmd.read_text(errors="replace")
        m = re.search(rf"^INFO {re.escape(v)} (.*)$", t, re.M)
        if m:
            try:
                d["info"] = json.loads(m.group(1))
            except ValueError:
                d["info"] = None
        m = re.search(rf"^GPU_PROC {re.escape(v)} pid=(\d+)", t, re.M)
        d["gpu_pid"] = int(m.group(1)) if m else None
        m = re.search(rf"^WINDOW {re.escape(v)} wid=\S+ stats=(.*)$", t, re.M)
        if m and m.group(1) != "null":
            try:
                d["stats"] = json.loads(m.group(1))
            except ValueError:
                d["stats"] = None
    s = d["stats"]
    d["picture"] = bool(s and s.get("rect") and s["dominant"] is not None
                        and s["dominant"] < 0.95 and s["colors"] >= 16)
    return d


def renderer(d):
    return (d["info"] or {}).get("glRenderer") or ""


def path_ok(d):
    if d["mem_guard"]:
        return "MEM_GUARD_ABORTED"
    if d["captured"] and "zink" in renderer(d).lower() and d["gpu_pid"] is not None:
        return "OK"
    return "PATH_NOT_ENGAGED"


ds = {v: read(v) for v in VARIANTS}
for v, d in ds.items():
    s = d["stats"] or {}
    print(f"{v:15s} captured={d['captured']} mem_guard={d['mem_guard']} gpu_pid={d['gpu_pid']} "
          f"dominant={s.get('dominant')} colors={s.get('colors')} black={s.get('black')} picture={d['picture']} "
          f"renderer={renderer(d)!r}")

c0 = ds["c0-sw"]
if not (c0["captured"] and c0["picture"]):
    print("\nV0 EGL_KOPPER_03_INVALID")
    sys.exit(0)
print("\nV0 VALID")

v1, v1k, c2 = ds["v1-egl"], ds["v1k-egl-kopper"], ds["c2-vk"]
p1, p1k = path_ok(v1), path_ok(v1k)
print(f"PATH v1-egl={p1} v1k-egl-kopper={p1k}")
if p1 == "OK":
    print(f"R -> {'REAL_APP_EGL_PRESENTS' if v1['picture'] else 'REAL_APP_BLACK_REPRODUCED'}")
else:
    print(f"R -> not judged (v1-egl {p1})")
if p1k == "OK":
    print(f"FIX -> {'REAL_APP_KOPPER_FIX_WORKS' if v1k['picture'] else 'REAL_APP_KOPPER_FIX_FAILS'}")
else:
    print(f"FIX -> not judged (v1k-egl-kopper {p1k})")
vk = any(k in renderer(c2) for k in ("Vulkan", "turnip", "Turnip"))
print(f"GPU control (info) c2-vk: captured={c2['captured']} vulkan_renderer={vk} picture={c2['picture']}")
