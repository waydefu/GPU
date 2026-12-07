#!/usr/bin/env python3
"""PreToolUse(Bash): refuse shell wait loops built on `pgrep -f`.

`pgrep -f PATTERN` matches full command lines, including the loop's own bash -c line,
so `while pgrep -f X; do sleep 5; done` never ends and outlives the agent that wrote it
(seen 2026-12-07: subagents left such loops running for hours).
Self-check: python3 no-pgrep-wait.py --check
"""
import json
import re
import sys

LOOP = re.compile(r"\b(while|until)\b")
PGREP_F = re.compile(r"\bpgrep\b(\s+-[A-Za-z]+)*\s+-[A-Za-z]*f")
DONE = re.compile(r"[;\n]\s*done\b")  # a real loop body, not prose that only mentions one

REASON = (
    "Blocked: a while/until loop around `pgrep -f` matches its own command line and never exits. "
    "Run the command in the foreground with a timeout (f8-heavy … with Bash timeout up to 600000), "
    "or run_in_background and wait for the completion notification, or Monitor the output file. "
    "Stop any background task you started before reporting."
)


def blocked(cmd: str) -> bool:
    return bool(LOOP.search(cmd) and PGREP_F.search(cmd) and DONE.search(cmd))


def main() -> None:
    if "--check" in sys.argv:
        assert blocked('while pgrep -f "gradlew assemble" >/dev/null; do sleep 10; done')
        assert blocked("until ! pgrep -af java; do sleep 1; done")
        assert blocked("while true; do pgrep -f x || break; sleep 2; done")
        assert not blocked("pgrep -f gradle")
        assert not blocked("while read l; do echo $l; done < f")
        assert not blocked("while pgrep java; do sleep 1; done")  # no -f: matches process name only
        assert not blocked('gh pr create --body "agents waited with `while pgrep -f` loops"')
        print("no-pgrep-wait self-check: OK")
        return
    try:
        cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    except (ValueError, AttributeError):
        return
    if isinstance(cmd, str) and blocked(cmd):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": REASON,
        }}))


if __name__ == "__main__":
    main()
