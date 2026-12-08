# perf.py <reps> <out.json> — run inside proot-fp; each workload with and without LD_PRELOAD=libf8fp.so, interleaved
import json, os, statistics, subprocess, sys, time
reps, out = int(sys.argv[1]), sys.argv[2]
W = os.environ.get("F8FP_BUILD_DIR", "/data/data/com.termux/files/home/build/proot-fastpath")
base = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C"); base.pop("LD_PRELOAD", None)   # the harness itself may run preloaded (as all processes would)
fast = dict(base, LD_PRELOAD=W + "/libf8fp.so")
repo = "/root/projects/waydefu-GPU"; nm = "/root/projects/clinic/node_modules"
WALK = f"import os\nn=0\nfor d,ds,fs in os.walk({repo!r}):\n ds[:]=[x for x in ds if x!='.git']\n for f in fs: os.lstat(os.path.join(d,f)); n+=1\nprint(n)"
W_ = {
  "git_status": ["git", "-C", repo, "-c", "core.checkStat=minimal", "status", "--porcelain"],
  "walk_lstat": ["python3", "-c", WALK],
  "py_import": ["python3", "-c", "import asyncio, json, ssl, email.mime.text, http.client, sqlite3, decimal, urllib.request; print('ok')"],
  "node_require": ["node", "-e", f"require({nm + '/eslint'!r}); require({nm + '/firebase-admin'!r}); console.log('ok')"],
  "git_grep": ["git", "-C", repo, "grep", "-c", "-I", "proot"],
}
res = {}
for name, cmd in W_.items():
    t = {"proot": [], "fast": []}; outs = {}
    for i in range(reps + 1):
        for mode, env in (("proot", base), ("fast", fast)) if i % 2 == 0 else (("fast", fast), ("proot", base)):
            s = time.perf_counter(); p = subprocess.run(cmd, env=env, capture_output=True); d = time.perf_counter() - s
            outs[mode] = (p.returncode, p.stdout)
            if i: t[mode].append(round(d * 1000, 1))
    res[name] = {m: statistics.median(v) for m, v in t.items()} | {"all": t, "same_output": outs["proot"] == outs["fast"], "rc": outs["proot"][0]}
    print(name, res[name]["proot"], res[name]["fast"], round(res[name]["proot"] / res[name]["fast"], 2), res[name]["same_output"], flush=True)
json.dump(res, open(out, "w"), indent=1)
