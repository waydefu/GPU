# AGENTS.md — GPU加速 / 非 Root Android PRoot 工作站研究

Project root `/root/projects/GPU加速` is a plain folder holding source trees (see `WORKTREE-MAP.md`), research docs, and frozen evidence. It is itself NOT a Git repo — work per-repo/worktree.

## 最高準則

[`VISION.md`](VISION.md)（使用者 2026-12-05 訂定）是本專案的最高準則：所有設計、取捨與優先順序以它為前提，只由使用者修改。下面的 Redlines 是願景裡「遵守限制」的具體內容，不因任何最佳化放寬。

## 工作方式（使用者 2026-12-19 決定；取代 2026-12-15 的「只修不加」）

- **效果優先**：代理系統（本倉庫的 `core-src/`、`scripts/` 與 `waydefu/agent-skills`）可以加新做法。每個新做法先寫明三件事：要改善哪個數字、怎麼量、什麼情況撤回；到了寫明的條件還沒改善就刪。現行項目與各自的驗收、退場條件在 [`docs/WORKSTATION-PLAN-20261219.md`](docs/WORKSTATION-PLAN-20261219.md)。
- **已部署的照樣要驗收**：已部署但還沒驗收的項目仍要驗（清單在 [`docs/CONVERGENCE-20261215.md`](docs/CONVERGENCE-20261215.md)），但不再排在新工作之前。
- **系統自耗有上限**：唯一的算法是 `python3 scripts/f8_cost_share.py`。長期上限 15%（`VISION.md` 原則 10）；建設期內超過不算違規，2027-01-31 之後超過就先刪減、不新增。

## Entry order by task scope

1. Read [`HANDOFF.md`](HANDOFF.md) first for project changes, track status, acceptance, or any runtime/device work. It is the current status authority across tracks; this file's redlines apply even on narrow tasks.
2. Read [`WORKTREE-MAP.md`](WORKTREE-MAP.md) when selecting, comparing, or modifying a source tree. For a fully specified, bounded read-only lookup or an unrelated task launched from this cwd, use the named evidence directly; do not reload project history, a worktree map, or runtime instructions unless a decision depends on them. This is not an exception to any repo's own governance.
3. Before any GPU, display, Termux:X11 or Gate A work, read [`.claude/rules/gpu-gates.md`](.claude/rules/gpu-gates.md) (Claude Code loads it by path; other clients and sessions working in the source trees read it by hand). Read [`TEST-MATRIX.md`](TEST-MATRIX.md) and historical ledgers in `docs/archive/handoffs/` only when touching historical Gate A / GL / PRoot artifacts.
4. F8 workstation redlines: `/root/.serena/memories/global/f8-workstation.md`.
   Cloud / remote sessions cannot read that path: use the snapshot copy in [`docs/local-context/`](docs/local-context/README.md) (machine redlines, subagent rules, memory, pitfalls). The local file wins on conflict.

## Current Track Boundary (2026-12-15)

- **PRoot Performance & Auto-Shard (LIVE `fast9+09c`)**: the live `out8/bin/proot-fast8` is fast9+09c; source of record is GitHub `waydefu/GPU` `core-src/f8-proot-fast/` (`d5ddc73`), and the local `src/f8-proot-fast` (`main` `ab18e49`) is the 09b history. Together they hold `proot-fast8` patches, `f8-shard` v2, `shard-daemon.sh` fix 4, and offline tests. Do not mutate live `$PREFIX/home/build/proot-fast/out8/`, `shard2/`, `$PREFIX/bin/f8desk*`, `/usr/local/bin/f8-shard`, `/root/.local/bin/f8-offload`, `/root/.local/bin/git` (`f8-git`), or the deployed Hybrid 2.0 pilot without explicit authorization. The `core-src/f8-proot-fast/fastpath/` prototype is not deployed; deployment is the user's decision.
- **Gate A 2D GPU Acceleration (CLOSED 2026-12-15; research assets kept)**: R6 (`0f1e546`), R7 (13/13), R8–R10 technical qualification stay as research assets; `XFCE-NOTEL-01` proved daily 2D GPU yields no net gain over CPU once `GATEA_TELEMETRY` is disabled. Do not reopen closed gates (P0/P1/P2-A/P2-B.1/P2-B.2), do not overwrite or retry any frozen cells under `evidence/session/gate-a-a1/`, and do not enable Production Gate A.
- **Track #3 GL/VK Present (CLOSED 2026-12-15)**: `GL-PRESENT-03` + `X3-DIRECT-FEAS` completed; X3 Vulkan copy yields too little net gain for its complexity. "EGL black-screen / no-present" remains conditional TODO.
- **Reopening GPU work** is the user's decision and needs new evidence, any one of: the platform changed (EGL/GLES accepts dma-buf, or the phone allows a non-protected virtual machine); a real daily workload is measured to be limited by software drawing; an upstream change (Mesa, Termux:X11) removes a premise of a recorded conclusion. Until the user reopens it, the redline "closed gates stay closed" applies unchanged. A reopened track opens new gates with new records: it never reopens a closed gate and never reruns a frozen cell.
- **Historical Gate A ledger**: Archived verbatim at `docs/archive/handoffs/HANDOFF-LEDGER-20260919.md` (plus `STATUS-HANDOFF-20260921.md`, `HANDOFF-NEXT-SESSION-20260923..27.md`). `docs/archive/handoffs/` is phone-local and absent from the GitHub clone: if you cannot read the ledger, treat every consumed cell as do-not-retry. All historical `do not retry` / `frozen` constraints on consumed device cells remain permanently in force.

