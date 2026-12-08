#!/usr/bin/env python3
"""W2 (descriptive) + resources for P2 (design §3): runs a few fixed commands A,B,B,A x n through the candidate
f8-offload. Each script ends by reading its own tracer's CPU ticks (utime+stime) and PSS (smaps_rollup), and the
shell's own PSS, so the cost of proot-fp + libf8fp can be compared with proot-fast8. Thresholds (design §3, frozen
2026-12-08 before data): median tracer CPU B <= 1.10 x A; PSS increase (tracer + shell) <= 8 MiB.

usage: w2res.py <out.jsonl> <n> <envA.json> <envB.json> <f8-offload>
"""
import json, os, statistics, subprocess, sys, time

out, n, ea, eb, off = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
base = {k: v for k, v in os.environ.items() if k not in ("F8_NO_OFFLOAD", "CLAUDE_PROJECT_DIR")}
envs = {"A": {**base, **json.load(open(ea))}, "B": {**base, **json.load(open(eb))}}
R = "/root/projects/waydefu-GPU"
CMDS = {
    "git-status": "git status --porcelain >/dev/null",
    "git-grep": "git grep -n proot-fp >/dev/null",
    "find": "find . -name '*.md' >/dev/null",
    "rg": "rg -n TODO >/dev/null",
    "echo": "echo hi >/dev/null",
    "cat": "cat README.md >/dev/null",
}
TAIL = ("; __t=0; while read -r __k __v _; do [ \"$__k\" = TracerPid: ] && { __t=$__v; break; }; done < /proc/self/status; "
        "read -r -a __s < /proc/$__t/stat; __p=$(awk '/^Pss:/{print $2}' /proc/$__t/smaps_rollup); "
        "__q=$(awk '/^Pss:/{print $2}' /proc/$$/smaps_rollup); echo \"RES $((__s[13]+__s[14])) $__p $__q\"")
log = open(out, "a")
for r in range(n):
    for name, cmd in CMDS.items():
        for arm in "ABBA":
            t0 = time.perf_counter()
            p = subprocess.run([off, "cd %s && %s%s" % (R, cmd, TAIL)], env=envs[arm], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=120)
            dt = time.perf_counter() - t0
            res = [l.split()[1:] for l in p.stdout.splitlines() if l.startswith("RES ")]
            rec = {"r": r, "cmd": name, "arm": arm, "dt": round(dt, 6), "rc": p.returncode}
            if res and len(res[-1]) == 3 and all(x.isdigit() for x in res[-1]):
                rec.update(cpu=int(res[-1][0]), tpss=int(res[-1][1]), spss=int(res[-1][2]))
            log.write(json.dumps(rec) + "\n")
    log.flush()

recs = [json.loads(l) for l in open(out)]
def med(cmd, arm, k):
    v = [x[k] for x in recs if x["cmd"] == cmd and x["arm"] == arm and k in x]
    return statistics.median(v) if v else None   # null, not 0, when nothing was measured
summary = {}
for c in CMDS:
    s = {k: (med(c, "A", k), med(c, "B", k)) for k in ("dt", "cpu", "tpss", "spss")}
    a, b = s["cpu"]; s["cpu_ratio"] = (b / a) if a else None
    if None not in s["tpss"] + s["spss"]:
        s["pss_inc_kb"] = (s["tpss"][1] + s["spss"][1]) - (s["tpss"][0] + s["spss"][0])
    s["wall_ratio"] = s["dt"][1] / s["dt"][0]
    summary[c] = s
print(json.dumps(summary, indent=1))
