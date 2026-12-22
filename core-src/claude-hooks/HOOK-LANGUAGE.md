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
| f8-resource-sample.sh (S2, second session) | SubagentStart event, same method, notifier and battery paths missing | 22.4 ms (`true` 3.1 ms, `python3 -I -c pass` 27.1 ms in that run) |
| f8-notify.py | Notification `permission_prompt`, `F8_NOTIFY_CMD` missing (the notifier itself runs detached) | 57.7 ms (same run) |
| f8-notify.py (Stop, 2026-12-10 third session) | Stop event, notifier `/bin/true`, real ledger (256 KiB tail searched) | 66.3 ms (`python3 -I -c pass` 29.8 ms in that run) |
| f8-notify.py (Stop, 2026-12-15, chat name and reply) | Stop event, notifier `/bin/true`, a 17 MB transcript (256 KiB tail searched for `custom-title`), a 1 KB reply ending in a question; median of 15, two runs | 73.8 / 52.8 ms; the 2026-12-10 version 62.2 / 54.0 ms in the same runs (`python3 -I -c pass` 28.5 / 21.2 ms) |
| `rtk hook claude` (2026-12-10, fourth session) | PreToolUse with rtk's default pipeline, `git status` (the wiring until then) | 25.7 ms (`true` 3.6 ms in that run) |
| `rtk hook claude` (same run) | PostToolUse with `rtk-pipeline.toml`: a 20-line output; a 400-line output that is cut | 11.1 ms; 29.3 ms |
| f8-handoff-check.py (2026-12-22) | not an implementer (`agent_type: f8-scout`): returns before reading the transcript; median of 20 | 50.1 ms (`python3 -I -c pass` 20.2 ms in that run) |
| f8-handoff-check.py (same run) | a hand-off compared with git and the transcript, on copies of real implementer transcripts of median (0.66 MB) and largest (38 MB) size; median of 20, the deploy tests running beside it | 725 ms; 919 ms (slowest single run 1005 ms) |

## Entries

