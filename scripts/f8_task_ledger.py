#!/usr/bin/env python3
"""Task ledger v1: turn Claude Code session transcripts into one record per task.

Definitions are frozen in evidence/session/agent-config/task-ledger-20261205/FREEZE.md.
Read-only; standard library only. Ledger rows hold session ids and project paths: keep them on the phone.

usage: f8_task_ledger.py [--root DIR | SESSION.jsonl ...] [--out FILE] [--summary]
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

LIVE = ("/root/.claude/hooks/", "/root/.claude/agents/", "/root/.claude/skills/", "/root/.claude/settings.json",
        "/root/.claude/CLAUDE.md", "/root/.local/bin/", "/usr/local/bin/", "/data/data/com.termux/files/usr/bin/")
ORDER = ("none", "commit", "push", "pr_opened", "merged", "deployed")
CLOSE_EVENTS = {"merged", "deployed"}
PUBLISH = {"push", "pr_opened", "merged", "deployed"}
EDIT_TOOLS = {"Edit", "Write", "NotebookEdit"}
INTERRUPT = "[Request interrupted by user"
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2[ \t]*(?=\n|$)", re.S)


def norm(path):
    for home in ("~/", "$HOME/", "${HOME}/"):
        if path.startswith(home):
            return "/root/" + path[len(home):]
    return path


def is_live(path):
    path = norm(path.strip("'\""))
    return any(path == p or (p.endswith("/") and path.startswith(p)) for p in LIVE)


def segments(cmd):
    """Split a shell command on unquoted && || ; | and newlines (heredoc bodies removed first)."""
    cmd, out, cur, quote, i = HEREDOC.sub("\n", cmd), [], [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if quote:
            if c == "\\" and quote == '"':
                cur.append(cmd[i:i + 2])
                i += 2
                continue
            quote = None if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "\\":
            cur.append(cmd[i:i + 2])
            i += 2
            continue
        elif c in ";|\n" or cmd.startswith("&&", i):
            out.append("".join(cur))
            cur = []
            i += 2 if cmd[i:i + 2] in ("&&", "||") else 1
            continue
        cur.append(c)
        i += 1
    return out + ["".join(cur)]


def command_events(cmd):
    found = set()
    for seg in segments(cmd):
        w = seg.split()
        while w and re.fullmatch(r"\w+=\S*", w[0]):   # leading VAR=value
            w = w[1:]
        if not w:
            continue
        if w[0] == "git":
            rest = w[1:]
            while len(rest) >= 2 and rest[0] in ("-C", "-c"):
                rest = rest[2:]
            if rest[:1] == ["commit"]:
                found.add("commit")
            elif rest[:1] == ["push"] and not {"--dry-run", "-n"} & set(rest):
                found.add("push")
        elif w[:3] == ["gh", "pr", "create"]:
            found.add("pr_opened")
        elif w[:3] == ["gh", "pr", "merge"]:
            found.add("merged")
        elif w[0] in ("cp", "mv", "install", "ln") and len(w) >= 3 and is_live(w[-1]):
            found.add("deployed")
    return found


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text")
    return ""


def new_usage():
    return {"api_calls": 0, "input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "thinking": 0}


def add_usage(acc, mix, record, seen, dedupe=True):
    m = record.get("message") or {}
    u, mid = m.get("usage"), m.get("id")
    if not u or not mid or m.get("model") == "<synthetic>" or (dedupe and mid in seen):
        return
    seen.add(mid)
    acc["api_calls"] += 1
    acc["input"] += u.get("input_tokens", 0)
    acc["cache_write"] += u.get("cache_creation_input_tokens", 0)
    acc["cache_read"] += u.get("cache_read_input_tokens", 0)
    acc["output"] += u.get("output_tokens", 0)
    acc["thinking"] += (u.get("output_tokens_details") or {}).get("thinking_tokens", 0)
    mix[f"{m.get('model')}|{record.get('effort')}"] += 1


def records(path):
    with open(path, errors="replace") as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def parse_session(path, seen_msgs=None, seen_turns=None, dedupe=True):
    """Return the human turns of one session file, in order. Turns already seen in another file are dropped."""
    seen_msgs = set() if seen_msgs is None else seen_msgs
    seen_turns = set() if seen_turns is None else seen_turns
    turns, cur, index = [], None, 0
    for o in records(path):
        kind = o.get("type")
        if kind == "user" and o.get("turnOrigin") == "human":
            index += 1
            if o.get("uuid") in seen_turns:      # forked or resumed session: same turn stored in two files
                cur = None
                continue
            seen_turns.add(o.get("uuid"))
            cur = {"index": index, "start": o.get("timestamp"), "end": o.get("timestamp"),
                   "text": text_of((o.get("message") or {}).get("content")), "usage": new_usage(),
                   "sub_usage": new_usage(), "mix": collections.Counter(), "tools": {}, "errored": set(),
                   "tool_errors": 0, "blocked": 0, "interrupted": 0, "scope": None, "last_text": "",
                   "last_stop": None, "subagents": 0, "cwd": o.get("cwd")}
            turns.append(cur)
        if cur is None:
            continue
        cur["end"] = o.get("timestamp") or cur["end"]
        content = (o.get("message") or {}).get("content")
        if kind == "assistant":
            add_usage(cur["usage"], cur["mix"], o, seen_msgs, dedupe)
            cur["last_stop"] = (o.get("message") or {}).get("stop_reason") or cur["last_stop"]
            for c in content if isinstance(content, list) else []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "text" and c.get("text", "").strip():
                    cur["last_text"] = c["text"]
                elif c.get("type") == "tool_use":
                    cur["tools"][c.get("id")] = (c.get("name", ""), c.get("input") or {})
                    if c.get("name", "").endswith("update_plan") and (c.get("input") or {}).get("scope"):
                        cur["scope"] = cur["scope"] or c["input"]["scope"]
        elif kind == "user":
            if INTERRUPT in text_of(content):
                cur["interrupted"] += 1
            if (o.get("permissionDecision") or {}).get("decision") == "reject":
                cur["blocked"] += 1
            for c in content if isinstance(content, list) else []:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"):
                    cur["tool_errors"] += 1
                    cur["errored"].add(c.get("tool_use_id"))
    attach_subagents(path, turns, seen_msgs, dedupe)
    for t in turns:
        t["events"], t["edits"] = set(), 0
        for tool_id, (name, args) in t["tools"].items():
            t["edits"] += name in EDIT_TOOLS
            if tool_id in t["errored"]:
                continue
            if name == "Bash":
                t["events"] |= command_events(str(args.get("command", "")))
            elif name in EDIT_TOOLS and is_live(str(args.get("file_path", ""))):
                t["events"].add("deployed")
    return turns


def attach_subagents(path, turns, seen_msgs, dedupe):
    """Add each subagent log's usage to the turn that spawned it: by meta.json toolUseId, else (workflow agents,
    whose logs sit under subagents/workflows/) by the log's first timestamp. Logs older than the first turn are skipped."""
    owner = {tool_id: t for t in turns for tool_id in t["tools"]}
    for log in glob.glob(os.path.join(path[:-len(".jsonl")], "subagents", "**", "*.jsonl"), recursive=True):
        turn = None
        try:
            with open(log[:-len(".jsonl")] + ".meta.json") as f:
                turn = owner.get(json.load(f).get("toolUseId"))
        except (OSError, ValueError):
            pass
        rows = list(records(log))
        if turn is None:
            first = next((o["timestamp"] for o in rows if o.get("timestamp")), None)
            started = [t for t in turns if first and t["start"] and t["start"] <= first]
            turn = started[-1] if started else None
        if turn is None:
            continue
        turn["subagents"] += 1
        for o in rows:
            if o.get("type") == "assistant":
                add_usage(turn["sub_usage"], turn["mix"], o, seen_msgs, dedupe)


