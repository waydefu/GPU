# claude-hooks — F8 redline guard

`f8-redline.py` is a Claude Code `PreToolUse` hook. It stops agents from accidentally crossing the redlines in `AGENTS.md`, `.claude/rules/gpu-structure.md` and `mem:global/f8-workstation`.

It is a seatbelt against mistakes, not a sandbox against an adversary: it judges only the literal command text, never what a called script does.

| # | Redline | Decision |
|---|---|---|
| 1 | Stable `com.termux.x11`; `termux-x11 :1`; GPU test clients (`glxgears`, `glxinfo`, `eglinfo`, `es2gears`, `es2_info`, `vkcube`, `vulkaninfo`, `glmark2`, `glmark2-es2`, `vkmark`, `f8-gpu`) on display `:1`, including an implicit DISPLAY | deny; read-only `dumpsys`/`pidof`/`logcat`/`pm list\|path` are allowed. `xkill` / `xfce4-session-logout` on `:1` → ask. Other X11 tools (`xdotool`, `xinput`, `xrandr`, `xfconf-query`, …) are allowed on `:1`: the lock is against GPU experiments breaking the daily desktop (user's decision of 2026-12-08), so keyboard, input-method and XFCE repairs go through. A GPU client that needs no display passes `DISPLAY=` |
| 2 | Broad kill: `pkill`, `killall`, `xargs kill`, `kill $(pgrep)`, `kill -1`, `kill 0`, `fuser -k` | deny |
| 3 | adb/scrcpy without `-P 5038` (or `ANDROID_ADB_SERVER_PORT=5038`), any 5037 | deny; `adb install` / device `pm install` → ask |
| 4 | Modifying live `proot-fast/out8`, `shard2`, `$PREFIX/bin/f8desk*`, `/usr/local/bin/f8-shard`; `f8desk stop\|restart\|kill` | ask |
| 5 | Writing, re-judging or re-running frozen `evidence/session/gate-a-a1/` (Bash and Write/Edit) | deny; read-only commands are allowed |
| 6 | Agent/Task/Workflow while `MemAvailable` < 1500 MB | deny |
| 7 | Publishing code outside `f8-ship` (`core-src/git-hooks/f8-ship`): `git push` (not `--dry-run`/`-n`/`--help`; a local path `/`, `./`, `../`, `file://` is allowed), `gh pr merge` (allowed only as `pr merge [<pr>] --disable-auto [-R x]`, judged on the arguments before message stripping), `gh repo create --push[=…]`, `gh repo edit --default-branch`, `gh alias set/import`, `gh repo sync <dest>`, and every `gh api` write outside a governance allow-list. A `gh api` call writes when `-X`/`--method` is not GET/HEAD, or without a method when it has `-f`/`-F`/`--field`/`--raw-field`/`--input`; pflag clusters such as `-iXDELETE` are read. Any such call is denied when it has a second positional (gh api takes one endpoint, so another word is a shell expansion such as `{"-fx=1","-HX: y"}`), mentions `method-override` (the `X-HTTP-Method-Override` header), or an argument holds an unquoted-looking brace expansion (`{a,b}`, `{1..3}`) or a field key is not `[A-Za-z_][A-Za-z0-9_[]]*` (a key made by `$(...)` or a brace). Allowed writes: REST endpoints written out literally (segments of `[A-Za-z0-9_.-]` or exactly `{owner}`/`{repo}`; no `.`/`..`, empty segments, `?`, `#`, globs, braces or `:` placeholders; case-sensitive) on `GOV_REPO` under `repos/<o>/<r>/` (the repository itself: PATCH only, no `--input`, no `default_branch`; `git/refs/heads/**`: a bodiless DELETE, not of `main`/`master`, to remove merged branches; GitHub itself refuses deleting the default branch) (settings, topics, labels, milestones, issues and comments, PRs and reviews, branch protection, rulesets, `actions/**`, environments, hooks, security toggles, pages, collaborators…) or `GOV_ROOT` (`user/repos`, `orgs/*/repos`, notifications); and `graphql`/`/graphql` calls whose every `query=` document, read or not, passes the walk: each mutation's top-level fields are on `GOV_GQL` (a GraphQL lexer skips strings and comments; fragment spreads at the top of a mutation, an unbalanced document and a `mutation` token anywhere but at the start of a definition are refused), with no `@file`, `--input`, backtick, gh placeholder (`{owner}`, `:branch`…), brace expansion (`{a,b}`, `{1..3}`) or undeclared `$`. Not on the lists, therefore denied: merges, ref creation and updates, contents, `git/*`, releases, statuses, check runs, branch rename, `update-branch`, gists. A write whose segment is cut by a backtick is denied (use `$(...)`). Claude only: `--client` codex/hermes/agy are out of scope. Also denied: a git alias defined or used inline (`-c alias.*`, `--config-env=alias.*`, a `git config alias.*` that is not `--get*`/`--list`), `GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_*`/`GIT_CONFIG_PARAMETERS`/`GH_CONFIG_DIR` and `GIT_CONFIG`/`GIT_CONFIG_GLOBAL`/`GIT_CONFIG_SYSTEM` other than `/dev/null` on git/gh, and words supplied by `xargs` or a backtick after bare `git`/`gh`, `gh alias`, `gh pr` (none or `merge`), `gh repo` (none, `create`, `edit`, `sync`), or `gh api` (xargs always; a backtick only when it writes); `env -S`/`--split-string` strings are judged as command lines; `-on` is `-o n`, not a dry run. Threat model: this rule stops Claude from publishing around `f8-ship` by habit or accident; it is not a sandbox against a deliberate evader (shell word splitting alone defeats any text check). Known gaps, all needing deliberate construction: an unquoted `$VAR`, `read`, or sourced file whose value holds gh/git options (`-f description=$V` with `V='x -fdefault_branch=feat'`); wrappers the Judge does not strip (`flock`, `watch`, `script -c`, `find -exec`, `rtk <subcommand> git push`); `gh gist create` and `gh release create/upload` publish files without `f8-ship`; aliases defined before this rule; an escaped `\$X:` declaration inside double quotes lets a shell-expanded `$X` pass the declared-variable check (needs deliberate quoting; the field still has to name an allow-listed mutation) | deny |
| 8 | A wait loop on `pgrep -f`: a `while`/`until` word, a `pgrep … -…f` and a `done` right after `;` or a newline (ASCII word boundaries). `pgrep -f` matches its own loop's `bash -c` line, so the loop never ends and outlives the agent that wrote it (`docs/PITFALLS-LOG.md` H1). Was `no-pgrep-wait.py` | deny |
| 9 | A `grep`/`egrep`/`sed`/`awk`/`gawk` command with a regex repeat count of 1000 or more, such as `[^"]{0,4000}`: GNU grep expands `{n,m}` into its automaton, so memory grows with the count (2 MB file: `{0,400}` 8 MB, `{0,4000}` 559 MB; one such grep on 2026-12-08 preceded a full Termux restart). Was `no-regex-bomb.py` | deny |

**How it judges:**
- It tokenises the command with `shlex`. Quotes, comments and here-docs are handled, along with `$((…))`.
- It tracks variables, `cd`, pipelines and loop blocks.
- It recurses into `bash -c`, `eval`, `adb shell`, `$(…)` and here-doc bodies fed to a shell.
- It judges every simple command by its real first word, after stripping keywords, env assignments and wrappers.
- Protected targets may only be touched by read-only commands.
- A deny anywhere beats an ask.
- Bad input → allow. An internal error → ask.
- `Monitor` and `mcp__terminal__run_in_terminal` commands are judged like Bash. The terminal tool's absolute `tool_input.cwd` replaces the session `cwd`. Known limit: when a terminal tab is reused, the shell's own cwd and variables are invisible to the hook; it is a seatbelt, not a sandbox.

## Two implementations

- **`f8-redline.py` is the reference.** Every rule change goes here and into `f8-redline.cases.tsv` first.
- **`f8-redline-rs/` is the deployed Rust port.** Its contract: byte-identical stdout and exit code to the Python for every stdin. It has no crate dependencies; Python's `re`, `json`, `shlex`, `str()` and character classes are re-implemented by hand. The character tables are generated from Python 3.12.3, and `test.sh` fails when `python3` is a different version.
- **Cost per call in PRoot, including the `sh` wrapper:** about 15 ms for Rust, about 70–100 ms for Python.

To change a rule:
1. Edit the Python and the cases.
2. Mirror the change in `src/main.rs`.
3. Run `f8-redline-rs/install.sh`. It builds the binary, runs `test.sh` and `diff.py` on it (random seed, printed; 0 differences required), and only then does it install the reference `f8-redline.py` to `/root/.claude/hooks/` and `mv` the binary to `/root/.claude/hooks/bin/f8-redline`. On any failure before that, both installed files are left untouched.

**Drift guard:** the binary embeds the `.py` it was built from. If `/root/.claude/hooks/f8-redline.py` differs (path overridable with `F8_REDLINE_PY`), it hands the same stdin to `python3` and relays the answer, and it warns on stderr that the build is stale.

Run every harness under `ulimit -v`. An exponential `A=$A$A` input against a build without the 64 KiB expansion cap ran the phone out of memory once (2026-12-01).

## Install

Add this entry to `~/.claude/settings.json` → `hooks.PreToolUse`, alongside the existing `rtk` entry. If the binary is missing, not executable or cannot run (exit 126/127), the hook falls back to Python:

```json
{"matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit|Agent|Task|Workflow|Monitor|mcp__terminal__run_in_terminal",
 "hooks": [{"type": "command", "command": "b=/root/.claude/hooks/bin/f8-redline; if [ -x \"$b\" ]; then \"$b\"; rc=$?; [ $rc -ne 126 ] && [ $rc -ne 127 ] && exit $rc; fi; exec python3 -I /root/.claude/hooks/f8-redline.py", "timeout": 5}]}
```

**Requires the `f8-offload` fix in this same PR** (`core-src/f8-proot-fast/shard/f8-offload`). `CLAUDE_CODE_SHELL_PREFIX=f8-offload` wraps hook commands and CLI-started stdio MCP servers too (serena showed `CONNECTION_CLOSED`, plausibly the same cause), and before the fix it gave every hook `/dev/null` as stdin. The hook then saw no input and allowed everything; `rtk hook` and the hybrid2 prompt hint have also been silently inert since 2026-11-30. With the fix, a command that has `CLAUDE_PROJECT_DIR` set runs in place and keeps its stdin. Claude Code sets that variable for hooks and never for Bash-tool commands.

A settings change reached the already-open session without a restart. The earlier "not blocked" probes were the empty stdin, not missing hook loading.

Live check (2026-12-01, after the fix):
- `killall f8_redline_probe_nonexistent_xyz` → blocked: `PreToolUse:Bash hook error: F8 redline: no broad kill …`.
- `echo redline_allow_ok` → ran.

Live check of the Rust build (2026-12-01, evening):
- With the settings above, `killall <nonexistent>` was blocked, and a logging wrapper around the binary showed the Rust binary ran.
- With the binary's execute bits removed, the same probe was still blocked, this time by the Python fallback.

Live check of the Workflow/Monitor/terminal rules (2026-12-02):
- With the matcher above, `Monitor` and `mcp__terminal__run_in_terminal` were each given `killall <nonexistent>`: both were blocked (`PreToolUse:Monitor hook error: F8 redline: no broad kill …`, and the same for the terminal tool). The settings change reached the open session without a restart.
- At that moment the installed binary was still the previous build, so the decision came from the Python through the drift guard.
- `Workflow` under low memory was not live-tested (it needs real memory pressure); `test.sh` covers it with a fake meminfo.
- `install.sh` now puts `~/.cargo/bin` first on PATH: on this box Termux's Android `rustc` precedes rustup's, and the build failed to link (`cannot find -llog`).

## Other agents: Codex, Hermes, AGY (`--client`)

The same rules guard the other agents on this box. Each agent's PreToolUse hook runs `f8-redline-client <client>`, which is installed as `/root/.claude/hooks/bin/f8-redline-client` and maps to the binary's `--client codex|hermes|agy` mode. That mode maps the agent's payload onto Claude-shaped items and answers in the agent's own format. Config examples are in `clients/`.

| Client | Hook config | Deny | `ask` becomes | Live check (2026-12-01) |
|---|---|---|---|---|
| Codex 0.171 | `~/.codex/hooks.json`, with two groups: shell and patch, and `mcp__.*`. The user trusts each group in Settings → Hooks or `/hooks`. Trust is per group (`hooks.json:pre_tool_use:<group>:<index>`), so add a group rather than editing one | Claude-shaped JSON | deny (Codex has no ask) | **PASS**: `cksum /usr/local/bin/f8-shard` issued by the model was blocked. Red control: with `-c features.hooks=false` it ran |
| Hermes 0.23.4 | `hooks.pre_tool_call` in `~/.hermes/config.yaml`, `fail_closed: true`, consent recorded in `shell-hooks-allowlist.json` | `{"decision":"block"}` + exit 2 | block (`approvals.mode: off` would turn an approve into allow) | **PASS**: same probe blocked. Red control: after `hermes hooks revoke` it ran |
| AGY 1.5.19 | `~/.gemini/config/hooks.json`, matcher `*` | `{"decision":"deny"}` | deny | **PASS** (2026-12-02): the global file loads; the payload is `toolCall.name=run_command` with the command in `toolCall.args.CommandLine`. `echo` passed; `cksum /usr/local/bin/f8-shard` was blocked with the rtk plugin enabled, so the deny wins over rtk's allow. Red control: with `"enabled": false` the same probe reached execution. Note: on this box agy's `run_command` fails to execute anything (`fork/exec <agy binary>: invalid argument`, cause not found) |

**What the adapters cover:**
- shell tools: Codex `Bash`/`exec_command`, Hermes `terminal`, AGY `run_command`/`shell_exec`
- input sent into running processes: Hermes `process` write/submit, AGY `send_command_input`
- patches: Codex `apply_patch`, also via a shell heredoc; Hermes `patch` with `path` or in V4A mode; header parsing is lenient
- file writes: Hermes `write_file`; any non-read AGY tool with a path-like argument
- MCP write tools: Codex `mcp__…`, Hermes `mcp_…`, AGY `mcp_tool` with nested `Arguments`
- subagents: Codex `spawn_agent`, Hermes `delegate_task`, AGY `invoke_subagent`
- code-running tools: Codex `mcp__node_repl__*`/`mcp__cua_repl__js`, Hermes `execute_code`, AGY `run_extension_code`/`execute_notebook`. The guard cannot follow code, so:
  - code that starts a process (`child_process`, `execSync`, `spawn`, `subprocess`, `os.system`, ...) is refused with "use the shell tool";
  - code that calls a file-writing API is checked against every string literal that is a frozen path (deny) or a live path (ask, which becomes deny on these clients);
  - reads are allowed.
- computer-use tools are **not** blocked; this is the user's decision of 2026-12-01. On this box Codex `cua_repl` drives the Stable desktop `:1`, and only its process/write rules above apply. Claude Desktop has no computer use on Linux.

**Client-only rules:**
- An interactive shell with no command (`bash`, `su`, `adb shell` without input from a pipe, file or here-doc) is denied. Codex `write_stdin` never fires hooks, and later stdin writes would bypass the check.
- Hermes keeps the shell cwd and variables between commands, and its hook sees neither. A command must not end inside a frozen or live directory after a `cd`/`pushd`, and must not store a protected path in a variable.
- An unknown `--client` value is denied with exit 2, so a typo in a hook config fails loudly.

**Reviews:**
- Opus mid-review: APPROVE_WITH_FIXES. It found heredoc apply_patch, indented headers, Hermes V4A, persistent cwd, interactive stdin, AGY tool names and MCP. It reproduced these end to end with the real Codex binary against a fake model server.
- Fable final review: APPROVE_WITH_FIXES. It found false positives on pipe- or heredoc-fed shells, Hermes variable persistence, one-off `workdir` false positives, `pushd`, unknown clients, AGY `shell_exec`/`mcp_tool`/`move`/`write_blob`, and wrapper exec failure.
- All findings are fixed, and each has a case in `f8-redline.client-cases.tsv` (108 cases, including code tools).
- Independent client-mode differential: 0 diffs over 2,500 inputs. Red control: 37/150 diffs against a pre-adapter build.

## Tests

`./f8-redline.test.sh` feeds all cases (264 with the built-in checks) in `f8-redline.cases.tsv` (`expected<TAB>tool<TAB>command-or-path`, with `\n` for newlines) to the hook. It also checks the memory gate with a fake meminfo (`F8_MEMINFO`) fail-open on garbage input and the session `cwd` field. It exits 1 on any mismatch.

`./f8-redline.client-test.sh` feeds `f8-redline.client-cases.tsv` (`expected<TAB>client<TAB>raw stdin`) in `--client` mode; `HOOK=` swaps the implementation.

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
- Clients: an AGY context line that contains a patch header is read as a header (false deny, rare). `sudo -i`, `su - user`, `python3` and `proot-distro login` are not caught as interactive. Hermes `computer_use` is not matched (by decision). An `ask` can never be authorized inside Codex/Hermes/AGY: hand live deploys and `adb install` back to Claude or the user.
- Python only: a token with many `$A` that each expand to just under 64 KiB is built in full before the cap check. Python then answers ask with an internal error, and Rust answers ask with the size reason.

**Default-deny false positives:**
- `xrandr` queries.
- `tar czf /tmp/… <frozen>`, `zstd -dc <frozen>`, `python3 tool.py <frozen>`.
- Commands after `cd <frozen>` inside a subshell.

**Not verified:**
- How `ask` behaves under headless or subagent runs.
- The output contract against the current official docs.

## Rules 8 and 9 (folded in 2026-12-09)

Rules 8 and 9 were the separate Python hooks `no-pgrep-wait.py` and `no-regex-bomb.py` (each about 45 ms a Bash call, measured 2026-12-09; the Rust hook takes about 4 ms for all rules). Folding them in also covers Codex, Hermes and AGY through `--client`. A random comparison over 200,000 commands built from their trigger words gave the same answer as the old hooks except one: the old `\b` treated `é` as a word character, so `épgrep -f` slipped through; the ASCII boundary now denies it.

Known limits (unchanged):
- Both judge text only. Prose or a here-doc that names all the trigger parts (a commit message about these rules) is also denied; write such text with the Edit or Write tool, or pass it through a file.
- Other polling styles (`ps | grep`) are not detected; the wait rule in `dispatch-limits` covers them. `rg`, `perl` and Python regexes are not checked: they do not build the same automaton.

After deploying a build with rules 8 and 9, remove the two old entries from `hooks.PreToolUse` in `~/.claude/settings.json` and delete `/root/.claude/hooks/no-pgrep-wait.py` and `no-regex-bomb.py`.

## f8-review-record.py (SubagentStop, #99 phase 2)

Records an `f8-reviewer` verdict on an `f8-ship merge` in the review ledger (`~/.local/state/f8-ship/ledger.jsonl`, or `F8_SHIP_LEDGER`). `f8-ship merge` writes a `pending` entry and prints the dispatch prompt; the reviewer ends its report with `F8-REVIEW: APPROVE <sha>` or `F8-REVIEW: BLOCK <sha>`; this hook appends `approve` or `block` for that sha, which releases or keeps holding `f8-ship merge` and deployment in that repository.

- Counts only `agent_type` `f8-reviewer` (or `agentType` in the `.meta.json` next to the transcript), only for a pending sha that the reviewer's own task prompt names, and only a verdict on a line of its own (markdown emphasis allowed).
- The report is the last `SubagentHandback` message in `agent_transcript_path` (on recent Claude Code `last_assistant_message` then holds only closing text), else the last assistant text, else `last_assistant_message`. The last line per sha wins.
- A reviewer dispatched for a pending sha that stops without a verdict line is sent back once (exit 2, the format on stderr); with `stop_hook_active` it is let go and the entry stays pending.
- Any error (bad input, unreadable transcript, malformed ledger) is reported on stderr and exits 0: the ledger stays as it was, so the merge gate stays closed rather than open.
- Not verified yet: whether SubagentStop fires for background subagents (the docs do not say); #99 acceptance 3 is a live run after deployment.

Tests: `python3 test_f8_review_record.py` (10, with red controls; removing any check turns one red). Install (deployment, needs authorization): copy to `/root/.claude/hooks/` and add to `~/.claude/settings.json`:

```json
"SubagentStop": [{"matcher": "f8-reviewer",
  "hooks": [{"type": "command", "command": "python3 -I /root/.claude/hooks/f8-review-record.py", "timeout": 10}]}]
```


## f8-lang-guard (Stop hook): replies to the user in Traditional Chinese

The global rule (user decision 2026-12-09): answer the user in Traditional Chinese. Three layers:

1. **Prevent:** `"language": "traditional chinese"` in `~/.claude/settings.json` (official setting), and a `## Compact instructions` section in `~/.claude/CLAUDE.md` so compaction summaries are written in Chinese. For every client, the shared block `language` (`f8-rules`, canonical `/root/.serena/memories/global/shared-rules/language.md`) heads `CLAUDE.md`, Codex `AGENTS.md`, both AGY `GEMINI.md` and Hermes `SOUL.md`.
2. **Verify:** `f8-lang-guard-rs/` is a Claude Code Stop hook. A reply with 15 or more plain English words and no Han character exits 2. Words inside code, `>` quotes and URLs do not count, and neither do paths or identifiers. Claude then rewrites the reply in Chinese. It lets the reply through when `stop_hook_active` is set, so it never blocks twice in a row. It also lets it through on unreadable input and on any bug. It runs in about 5 ms per reply (Python would take about 42 ms).
3. **Measure:** `lang-scan.py` reports the English-reply rate from the transcripts. `--hook BIN` replays every reply through the binary and fails on any decision that differs from the script.

The baseline before the hook covers main-session replies of 15 or more words, 2026-11-01 to 12-09:

| Reply | English |
|---|---|
| Ordinary | 45/775 (5.8%) |
| First after a compaction | 8/34 (23.5%) |

Once a session drifted into English, it stayed there.

Install: `f8-lang-guard-rs/install.sh`. It builds the binary, runs `test_f8_lang_guard.py` on the staged binary, then moves it to `/root/.claude/hooks/bin/f8-lang-guard`. Then add this entry to `hooks.Stop`:

```json
{"hooks": [{"type": "command", "command": "/root/.claude/hooks/bin/f8-lang-guard", "timeout": 5}]}
```

Limits:
- A Stop hook acts after the reply is shown, so the English reply stays visible and the Chinese rewrite follows it. The prevention layer is what stops the reply from being English in the first place.
- Codex, AGY and Hermes get only the rule text for now. No transcript data has been collected for them, so no hook was added.
- Simplified Chinese is not detected. The baseline did not measure it.
- An English reply the user asked for (an English letter, JSON for a script) is blocked once too. The message then says to send it again unchanged; the second stop passes through `stop_hook_active`.
