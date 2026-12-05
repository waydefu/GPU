#!/usr/bin/env python3
"""Task ledger v2 outcome fields per PR (merged, ci_never_failed, reverted, fixed_after, reworked).

Definitions are frozen in evidence/session/agent-config/task-ledger-v2-20261205/FREEZE.md section 2.
Read-only (gh api GET); standard library only. Output rows hold repo names and session ids: keep them local.
Fetching (gh) and computing (pure functions on plain dicts) are separate so the computation tests offline.

usage: f8_ledger_outcomes.py [--root DIR] [--out FILE] [--summary] [--now ISO] [--timeout SEC]
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import subprocess
import sys

WINDOW = datetime.timedelta(days=7)
HUB_RATIO = (1, 5)  # a file touched by >= 1/5 (20%) of analysed merged PRs is a hub file
BAD_CONCLUSIONS = {"failure", "timed_out", "cancelled", "action_required"}
FIX_TITLE = re.compile(r"^(fix|hotfix)\b", re.I)
FIX_WORDS = ("修正", "修復", "勘誤", "erratum")
FIELDS = ("merged", "ci_never_failed", "reverted", "fixed_after", "reworked")


def parse_time(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def in_window(merged_at, t):
    return merged_at < t <= merged_at + WINDOW


def is_fix_title(title):
    return bool(FIX_TITLE.match(title)) or any(w in title.lower() for w in FIX_WORDS)


def mentions(text, number, sha):
    if re.search(r"(?<![\w/])#%d(?!\d)" % number, text):
        return True
    return bool(sha) and len(sha) >= 7 and any(
        sha.startswith(m) or m.startswith(sha) for m in re.findall(r"\b[0-9a-f]{7,40}\b", text))


def hub_files(prs):
    """prs: {number: pr dict}. Hub = file touched by >= 20% of merged PRs whose file list is known."""
    known = [p["files"] for p in prs.values() if p.get("merged_at") and p.get("files") is not None]
    cnt = collections.Counter(f for files in known for f in set(files))
    return {f for f, c in cnt.items() if c * HUB_RATIO[1] >= len(known) * HUB_RATIO[0]}


def ci_never_failed(pr):
    runs = pr.get("check_conclusions")
    if not runs:  # None (fetch failed) or [] (no check run at all)
        return None
    return not any(c in BAD_CONCLUSIONS for c in runs)


def reverted(pr, others, commits):
    """others: merged PR dicts of the repo; commits: [{sha,message,date}]. None when either list is unavailable."""
    if others is None or commits is None:
        return None
    t0 = parse_time(pr["merged_at"])
    sha = pr.get("merge_sha")
    for o in others:
        if o["number"] != pr["number"] and in_window(t0, parse_time(o["merged_at"])) \
                and o["title"].startswith("Revert") and mentions(o["title"] + "\n" + (o.get("body") or ""), pr["number"], sha):
            return True
    for c in commits:
        if c["sha"] != sha and in_window(t0, parse_time(c["date"])) and c["message"].startswith("Revert") \
                and mentions(c["message"], pr["number"], sha):
            return True
    return False


def fixed_after(pr, others, hubs):
    """Returns the list of fixing PR numbers, or None when it cannot be decided (own files, candidate list, or a
    fix-titled candidate's files missing and no match found)."""
    if pr.get("files") is None or others is None:
        return None
    t0 = parse_time(pr["merged_at"])
    mine = set(pr["files"]) - hubs
    hits, unknown = [], False
    for o in others:
        if o["number"] == pr["number"] or not in_window(t0, parse_time(o["merged_at"])) or not is_fix_title(o["title"]):
            continue
        if o.get("files") is None:
            unknown = True
        elif mine & (set(o["files"]) - hubs):
            hits.append(o["number"])
    return None if unknown and not hits else hits


def compute(prs, others, commits, now):
    """prs: {number: pr dict with title, body, merged, merged_at, merge_sha, files|None, check_conclusions|None, errors}.
    others: other merged PRs of the repo (number,title,body,merged_at,files|None) or None if unavailable.
    Returns {number: row}; row fields are True/False/None, row['fixed_by'] lists fixing PR numbers."""
    hubs = hub_files(prs)
    rows = {}
    for n, p in prs.items():
        r = {"merged": p.get("merged"), "ci_never_failed": ci_never_failed(p), "reverted": None,
             "fixed_after": None, "reworked": None, "fixed_by": [], "errors": list(p.get("errors", []))}
        if p.get("merged"):
            r["reverted"] = reverted(p, others, commits)
            fx = fixed_after(p, others, hubs)
            if fx is not None:
                r["fixed_after"], r["fixed_by"] = bool(fx), fx
            if now >= parse_time(p["merged_at"]) + WINDOW:
                parts = [r["reverted"], r["fixed_after"]]
                r["reworked"] = True if True in parts else (None if None in parts else False)
        rows[n] = r
    return rows


# ---- fetching -------------------------------------------------------------------------------

class ApiError(Exception):
    pass


def gh_get(path, timeout):
    name = path.split("?")[0]
    try:
        p = subprocess.run(["gh", "api", "--method", "GET", path], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ApiError("timeout " + name)
    except OSError as e:
        raise ApiError("gh unavailable: %s" % e)
    if p.returncode:
        raise ApiError("%s: %s" % (name, (p.stderr.strip().splitlines() or ["rc %d" % p.returncode])[0][:160]))
    try:
        return json.loads(p.stdout)
    except ValueError:
        raise ApiError("bad json " + name)


def pages(path, timeout, key=None, max_pages=10, stop=None):
    out, sep = [], "&" if "?" in path else "?"
    for page in range(1, max_pages + 1):
        data = gh_get("%s%sper_page=100&page=%d" % (path, sep, page), timeout)
        items = data[key] if key else data
        out += items
        if len(items) < 100 or (stop and stop(items)):
            break
    return out


def file_names(repo, number, timeout):
    return [f["filename"] for f in pages("repos/%s/pulls/%d/files" % (repo, number), timeout, max_pages=30)]


def fetch_pr(repo, number, timeout):
    p = {"number": number, "title": "", "body": "", "merged": None, "merged_at": None, "merge_sha": None,
         "files": None, "check_conclusions": None, "errors": []}
    try:
        d = gh_get("repos/%s/pulls/%d" % (repo, number), timeout)
    except ApiError as e:
        p["errors"].append(str(e))
        return p
    p.update(title=d.get("title") or "", body=d.get("body") or "", merged=bool(d.get("merged_at")),
             merged_at=d.get("merged_at"), merge_sha=d.get("merge_commit_sha"))
    try:
        p["files"] = file_names(repo, number, timeout)
    except ApiError as e:
        p["errors"].append(str(e))
    try:
        concl = []
        for c in pages("repos/%s/pulls/%d/commits" % (repo, number), timeout):
            for run in pages("repos/%s/commits/%s/check-runs" % (repo, c["sha"]), timeout, key="check_runs"):
                concl.append(run.get("conclusion"))
        p["check_conclusions"] = concl
    except ApiError as e:
        p["errors"].append(str(e))
    return p


def fetch_repo(repo, numbers, timeout):
    """Returns (prs, others|None, commits|None, repo_errors). Candidate files are fetched only for fix-titled PRs."""
    prs = {n: fetch_pr(repo, n, timeout) for n in numbers}
    merged = [p for p in prs.values() if p["merged"]]
    if not merged:
        return prs, [], [], []
    errs, others, commits = [], [], []
    lo = min(parse_time(p["merged_at"]) for p in merged)
    try:
        closed = pages("repos/%s/pulls?state=closed&sort=updated&direction=desc" % repo, timeout,
                       stop=lambda items: parse_time(items[-1]["updated_at"]) < lo)
        for d in closed:
            if d.get("merged_at") and parse_time(d["merged_at"]) > lo:
                o = {"number": d["number"], "title": d.get("title") or "", "body": d.get("body") or "",
                     "merged_at": d["merged_at"], "files": None}
                if is_fix_title(o["title"]):
                    try:
                        o["files"] = file_names(repo, o["number"], timeout)
                    except ApiError as e:
                        errs.append(str(e))
                others.append(o)
    except ApiError as e:
        errs.append("candidates: %s" % e)
        others = None
    try:
        for c in pages("repos/%s/commits?since=%s" % (repo, lo.strftime("%Y-%m-%dT%H:%M:%SZ")), timeout):
            commits.append({"sha": c["sha"], "message": c["commit"]["message"], "date": c["commit"]["committer"]["date"]})
    except ApiError as e:
        errs.append("commits: %s" % e)
        commits = None
    return prs, others, commits, errs


def collect(root):
    """-> {(repo, number): {'sessions': set, 'first': iso}} from pr-link records."""
    found = {}
    for path in sorted(glob.glob(os.path.join(root, "*", "*.jsonl"))):
        with open(path, errors="replace") as f:
            for line in f:
                if '"pr-link"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("type") != "pr-link" or not o.get("prRepository") or not isinstance(o.get("prNumber"), int):
                    continue
                e = found.setdefault((o["prRepository"], o["prNumber"]), {"sessions": set(), "first": None})
                e["sessions"].add(o.get("sessionId"))
                ts = o.get("timestamp")
                if ts and (e["first"] is None or ts < e["first"]):
                    e["first"] = ts
    return found


def summarize(rows, hubs, repo_errors):
    s = {}
    for repo, rs in rows.items():
        c = {f: {"true": 0, "false": 0, "null": 0} for f in FIELDS}
        for r in rs.values():
            for f in FIELDS:
                c[f]["null" if r[f] is None else "true" if r[f] else "false"] += 1
        s[repo] = {"prs": len(rs), "merged": c["merged"]["true"], "fields": c, "hub_files": sorted(hubs[repo]),
                   "fixed_after_pairs": [{"pr": n, "fixed_by": b} for n, r in sorted(rs.items()) for b in r["fixed_by"]],
                   "errors": repo_errors[repo] + sorted({e for r in rs.values() for e in r["errors"]})}
    return s


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/root/.claude/projects")
    ap.add_argument("--out")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--now")
    ap.add_argument("--timeout", type=int, default=30)
    a = ap.parse_args(argv)
    now = parse_time(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    found = collect(a.root)
    by_repo = collections.defaultdict(list)
    for repo, n in found:
        by_repo[repo].append(n)
    all_rows, hubs, rerr, out = {}, {}, {}, []
    for repo in sorted(by_repo):
        prs, others, commits, errs = fetch_repo(repo, sorted(by_repo[repo]), a.timeout)
        rows = compute(prs, others, commits, now)
        all_rows[repo], hubs[repo], rerr[repo] = rows, hub_files(prs), errs
        for n, r in sorted(rows.items()):
            e = found[(repo, n)]
            out.append({"repo": repo, "pr": n, "sessions": sorted(x for x in e["sessions"] if x),
                        "first_seen": e["first"], **{f: r[f] for f in FIELDS}, "errors": r["errors"] + errs})
    if a.out:
        with open(a.out, "w") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in out)
    if a.summary:
        json.dump(summarize(all_rows, hubs, rerr), sys.stdout, ensure_ascii=False, indent=2)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