## Redlines

- Stable display `:1` (daily driver, `com.termux.x11`): nothing that cannot be recovered (user's decision, 2026-12-21, relaxing the 2026-12-08 "no GPU or display experiments"; the old line came from an experiment that made the whole desktop vanish and the desktop widget could not reopen it). User's words: 「只要小工具能重新打開的，能重新叫到 agent 來修或是可逆的，我基本上都沒有問題」.
  - Allowed: running on `:1` a GPU client or tool that was already proven on `:3` (for example the WebGPU browser), when the desktop widget can reopen the desktop, an agent can fix it, or the change is reversible; write the recovery path down first. Routine repairs of the daily desktop on `:1` (keyboard, input method, XFCE settings, restarting an application) stay allowed (2026-12-08).
  - Ask the user first: replacing or reinstalling `com.termux.x11`, changing how the `:1` X server starts, or anything else that could stop the widget from reopening the desktop, unless a rollback that gets the widget working again was tested on `:3`. New APK, DDX or renderer experiments start on `com.waydefu.x11gpu` / `:3`.
  - The redline hook still denies these by default (`stable`, `display`, `gpu-client`); since 2026-12-21 the user can lift them with their own `f8-allow <sha>` or `f8-allow --rule <id> --for <duration>` (user's request: 「做成像另外一個一樣可以限時放行」; effective once the new hook is installed). Agents never grant passes.
- Closed gates stay closed: P0 / P1 / P2-A / P2-B.1 / P2-B.2 (R3 PASS) / R6 / R7 (13/13) / R8–R10 (closed 2026-12-15). Do not reopen closed gates or retry frozen device cells/CIs listed in [`docs/archive/handoffs/HANDOFF-LEDGER-20260919.md`](docs/archive/handoffs/HANDOFF-LEDGER-20260919.md) and [`TEST-MATRIX.md`](TEST-MATRIX.md); Production Gate A stays BLOCKED.
- Predicate stays narrow: mask / two-pass / transform / bilinear / repeat / componentAlpha remain software.
- No `termux/termux-x11` origin PR. Docs-only `waydefu/GPU` PRs are records, not qualification. No `±1 UNORM counts as PASS`. Before any authorized kill/install, verify the experimental target and applicable lane in `HANDOFF.md`, `f8-workstation`, and the relevant qualification ledger; stop if the exact safe target or procedure is not documented. Stable is never a fallback.
- An ART JIT crash of Termux:X11 (faulting PC in `[anon_shmem:dalvik-jit-code-cache]`, `0x4800xxxx`; `SIGSEGV` / `SEGV_MAPERR`; inside `libXlorie.so` only `p2a3CrashHandler` is visible) is a system-level race: never change the C/C++ core (socket pump, waiter, DDX) for it and never silent-retry. Before acting on one, read the full signature and the handling in `.claude/rules/gpu-gates.md` and `mem:global/art-jit-crash-triage`.
- Subagents are bound by every redline here: on Stable only what the brief assigns and can be recovered (never replacing/reinstalling `com.termux.x11` or changing how `:1` starts), no wider scope, no changes of their own to high-risk renderer / ownership / fence semantics. Dispatch rules are the global ones; the Luna/Sol split for GPU research is in `.claude/rules/gpu-gates.md`.

## Done means

For gate qualification: add a dated gate record under an open `evidence/session/<area>/` (published evidence is append-only and closed directories reject new files), run the stress the authorization names against thresholds frozen beforehand, check current track boundaries in `HANDOFF.md`, and verify Stable untouched. For other work, meet its stated scope and acceptance criteria; a read-only result or docs-only change is not gate qualification and does not authorize stress or device work.
