# Hook implementation language

User rule (2026-12-10): before writing a new hook or rewriting one, write a short evaluation and record it
here. The evaluation covers:

- how often the event fires (per tool call, per prompt, per turn, or rarely);
- time per run;
- whether the hook parses untrusted input (hook JSON, transcripts, prompts);
- maintenance cost (how often its rules change, who has to review them).

Then compare Rust, C, Python and shell (other languages when relevant), choose one, and add an entry below.
Existing hooks have entries too.

## Rule of thumb (judgement)

- Events that fire per tool call, per prompt or per turn: a compiled language (Rust).
- Rare events (a few dozen times a day or less): Python is fine.
- Shell only for hooks with no parsing logic.
- C: not chosen for any hook. The Rust hooks already run in about the time of starting a bare process
  (see below), and every hook parses untrusted JSON, where C would need hand-written memory safety for no gain.

## Measurements

Method: 2026-12-10, this machine, inside PRoot. A Python driver runs each command 15 times with
`subprocess.run`, stdin from a prepared JSON hook input, timed with `time.perf_counter`; the table gives the
median. Scratch paths for every state or log variable (`F8_LANG_GUARD_STATE`, `F8_LEDGER_DIR`,
`F8_SHIP_LEDGER`, `F8_REDLINE_LOG`, which f8-redline does not read); `F8_BATTERY_CMD` pointed at a missing
file. Two full runs agreed within 2 ms on every row (within 0.6 ms on every row under 12 ms); the second
run is shown. Absolute values move with machine load, so compare rows within
one run.

| What | Input | Median |
|---|---|---|
| `true` | - | 3.1 ms |
| `bash -c :` | - | 6.1 ms |
| `python3 -I -c pass` | - | 24.1 ms |
| f8-redline (Rust, deployed binary) | PreToolUse Bash `ls` (allowed, no output) | 3.9 ms |
| f8-redline.py (Python fallback) | same | 61.7 ms |
| f8-lang-guard Stop | a Traditional Chinese reply | 3.4 ms |
| f8-lang-guard `--prompt` | `所以具體呢` (two hints) | 3.7 ms |
| f8-lang-guard `--batch` | a two-entry transcript | 3.3 ms |
| f8-lang-guard `--compact` | `source: compact` | 3.4 ms |
| f8-review-record.py | not a reviewer (`agent_type: f8-scout`): returns before reading any ledger | 43.7 ms |
| f8-resource-sample.sh | Stop event; the sampling itself runs detached after the hook returns | 11.0 ms |
| `rtk hook claude` | not measured with this method (third-party) | - |

## Entries

| Hook | Fires | Untrusted input | Language | Decision |
|---|---|---|---|---|
| f8-redline | PreToolUse for the tools its matcher lists: Bash, Write, Edit, MultiEdit, NotebookEdit, Agent, Task, Workflow, Monitor, mcp__terminal__run_in_terminal | yes (tool input JSON) | Rust; the Python reference is the specification and the fallback | keep |
| f8-lang-guard | every prompt (`--prompt`), tool batch (`--batch`), turn end (Stop) and SessionStart after a compaction (`--compact`) | yes (hook JSON, transcript tail, prompt) | Rust | keep |
| f8-review-record.py | SubagentStop of f8-reviewer only (tens per day) | yes (transcript) | Python | keep |
| f8-resource-sample.sh | every prompt and turn end | no parsing logic | shell | keep for now |
| hybrid2-prompt-hint.py | (was every prompt) | - | Python | unregistered 2026-12-09 by the user's decision |

Notes (judgement unless marked measured):

- **f8-lang-guard phrase hints (2026-12-10).** Hints for the user's short phrases join the existing
  `--prompt` mode instead of a new hook. UserPromptSubmit already starts this binary (measured 3.7 ms with
  two hints); a separate Python hook would add at least the Python start, measured 24.1 ms per prompt, plus
  its own work. The rules are fixed strings in `src/main.rs` and are covered by `test_f8_lang_guard.py`.
  Calibration on the real prompts since 2026-12-01 (measured): the first rule set hinted 77.8% of 1280
  prompts (58% from a short-message fallback), so the fallback was dropped and the rules tightened; with
  rules 11, 14, 15 and 18 matching the whole sentence against a fixed shape and no 好了 form in rule 14,
  203 of 1281 prompts (15.8%) get a hint.
  The 好了 forms of rule 14 (好了, 登好了, 無線偵錯開好了, …) were removed on the user's decision of
  2026-12-10 because 好了 also ends suggestions (那就重開好了); do not add them back without the user. Judgement: rules whose hint changes what the agent does (do it now, the user's step is done,
  merge when green, stop) match a whole-sentence shape, because "the phrase occurs somewhere" cannot be
  made safe with exclusion lists (誰說綠了就合, 已點開，閃退).
- **f8-redline.** The deployed hook command is a `sh -c` wrapper that runs the binary and falls back to the
  Python file; the `sh -c` start comes on top of the 3.9 ms (not measured itself; `bash -c :` measured
  6.1 ms for comparison).
- **f8-review-record.py.** 43.7 ms (measured, early-exit path) on a rare event; its rules change often and
  are easier to review in Python.
- **f8-resource-sample.sh.** 11.0 ms (measured) on two events per turn; a port would save little. Fold it
  into a compiled hook when it is next rewritten.
- **rtk hook.** Third-party, runs on every Bash call; not ours to rewrite and not measured here.