def build_tasks(session, turns):
    tasks, group = [], []
    for i, t in enumerate(turns):
        group.append(t)
        nxt = turns[i + 1] if i + 1 < len(turns) else None
        if t["events"] & CLOSE_EVENTS or nxt is None or nxt["scope"] == "new_task":
            tasks.append(make_task(session, group, turns))
            group = []
    return tasks


def make_task(session, group, turns):
    events = set().union(*(t["events"] for t in group))
    tools = sum(len(t["tools"]) for t in group)
    edits = sum(t["edits"] for t in group)
    usage, sub = new_usage(), new_usage()
    mix = collections.Counter()
    for t in group:
        for k in usage:
            usage[k] += t["usage"][k]
            sub[k] += t["sub_usage"][k]
        mix.update(t["mix"])
    approvals = 0
    for t in group:
        prev = turns[turns.index(t) - 1] if turns.index(t) else None
        short = len("".join(t["text"].split())) < 20
        approvals += bool(prev and short and prev["last_text"].rstrip().endswith(("？", "?")))
    last = group[-1]
    kind = ("deliver" if events & PUBLISH else "change" if edits or "commit" in events
            else "investigate" if tools else "qa")
    return {
        "session": session, "cwd": group[0]["cwd"], "first_turn": group[0]["index"], "last_turn": last["index"],
        "start": group[0]["start"], "end": last["end"], "kind": kind,
        "delivered": max(events | {"none"}, key=ORDER.index), "events": sorted(events),
        "interventions": len(group), "approval_only": approvals,
        "interrupted": sum(t["interrupted"] for t in group), "blocked": sum(t["blocked"] for t in group),
        "tool_errors": sum(t["tool_errors"] for t in group), "tool_calls": tools,
        "ended": ("normal" if last["last_stop"] == "end_turn" else "interrupted" if last["interrupted"] else "unfinished"),
        "ci_first_pass": None, "reworked": None, "one_shot": None,
        "usage": usage, "subagent_usage": sub, "subagents": sum(t["subagents"] for t in group),
        "model_effort_calls": dict(mix),
    }


def ledger(paths):
    seen_msgs, seen_turns, tasks = set(), set(), []
    for path in sorted(paths, key=os.path.getmtime, reverse=True):   # newest first: a fork keeps the fuller copy
        tasks += build_tasks(os.path.basename(path)[:-len(".jsonl")], parse_session(path, seen_msgs, seen_turns))
    return tasks


def summary(tasks):
    by = collections.defaultdict(lambda: collections.Counter())
    for t in tasks:
        b = by[t["kind"]]
        b["tasks"] += 1
        b["interventions"] += t["interventions"]
        b["approval_only"] += t["approval_only"]
        b["context_tokens"] += sum(t[k]["cache_read"] + t[k]["cache_write"] + t[k]["input"]
                                   for k in ("usage", "subagent_usage"))
        b["output_tokens"] += t["usage"]["output"] + t["subagent_usage"]["output"]
        b["api_calls"] += t["usage"]["api_calls"] + t["subagent_usage"]["api_calls"]
        b["ended_" + t["ended"]] += 1
        b["delivered_" + t["delivered"]] += 1
    return {k: dict(v) for k, v in by.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--root", default="/root/.claude/projects")
    ap.add_argument("--out")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    tasks = ledger(a.files or glob.glob(os.path.join(a.root, "*", "*.jsonl")))
    if a.out:
        with open(a.out, "w") as f:
            f.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks)
    if a.summary or not a.out:
        json.dump(summary(tasks) if a.summary else tasks, sys.stdout, ensure_ascii=False, indent=1)
        print()


if __name__ == "__main__":
    main()
