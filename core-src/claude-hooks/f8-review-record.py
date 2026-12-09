#!/usr/bin/env python3
"""SubagentStop hook: record an f8-reviewer verdict on an f8-ship merge in the review ledger.

f8-ship merge appends {"status": "pending", "head_sha": ...} and asks the main agent to dispatch f8-reviewer with
a prompt naming that sha; the reviewer ends its report with `F8-REVIEW: APPROVE <sha>` or `F8-REVIEW: BLOCK <sha>`.
This hook reads that line from the reviewer's final report and appends {"status": "approve"|"block"} for the sha,
which releases (or keeps holding) f8-ship merge and deployment. Only an f8-reviewer counts, only for a pending sha
its own task prompt named. A reviewer dispatched for a pending sha that stops without the line is sent back once
(exit 2) to add it. Anything unexpected leaves the ledger alone: the merge gate then simply stays closed.
"""
import datetime
import json
import os
import re
import sys

VERDICT = re.compile(r"^[ \t>*`]*F8-REVIEW: (APPROVE|BLOCK) ([0-9a-f]{40})[ \t*`]*$", re.M)
SHA = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")
REVIEWER = "f8-reviewer"


def ledger_path():
    return os.environ.get("F8_SHIP_LEDGER") or os.path.expanduser("~/.local/state/f8-ship/ledger.jsonl")


def pending():
    """head_sha values whose latest status is pending (same merge rule as f8-ship's ledger_state)."""
    state = {}
    try:
        with open(ledger_path(), encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rec = json.loads(line)
                sha = rec["head_sha"]
                if sha in state:
                    state[sha].update(rec)
                elif "url" in rec:
                    state[sha] = dict(rec)
    except FileNotFoundError:
        return set()
    return {sha for sha, e in state.items() if e.get("status") == "pending"}


def texts(content):
    if isinstance(content, str):
        return [content]
    return [b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]


def read_transcript(path):
    """(task prompts, final report): every user text (a resumed reviewer gets its new sha in a later message, e.g.
    SendMessage; tool results are not text blocks), and the last SubagentHandback message or assistant text."""
    prompts, handback, last = [], None, None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            msg = rec.get("message") if isinstance(rec, dict) else None
            if not isinstance(msg, dict):
                continue
            if rec.get("type") == "user":
                prompts.extend(texts(msg.get("content")))
            elif rec.get("type") == "assistant":
                content = msg.get("content")
                for b in content if isinstance(content, list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "SubagentHandback":
                        m = (b.get("input") or {}).get("message")
                        if isinstance(m, str):
                            handback = m
                t = "\n".join(texts(content))
                if t.strip():
                    last = t
    return "\n".join(prompts), handback or last or ""


def agent_type(d):
    if d.get("agent_type"):
        return d["agent_type"]
    path = d.get("agent_transcript_path") or ""
    try:  # older payloads: the meta file next to the transcript names the type
        with open(re.sub(r"\.jsonl$", ".meta.json", path), encoding="utf-8") as fh:
            return json.load(fh).get("agentType")
    except (OSError, ValueError, AttributeError):
        return None


def main():
    try:
        d = json.load(sys.stdin)
        if not isinstance(d, dict) or agent_type(d) != REVIEWER or not d.get("agent_transcript_path"):
            return 0
        owed = pending()
        prompt, report = read_transcript(d["agent_transcript_path"])
        asked = owed & set(SHA.findall(prompt))
        if not asked:
            return 0  # not dispatched for an f8-ship merge review
        found = VERDICT.findall(report) or VERDICT.findall(str(d.get("last_assistant_message") or ""))
        verdicts = [(v, sha) for v, sha in found if sha in asked]
        if not verdicts:
            if d.get("stop_hook_active"):
                return 0
            print("End your report with one line per reviewed sha: 'F8-REVIEW: APPROVE <sha>' or "
                  f"'F8-REVIEW: BLOCK <sha>' (pending: {', '.join(sorted(asked))}). f8-ship records it.",
                  file=sys.stderr)
            return 2
        ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        with open(ledger_path(), "a", encoding="utf-8") as fh:
            for v, sha in dict((sha, (v, sha)) for v, sha in verdicts).values():  # the last line per sha wins
                fh.write(json.dumps({"ts": ts, "head_sha": sha, "status": v.lower(), "agent_id": d.get("agent_id"),
                                     "transcript": d["agent_transcript_path"], "source": "SubagentStop"}) + "\n")
    except Exception as error:  # never break the session; an unrecorded verdict keeps the merge gate closed
        print(f"f8-review-record: {type(error).__name__}: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
