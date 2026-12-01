# count-ana.py <dir> — trapped syscall stops per workload (minus the "none" baseline), proot vs fast
import re, sys, collections, os, json
d = sys.argv[1]; R = re.compile(r"vpid \d+: sys(enter|exit) start: (\w+)\(")
def cnt(f):
    c = collections.Counter()
    for l in open(os.path.join(d, f), errors="replace"):
        m = R.search(l)
        if m: c[(m.group(1), m.group(2))] += 1
    return c
res = {}
for mode in ("", "fast"):
    base = cnt("none%s.log" % mode)
    for w in ("git_status", "walk_lstat", "py_import", "node_require", "git_grep"):
        c = cnt(w + mode + ".log"); c.subtract(base)
        res[w + (":" + mode if mode else "")] = {f"{k[1]}{'' if k[0]=='enter' else '@exit'}": v for k, v in c.items() if v > 0}
for w in ("git_status", "walk_lstat", "py_import", "node_require", "git_grep"):
    p, f = res[w], res[w + ":fast"]
    stops = lambda r: sum(r.values())
    print(f"\n== {w}: stops proot={stops(p)} fast={stops(f)}  (enter+exit)")
    for k, v in sorted(f.items(), key=lambda x: -x[1])[:12]:
        print(f"   {k:22s} fast={v:6d}  proot={p.get(k,0):6d}")
json.dump(res, open(os.path.join(d, "counts.json"), "w"), indent=1)
