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

## Retest

Pending: Claude Desktop chat and Hermes Desktop after restart. Antigravity is deferred (quota exhausted).
