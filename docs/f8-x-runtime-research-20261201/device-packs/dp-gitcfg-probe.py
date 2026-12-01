#!/usr/bin/env python3
"""dp-gitcfg-probe.py — F8-X ET-11 / ADR D2: which git config layers do Claude's git calls read?

Read-only. Run INSIDE the PRoot guest while the user does ordinary Claude Code work, or with
--selftest in any Linux shell. It polls /proc for short-lived `git` processes and records, per
call: the git subcommand, the ancestry (comm names only), whether CLAUDECODE is set (v2), and for an ALLOWLIST of GIT_* variables
either the value (only for the boolean/enum ones below) or just "set". It never stores other
environment values, paths, tokens or arguments beyond the subcommand.

Question answered (verdict §5.1 item 6): if Claude's git calls carry GIT_CONFIG_NOSYSTEM=1, a
`core.createObject=rename` placed in the guest /etc/gitconfig will NOT reach them, and D2 must
fall back to per-repo config with the user's consent per repo.

Usage:
  python3 dp-gitcfg-probe.py --seconds 300 --out gitcfg.jsonl     # observe real calls
  python3 dp-gitcfg-probe.py --selftest                            # positive + red control
Also prints the claude binary's static GIT_CONFIG_* strings (O7 method) and `git config
--system --list --show-origin` key names (no values).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

VALUE_KEYS = {"GIT_CONFIG_NOSYSTEM", "GIT_OPTIONAL_LOCKS", "GIT_TERMINAL_PROMPT", "GIT_CONFIG_COUNT"}
SET_KEYS = {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
            "GIT_CONFIG_PARAMETERS", "GIT_EDITOR", "GIT_PAGER", "GIT_ASKPASS"}


def read(path, mode="rb"):
    try:
        with open(path, mode) as f:
            return f.read()
    except OSError:
        return None


def comm(pid):
    c = read(f"/proc/{pid}/comm", "r")
    return c.strip() if c else None


def ppid(pid):
    s = read(f"/proc/{pid}/stat", "r")
    if not s:
        return None
    return int(s.rsplit(")", 1)[1].split()[1])


def ancestry(pid, limit=12):
    chain = []
    p = ppid(pid)
    while p and p > 1 and len(chain) < limit:
        chain.append(comm(p) or "?")
        p = ppid(p)
    return chain


def snapshot(pid):
    argv = (read(f"/proc/{pid}/cmdline") or b"").split(b"\0")
    env = read(f"/proc/{pid}/environ")
    if env is None:
        return None
    sub = next((a.decode(errors="replace") for a in argv[1:] if a and not a.startswith(b"-")
                and b"=" not in a and not a.startswith(b"/")), None)
    rec = {"subcommand": sub, "ppid": ppid(pid), "ancestry": ancestry(pid), "env": {}}
    for kv in env.split(b"\0"):
        k, _, v = kv.partition(b"=")
        k = k.decode(errors="replace")
        if k in VALUE_KEYS:
            rec["env"][k] = v.decode(errors="replace")[:8]
        elif k in SET_KEYS or k.startswith("GIT_CONFIG_KEY_"):
            rec["env"][k] = "set"
    rec["claude_ancestor"] = any("claude" in (c or "").lower() for c in rec["ancestry"])
    # v2 (device 2026-12-01): since Bash goes through f8-offload -> shard-daemon, the ancestry no longer shows
    # claude. Claude Code's Bash tool exports CLAUDECODE=1 and f8-offload forwards the environment, so its
    # presence attributes the call. Only presence is recorded, never a value.
    rec["claude_env"] = any(kv.split(b"=", 1)[0] == b"CLAUDECODE" for kv in env.split(b"\0"))
    rec["claude"] = rec["claude_ancestor"] or rec["claude_env"]
    return rec


def observe(seconds, interval, me):
    seen, out = set(), []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for d in os.scandir("/proc"):
            if not d.name.isdigit() or d.name in seen or int(d.name) == me:
                continue
            if comm(d.name) != "git":
                continue
            seen.add(d.name)
            r = snapshot(d.name)
            if r:
                r["t"] = round(time.time(), 3)
                out.append(r)
        time.sleep(interval)
    return out


def static_strings():
    exe = subprocess.run(["sh", "-c", "command -v claude"], capture_output=True, text=True).stdout.strip()
    if not exe:
        return {"claude": None}
    real = os.path.realpath(exe)
    blob = read(real) or b""
    hits = sorted(set(m.decode() for m in re.findall(rb"GIT_CONFIG_[A-Z_]{3,20}", blob)))
    return {"claude": os.path.basename(real), "size": len(blob), "git_config_strings": hits}


def system_layer():
    r = subprocess.run(["git", "config", "--system", "--list", "--show-origin", "--name-only"],
                       capture_output=True, text=True)
    return {"rc": r.returncode, "keys": [l.split("\t")[-1] for l in r.stdout.splitlines()]}


def selftest():
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["git", "init", "-q", d], check=True)
        env = dict(os.environ)
        procs = []
        for nosys in ("1", None):
            e = dict(env)
            e.pop("GIT_CONFIG_NOSYSTEM", None)
            e.pop("CLAUDECODE", None)
            if nosys:
                e["GIT_CONFIG_NOSYSTEM"] = nosys
                e["CLAUDECODE"] = "1"      # attributed by environment (v2), not by ancestry
            # `git -C d cat-file --batch` waits on stdin, so it lives long enough to be seen.
            procs.append(subprocess.Popen(["git", "-C", d, "cat-file", "--batch"], env=e,
                                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL))
        recs = [r for r in observe(1.0, 0.02, os.getpid()) if r["ppid"] == os.getpid()]
        for p in procs:
            p.stdin.close()
            p.wait()
    with_ns = [r for r in recs if r["env"].get("GIT_CONFIG_NOSYSTEM") == "1"]
    without = [r for r in recs if "GIT_CONFIG_NOSYSTEM" not in r["env"]]
    # red control: the call without CLAUDECODE must NOT be attributed to Claude, the other one must
    attrib_ok = all(r["claude_env"] for r in with_ns) and not any(r["claude_env"] for r in without)
    ok = len(with_ns) >= 1 and len(without) >= 1 and attrib_ok and all(r["subcommand"] == "cat-file" for r in recs)
    print(json.dumps({"selftest": "PASS" if ok else "FAIL", "seen": len(recs), "with_nosystem": len(with_ns),
                      "without": len(without), "env_attribution": "ok" if attrib_ok else "FAIL"}))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=300)
    ap.add_argument("--interval", type=float, default=0.02)
    ap.add_argument("--out", default="gitcfg.jsonl")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    recs = observe(a.seconds, a.interval, os.getpid())
    with open(a.out, "w") as f:
        f.write(json.dumps({"static": static_strings(), "system_layer": system_layer()}) + "\n")
        for r in recs:
            f.write(json.dumps(r) + "\n")
    claude = [r for r in recs if r["claude"]]
    ns = [r for r in claude if r["env"].get("GIT_CONFIG_NOSYSTEM") == "1"]
    print(json.dumps({"git_calls": len(recs), "claude_calls": len(claude), "claude_calls_nosystem": len(ns),
                      "subcommands_nosystem": sorted({r["subcommand"] or "?" for r in ns})}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
