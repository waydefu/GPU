#!/usr/bin/env python3
"""SubagentStop hook: record an f8-reviewer verdict on an f8-ship merge in the review ledger.

f8-ship review-request (or a merge attempt) appends {"status": "requested", "head_sha": ...} for an open PR's head
and asks the main agent to dispatch f8-reviewer with a prompt naming that sha; the reviewer ends its report with
`F8-REVIEW: APPROVE <sha>` or `F8-REVIEW: BLOCK <sha>`. This hook reads that line from the reviewer's final report
and appends {"status": "pre_approve"|"pre_block"} for the sha, which lets f8-ship merge merge it (or keeps it out).
A sha merged before the pre-merge review existed is `pending`; its verdict is appended as "approve"|"block", which
releases (or keeps holding) f8-ship merge and deployment. Only an f8-reviewer counts, only for a pending or requested
sha its own task prompt named. A reviewer dispatched for such a sha that stops without the line is sent back once
(exit 2) to add it. Anything unexpected leaves the ledger alone: the merge gate then simply stays closed.

The main agent is the party under review and writes the reviewer's prompt, so a verdict must prove something:
- only the verdict block at the end of the report counts (the last non-empty line and the verdict lines directly
  above it, each a whole plain line); a verdict quoted anywhere else is ignored, but APPROVE and BLOCK for one sha
  of the block (both in the block, or the opposite one as a whole line above it) reject it;
- an APPROVE needs an Opus or Fable reviewer (model from the agent's .meta.json, else from its transcript) and a
  transcript that looked at the change: a Bash or hybrid2 git_ro call naming the sha or its diff_base (first 7
  characters), or `gh pr diff|view <pr>`, plus at least 3 tool calls besides the hand-back. Only calls of this round
  count: those after the first message that names the sha (a resumed reviewer cannot use the last round's). A BLOCK
  needs no proof;
- the verdict must follow from the F8-FINDING lines (since 2026-12-22; `f8-ship parse-report` reads them): a BLOCK has a
  CONFIRMED blocker or major, an APPROVE has none. While the sha's request says gate.mode "observe", or there is no
  request, the verdict is recorded with would_reject; with "enforce" it is rejected.
A rejected verdict leaves the ledger alone (the sha stays pending or requested) and is appended to
review-rejects.jsonl next to the ledger; the reviewer is sent back once (exit 2) to do the missing part, except for a
wrong model, which only a new reviewer can fix. A report that starts with F8-BRIEF: UNCLEAR and has no verdict line is
let go: the main agent answers its questions and asks again.

A verdict that comes before its request (2026-12-16: the reviewer was dispatched before f8-ship review-request, and
the verdict was dropped, so the review was done again): a sha in the end block that has no ledger record yet and that
the task names as f8-ship's dispatch line does (`git diff <40-hex base>..<sha>`) is checked the same way and kept in
review-early.jsonl next to the ledger, as {"head_sha", "verdict": "approve"|"block", "diff_base", ...}. f8-ship takes it over when it records the request (at most an hour
later); the ledger itself never holds a verdict without its request.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

VERDICT_LINE = re.compile(r"F8-REVIEW: (APPROVE|BLOCK) ([0-9a-f]{40})[ \t\r]*")  # fullmatch: the whole line
QUOTED = re.compile(r"F8-REVIEW: (APPROVE|BLOCK) ([0-9a-f]{40})")  # anywhere: only to explain a rejection
SHA = re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])")
REVIEWER = "f8-reviewer"
HANDBACK = "SubagentHandback"
MIN_TOOL_CALLS = 3
GIT_RO = "mcp__hybrid2__git_ro"
UNCLEAR = re.compile(r"(?:[ \t\r]*\n)*F8-BRIEF: UNCLEAR[ \t\r]*(?:\n|\Z)")  # as f8-ship reads it


def ledger_path():
    return os.environ.get("F8_SHIP_LEDGER") or os.path.expanduser("~/.local/state/f8-ship/ledger.jsonl")


WAITING = {"pending": "", "requested": "pre_"}  # status awaiting a verdict -> prefix of the status it gets


def pending():
    """{head_sha: merged record} whose latest status is pending or requested (same merge rule as f8-ship's
    ledger_state). A sha that was ever `pending` was merged: it stays `pending` here even if a `requested` record
    came later, so its verdict is approve/block (owed until reverted), never pre_approve/pre_block."""
    state, merged = {}, set()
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
                if rec.get("status") == "pending":
                    merged.add(sha)
    except FileNotFoundError:
        return {}
    return {sha: dict(e, status="pending") if sha in merged else e
            for sha, e in state.items() if e.get("status") in WAITING}


def known():
    """Every head sha with a ledger record."""
    shas = set()
    try:
        with open(ledger_path(), encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    shas.add(json.loads(line)["head_sha"])
    except FileNotFoundError:
        pass
    return shas


def texts(content):
    if isinstance(content, str):
        return [content]
    return [b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]


def read_transcript(path):
    """(task prompts, hand-back, last assistant text, tool calls, models).

    Task prompts: (number of tool calls before it, text) of every user text (a resumed reviewer gets its new sha in a
    later message, e.g. SendMessage; tool results are not text blocks). Hand-back: the last SubagentHandback message, None if there is none. Tool calls:
    (name, input) of every tool_use but the hand-back, once per tool_use id (a message can span several records).
    Models: the assistant entries' message.model in order of appearance. A line that does not decode as UTF-8 or
    is not JSON is skipped."""
    prompts, handback, last, calls, models, seen = [], None, None, [], [], set()
    with open(path, "rb") as fh:
        for raw in fh:
            try:
                rec = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            msg = rec.get("message") if isinstance(rec, dict) else None
            if not isinstance(msg, dict):
                continue
            if rec.get("type") == "user":
                prompts.extend((len(calls), t) for t in texts(msg.get("content")))
            elif rec.get("type") == "assistant":
                model = msg.get("model")
                if isinstance(model, str) and model and model != "<synthetic>" and model not in models:
                    models.append(model)
                content = msg.get("content")
                for b in content if isinstance(content, list) else []:
                    if not (isinstance(b, dict) and b.get("type") == "tool_use"):
                        continue
                    if isinstance(b.get("id"), str):
                        if b["id"] in seen:
                            continue
                        seen.add(b["id"])
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if b.get("name") == HANDBACK:
                        if isinstance(inp.get("message"), str):
                            handback = inp["message"]
                    else:
                        calls.append((b.get("name"), inp))
                t = "\n".join(texts(content))
                if t.strip():
                    last = t
    return prompts, handback, last, calls, models


def round_calls(sha, prompts, calls):
    """The tool calls of this round: those after the first user text that names the whole sha."""
    return next((calls[n:] for n, text in prompts if sha in SHA.findall(text)), [])


def parse_report(report):
    """What `f8-ship parse-report` reads in the report's F8-FINDING lines; {} when it cannot be asked or does not answer."""
    try:
        ship = os.environ.get("F8_SHIP_BIN") or shutil.which("f8-ship") or os.path.expanduser("~/.local/bin/f8-ship")
        p = subprocess.run([ship, "parse-report"], input=report.encode("utf-8", "replace"), capture_output=True, timeout=5)
        said = json.loads(p.stdout) if p.returncode == 0 else {}
        return said if isinstance(said, dict) else {}
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
        return {}


