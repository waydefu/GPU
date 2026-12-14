#!/usr/bin/env python3
"""Dispatch advisor: work category + current memory and CPU temperature -> model, effort, agent type, concurrency caps.

Every number lives in f8_dispatch_params.json next to this file (the global dispatch rules stay the authority for the
ladder, the kinds and the memory tiers; keep that file in step with them). Advises only: it starts nothing.
Standard library only. Exit 0 = may dispatch, 1 = caps for this kind are 0 right now, 2 = usage, unreadable memory or
unreadable parameters.

usage: f8_dispatch.py --kind KIND [--failed N] [--browser] [--mem-kb N] [--cpu-c C] [--params FILE]
       f8_dispatch.py --list
"""
import argparse
import glob
import json
import os
import sys

PARAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f8_dispatch_params.json")
CLASSES = ("readonly", "writer", "external")


def load_params(path=PARAMS):
    with open(path) as f:
        p = json.load(f)
    tiers = p["mem_tiers"]
    if [t["floor_mb"] for t in tiers] != sorted((t["floor_mb"] for t in tiers), reverse=True) or tiers[-1]["floor_mb"] != 0:
        raise ValueError("mem_tiers must go from the highest floor_mb down to 0")
    if not all(1 <= k[0] <= len(p["ladder"]) for k in p["kinds"].values()):
        raise ValueError("a kind starts outside the ladder")
    t = p["thermal"]
    if not (t["soft_c"] <= t["hard_c"] and 0 < t["soft_factor"] <= 1):
        raise ValueError("thermal needs soft_c <= hard_c and 0 < soft_factor <= 1")
    return p


P = load_params()


def mem_available_kb(path="/proc/meminfo"):
    with open(path) as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])
    raise ValueError("no MemAvailable in " + path)


def cpu_max_c(root="/sys/class/thermal"):
    """Hottest cpu* zone in Celsius (the cpu-hw-trip* zones hold a fixed trip value, not a reading); None if unreadable."""
    best = None
    for z in glob.glob(os.path.join(root, "thermal_zone*")):
        try:
            with open(os.path.join(z, "type")) as f:
                ty = f.read().strip()
            with open(os.path.join(z, "temp")) as f:
                t = int(f.read().strip()) / 1000
        except (OSError, ValueError):
            continue
        if ty.startswith("cpu") and not ty.startswith("cpu-hw-trip") and (best is None or t > best):
            best = t
    return best


def caps_explained(mem_kb, browser=False, cpu_c=None, p=None):
    """(caps, limits): the tier caps, then lowered by per_agent_mb and by temperature; limits names what lowered them."""
    p = p or P
    mb = mem_kb // 1024
    tier = next(t for t in p["mem_tiers"] if mb >= t["floor_mb"] and not (browser and t.get("no_browser")))
    c, limits = {k: tier[k] for k in CLASSES}, []
    for k in CLASSES:
        per = p["per_agent_mb"][k]
        if per > 0 and c[k] > max(0, (mb - p["reserve_mb"]) // per):
            c[k] = max(0, (mb - p["reserve_mb"]) // per)
            limits.append(f"per_agent_mb:{k}")
    if cpu_c is not None and cpu_c >= p["thermal"]["hard_c"]:
        c, limits = dict.fromkeys(CLASSES, 0), limits + ["thermal_hard"]
    elif cpu_c is not None and cpu_c >= p["thermal"]["soft_c"]:
        c = {k: max(1, int(v * p["thermal"]["soft_factor"])) if v else 0 for k, v in c.items()}
        limits.append("thermal_soft")
    elif cpu_c is None:
        # No reading lowers nothing (that policy is the user's), but the thermal stop cannot trigger: say so.
        limits.append("thermal_unknown")
    return c, limits


def caps(mem_kb, browser=False, cpu_c=None, p=None):
    return caps_explained(mem_kb, browser, cpu_c, p)[0]


def advise(kind, failed, mem_kb, browser=False, cpu_c=None, p=None):
    p = p or P
    start, agent, writes = p["kinds"][kind]
    top = len(p["ladder"])
    level = min(start + failed, top)
    model, effort = p["ladder"][level - 1]
    c, limits = caps_explained(mem_kb, browser, cpu_c, p)
    out = {"kind": kind, "level": level, "model": model, "effort": effort,
           "agent_type": agent, "writes": writes, "mem_available_mb": mem_kb // 1024, "cpu_max_c": cpu_c, "caps": c,
           "limited_by": limits, "expected": p["expected"].get(f"{agent}|{model}|{effort}"),
           "may_dispatch": c["writer" if writes else "readonly"] > 0, "note": None}
    if start + failed > top:
        out["note"] = f"level {top} already failed: hand the whole batch to fable for one final review, or report to the user"
    elif failed:
        out["note"] = f"escalated from level {start} after {failed} failed acceptance(s): state the failure in the report"
    return out


def main(argv=None):
    global P
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kind")
    ap.add_argument("--failed", type=int, default=0, help="objective acceptance failures so far on this piece of work")
    ap.add_argument("--browser", action="store_true", help="a browser or e2e run is active on the device")
    ap.add_argument("--mem-kb", type=int, help="override the MemAvailable reading (tests)")
    ap.add_argument("--cpu-c", type=float, help="override the CPU temperature reading (tests)")
    ap.add_argument("--params", help="another parameter file")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    try:
        p = load_params(a.params) if a.params else P
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"f8_dispatch: bad parameters: {e}", file=sys.stderr)
        return 2
    if a.list:
        print("\n".join(f"{k}\t{'/'.join(p['ladder'][v[0] - 1])}\t{v[1]}" for k, v in sorted(p["kinds"].items())))
        return 0
    if a.kind not in p["kinds"] or a.failed < 0:
        ap.error("--kind must be one of --list and --failed must be >= 0")
    try:
        mem = a.mem_kb if a.mem_kb is not None else mem_available_kb()
    except (OSError, ValueError) as e:
        print(f"f8_dispatch: {e}", file=sys.stderr)
        return 2
    out = advise(a.kind, a.failed, mem, a.browser, a.cpu_c if a.cpu_c is not None else cpu_max_c(), p)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["may_dispatch"] else 1


if __name__ == "__main__":
    sys.exit(main())
