# Stage 7.6 desktop blind tests and fix: git `-<n>` shorthand, native-preference tool hints (2026-11-29)

Scope: daily 4-way Hybrid 2.0 pilot (Stage 7.6, merged PR #55 `68d60fd`). The user approved fixing and deploying both items found by the desktop blind tests. Stable `:1` and Fast9+09c were not touched.

## Blind tests that led to the fix

A pass needs all three: the model picks hybrid2 without being told, the answer is right, and the native audit log `~/.f8hyb2/audit.jsonl` shows an `ok` for that call.

| Client | Question (no tool named) | Answer | Tool picked | Native audit | Verdict |
|---|---|---|---|---|---|
| Claude Code (1st) | files in `src/` containing `seccomp` | 33 (correct) | Bash `grep` | none | FAIL (not selected) |
| Claude Code (2nd, after `~/.claude/CLAUDE.md` rule) | files mentioning `PTRACE_O_TRACESECCOMP` | 3 (correct) | `repo_text_search` | 11:37:38 `ok` | PASS |
| Claude Desktop chat | file count in `src/extension` | 50 (correct) | `find` | only `initialize`/`tools/list` in `mcp-server-hybrid2.log` | FAIL (not selected) |
| Hermes Desktop | latest commit of `termux-proot-upstream` | `edc3319` (correct) | `git_ro` `["log","-1","--format=%h %s"]` | 11:47:21 `refuse: git-option-denied` | FAIL (refused), fell back to terminal `git` as the rule says |

Causes:
- Claude Code lists MCP tools by name only (loaded on demand), so plain Bash looked shorter. Fixed in the rule: load the three tools with one `ToolSearch` first.
- Claude Desktop chat does not read `CLAUDE.md`. The tool description is its only hint, and that text did not say when to prefer the tool.
- The `git_ro` allowlist had `-n <n>`, `-n<n>` and `--max-count`, but not git's `-<n>` shorthand.

## Change (`fix/hybrid2-count-flag-tool-hints`, `1e8016b`, based on `68d60fd`)

- `f8_hybrid2_policy.py`: `-<digits>` is accepted only for `log` and `rev-list`, where git defines it as `-n <digits>`. `show`, `shortlog`, `tag` and `status` still refuse it, and so do non-digit forms (`-1x`, `-0x`). This adds no new capability.
- `f8_hybrid2_tools.py`: the three tool descriptions now say the tools run natively, are faster than shell `find`/`grep`/`git` on these workspaces, and should be preferred for read-only work. `tools/list` appends the guest workspace roots (`Workspace roots: /root/projects.`). Shared `TOOL_DEFS` stay unmodified.
- Tests: `log -1 --format=...` and `rev-list -3` are added to the allowed list. Six denied cases are added. A new `test_tools_list_names_workspace_roots_and_prefers_native` checks the descriptions. Both checks fail without the change (red check: 1 ERROR + 1 FAIL).

| Suite | Result |
|---|---|
| PRoot | 65/65 OK |
| Termux native via `termux-bg-run` (TracerPid 0, isolated copy in `~/.f8h2-native-test-20261129`) | 65/65 OK |

## Deployment

- Backup: `tools/hybrid2.pre-s76b-20261129-115438`. Before overwriting, `policy`/`tools` were confirmed byte-identical to `68d60fd`.
- Only `f8_hybrid2_policy.py` and `f8_hybrid2_tools.py` were replaced. `DEPLOYED.sha256` was regenerated for the 7 files; `sha256sum` of the manifest is `300c21f0…8144`.
- Daemon restart (construction, recorded): `f8_hybrid2_ctl.py --dir ~/.f8hyb2 stop` sent SIGTERM to pid 24097, which was running `f8_hybrid2_daemon.py` with `--idle-timeout 300.0`, governed, auto-started on 11-28 20:41. Audit log: `stop reason=signal` at 11:54:47. The next client call auto-started pid 9025 (`governed: True`, `tracer_pid: 0`) at 11:54:59.
- End-to-end probe through `f8_hybrid2_launch.py`:
  - `tools/list` returns the new descriptions with roots.
  - `git_ro log -1 --format=%h %s` returns `edc3319 …` natively (`ok`, 31.9 ms).
  - `git_ro show -1` returns `Policy refused: git-option-denied`.
  - An earlier probe attempt redirected the relay's stdout to a regular file, which epoll cannot register (`EPERM`), so the relay crashed. That was a harness mistake, not a product fault. The rerun used a pipe.
- Client relays that were connected to pid 24097 lost their daemon session. They come back on client restart, which is also needed to load the new tool descriptions.
- Red lines: Stable X1 inode 2057003 is unchanged since the 11-28 20:40 Termux restart, which happened before this work. Fast9+09c `deployed.sha256` 3/3.

## Round 2: governance audit and official-docs review (sonnet subagents, read-only)

Audit result (verified by the parent before acting):
- 12 of 20 `trusted-git-roots.json` entries are linked worktrees. `git_ro` refuses them by design (`gitfile-absolute`).
- `~/.claude.json` has no user-scope hybrid2. This is by design: Claude Desktop runs 2 relays, and one is shared with every Code session, so the 4 leases are not used up.
- `~/.codex/config.toml` held a hook trust entry for an empty `hooks.json`.
- Three files were mode 644.
- Concurrency limits, the memory gate, the model roster and the hybrid2 rule text are consistent across all clients.

Applied:
- Commit `838135b` (`f8_hybrid2_tools.py` only):
  - The `initialize` result carries MCP `instructions` (prefer the native tools under the roots, fall back on refusal, no .gitignore, worktrees refused) and `serverInfo.title`.
  - Every tool has a `title` and the annotations `readOnlyHint` true, `destructiveHint` false, `idempotentHint` true, `openWorldHint` false.
  - The `git_ro` description says linked worktrees are refused.
  - Tests: 65/65 in PRoot and 65/65 Termux native. The extended check errors without the change.
  - Deployed with backup `tools/hybrid2.pre-s76c-20261129-120603`. `DEPLOYED.sha256` was regenerated.
  - No daemon restart was needed, because the relay answers `initialize` and `tools/list` itself. Daemon 9025 had already idle-exited at 12:00:23, with no clients connected since the 11:54 swap.
  - A launcher probe showed the new `instructions`, titles and annotations, and `repo_tree_scan` returned 50 files.
- `~/.codex/config.toml`: removed the stale `[hooks.state...]` block (backup `.pre-hookstate-20261129`). TOML was re-parsed: no `hooks` key, and `node_repl`, `serena` and `hybrid2` are kept.
- `chmod 600`: `~/.hermes/SOUL.md`, `~/.codex/AGENTS.md.bak-rtk-20261119`, `~/.codex/state_5.sqlite.before-gpu-root-20260908-175800.bak`.

Not applied, with reasons:
- Merging the two `GEMINI.md` files: Antigravity is out of quota, so a change cannot be verified.
- Trimming duplicated rule text: the Claude Code blind test showed the inline rule is what changes behaviour.
- Moving backups: HANDOFF and memories cite these rollback paths.
- Pointing Hermes serena at `f8-serena-mcp`: Hermes starts MCP servers with cwd `/`, so the wrapper would fall back to the same `--project-from-cwd`.
- Claude Desktop profile preferences: this is an account setting for the user. The new server `instructions` cover the same ground.
- Tools and skills: nothing clearly better than hybrid2, rg and Serena was found, so nothing was installed. `ast-grep` was rated MAYBE, but Serena covers symbol search.

## Retest (after Claude Desktop restart at 12:48:33)

| Client | Question | Answer | Tool | Native audit | Verdict |
|---|---|---|---|---|---|
| Claude Code (new session) | last 5 commits and authors of `termux-proot-upstream` | `edc3319` root plus 4 by Sylirre (correct) | `git_ro` `log -5 --format=…` (uses the new `-<n>` shorthand), with no duplicate shell query | 12:52:54 `git_ro ok` 39.4 ms | PASS |
| Hermes Desktop | latest commit | `edc3319` (correct) via terminal `git` | chose `git_ro` by itself (`tool_search` for hybrid2) | none: Hermes reported `lost its stdio subprocess` | FAIL (stale relay). The Hermes gateway was not restarted. It still held the tool list and relay from before the 11:54 daemon swap (`tool_describe` showed the oldest description). By design it did not replay the call, and it respawned relay pid 19586 at 12:51:26. |
| Hermes Desktop (new conversation, 2nd try) | latest commit | `edc3319` (correct) | `git_ro` `log -1 …` after one malformed call that Hermes rejected client-side (missing args, not invoked) | 12:55:24 `git_ro ok` 74 ms, 194 B | PASS |
| Claude Desktop chat (new conversation) | file count in `src/extension` | 50 (correct) | shell-style listing ("includes hidden files, no symlinks"); also wrongly said the directory is not in a git repo | `mcp-server-hybrid2.log` has no `tools/call` after 12:48:33 | FAIL (not selected), 2nd time; server `instructions` and annotations did not change it |

The Claude Code session prompt contains the new MCP server `instructions` (4 matches in its transcript).

Pending after this: Their relays lost the daemon at 11:54 and need a restart to load the new descriptions. Antigravity is deferred (quota exhausted).

## Correction: the "Claude Desktop chat" rows were Claude Code on Haiku

The two tests the user ran as "Claude Desktop chat" (sessions `d93fbf30` at 11:41 and `0a83c2d5` at 12:49) are Claude Code sessions in the Code tab. Both transcripts are in the project's session directory, both ran on `claude-haiku-5-5`, and both used only `Bash`. They had both `CLAUDE.md` and the server `instructions` loaded (2 matches in `0a83c2d5`), and Haiku still chose Bash. Every session that passed ran on `claude-opus-5-5`. The real Claude Desktop chat (non-Code) has not been tested.

On the user's request, the Haiku session saved a project feedback memory `hybrid2-readonly-first.md`. It says to load the three tools with ToolSearch first and gives the fallback conditions. It is indexed in `MEMORY.md`.

| Client | Question | Answer | Tool | Native audit | Verdict |
|---|---|---|---|---|---|
| Claude Code on Haiku 5.5 (new session, with the feedback memory) | file count in `src/tracee` | 13 (correct, matches `find`) | `ToolSearch` then `repo_tree_scan`, nothing else | 13:04:33 `repo_tree_scan ok` 3.9 ms | PASS |
| Claude Desktop chat (local agent mode: Claude Code in a scratch workspace under `~/.config/Claude/scratch-workspaces/…`, session `18c21a74`, Haiku 5.5) | file count in `src/extension` | 50 (correct) | `Bash` only, although hybrid2 tools were listed, the server `instructions` were present (2 matches) and the global `CLAUDE.md` rule was loaded (2 matches). The project feedback memory does not reach this workspace. | no `tools/call` | FAIL (not selected) |

Haiku 5.5 is the deciding factor. Opus 5.5 follows the global rule. In the GPU加速 project, Haiku followed it once, with the project feedback memory loaded (n=1). In the Desktop chat scratch workspace, which has no project memory, Haiku used Bash.

## Global hook for Haiku (2026-11-29 13:1x)

Added a user-level `UserPromptSubmit` hook in `~/.claude/settings.json` (backup `.pre-hybrid2-hook-20261129`; the existing RTK `PreToolUse` hook is kept), running `~/.claude/hooks/hybrid2-prompt-hint.py`.
- When the prompt contains `/root/projects`, the script adds `additionalContext`: load the three hybrid2 tools with ToolSearch, prefer them over Bash find/grep/git, and the fallback conditions.
- It never blocks.
- Pipe-tested on three inputs: a matching prompt gives the context, an unrelated prompt gives no output, and malformed input exits 0.
- `jq -e` validated the settings file.

Subagent rules in global stores: the folder-less Desktop chat transcript `18c21a74` contains the global `CLAUDE.md` 子代理派工 section, with the 4/2/1 limits, the 1500 MB gate, and the `dispatch-roster` and `hermes-luna-subagent-sop` pointers.

The same limits appear in `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md:9`, `~/.hermes/SOUL.md` and the Serena `dispatch-roster` and `hermes-luna-subagent-sop`. The only outlier is `~/.gemini/config/GEMINI.md:68`, which says `Model="flash"` and has no limits; it is left alone until Antigravity can be verified.

| Client | Question | Answer | Tool | Native audit | Verdict |
|---|---|---|---|---|---|
| Claude Code on Haiku 5.5, cwd `/root/projects` (no project memory), hook active | file count in `src/syscall` | 27 (correct, matches `find`) | `ToolSearch` then `repo_tree_scan` | 13:13:05 `repo_tree_scan ok` 11.8 ms; hook context present in transcript (2 matches) | PASS |
| Claude Desktop chat, no folder (scratch workspace session `b1505c43`, Haiku 5.5), hook active | file count in `src/tracee` | 13 (correct) | `ToolSearch` then `repo_tree_scan` | 13:14:40 `repo_tree_scan ok` 6.1 ms; hook context present (2 matches) | PASS |

## Governance pass (2026-11-29, after the completion-gate rule)

- **Shared rule blocks, one source**:
  - The completion-gate rule now lives once in `/root/.serena/memories/global/shared-rules/completion-gate.md`.
  - It is copied between `<!-- f8-shared:completion-gate:begin/end -->` markers into five client rule files: `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.gemini/config/GEMINI.md` and `~/.hermes/SOUL.md`.
  - The Hermes paragraph was replaced by the same block.
- **`/root/.local/bin/f8-rules`** has three subcommands:
  - `check` exits 1 on drift. It checks:
    - marker blocks against the canonical file
    - the dispatch limits 4/2/1 and 1500 MB in every client file and in `dispatch-roster`
    - the hybrid2 rule facts, and the Claude Code ToolSearch note
    - that hybrid2 MCP wiring points to the launcher in all clients and is absent from `~/.claude.json` user scope
    - that the Hermes hybrid2 server is enabled
    - the Claude hint hook
    - `DEPLOYED.sha256`
    - that every trusted root is a standalone repo
  - `sync` rewrites the marker blocks from the canonical file.
  - `selftest` runs on temp copies only. Its red cases are a one-word edit inside a block, 1500→1200 MB, and a changed Codex launcher path; each turns exactly its own check red. It also confirms that `sync` repairs a broken block.
  - Result: selftest OK; live `check` 26/26 PASS.
- **`~/.gemini/config/GEMINI.md`** (backup `.pre-rules-sync-20261129`) gained the dispatch paragraph and the shared block it lacked. `Model="flash"` was left alone; it is an Antigravity `invoke_subagent` value that cannot be verified while out of quota.
- **Trust list**: `trusted-git-roots.json` went from 20 to 8 entries (backup `.pre-prune-20261129`). The 12 removed entries were linked worktrees that `git_ro` always refused.
  - Checked with the deployed policy module and the new list: `termux-proot-upstream` and `upstream` are allowed, and `f8-ahb` is still refused, now as `git-checkout-not-trusted` instead of `gitfile-absolute`. Both reasons are on the fallback list.
  - Running daemons keep the old list until their next restart, which is harmless because the removed entries were refused anyway. No forced restart was done, so no client was disconnected.
- **Cleanup**: removed the isolated native test copy `~/.f8h2-native-test-20261129`.

## Codex standalone CLI retest (2026-11-29 21:04)

| Client | Question | Answer | Tool | Native audit | Verdict |
|---|---|---|---|---|---|
| Codex CLI `exec` (0.171.0-alpha.13.2; shares `~/.codex` with the ChatGPT desktop Codex mode) | file count in `src/cli` | 6 (correct, matches `find`) | `repo_tree_scan` | 21:04:43 `repo_tree_scan ok` 18.5 ms | PASS |

- The 11-28 failure (connections only, no tool event) did not reproduce: NON-REPRODUCED / ROOT CAUSE NOT PROVEN.
- The first attempt hung on `Reading additional input from stdin` until `timeout` (rc 124). That was a harness mistake; the rerun used `< /dev/null`.
- Model-list refresh logged 401 expired-token errors, but the turn still completed.
- A transient `codex -c mcp_servers.hybrid2.enabled=false app-server` process was seen once, and its parent had exited.
  - The flag is not in the Hermes sources or config, and not in the Codex config.
  - A 30 s watch showed no recurrence, and ChatGPT desktop was not running.
  - Origin unknown.
- Shared-block begin markers now name the canonical file and `f8-rules sync`, so an agent editing a rule file sees where to change the text. Selftest OK; check 26/26 PASS.