def read_meta(path):
    """The meta file next to the transcript (agent-<id>.meta.json): agentType, model, effort."""
    try:
        with open(re.sub(r"\.jsonl$", ".meta.json", path), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def end_block(report):
    """[(VERDICT, sha)] of the verdict lines ending the report: the last non-empty line and the verdict lines
    directly above it. Empty when the last non-empty line is not a verdict line."""
    return split_report(report)[0]


def split_report(report):
    """(end block, [(VERDICT, sha)] of the whole-line verdicts above it)."""
    lines = report.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    block = []
    while lines:
        m = VERDICT_LINE.fullmatch(lines[-1])
        if not m:
            break
        block.append((m.group(1), m.group(2)))
        lines.pop()
    earlier = [(m.group(1), m.group(2)) for m in map(VERDICT_LINE.fullmatch, lines) if m]
    return block[::-1], earlier


def opus_or_fable(models):
    return bool(models) and all(re.search(r"opus|fable", m, re.I) for m in models)


def looked_at(sha, entry, calls):
    """A Bash command or git_ro call naming the sha or the recorded diff_base (first 7 characters), or gh pr diff|view of
    the PR."""
    marks = [x[:7] for x in (sha, entry.get("diff_base")) if isinstance(x, str) and len(x) >= 7]
    pr = entry.get("pr")
    gh = None
    if isinstance(pr, int) and not isinstance(pr, bool):
        gh = re.compile(r"\bgh\s+pr\s+(?:diff|view)\b[^;&|\n]*?(?:\s#?|/pull/)" + str(pr) + r"(?!\w)")
    for name, inp in calls:
        cmd = inp.get("command")
        if name == "Bash" and isinstance(cmd, str) and (any(m in cmd for m in marks) or (gh and gh.search(cmd))):
            return True
        if name == GIT_RO and any(m in json.dumps(inp) for m in marks):
            return True
    return False


WHY = {"not-last-line": "a verdict counts only in the plain 'F8-REVIEW: APPROVE|BLOCK <sha>' line(s) ending the report",
       "conflicting": "both APPROVE and BLOCK lines for the same sha; keep only the one you mean",
       "no-evidence": "an APPROVE needs the review in the transcript: a Bash command on the change (its sha or diff "
                      "base, e.g. git diff <base>..<sha>, or gh pr diff <pr>) and at least "
                      f"{MIN_TOOL_CALLS} tool calls besides the hand-back, all of them after the message that asked for it",
       "no-findings": "a BLOCK needs at least one F8-FINDING: line of nine fields with a blocker or major that is CONFIRMED",
       "approve-with-blocker": "an APPROVE cannot stand beside a CONFIRMED blocker or major in an F8-FINDING: line"}


# f8-ship prints a PR's work order after its dispatch sentence, every line behind a bar. It is the PR's text: a sha or a
# `git diff` in it dispatches nothing. The sentence may be quoted or a list item; its line ends with a colon.
WORK_ORDER = re.compile(r"^[ \t>*-]*The work order it must satisfy \(from the PR description[^\n]*:[ \t*\r]*$(?:\n[ \t>]*\|[^\n]*)*", re.M)


def write_rows(name, rows):
    """Append rows to a file next to the ledger; no file for no rows."""
    if rows:
        with open(os.path.join(os.path.dirname(os.path.abspath(ledger_path())), name), "a", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))


