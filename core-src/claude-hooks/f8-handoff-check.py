#!/usr/bin/env python3
"""SubagentStop hook: compare an implementer's hand-off with git and with what the implementer really ran.

An implementer ends its report with this section (core-src/claude-agents/f8-implementer.md):

  F8-HANDOFF
  understood: <one sentence>
  commit: <40-hex sha, or none>
  check: `<command>` => exit <n>
  not-run: `<command>` | <why>        (or `not-run: none`)

  item  what is compared                                                              gap
  a     the report ends with the section, or its first line is F8-BRIEF: UNCLEAR      no-handoff
        (then nothing else is compared)
  b     the commit exists in the brief's worktree; the worktree is clean              commit-missing, worktree-dirty
  c     every command of the brief's `Check:` is on a check: or not-run: line         check-unlisted
  d     every check: command is part of a Bash call of the transcript, after the      check-not-run, check-stale,
        last Edit or Write in the worktree, and that call's result is no error        check-failed

One row per hand-off goes to handoffs.jsonl next to the f8-ship ledger. An item that cannot be judged (git timed out,
no transcript, no `Worktree:` path, no command in `Check:`) is listed in the row's `unknown` and is no gap: not measured
is not the same as passed.

  f8-handoff-check.py             records only: exit 0, no output
  f8-handoff-check.py --enforce   a gap sends the implementer back once (exit 2, the gaps on stderr); with
                                  stop_hook_active it is let go and the gaps stay in the row

Known limits: a file changed through Bash (sed -i) is not seen as an edit; one good run after the last edit is enough, also
when a later one failed; a command that is only printed (echo) counts as run. This catches "said it ran, did not run it";
whether the code is right is for CI and the review. Any exception: one line on stderr, exit 0.
"""
import datetime
import json
import os
import re
import subprocess
import sys

AGENTS = ("f8-implementer", "f8-route:f8-implementer-high", "f8-route:f8-implementer-xhigh")
HANDBACK = "SubagentHandback"
EDITS = ("Edit", "Write")
GIT_TIMEOUT = 8  # seconds, for each of the two git commands; the hook itself gets 20
# The label lines of a brief: a copy of LABEL_RE in scripts/f8_route.py (this file is installed alone); the test compares them.
LABEL_RE = re.compile(r"^[ \t>*#-]*(?:\d{1,3}[.)][ \t]*|\[[ xX]\][ \t]*)?(?:\*\*)?(worktree|工作樹|interface|介面|check|acceptance|驗收"
                      r"|goal|目的|scope|範圍|output|輸出)(?:\*\*)?[ \t]*[:：](.*)$",
                      re.I | re.M)
UNCLEAR_RE = re.compile(r"(?:[ \t\r]*\n)*F8-BRIEF: UNCLEAR[ \t\r]*(?:\n|\Z)")  # as register.ts reads it
FIELD_RE = re.compile(r"(understood|commit|check|not-run):[ \t]*(.*)")
CHECK_RE = re.compile(r"`(.+)`[ \t]*=>[ \t]*exit[ \t]+-?\d+(?!\d|\.\d|[A-Za-z_]).*")  # words after the exit code are let be
NOT_RUN_RE = re.compile(r"`(.+)`[ \t]*\|[ \t]*\S.*")
PATH_RE = re.compile(r"(?<![^\s`])/[^\s`（），；。]*")
COMPACTED = "This session is being continued from a previous conversation"  # the host's summary, not a brief
# The host's line about a command that still runs in the background, whoever sent it there: after a timeout, for a message, by the
# user. What the command had printed by then stands above it, and the result is no error.
MOVED_RE = re.compile(r"^Command (?=[^\n]*background)[^\n]*Output is being written to: ", re.M)
WHY = {
    "no-handoff": "the report must end with the F8-HANDOFF section (understood:, commit:, check:, not-run:), no text after it",
    "commit-missing": "commit: must be the full 40-character sha of a commit that exists in the brief's worktree",
    "worktree-dirty": "the worktree has uncommitted changes: commit your own, or remove your leftovers",
    "check-unlisted": "every command of the brief's Check: must be on a check: or a not-run: line, word for word",
    "check-not-run": "a check: line names a command that this session never ran: run it, or move it to not-run:",
    "check-stale": "a check: command ran before the last edit: run it again",
    "check-failed": "a check: command ended in an error after the last edit: fix it, or keep the line and say above why it fails",
}


def rows_path():
    ledger = os.environ.get("F8_SHIP_LEDGER") or os.path.expanduser("~/.local/state/f8-ship/ledger.jsonl")
    return os.path.join(os.path.dirname(os.path.abspath(ledger)), "handoffs.jsonl")


def squash(text):
    return " ".join(text.split())


