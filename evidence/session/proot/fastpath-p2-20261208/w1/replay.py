#!/usr/bin/env python3
"""W1 replay for fast-path P2 (see FREEZE-W1.md). Runs each sampled command A,B,B,A per round through the
candidate f8-offload; records wall time, rc and sha256 of stdout/stderr per run to <out>/runs.jsonl.

usage: replay.py <sample.json> <out-dir> <rounds> <envA.json> <envB.json> <f8-offload>
envX.json: {"VAR": "value", ...} added to the current environment for that arm.
"""
import hashlib, json, os, shlex, subprocess, sys, time

sample_p, out, rounds, ea_p, eb_p, off = sys.argv[1:7]
rounds = int(rounds)
sample = json.load(open(sample_p))
arms = {"A": json.load(open(ea_p)), "B": json.load(open(eb_p))}
os.makedirs(out, exist_ok=True)
base = dict(os.environ)
for k in ("F8_NO_OFFLOAD", "CLAUDE_PROJECT_DIR"):
    base.pop(k, None)
envs = {a: {**base, **e} for a, e in arms.items()}
log = open(os.path.join(out, "runs.jsonl"), "a")
excluded = set()


def run(arm, i, item):
    script = "cd %s && %s" % (shlex.quote(item["cwd"]), item["cmd"])
    t0 = time.perf_counter()
    try:
        p = subprocess.run([off, script], env=envs[arm], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=60)
        dt, rc, so, se = time.perf_counter() - t0, p.returncode, p.stdout, p.stderr
        status = "ok" if rc >= 0 else "signal"
    except subprocess.TimeoutExpired:
        dt, rc, so, se, status = time.perf_counter() - t0, None, b"", b"", "timeout"
    rec = {"i": i, "arm": arm, "dt": round(dt, 6), "rc": rc, "status": status,
           "out": hashlib.sha256(so).hexdigest()[:16], "err": hashlib.sha256(se).hexdigest()[:16],
           "t": round(time.time(), 3)}
    return rec


for r in range(rounds):
    for i, item in enumerate(sample):
        if i in excluded:
            continue
        for arm in ("A", "B", "B", "A"):
            rec = run(arm, i, item)
            rec["round"] = r
            log.write(json.dumps(rec) + "\n")
            if r == 0 and arm == "A" and rec["status"] != "ok":
                excluded.add(i)
                log.write(json.dumps({"i": i, "excluded": rec["status"]}) + "\n")
                break
    log.flush()
    print("round %d done %s" % (r, time.strftime("%T")), flush=True)
