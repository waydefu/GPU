#!/usr/bin/env python3
# bench.py <proot|native> <reps> <out.json> — step 0 of "hot path off ptrace" (2026-12-01).
# The SAME binaries on the SAME files, once under PRoot (this harness run inside it) and once natively
# (harness run by TermuxService). One warm-up, then <reps> timed runs.
# Each workload also records its output digest so both modes are proven to have done the same work.
import hashlib, json, os, statistics, subprocess, sys, time
mode, reps, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
R = "/data/data/com.termux/files/usr/var/lib/proot-distro/containers/ubuntu/rootfs"
P = "" if mode == "proot" else R
T = "/data/data/com.termux/files/usr/bin"
# The SAME Termux (bionic) binaries in both modes: Ubuntu's glibc dies of SIGSYS outside proot (Android's app seccomp),
# while Termux binaries run under proot too. So the only difference between the modes is the ptrace tracer.
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", LC_ALL="C", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")
repo = P + "/root/projects/waydefu-GPU"
WALK = f"import os\nn=0\nfor d,ds,fs in os.walk({repo!r}):\n ds[:]=[x for x in ds if x!='.git']\n for f in fs: os.lstat(os.path.join(d,f)); n+=1\nprint(n)"
G = [T + "/git", "-C", repo, "-c", "safe.directory=*", "-c", "core.checkStat=minimal"]
W = {
  "git_status": G + ["status", "--porcelain"],
  "git_grep": G + ["grep", "-c", "-I", "proot"],
  "git_log_stat": G + ["log", "-200", "--stat", "--format=%H"],
  "walk_lstat": [T + "/python3", "-c", WALK],
  "py_import": [T + "/python3", "-c", "import asyncio, json, ssl, email.mime.text, http.client, sqlite3, decimal, urllib.request; print('ok')"],
  "spawn50": [T + "/bash", "-c", f"for i in $(seq 50); do {T}/true; done; echo ok"],
}
if mode == "proot":   # reference only: what agents actually run (Ubuntu glibc) under proot; no native counterpart
    nm = "/root/projects/clinic/node_modules"
    W["ubu_py_import"] = ["/usr/bin/python3.12", "-c", W["py_import"][2]]
    W["ubu_spawn50"] = ["/bin/bash", "-c", "for i in $(seq 50); do /usr/bin/true; done; echo ok"]
    W["ubu_node_require"] = ["/usr/bin/node", "-e", f"require({nm + '/eslint'!r}); require({nm + '/firebase-admin'!r}); console.log('ok')"]
    W["ubu_git_status"] = ["/usr/bin/git"] + G[1:] + ["status", "--porcelain"]
res = {}
for name, cmd in W.items():
    times, dig, rc = [], None, None
    for i in range(reps + 1):
        t = time.perf_counter(); p = subprocess.run(cmd, env=env, capture_output=True); dt = time.perf_counter() - t
        rc = p.returncode; o = p.stdout.replace(R.encode(), b"")   # same work => same output once the host prefix is dropped
        dig = hashlib.sha256(o).hexdigest()[:12]
        if i: times.append(round(dt * 1000, 1))
    res[name] = {"median_ms": statistics.median(times), "ms": times, "rc": rc, "out": dig, "err": p.stderr[-200:].decode(errors="replace")}
    print(mode, name, res[name]["median_ms"], rc, dig, flush=True)
json.dump({"mode": mode, "at": time.strftime("%F %T"), "res": res}, open(out, "w"), indent=1)
