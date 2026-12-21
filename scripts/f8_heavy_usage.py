#!/usr/bin/env python3
"""Compare what f8-heavy reserves for a job (`need`) with how far MemAvailable actually fell while it ran.

Reads ~/.local/state/f8-heavy/usage.tsv (written by f8-heavy since 2026-12-19; one line per job that ran to its
end): epoch at the end, exit code, seconds, need MB, MemAvailable MB at admission, lowest MemAvailable MB while it
ran, the drop between the two, other busy slots at admission, command (80 chars).

Per kind of command: how many ran, the `need` values they ran with, the drop (median, 90th and 95th percentile,
highest) over the jobs that had the queue to themselves, and a suggested `need`: the 95th percentile of those drops
rounded up to 100 MB, at least 300, given only from MIN_N such jobs on (default 20).

What the numbers cannot say:
  - the drop is MemAvailable for the whole phone, so anything else that allocated meanwhile is in it;
  - a job that was killed (by a signal, or with all of Termux by lmkd) wrote no line, so the worst runs are missing:
    a kind whose jobs have been killed for memory needs a hard cap, not a `need` from this table;
  - f8-heavy samples every 2 s, so a short spike can be missed.

Usage: f8_heavy_usage.py [--usage PATH] [--min-n N]
"""
import argparse
import math
import os
import re

PREFIX = re.compile(r"^(?:(?:nice -n \d+|timeout \d+|env|[A-Za-z_][A-Za-z0-9_]*=\S*) +)+")
# First match wins. The wording is what the report prints.
KINDS = (
    ("ffmpeg and video build scripts", re.compile(r"\bffmpeg\b|\bbuild_(?:v\d|final)")),
    ("browser named in the command", re.compile(r"playwright|chromium|headless|f8-shot")),
    ("vitest", re.compile(r"\bvitest\b")),
    ("claude plugin test", re.compile(r"\bclaude plugin test\b")),
    ("cargo", re.compile(r"\bcargo\b")),
    ("tsc and eslint", re.compile(r"\b(?:tsc|eslint)\b")),
    ("redline guard tests", re.compile(r"f8-redline|\bfuzz\.py|\bdiff\.py|monotone")),
    ("python unit tests", re.compile(r"\bpython3?\b.*(?:-m (?:unittest|pytest)|\btest_\w+\.py|\w+_test\.py)")),
    ("pnpm and npm scripts", re.compile(r"^(?:pnpm|npm|npx|yarn)\b")),
    # One kind: from 80 characters of `node x.mjs` nobody can tell whether the script starts a browser, and here
    # most do (screenshots, play-throughs).
    ("node scripts", re.compile(r"^node\b")),
    ("shell scripts (other)", re.compile(r"^(?:bash|sh)\b")),
    ("python (other)", re.compile(r"^python3?\b")),
)


def kind_of(cmd):
    cmd = PREFIX.sub("", cmd.strip())
    for name, rx in KINDS:
        if rx.search(cmd):
            return name
    return "other"


def read_usage(path):
    rows = []
    with open(path, errors="replace") as f:   # command text is cut at 80 bytes, so it is not always UTF-8
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 9:
                continue
            try:
                end, rc, secs, need, m0, low, drop, busy = (int(x) for x in p[:8])
            except ValueError:
                continue
            rows.append({"end": end, "rc": rc, "secs": secs, "need": need, "m0": m0, "low": low,
                         "drop": max(0, drop), "busy": busy, "cmd": p[8]})
    return rows


def pct(values, p):
    """Nearest-rank percentile; 0 for no values."""
    if not values:
        return 0
    v = sorted(values)
    return v[max(0, math.ceil(p * len(v)) - 1)]


def overlapped(rows):
    """How many jobs ran while another recorded job ran (from end epoch and seconds)."""
    spans = sorted((r["end"] - r["secs"], r["end"]) for r in rows)
    hit = [False] * len(spans)
    for i, (s, e) in enumerate(spans):
        for j in range(i + 1, len(spans)):  # sorted by start: the first one that starts at or after e ends the scan
            s2, e2 = spans[j]
            if s2 >= e:
                break
            if s < e2:
                hit[i] = hit[j] = True
    return sum(hit)


def suggest(solo_drops, min_n):
    if len(solo_drops) < min_n:
        return None
    return max(300, math.ceil(pct(solo_drops, 0.95) / 100) * 100)


def summarize(rows, min_n):
    kinds = {}
    for r in rows:
        kinds.setdefault(kind_of(r["cmd"]), []).append(r)
    out = []
    for name, rs in sorted(kinds.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        solo = [r["drop"] for r in rs if r["busy"] == 0]
        needs = {}
        for r in rs:
            needs[r["need"]] = needs.get(r["need"], 0) + 1
        out.append({"kind": name, "n": len(rs), "needs": sorted(needs.items(), key=lambda kv: -kv[1]),
                    "solo_n": len(solo), "p50": pct(solo, 0.5), "p90": pct(solo, 0.9), "p95": pct(solo, 0.95),
                    "max": max(solo, default=0), "over": sum(1 for r in rs if r["drop"] > r["need"]),
                    "suggest": suggest(solo, min_n)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usage", default=os.path.expanduser("~/.local/state/f8-heavy/usage.tsv"))
    ap.add_argument("--min-n", type=int, default=20)
    a = ap.parse_args(argv)
    try:
        rows = read_usage(a.usage)
    except OSError as e:
        print(f"f8_heavy_usage: cannot read {a.usage}: {e.strerror}")
        return 2
    if not rows:
        print("no usage lines")
        return 0
    days = (rows[-1]["end"] - rows[0]["end"]) / 86400
    ov = overlapped(rows)
    print(f"{len(rows)} jobs over {days:.1f} days; {ov} ({100 * ov // len(rows)}%) ran while another recorded job ran")
    print(f"{'kind':<32} {'n':>4}  {'need MB x jobs':<22} {'alone':>5} {'p50':>5} {'p90':>5} {'p95':>5} {'max':>5} "
          f"{'drop>need':>9}  suggested need")
    for k in summarize(rows, a.min_n):
        needs = ", ".join(f"{n}x{c}" for n, c in k["needs"][:3])
        sug = f"{k['suggest']}" if k["suggest"] is not None else f"- (under {a.min_n} jobs alone)"
        print(f"{k['kind']:<32} {k['n']:>4}  {needs:<22} {k['solo_n']:>5} {k['p50']:>5} {k['p90']:>5} {k['p95']:>5} "
              f"{k['max']:>5} {k['over']:>9}  {sug}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