def read_meta(path):
    """The meta file next to the transcript (agent-<id>.meta.json): agentType, inWorkflowRun."""
    try:
        with open(re.sub(r"\.jsonl$", ".meta.json", path), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def read_transcript(path):
    """(user texts, last hand-back message, last assistant text, tool calls), as f8-review-record.py reads them.

    Tool calls in order: {"name", "command", "path", "error"}; error is None when the transcript does not hold how the call
    ended (no result, or a command left running in the background, by the agent or by the host)."""
    prompts, handback, last, calls, by_id = [], None, None, [], {}
    with open(path, "rb") as fh:
        for raw in fh:
            try:
                rec = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            msg = rec.get("message") if isinstance(rec, dict) else None
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
            blocks = [b for b in blocks if isinstance(b, dict)] if isinstance(blocks, list) else []
            texts = [b["text"] for b in blocks if b.get("type") == "text" and isinstance(b.get("text"), str)]
            if rec.get("type") == "user":
                prompts.extend(t for t in texts if not t.lstrip().startswith(COMPACTED))
                for b in blocks:
                    call = by_id.get(str(b.get("tool_use_id"))) if b.get("type") == "tool_result" else None
                    said = b.get("content") if call else None
                    if isinstance(said, list):
                        said = "\n".join(x["text"] for x in said if isinstance(x, dict) and isinstance(x.get("text"), str))
                    moved = isinstance(said, str) and MOVED_RE.search(said)
                    if call and (b.get("is_error") is True or not (call["background"] or moved)):
                        call["error"] = b.get("is_error") is True
            elif rec.get("type") == "assistant":
                for b in blocks:
                    if b.get("type") != "tool_use" or str(b.get("id")) in by_id:
                        continue
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if b.get("name") == HANDBACK:
                        if isinstance(inp.get("message"), str):
                            handback = inp["message"]
                        continue
                    command, target = inp.get("command"), inp.get("file_path")
                    call = {"name": b.get("name"), "command": squash(command) if isinstance(command, str) else "", "error": None,
                            "path": target if isinstance(target, str) else "", "background": inp.get("run_in_background") is True}
                    calls.append(call)
                    if b.get("id") is not None:
                        by_id[str(b["id"])] = call
                if "".join(texts).strip():
                    last = "\n".join(texts)
    return prompts, handback, last, calls


def section(report):
    """The fields of the F8-HANDOFF section that ends the report, as [(name, value)], or None."""
    lines = [ln.rstrip() for ln in report.rstrip().split("\n")]
    if "F8-HANDOFF" not in lines:
        return None
    start = len(lines) - 1 - lines[::-1].index("F8-HANDOFF")
    fields = [FIELD_RE.fullmatch(ln) for ln in lines[start + 1:] if ln]
    return [(m.group(1), m.group(2)) for m in fields] if fields and all(fields) else None


def code(body):
    """What stands in code in a piece of markdown: every line of a closed ``` block, then every inline span."""
    found, prose, block = [], [], None
    for line in body.split("\n"):
        fence = line.strip().startswith("```") and "`" not in line.strip()[3:]
        if block is None and fence:
            block = []
        elif block is None:
            prose.append(line)
        elif fence and line.strip() == "```":
            found += block
            block = None
        elif line.strip():
            block.append(line)
    return found + re.findall(r"`([^`\n]+)`", "\n".join(prose + (block or [])))


def brief_worktree(prompts):
    """The first absolute path on the last `Worktree:` line that has one, or None."""
    found = None
    for text in prompts:
        for m in LABEL_RE.finditer(text):
            if m.group(1).lower() in ("worktree", "工作樹"):
                path = PATH_RE.search(m.group(2))
                found = path.group().rstrip(",;.，；。") if path else found
    return found


def brief_checks(prompts):
    """The commands of the brief's `Check:`: each inline code span and each line of a code block, up to the next label line.
    The last message that has a `Check:` counts (a resumed agent gets a new brief). None: no command to compare."""
    for text in reversed(prompts):
        labels = list(LABEL_RE.finditer(text))
        found, seen = [], False
        for m, nxt in zip(labels, labels[1:] + [None]):
            if m.group(1).lower() != "check":
                continue
            seen = True
            body = text[m.start(2):nxt.start() if nxt else len(text)]
            if body.strip(" \t\r\n*").lower().startswith("none:"):
                continue
            found += code(body)
        if seen:
            return [squash(c) for c in found] or None
    return None


def git(worktree, *args):
    """(exit code, output) of one git command in the worktree, or None when it could not be asked."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env["GIT_OPTIONAL_LOCKS"] = "0"  # status must not take the index lock of a worktree in use
    try:
        r = subprocess.run(["git", "-C", worktree, *args], stdin=subprocess.DEVNULL, capture_output=True, env=env,
                           timeout=GIT_TIMEOUT)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return r.returncode, r.stdout


def compare_commit(commit, worktree):
    """(gaps, could everything be judged, the worktree or None when there is none at that path) of item b."""
    if not worktree:
        return [], False, None
    status = git(worktree, "status", "--porcelain")
    if status is None or status[0] != 0:  # timed out, which says nothing about the path; or not a git worktree
        return [], False, worktree if status is None else None
    gaps, judged = ["worktree-dirty"] if status[1].strip() else [], True
    if commit != "none":
        if not re.fullmatch(r"[0-9a-f]{40}", commit or ""):
            gaps.insert(0, "commit-missing")
        else:
            there = git(worktree, "cat-file", "-e", commit + "^{commit}")
            if there is None:
                judged = False
            elif there[0] != 0:
                gaps.insert(0, "commit-missing")
    return gaps, judged, worktree


def last_edit(calls, worktree):
    """Index of the last edit that can make a check stale, or -1. An edit that failed changed nothing, and one outside the brief's
    worktree (a commit message in /tmp) does not count. worktree None: not known, so every edit counts."""
    inside = os.path.realpath(worktree or "/").rstrip("/") + "/"
    for i in range(len(calls) - 1, -1, -1):
        if calls[i]["name"] not in EDITS or calls[i]["error"] is True:
            continue
        try:
            if not calls[i]["path"].startswith("/") or os.path.realpath(calls[i]["path"]).startswith(inside):
                return i
        except ValueError:  # a path no file system has (NUL, a lone surrogate)
            return i
    return -1


def compare_run(command, calls, edited):
    """(row, gap or None) of item d for one check: command. calls is None when the transcript could not be read; edited is the
    index of the last edit."""
    row = {"command": command[:120], "ran": None, "after_last_edit": None, "ok": None}
    if calls is None:
        return row, None
    runs = [i for i, c in enumerate(calls) if c["name"] == "Bash" and command in c["command"]]
    row["ran"] = bool(runs)
    if not runs:
        return row, "check-not-run"
    after = [calls[i]["error"] for i in runs if i > edited]
    row["after_last_edit"] = bool(after)
    if not after:
        return row, "check-stale"
    row["ok"] = True if False in after else None if None in after else False
    return row, "check-failed" if row["ok"] is False else None


def judge(d, path):
    """The row for handoffs.jsonl."""
    try:
        prompts, handback, last, calls = read_transcript(path)
    except OSError:
        prompts, handback, last, calls = [], None, None, None
    reports = [handback] if handback is not None else [
        r for r in (d.get("last_assistant_message"), last) if isinstance(r, str) and r.strip()]
    row = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "agent_id": d.get("agent_id"),
           "commit": None, "checks": [], "gaps": [], "unknown": [], "unclear": any(UNCLEAR_RE.match(r) for r in reports)}
    if row["unclear"]:
        return row
    fields = next((f for f in map(section, reports) if f is not None), None)
    if fields is None:
        row["unknown"] = ["b", "c", "d"]
        if calls is None:
            row["unknown"].insert(0, "a")  # the hand-back may be in the transcript that could not be read
        else:
            row["gaps"].append("no-handoff")
        return row
    commits = [v.strip(" \t`") for k, v in fields if k == "commit"]
    row["commit"] = commits[-1][:40] if commits else None
    gaps, judged, worktree = compare_commit(commits[-1] if commits else None, brief_worktree(prompts))
    row["gaps"] += gaps
    if not judged:
        row["unknown"].append("b")
    said = {k: [squash(m.group(1)) for m in (rx.fullmatch(v.strip()) for name, v in fields if name == k) if m]
            for k, rx in (("check", CHECK_RE), ("not-run", NOT_RUN_RE))}
    wanted = brief_checks(prompts)
    if wanted is None:
        row["unknown"].append("c")
    elif not set(wanted) <= set(said["check"] + said["not-run"]):
        row["gaps"].append("check-unlisted")
    if len(said["check"]) < sum(name == "check" for name, _ in fields):
        row["unknown"].append("d")  # a check: line in another form: not compared, so not passed either
    edited = last_edit(calls or [], worktree)
    for command in said["check"]:
        entry, gap = compare_run(command, calls, edited)
        row["checks"].append(entry)
        if gap and gap not in row["gaps"]:
            row["gaps"].append(gap)
        if gap is None and entry["ok"] is None and "d" not in row["unknown"]:
            row["unknown"].append("d")
    return row


def main(argv):
    try:
        d = json.load(sys.stdin)
        path = d.get("agent_transcript_path") if isinstance(d, dict) else None
        if not isinstance(path, str) or not path:
            return 0
        meta = read_meta(path)
        if (d.get("agent_type") or meta.get("agentType")) not in AGENTS or meta.get("inWorkflowRun") is True:
            return 0  # a Workflow agent hands in structured output, not this section
        row = judge(d, path)
        os.makedirs(os.path.dirname(rows_path()), exist_ok=True)
        with open(rows_path(), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        if "--enforce" in argv and row["gaps"] and d.get("stop_hook_active") is not True:
            print("f8-handoff-check: the hand-off does not match git or this session:", file=sys.stderr)
            for gap in row["gaps"]:
                print(f"- {gap}: {WHY[gap]}", file=sys.stderr)
            print("Do the missing part, then report again with a correct F8-HANDOFF section at the end.", file=sys.stderr)
            return 2
    except Exception as error:  # a broken check must never hold an agent
        print(f"f8-handoff-check: {type(error).__name__}: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