| Hook | Fires | Untrusted input | Language | Decision |
|---|---|---|---|---|
| f8-redline | PreToolUse for the tools its matcher lists: Bash, Write, Edit, MultiEdit, NotebookEdit, Agent, Task, Workflow, Monitor, mcp__terminal__run_in_terminal | yes (tool input JSON) | Rust; the Python reference is the specification and the fallback | keep |
| f8-lang-guard | every prompt (`--prompt`), tool batch (`--batch`), turn end (Stop) and SessionStart after a compaction (`--compact`) | yes (hook JSON, transcript tail, prompt) | Rust | keep |
| f8-review-record.py | SubagentStop of f8-reviewer only (tens per day) | yes (transcript) | Python | keep |
| f8-handoff-check.py | SubagentStop of f8-implementer and its two variants (about 10–15 a day) | yes (the report and the brief in the transcript, both written by a model) | Python | new 2026-12-22 |
| f8-resource-sample.sh | every prompt and turn end; since S2 also SubagentStart/SubagentStop, StopFailure, PermissionDenied, Notification | copies identifier-shaped values only (`[A-Za-z0-9_.:-]`, 1–128 chars) | shell | keep for now |
| f8-notify.py | Notification (a few to a few dozen times a day); since 2026-12-10 also Stop and StopFailure (every turn end, about 300 a day) | yes (message text; for Stop the reply `last_assistant_message` and the `custom-title` record of the transcript tail since 2026-12-15, plus the event name, session id, folder, error type and the length of `background_tasks`) | Python | keep; re-evaluate if turn ends feel slow |
| f8-redline-client | PreToolUse of Codex, Hermes, AGY | passes stdin on unread | POSIX sh | keep (no parsing) |
| hybrid2-prompt-hint.py | (was every prompt) | - | Python | unregistered 2026-12-09 by the user's decision |
| f8-route mod (`core-src/claude-mods/f8-route/hooks/register.ts`) | every agent spawn (`agent.spawn`, also each Workflow agent), its report or finish, each session start (about 80–200 dispatches a day) | yes (host event objects; the description and the brief go to `f8-route decide` as JSON on stdin, never through a shell) | TypeScript function hook; the decision itself in Python (`scripts/f8_route.py`) | keep |
| f8-redline rule 17 `heavy-direct` | inside f8-redline: every judged Bash call, after every other rule | yes (tool input JSON) | Rust plus the Python reference, like the rest of f8-redline | keep |
| f8-heavy CI-only judgment (not a hook: a part of `f8-heavy`) | only an `f8-heavy` call that names a token of its table; `f8-heavy` itself runs about 160 times a day | yes (agent-written command lines, also whole `bash -c` strings) | shell builtins for the per-call test, Python for the judgment | new 2026-12-15 |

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
  Changed 2026-12-22 (this round's evidence, findings read by `f8-ship parse-report`): still once per finished reviewer. It
  now starts one more process, because the parser has to be the one that `f8-ship review` uses; a second copy in this file or in
  another language could read a report differently, and a verdict would then depend on which client asked for it. Untrusted
  input: the report goes to that process on stdin, never into a command line; 5 s limit, and a failure leaves `null`. Cost on
  copies of real reviewer transcripts of median (0.78 MB) and largest (12.9 MB) size, 20 alternating runs each, medians:
  64.5 -> 172.1 ms and 105.4 -> 223.4 ms. After minutes of review that is not felt. Python stays.
- **f8-handoff-check.py (2026-12-22).** Fires once per finished implementer, about 10–15 times a day, after minutes of work, so
  its time is not felt; most of the measured 0.7–0.9 s is not the interpreter (20 ms) but the work any language would start too:
  two `git` commands under PRoot. Untrusted input: JSON lines, a report and a brief written by models. They need a real JSON parser
  and regular expressions, which rules out shell; no text of them reaches a shell, and the only value passed on is one argument of
  `git -C`. Rust would save at most the interpreter start and the JSON reading, for a second crate to build and deploy, on rules
  that will change after the first real hand-offs; C would add hand-written memory safety to that. Python, like
  f8-review-record.py, which reads the same transcripts.
- **f8-resource-sample.sh.** 11.0 ms (measured) on two events per turn; a port would save little. Fold it
  into a compiled hook when it is next rewritten.
- **rtk hook.** Third-party, runs after every Bash call (PostToolUse since 2026-12-10; before that on PreToolUse,
  where its rewrite of the command cost an auto-mode review each time, README "rtk"); not ours to rewrite.
- **f8-resource-sample.sh, S2 events (2026-12-10).** The new events fire per subagent and on rare failures; the
  added work is a fixed `case` and anchored regexes over identifier characters, so it stays shell. Free text
  (prompts, reasons, messages) is never copied. The 22.4 ms vs 11.0 ms difference is between two runs on
  different days, not the new code alone (`python3 -I -c pass` also moved, 24.1 → 27.1 ms).
- **f8-notify.py (2026-12-10).** Rare event, parses untrusted text and builds an argv for another program:
  Python's `json` and `subprocess` list form avoid hand-written escaping; Rust would save about 50 ms a few
  dozen times a day. Shell rejected (JSON string unescaping by regex). It never waits for the notifier.
- **f8-notify.py on Stop / StopFailure (2026-12-10).** The desktop app was never seen raising Notification
  (measured: 129 turn ends after the wiring went in, 76 of them followed by more than 90 s without a prompt,
  no Notification row), so the hook now also runs at every turn end: about 300 a day instead of a few dozen.
  Evaluation: frequency about 300/day; cost 66 ms each (measured, 30 ms of it the Python start), run beside
  the other Stop hooks and after the reply is already on screen, about 20 s of CPU a day; untrusted input is
  the hook JSON and the ledger rows, both parsed with `json`; maintenance is one 110-line file with offline
  tests. Rust would bring it to a few ms and shell to about 10 ms, but shell cannot parse the JSON safely and
  a Rust port means a second crate to build and deploy for a delay nobody sees. Python stays. The prompt time
  is read from the resource ledger instead of a second hook on UserPromptSubmit, which would add a Python
  start to every prompt, where the delay is felt.
- **f8-notify.py names the chat and the reply (2026-12-15).** The user asked that the notification say which chat
  and what. Frequency is unchanged (about 300 a day); the cost stayed within run-to-run noise (table: 53–74 ms
  against 54–62 ms for the earlier version in the same runs). New untrusted input: `last_assistant_message`
  (not capped by Claude Code: 2.1.337 passes the whole reply) and the `customTitle` of the transcript tail; both
  go through `json`, are reduced to printable single-line text and passed as one argv element. Two of the regexes
  are quadratic on hostile text (unclosed `[`, long whitespace runs; the review of 325bbcb measured 4 s for 30 000
  `[`, past the 5 s hook timeout at about 40 000), so a long reply is cut to its first 8000 and last 2000
  characters, each line to 400 before the Markdown regexes, and the clip marker is searched in the last 64
  only; 100 000 hostile characters now run in normal time (test_long_hostile_reply_stays_fast). Python stays for the reasons above. `F8_NOTIFY_PLAIN=1` turns the new reading off.
- **f8-redline-client (2026-12-10).** Wraps another judge and does no parsing; `sh` keeps it free of an
  interpreter start on the common path (the binary's verdict).
- **f8-route mod (2026-12-10, slice D of `docs/F8-ROUTE-DESIGN-20261210.md`).** Fires per dispatch: about 80–200 a day
  (design 7.7), each waiting for the answer before the agent starts. Time: the decision, run as `f8-route decide` in
  Python, took about 115 to 625 ms per dispatch measured live on 2026-12-10, inside the limit of `decide.timeout_ms` (3 s, raised to 6 s the same day after one answer took 2996 ms in the CLI and more than 3 s on the mod's clock; design 9)
  after which the mod lets the spawn through unchanged; next to an agent that runs for minutes. Untrusted input: the
  description and the whole brief (up to 64 kB), parsed only by the Python side with anchored or linear patterns (slice A,
  test 34). Maintenance: the policy changes by reviewed PRs in S5, and its tests are in Python. Language: the hook layer
  has no choice. Changing the model, the agent type or the prompt of a spawn is possible only in a hooks module's
  `agent.spawn` function, and a hooks module is TypeScript (design 7.7); a command hook cannot rewrite a spawn. The
  module holds no policy and parses no files. For the decision, Rust would save the Python start (about 25–60 ms of the
  115–625 ms) at the price of a JSON dependency, a second build to deploy and a rewrite of the tested `f8_dispatch.py`;
  shell cannot parse this input safely; C adds hand-written memory safety for untrusted JSON. Python stays.
- **f8-heavy CI-only judgment (2026-12-15).** Not a hook; the same rule applied, and the user asked for C and Rust
  to be weighed. The work is tokenizing an agent-written shell string (quotes, `;`, `&&`, `|`) and judging each of
  its commands. Measured, 15 runs each, median, two rounds, this machine (`python3 -c pass`: 32.9 ms):
  - shell only (reviewed as f804ffc): hand-written word splitting. Two reviews found wrong refusals and whole runs
    let through in `bash -c` chains, and it ran `git` on every `f8-heavy` call: 106 ms a call against 73–86 ms on
    origin/main.
  - shell test plus Python judgment (chosen): the per-call part is builtins only, 82–83 ms, no extra process for a
    command that names no token. Python (shlex) starts only when a token is named: 143–153 ms for a command that
    turns out to start no run, 127–205 ms with the `git` call for a judged one.
  - Rust or C (judgement): about 4 ms of start instead of about 65 ms on the judged path. The log shows about 2
    judged calls a day (an undercount: its command column is cut at 80 characters); at a few dozen a day the gain
    is a few seconds a day in front of commands that run for seconds to minutes. The price is a hand-written shell
    lexer (this repository's Rust has no crate dependencies and std has no lexer), a second build, and a new
    deployed binary with its own drift check, while the system only gets repairs (the user's decision of 2026-12-15, until 2027-01-31).
    C adds hand-written memory safety for agent-written input.
  The rule of thumb above (rare events: Python) holds. Re-evaluate when the judged path passes a few hundred calls
  a day, or when the judgment moves into a per-tool-call hook: then it belongs in f8-redline's Rust tokenizer, which
  already classifies test runs for rule 17, not in a second implementation.
- **f8-redline rule 17 `heavy-direct` (2026-12-10).** Not a hook of its own: a rule inside f8-redline, so it fires
  wherever f8-redline does and takes its languages (the Rust binary, with the Python file as reference and fallback,
  compared by `diff.py`). Cost measured in `core-src/claude-hooks/README.md`: Rust 4.8 → 4.8 ms for a command that does
  not match, 4.8 → 5.6 ms for one that matches; memory and `.info` files are read only on a match. A separate hook
  would add a second process start to every Bash call for the same parsing.
- **f8-redline quotes nested in a quoted substitution (2026-12-20).** A change inside f8-redline (a reader for
  `"$( … "…" … )"`, README Known limits, Shell text (d)), not a hook of its own; evaluated again because it adds a
  parser. Fires: every judged Bash, Monitor and terminal call; the reader runs only on a text that holds a `"` and a
  `$(` or backtick (10752 of the 79393 distinct commands in 14 days of transcripts), and the second reading it queues
  only when a quoted substitution holds a quote, backslash or parenthesis (1292, 1.6%). Untrusted input: yes,
  agent-written shell text of any size, so no recursion (an explicit stack: 8000 levels of nesting are read) and one
  pass. Cost, measured on this machine with the build of origin/main and the new build side by side at the same path
  depth, alternating, medians: commands without nested quotes 9.13 → 9.11 ms (320 runs each); commands with them
  11.65 → 11.74 ms and 5.42 → 5.47 ms (two rounds of 320 runs each; the machine's load moved between the rounds,
  each round alternates the two builds). 100 KB worst cases (deep nesting, open quotes, open here-docs, `case` patterns): 64–278 ms, against
  62–195 ms before; the Python reference 270–950 ms. Maintenance: one reader written twice (about 300 lines of Python,
  400 of Rust), compared by `diff.py`, whose generator now makes nested quotes. Python alone would put its start
  (about 33 ms) in front of every Bash call, the reason this hook is Rust; shell cannot read this text safely; C adds
  hand-written memory safety for agent-written text; a bash-parser crate would be the first dependency of a binary
  that has none and would still need its twin in the reference. It stays Rust with the Python reference.
- **f8-redline subshell variables, `time` options, the exception narrowed (2026-12-20, review of #275).** Changes
  inside f8-redline (README Known limits, Shell text (d) and (e)), not a hook of its own; evaluated again because one
  of them judges a command twice. Fires: every reading keeps a log of the variable names assigned and notes, at the
  end of each subshell, the ones it assigned (two integer compares per parenthesis); the second judgment runs only
  when a later word reads such a name: 82 of the 71785 distinct Bash commands in 14 days of transcripts (0.11%), none
  of which changed verdict. A command with `time -x` is read twice at that command only. The exception's new
  condition is one more lexing of a text that already was denied `ship`. Untrusted input: yes; the copies of the
  variables a subshell gets are counted in the work budget (1 + the number of variables each), so nested parentheses
  around many variables end in `big-var`, not in quadratic work. Cost, measured on this machine with the build of
  88f6c04 and the new build at the same path depth, alternating, medians of 440 runs each, two rounds: 16.18 -> 16.18
  ms and 16.14 -> 16.28 ms over eleven ordinary commands (the numbers include the measuring script's process start);
  per command, the ones that take the second judgment +0.4 to +0.5 ms (`( cd d && V=1 && make V=$V ); echo $V`),
  `time -p ls` +0.3 ms, the others within 0.3 ms either way. Maintenance: about 150 lines of Python and 190 of
  Rust, compared by `diff.py` (its generator now makes subshell assignments and `time` options: 15377 inputs, 0
  differences) and checked by `f8-redline-monotone.py` (0 flips outside the exception, 14 inside, none of which
  publishes). Doing the scoping in the first reading instead would be less code but could take a deny of 88c01f5
  away (a value only the subshell had), which the invariant forbids; a second judgment only adds denies. It stays
  Rust with the Python reference, for the reasons above.
  Second review of #275 (same day), three corrections. The `time -x` reading shared the first reading's state, so
  `command time -p A=--dry-run; … $A` and `command time -p cd /root; …` lost a deny of 88c01f5: it now works on
  copies (the directory state copied, the variables put back after it) and leaves only denies, heavy commands
  and queued texts. `case` after `coproc [NAME]` or `function NAME` was not seen as the keyword: the exception
  now never applies to a text with the plain word `case` outside quotes. The exception's condition was a list of
  names that run text (`eval`, shells, wrappers), which `trap`, `awk`, `sed e`, `ssh`, `ksh -c`, `git -c` and
  `GIT_SSH_COMMAND=` passed: it is now an allowlist (`quiet_only`; README Known limits, Shell text (d)), which
  also leaves out arithmetic expansions, `printf -v`/`%n`, `test -v` and output redirections to a file. Cost: the
  allowlist is one lexing of a text already denied `ship`, as before; the copies are made only at a command with
  `time -x`. Measured as above against the build of 60793f4, medians of 440 runs each, two rounds: 5.00 -> 5.05
  ms and 3.94 -> 3.89 ms over the same eleven commands. `diff.py`: 15415 inputs, 0 differences (59 with the
  build of 60793f4 as a red control). `f8-redline-monotone.py`: 4766 inputs, 0 flips outside the exception, 10
  inside, each an `echo`, `cat`, `cmp`, `printf | grep` or read-only `gh` call (57 flips with the reference of
  60793f4 as a red control). The 72159 distinct Bash commands of 14 days of transcripts, installed build against
  the new one: no allow turned deny, one `ship` deny taken back, the GraphQL query the exception was made for.
- **f8-redline: the exception removed (2026-12-21, third review of #275).** The review of 36014a5 found the exception's allowlist reading `\ #` as a comment (`echo a\ #; eval "$(…)"`) and an unquoted `$(…)` inside a `gh`/`git` word splitting into options; both were denied on main. The owner chose to drop the exception (`nest_allows`, `quiet_only` and their helpers, in both languages): a deny is never taken back, and the one false deny it removed (a read-only GraphQL query with `--jq 'join(", ")'` inside `echo "$(…)"`) stays, with the workaround in README, Known limits, Shell text. `f8-redline-monotone.py` now compares with main (5850efe) and allows no flip; a deny raised in the `time` reading logs the denied command's word. No per-call cost was added: the change only removes code.
