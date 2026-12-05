#!/usr/bin/env python3
"""Dispatch advisor: work category + current memory -> model, effort, agent type and concurrency caps.

Deterministic lookup of the ladder and resource table in the global dispatch rules (the rules file is the authority;
keep this table in step with it). Advises only: it starts nothing. Standard library only.
Exit 0 = may dispatch, 1 = caps for this kind are 0 right now, 2 = usage or unreadable memory.

usage: f8_dispatch.py --kind KIND [--failed N] [--browser] [--mem-kb N]      (f8_dispatch.py --list for the kinds)
"""
import argparse
import json
import sys

LADDER = [("haiku", "medium"), ("sonnet", "medium"), ("sonnet", "high"), ("opus", "medium"), ("opus", "high")]
# kind: (start level 1-5, agent type, writes files)
KINDS = {
    "find": (1, "f8-scout", False), "inventory": (1, "f8-scout", False), "log": (1, "f8-scout", False),
    "checklist": (1, "f8-scout", False), "counter-check": (1, "f8-scout", False),
    "read": (2, "f8-scout", False), "doc-compare": (2, "f8-scout", False), "git-trace": (2, "f8-scout", False),
    "explore": (2, "f8-scout", False), "implement": (2, "f8-implementer", True), "test": (2, "f8-implementer", True),
    "review": (5, "f8-reviewer", False), "blind-test": (5, "f8-visual-qa", False), "root-cause": (5, "f8-reviewer", False),
    "security": (5, "f8-reviewer", False), "ci": (5, "f8-reviewer", False), "research-lead": (5, "f8-reviewer", False),
    "design": (5, "f8-implementer", True),
}
# (MemAvailable floor in MB, read-only cap, writer cap, external CLI cap), highest first
TIERS = [(4100, 8, 3, 2), (3000, 8, 3, 0), (1500, 4, 1, 0), (0, 0, 0, 0)]


def mem_available_kb(path="/proc/meminfo"):
    with open(path) as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1])
    raise ValueError("no MemAvailable in " + path)


def caps(mem_kb, browser=False):
    mb = mem_kb // 1024
    if mb >= 4500 and not browser:
        return {"readonly": 12, "writer": 5, "external": 2}
    ro, wr, ext = next(t[1:] for t in TIERS if mb >= t[0])
    return {"readonly": ro, "writer": wr, "external": ext}


def advise(kind, failed, mem_kb, browser=False):
    start, agent, writes = KINDS[kind]
    level = min(start + failed, 5)
    c = caps(mem_kb, browser)
    out = {"kind": kind, "level": level, "model": LADDER[level - 1][0], "effort": LADDER[level - 1][1],
           "agent_type": agent, "writes": writes, "mem_available_mb": mem_kb // 1024, "caps": c,
           "may_dispatch": c["writer" if writes else "readonly"] > 0, "note": None}
    if start + failed > 5:
        out["note"] = "level 5 already failed: hand the whole batch to fable for one final review, or report to the user"
    elif failed:
        out["note"] = f"escalated from level {start} after {failed} failed acceptance(s): state the failure in the report"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kind", choices=sorted(KINDS))
    ap.add_argument("--failed", type=int, default=0, help="objective acceptance failures so far on this piece of work")
    ap.add_argument("--browser", action="store_true", help="a browser or e2e run is active on the device")
    ap.add_argument("--mem-kb", type=int, help="override the MemAvailable reading (tests)")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(f"{k}\t{LADDER[v[0] - 1][0]}/{LADDER[v[0] - 1][1]}\t{v[1]}" for k, v in sorted(KINDS.items())))
        return 0
    if not a.kind or a.failed < 0:
        ap.error("--kind is required and --failed must be >= 0")
    try:
        mem = a.mem_kb if a.mem_kb is not None else mem_available_kb()
    except (OSError, ValueError) as e:
        print(f"f8_dispatch: {e}", file=sys.stderr)
        return 2
    out = advise(a.kind, a.failed, mem, a.browser)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["may_dispatch"] else 1


if __name__ == "__main__":
    sys.exit(main())
