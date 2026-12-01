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

## Two implementations

- **`f8-redline.py` is the reference.** Every rule change goes here and into `f8-redline.cases.tsv` first.
- **`f8-redline-rs/` is the deployed Rust port.** Its contract: byte-identical stdout and exit code to the Python for every stdin. It has no crate dependencies; Python's `re`, `json`, `shlex`, `str()` and character classes are re-implemented by hand. The character tables are generated from Python 3.12.3, and `test.sh` fails when `python3` is a different version.
- **Cost per call in PRoot, including the `sh` wrapper:** about 15 ms for Rust, about 70–100 ms for Python.

To change a rule:
1. Edit the Python and the cases.
2. Mirror the change in `src/main.rs`.
3. Run `f8-redline-rs/install.sh`. It builds the binary, runs `test.sh` and `diff.py` on it (random seed, printed; 0 differences required), and only then does it `mv` the binary to `/root/.claude/hooks/bin/f8-redline`. On any failure the installed binary is left untouched.

**Drift guard:** the binary embeds the `.py` it was built from. If `/root/.claude/hooks/f8-redline.py` differs (path overridable with `F8_REDLINE_PY`), it hands the same stdin to `python3` and relays the answer, and it warns on stderr that the build is stale.

Run every harness under `ulimit -v`. An exponential `A=$A$A` input against a build without the 64 KiB expansion cap ran the phone out of memory once (2026-12-01).

## Install

Add this entry to `~/.claude/settings.json` → `hooks.PreToolUse`, alongside the existing `rtk` entry. If the binary is missing or not executable, the hook falls back to Python:

```json
{"matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit|Agent|Task",
 "hooks": [{"type": "command", "command": "b=/root/.claude/hooks/bin/f8-redline; [ -x \"$b\" ] && exec \"$b\"; exec python3 -I /root/.claude/hooks/f8-redline.py", "timeout": 5}]}
```

**Requires the `f8-offload` fix in this same PR** (`core-src/f8-proot-fast/shard/f8-offload`). `CLAUDE_CODE_SHELL_PREFIX=f8-offload` wraps hook commands and CLI-started stdio MCP servers too (serena showed `CONNECTION_CLOSED`, plausibly the same cause), and before the fix it gave every hook `/dev/null` as stdin. The hook then saw no input and allowed everything; `rtk hook` and the hybrid2 prompt hint have also been silently inert since 2026-11-30. With the fix, a command that has `CLAUDE_PROJECT_DIR` set runs in place and keeps its stdin. Claude Code sets that variable for hooks and never for Bash-tool commands.

A settings change reached the already-open session without a restart. The earlier "not blocked" probes were the empty stdin, not missing hook loading.

Live check (2026-12-01, after the fix):
- `killall f8_redline_probe_nonexistent_xyz` → blocked: `PreToolUse:Bash hook error: F8 redline: no broad kill …`.
- `echo redline_allow_ok` → ran.

Live check of the Rust build (2026-12-01, evening):
- With the settings above, `killall <nonexistent>` was blocked, and a logging wrapper around the binary showed the Rust binary ran.
- With the binary's execute bits removed, the same probe was still blocked, this time by the Python fallback.

## Tests

`./f8-redline.test.sh` feeds all cases (248 with the built-in checks) in `f8-redline.cases.tsv` (`expected<TAB>tool<TAB>command-or-path`, with `\n` for newlines) to the hook. It also checks the memory gate with a fake meminfo (`F8_MEMINFO`) fail-open on garbage input and the session `cwd` field. It exits 1 on any mismatch.

A red control is part of acceptance: flip one expectation and confirm the runner fails.

## Review record (2026-12-01)

Fable 5.2 reviewed this independently in four rounds:
- **Round 1:** bash/grep version → APPROVE_WITH_FIXES (M1–M4).
- **Round 2:** bash per-segment rewrite → APPROVE_WITH_FIXES (R1–R7 regressions). Regex-on-bash was abandoned after this round.
- **Round 3:** Python/shlex rewrite → APPROVE_WITH_FIXES (C1–C5).
- **Round 4:** → **APPROVE**. The one remaining minor finding (adb as a plain argument was falsely denied) was fixed afterwards, and its cases were added.

Rust port (2026-12-01, evening). The port was written by Opus, mid-reviewed by Opus and final-reviewed by Fable 5.2:
- **Opus mid-review:** APPROVE_WITH_FIXES. 0 diffs over about 12k inputs. It found an empty-string-token bypass in the **Python original**: `printf "" > <frozen>` and a bare `> <frozen>` were allowed. Both implementations were fixed.
- **Fable final review:** APPROVE_WITH_FIXES. 0 port diffs except an allocation abort on exponential expansion, fixed with a 64 KiB cap on both sides. It found these gaps in the original rules, all now fixed with cases:
  - glued operators (`(echo a)>F`, `echo $(date)>F`, `;>`, `\n>`)
  - `>& F`
  - a session `cwd` inside frozen or live directories
  - `sort --output F`
  - two O(n²) paths in the Rust port
  - the deploy-safety items above
- **Independent checks:** two independently written differential fuzzers, each with a red control, reported 0 diffs over more than 25k inputs.

Every reviewer repro is in the cases file.

## Known limits (accepted)

**Not seen:**
- Indirect writes: `make install`, `git reset --hard`, `python -c`.
- `pgrep … | while read p; do kill $p; done`, device-side for-loop kill, and `function f { … }` bodies.
- `adb shell am force-stop com.termux` and `reboot`: outside the redlines.
- `/tmp/../<frozen>` (the `/tmp/` exemption is a prefix check), writes after `cd` splits a live path, and output options of read-only tools (`uniq in F`, `awk '{print > "F"}'`, `sed -n 'w F'`, `logcat -f F`).
- Python only: a token with many `$A` that each expand to just under 64 KiB is built in full before the cap check. Python then answers ask with an internal error, and Rust answers ask with the size reason.

**Default-deny false positives:**
- `xrandr` queries.
- `tar czf /tmp/… <frozen>`, `zstd -dc <frozen>`, `python3 tool.py <frozen>`.
- Commands after `cd <frozen>` inside a subshell.

**Not verified:**
- How `ask` behaves under headless or subagent runs.
- The output contract against the current official docs.
