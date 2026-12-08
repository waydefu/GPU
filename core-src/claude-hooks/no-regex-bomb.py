#!/usr/bin/env python3
"""PreToolUse(Bash): refuse grep/sed/awk patterns with a huge bounded repeat such as `[^"]{0,4000}`.

GNU grep expands `{n,m}` into its automaton, so memory grows with the count, not the input:
on a 2 MB file `{0,400}` peaks at 8 MB and `{0,4000}` at 559 MB in 1.6 s (measured 2026-12-08).
Seen the same day: one such grep over 47 MB of transcripts took MemAvailable from 4411 MB to
2456 MB in 42 s, and all of Termux restarted a minute later.
Self-check: python3 no-regex-bomb.py --check
"""
import json
import re
import sys

LIMIT = 1000  # {0,400} is harmless; nothing in daily use comes near 1000
TOOL = re.compile(r"(?<![\w-])(?:e?grep|sed|awk|gawk)(?![\w-])")
REPEAT = re.compile(r"\{(\d*),?(\d*)\}")

REASON = (
    f"Blocked: a regex repeat count of {LIMIT} or more (like `{{0,4000}}`) makes grep/sed/awk use "
    "gigabytes of memory, and low memory gets all of Termux killed. Parse the file in Python instead "
    "(for JSONL: json.loads per line), or drop the upper bound (`[^\"]*`)."
)


def blocked(cmd: str) -> bool:
    if not TOOL.search(cmd):
        return False
    return any(int(n) >= LIMIT for m in REPEAT.finditer(cmd) for n in m.groups() if n)


def main() -> None:
    if "--check" in sys.argv:
        assert blocked('cat a.jsonl | grep -oE \'"command":"[^"]{0,4000}\'')
        assert blocked("grep -E 'x{1000}' f")
        assert blocked("egrep 'a{2000,}' f")
        assert blocked("sed -E 's/.{0,5000}$//' f")
        assert blocked("rtk bypass grep -oE '.{1,1500}' f")
        assert not blocked("grep -oE '[0-9a-f]{40}' f")
        assert not blocked("grep -E '.{0,400}' f")
        assert not blocked("grep -c foo f")
        assert not blocked("awk '{print $1}' f")
        assert not blocked("echo {1,2000}")  # no regex tool involved
        assert not blocked("python3 -c 'print(1)' > out{0,4000}")
        assert not blocked("pgrep -f x")
        print("no-regex-bomb self-check: OK")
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
