#!/usr/bin/env python3
"""f8_guard_report.py: what the redline guard really stopped, rule by rule, and how often it was wrong. Read-only.

The decision log says how often a rule denied; it cannot say whether the deny was right. That is read from the
command, which only the transcripts have, and written down once as a label.

  f8_guard_report.py [--days 14]        one row per rule
  f8_guard_report.py --list             the denies without a label: time, rule, sha, transcript:line
  f8_guard_report.py --show <sha>       the denied command (private: do not paste it into a public place)

- Counted: rows with via=hook. via=direct is a test that ran the guard by hand. Rows without `via` (before
  2026-12-17) cannot be told apart, so they are only mentioned.
- A label is a line `<sha><TAB>real|false|test<TAB><why>` in ~/.local/state/f8-guard-labels.tsv; the last one for a
  sha wins. real: the rule was right to stop it. false: harmless. test: text written to try the guard.
- `subagent`: denied inside a subagent. `no match`: no transcript has this deny (another client, or a deleted one).
- `lifted`: a pass (`f8-allow`) used on a command this window shows denied. A rule-wide pass also logs the commands it
  let through that were never denied; those are not counted.
- A log row that is not JSON, or lacks `ts` (a number), `id`, `cmd_sha` or `decision`, is skipped.

Kept only while it is used: delete it if no decision has quoted its output by 2027-01-10.
"""
import argparse
import collections
import json
import os
import re
import sys
import time

LABELS = ("real", "false", "test")
DENIED = re.compile(r"F8 redline: .*? sha=([0-9a-f]{12})\]", re.S)


def rows(path):
    """The JSON objects of a JSONL file with their line numbers; broken lines are skipped."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                yield n, rec


def blocks(rec):
    content = (rec.get("message") or {}).get("content") if isinstance(rec.get("message"), dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def denials(root, since, wanted):
    """{sha: (transcript:line, in a subagent, tool input)} of the wanted denies, from transcripts written since."""
    found = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = os.path.join(folder, name)
            if not name.endswith(".jsonl") or os.path.getmtime(path) < since:
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                if not any("F8 redline: " in line for line in fh):
                    continue
            calls = {}
            for n, rec in rows(path):
                for b in blocks(rec):
                    if b.get("type") == "tool_use":
                        calls[b.get("id")] = b.get("input")
                    elif b.get("type") == "tool_result" and b.get("is_error") and b.get("tool_use_id") in calls:
                        body = b.get("content")
                        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
                        m = DENIED.search(text)
                        if m and m.group(1) in wanted:
                            found.setdefault(m.group(1), (f"{path}:{n}", name.startswith("agent-"),
                                                          calls[b["tool_use_id"]]))
    return found


def read_labels(path):
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh, 1):
                part = line.rstrip("\n").split("\t")
                if part == [""]:
                    continue
                if len(part) < 3 or part[1] not in LABELS or not part[2].strip():
                    sys.exit(f"{path}:{n}: want <sha><TAB>{'|'.join(LABELS)}<TAB><why>")
                out[part[0]] = part[1]
    return out


def main(argv=None):
    home = os.path.expanduser("~")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--show", metavar="SHA")
    ap.add_argument("--log", default=home + "/.local/state/f8-redline/decisions.jsonl")
    ap.add_argument("--root", default=home + "/.claude/projects")
    ap.add_argument("--labels", default=home + "/.local/state/f8-guard-labels.tsv")
    a = ap.parse_args(argv)
    if not os.path.exists(a.log):
        sys.exit(f"no decision log at {a.log}")
    since = time.time() - a.days * 86400
    recent = [r for _, r in rows(a.log) if isinstance(r.get("ts"), (int, float)) and r["ts"] >= since]
    hook = [r for r in recent if r.get("via") == "hook" and all(isinstance(r.get(k), str) for k in ("id", "cmd_sha", "decision"))]
    denied = [r for r in hook if r["decision"] == "deny"]
    stopped = {r["cmd_sha"] for r in denied}
    found = denials(a.root, since, {r["cmd_sha"] for r in denied})
    labels = read_labels(a.labels)
    if a.show:
        if a.show not in found:
            sys.exit(f"no transcript of the last {a.days:g} days has {a.show}")
        where, _, call = found[a.show]
        print(where)
        print(call.get("command") if isinstance(call, dict) and "command" in call else json.dumps(call, ensure_ascii=False))
        return 0
    if a.list:
        for r in denied:
            if r["cmd_sha"] not in labels:
                when = time.strftime("%m-%d %H:%M", time.localtime(r["ts"]))
                print(when, r["id"], r["cmd_sha"], found.get(r["cmd_sha"], ("no match",))[0], sep="\t")
        return 0
    names = ("denied", *LABELS, "unlabelled", "lifted", "subagent", "no match")
    table = collections.defaultdict(collections.Counter)
    for r in hook:
        for key in (r["id"], "total"):
            c = table[key]
            if r["decision"] != "deny":
                c["lifted"] += r["cmd_sha"] in stopped
                continue
            c["denied"] += 1
            c[labels.get(r["cmd_sha"], "unlabelled")] += 1
            c["no match"] += r["cmd_sha"] not in found
            c["subagent"] += r["cmd_sha"] in found and found[r["cmd_sha"]][1]
    total = table.pop("total", collections.Counter())
    print("rule", *names, sep="\t")
    for rid, c in sorted(table.items(), key=lambda x: -x[1]["denied"]) + [("total", total)]:
        print(rid, *(c[n] for n in names), sep="\t")
    via = collections.Counter(r.get("via", "") for r in recent)
    print(f"\nlast {a.days:g} days; left out: {via['direct']} rows of tests that ran the guard by hand (via=direct), "
          f"{via['']} rows from before `via` was recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