def main():
    try:
        d = json.load(sys.stdin)
        if not isinstance(d, dict) or not d.get("agent_transcript_path"):
            return 0
        tp = d["agent_transcript_path"]
        meta = read_meta(tp)  # older payloads have no agent_type: the meta file names it
        if (d.get("agent_type") or meta.get("agentType")) != REVIEWER:
            return 0
        owed = pending()
        prompts, handback, last, calls, models = read_transcript(tp)
        prompts = [(n, WORK_ORDER.sub("", text)) for n, text in prompts]
        prompt = "\n".join(text for _, text in prompts)
        named = set(SHA.findall(prompt))
        asked = {sha: e for sha, e in owed.items() if sha in named}
        # the handed-back report is the report; the closing chatter counts only when nothing was handed back
        if handback is not None:
            reports = [handback]
        else:
            reports = [r for r in (last, d.get("last_assistant_message")) if isinstance(r, str) and r.strip()]
        report = next((r for r in reports if end_block(r)), "")
        early = {}
        bases = {m.group(2): m.group(1) for m in re.finditer(r"git diff ([0-9a-f]{40})\.\.([0-9a-f]{40})\b", prompt)}
        if any(sha in bases and sha not in asked for _, sha in end_block(report)):
            seen = known()
            early = {sha: {"diff_base": bases[sha]} for _, sha in end_block(report)
                     if sha in bases and sha not in asked and sha not in seen}
        if not asked and not early:
            return 0  # not dispatched for an f8-ship merge review
        targets = dict(early, **asked)
        if isinstance(meta.get("model"), str) and meta["model"] and meta["model"] != "inherit":
            models = [meta["model"]]
        model = ",".join(models) or None
        effort = meta.get("effort")
        ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        accepted, rejects = [], []

        def reject(sha, verdict, reason):
            rejects.append({"ts": ts, "head_sha": sha, "verdict": verdict, "reason": reason, "model": model,
                            "effort": effort, "tool_calls": len(round_calls(sha, prompts, calls)),
                            "tool_calls_total": len(calls), "agent_id": d.get("agent_id"), "transcript": tp})

        if not report and any(UNCLEAR.match(r) for r in reports):
            for sha in sorted(asked):
                reject(sha, None, "unclear")
            write_rows("review-rejects.jsonl", rejects)
            return 0
        said = parse_report(report) if report else {}
        problems = said.get("problem") if isinstance(said.get("problem"), dict) else {}

        block = {}
        final, earlier = split_report(report)
        for v, sha in final:
            if sha in targets:
                block.setdefault(sha, set()).add(v.lower())
        for v, sha in earlier:  # an opposite whole-line verdict above the end block: the reviewer must say which
            if sha in block:
                block[sha].add(v.lower())
        if len(block) > 1:
            problems = {}  # one list of findings for several commits: whose they are is not known
        would = {}
        for sha in sorted(targets):
            verdicts = block.get(sha)
            mine = round_calls(sha, prompts, calls)
            if not verdicts:
                elsewhere = [v for r in reports for v, s in QUOTED.findall(r) if s == sha]
                if elsewhere:
                    reject(sha, elsewhere[-1].lower(), "not-last-line")
            elif len(verdicts) > 1:
                reject(sha, "approve|block", "conflicting")
            elif problems.get(min(verdicts)) and (targets[sha].get("gate") or {}).get("mode") == "enforce":
                reject(sha, min(verdicts), problems[min(verdicts)])
            elif verdicts == {"block"}:
                accepted.append(("block", sha))  # blocking needs no proof
            elif not opus_or_fable(models):
                reject(sha, "approve", "model")
            elif len(mine) < MIN_TOOL_CALLS or not looked_at(sha, targets[sha], mine):
                reject(sha, "approve", "no-evidence")
            else:
                accepted.append(("approve", sha))
            if verdicts and len(verdicts) == 1:
                would[sha] = problems.get(min(verdicts))

        def info(sha):
            return {"agent_id": d.get("agent_id"), "transcript": tp, "source": "SubagentStop", "model": model,
                    "effort": effort, "tool_calls": len(round_calls(sha, prompts, calls)), "tool_calls_total": len(calls),
                    "findings": said.get("findings"), "counts": said.get("counts"), "would_reject": would.get(sha)}
        now_rows = [(v, sha) for v, sha in accepted if sha in asked]
        if now_rows:
            with open(ledger_path(), "a", encoding="utf-8") as fh:
                fh.write("".join(json.dumps(dict({"ts": ts, "head_sha": sha,
                                                  "status": WAITING[asked[sha]["status"]] + v}, **info(sha))) + "\n"
                                 for v, sha in now_rows))
        early_rows = [(v, sha) for v, sha in accepted if sha not in asked]
        write_rows("review-early.jsonl", [dict({"ts": ts, "head_sha": sha, "verdict": v, "diff_base": early[sha]["diff_base"]},
                                               **info(sha)) for v, sha in early_rows])
        write_rows("review-rejects.jsonl", rejects)
        if d.get("stop_hook_active"):
            return 0  # sent back once already: no loop
        fixable = [r for r in rejects if r["reason"] != "model"]
        if not accepted and not rejects:
            print("End your report with one line per reviewed sha: 'F8-REVIEW: APPROVE <sha>' or "
                  f"'F8-REVIEW: BLOCK <sha>' (pending: {', '.join(sorted(asked))}). f8-ship records it.",
                  file=sys.stderr)
            return 2
        # a pending sha this task was dispatched to review (the head of a `git diff <base>..<sha>` in it) that the
        # report says nothing about, while another sha got a verdict: send back for it too. A pending sha only
        # mentioned in passing (a diff base, a merge-tree peer) is never asked for: it was not reviewed here.
        missing = sorted(sha for sha in asked if sha in bases and sha not in block
                         and all(r["head_sha"] != sha for r in rejects))
        if any(r["reason"] == "model" for r in rejects):
            print(f"f8-review-record: APPROVE not recorded (model): reviewer model {model or 'unknown'} is not Opus "
                  "or Fable; this review must be redone by an Opus reviewer.", file=sys.stderr)
        if fixable or missing:
            print("f8-review-record: not recorded: " + "; ".join(
                [f"{r['head_sha']} {r['reason']}: {WHY[r['reason']]}" for r in fixable] +
                [f"{sha} missing: no verdict line for this pending sha" for sha in missing]) +
                ". Do the missing part, then end the report with the verdict line(s).", file=sys.stderr)
            return 2
    except Exception as error:  # never break the session; an unrecorded verdict keeps the merge gate closed
        print(f"f8-review-record: {type(error).__name__}: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
