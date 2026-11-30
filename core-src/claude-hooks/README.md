# claude-hooks — F8 redline guard

`f8-redline.py` is a Claude Code `PreToolUse` hook. It stops agents from accidentally crossing the redlines in `AGENTS.md`, `.claude/rules/gpu-structure.md` and `mem:global/f8-workstation`.

It is a seatbelt against mistakes, not a sandbox against an adversary: it judges only the literal command text, never what a called script does.

| # | Redline | Decision |
|---|---|---|
| 1 | Stable `com.termux.x11` / display `:1` (including X11 tools with an implicit DISPLAY) | deny; read-only `dumpsys`/`pidof`/`logcat`/`pm list\|path` are allowed |
| 2 | Broad kill: `pkill`, `killall`, `xargs kill`, `kill $(pgrep)`, `kill -1`, `kill 0`, `fuser -k` | deny |
| 3 | adb/scrcpy without `-P 5038` (or `ANDROID_ADB_SERVER_PORT=5038`), any 5037 | deny; `adb install` / device `pm install` → ask |
| 4 | Modifying live `proot-fast/out8`, `shard2`, `$PREFIX/bin/f8desk*`, `/usr/local/bin/f8-shard`; `f8desk stop\|restart\|kill` | ask |
| 5 | Writing, re-judging or re-running frozen `evidence/session/gate-a-a1/` (Bash and Write/Edit) | deny; read-only commands are allowed |
| 6 | Agent/Task while `MemAvailable` < 1500 MB | deny |

**How it judges:**
- It tokenises the command with `shlex`. Quotes, comments and here-docs are handled, along with `$((…))`.
- It tracks variables, `cd`, pipelines and loop blocks.
- It recurses into `bash -c`, `eval`, `adb shell`, `$(…)` and here-doc bodies fed to a shell.
- It judges every simple command by its real first word, after stripping keywords, env assignments and wrappers.
- Protected targets may only be touched by read-only commands.
- A deny anywhere beats an ask.
- Bad input → allow. An internal error → ask.

Cost: about 90–120 ms per call in PRoot, which is Python startup.

## Install

Add this entry to `~/.claude/settings.json` → `hooks.PreToolUse`, alongside the existing `rtk` entry:

```json
{"matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit|Agent|Task",
 "hooks": [{"type": "command", "command": "python3 -I /root/.claude/hooks/f8-redline.py", "timeout": 5}]}
```

**Requires the `f8-offload` fix in this same PR** (`core-src/f8-proot-fast/shard/f8-offload`). `CLAUDE_CODE_SHELL_PREFIX=f8-offload` wraps hook commands and CLI-started stdio MCP servers too (serena showed `CONNECTION_CLOSED`, plausibly the same cause), and before the fix it gave every hook `/dev/null` as stdin. The hook then saw no input and allowed everything; `rtk hook` and the hybrid2 prompt hint have also been silently inert since 2026-11-30. With the fix, a command that has `CLAUDE_PROJECT_DIR` set runs in place and keeps its stdin. Claude Code sets that variable for hooks and never for Bash-tool commands.

A settings change reached the already-open session without a restart. The earlier "not blocked" probes were the empty stdin, not missing hook loading.

Live check (2026-12-01, after the fix):
- `killall f8_redline_probe_nonexistent_xyz` → blocked: `PreToolUse:Bash hook error: F8 redline: no broad kill …`.
- `echo redline_allow_ok` → ran.

## Tests

`./f8-redline.test.sh` feeds all 213 cases in `f8-redline.cases.tsv` (`expected<TAB>tool<TAB>command-or-path`, with `\n` for newlines) to the hook. It also checks the memory gate with a fake meminfo (`F8_MEMINFO`) and fail-open on garbage input. It exits 1 on any mismatch.

A red control is part of acceptance: flip one expectation and confirm the runner fails.

## Review record (2026-12-01)

Fable 5.2 reviewed this independently in four rounds:
- **Round 1:** bash/grep version → APPROVE_WITH_FIXES (M1–M4).
- **Round 2:** bash per-segment rewrite → APPROVE_WITH_FIXES (R1–R7 regressions). Regex-on-bash was abandoned after this round.
- **Round 3:** Python/shlex rewrite → APPROVE_WITH_FIXES (C1–C5).
- **Round 4:** → **APPROVE**. The one remaining minor finding (adb as a plain argument was falsely denied) was fixed afterwards, and its cases were added.

Every reviewer repro is in the cases file.

## Known limits (accepted)

**Not seen:**
- Indirect writes: `make install`, `git reset --hard`, `python -c`.
- `pgrep … | while read p; do kill $p; done`, device-side for-loop kill, and `function f { … }` bodies.
- `adb shell am force-stop com.termux` and `reboot`: outside the redlines.

**Default-deny false positives:**
- `xrandr` queries.
- `tar czf /tmp/… <frozen>`, `zstd -dc <frozen>`, `python3 tool.py <frozen>`.
- Commands after `cd <frozen>` inside a subshell.

**Not verified:**
- How `ask` behaves under headless or subagent runs.
- The output contract against the current official docs.
