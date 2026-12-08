# AGENTS.md — GPU加速 / 非 Root Android PRoot 工作站研究

Project root `/root/projects/GPU加速` is a plain folder holding source trees (see `WORKTREE-MAP.md`), research docs, and frozen evidence. It is itself NOT a Git repo — work per-repo/worktree.

## 最高準則

[`VISION.md`](VISION.md)（使用者 2026-12-05 訂定）是本專案的最高準則：所有設計、取捨與優先順序以它為前提，只由使用者修改。下面的 Redlines 是願景裡「遵守限制」的具體內容，不因任何最佳化放寬。

## Entry order by task scope

1. Read [`HANDOFF.md`](HANDOFF.md) first for project changes, track status, acceptance, or any runtime/device work. It is the current status authority across tracks; this file's redlines apply even on narrow tasks.
2. Read [`WORKTREE-MAP.md`](WORKTREE-MAP.md) when selecting, comparing, or modifying a source tree. For a fully specified, bounded read-only lookup or an unrelated task launched from this cwd, use the named evidence directly; do not reload project history, a worktree map, or runtime instructions unless a decision depends on them. This is not an exception to any repo's own governance.
3. Read [`TEST-MATRIX.md`](TEST-MATRIX.md) and historical ledgers in `docs/archive/handoffs/` only when touching historical Gate A / GL / PRoot artifacts.
4. F8 workstation redlines: `/root/.serena/memories/global/f8-workstation.md`.
   Cloud / remote sessions cannot read that path: use the snapshot copy in [`docs/local-context/`](docs/local-context/README.md) (machine redlines, subagent rules, memory, pitfalls). The local file wins on conflict.

## Current Track Boundary (2026-12-01)

- **PRoot Performance & Auto-Shard (LIVE `fast9+09c`)**: the live `out8/bin/proot-fast8` is fast9+09c; source of record is GitHub `waydefu/GPU` `core-src/f8-proot-fast/` (`d5ddc73`), and the local `src/f8-proot-fast` (`main` `ab18e49`) is the 09b history. Together they hold `proot-fast8` patches, `f8-shard` v2, `shard-daemon.sh` fix 4, and offline tests. Do not mutate live `$PREFIX/home/build/proot-fast/out8/`, `shard2/`, `$PREFIX/bin/f8desk*`, `/usr/local/bin/f8-shard`, `/root/.local/bin/f8-offload`, `/root/.local/bin/git` (`f8-git`), or the deployed Hybrid 2.0 pilot without explicit authorization. The `core-src/f8-proot-fast/fastpath/` prototype is not deployed; deployment is the user's decision.
- **Gate A 2D GPU Acceleration (RESEARCH COMPLETE / PAUSED)**: R6 (`0f1e546`), R7 (13/13), R8–R10 technical qualification completed as research assets; `XFCE-NOTEL-01` proved daily 2D GPU yields no net gain over CPU once `GATEA_TELEMETRY` is disabled. Do not reopen closed gates (P0/P1/P2-A/P2-B.1/P2-B.2), do not overwrite or retry any frozen cells under `evidence/session/gate-a-a1/`, and do not enable Production Gate A.
- **Track #3 GL/VK Present (FEASIBILITY COMPLETE / PAUSED)**: `GL-PRESENT-03` + `X3-DIRECT-FEAS` completed; X3 Vulkan copy yields too little net gain for its complexity. "EGL black-screen / no-present" remains conditional TODO.
- **Historical Gate A ledger**: Archived verbatim at `docs/archive/handoffs/HANDOFF-LEDGER-20260919.md` (plus `STATUS-HANDOFF-20260921.md`, `HANDOFF-NEXT-SESSION-20260923..27.md`). `docs/archive/handoffs/` is phone-local and absent from the GitHub clone: if you cannot read the ledger, treat every consumed cell as do-not-retry. All historical `do not retry` / `frozen` constraints on consumed device cells remain permanently in force.

## ART JIT 偶發當機（0x4800xxxx / dalvik-jit 類）

- 特徵：faulting PC 落在 `[anon_shmem:dalvik-jit-code-cache]`（`0x4800xxxx`）、`SIGSEGV`／`SEGV_MAPERR`／`si_addr=0x0`、`Uraw 60` 含 `undleMonitorStub`、`libXlorie.so` 內只看得到 `p2a3CrashHandler`。完整簽名見 `mem:global/art-jit-crash-triage`（`/root/.serena/memories/global/art-jit-crash-triage.md`）。
- 定性：Termux:X11 以 `app_process64` 起 ART 時的 Android 16／HyperOS JIT 系統級競態，**不是** `libXlorie.so` 或 Gate A DDX／renderer／socket pump 的問題；**嚴禁**為它改 C/C++ 核心（socket pump、waiter、DDX）。
- 處置：低階代理只回最小特徵包（maps 對齊、PC/Uraw、Build ID、logcat），不判定「軟體 bug」。高階代理標 `OBSERVED`，經授權才做一次有界重跑；重跑 PASS 判 `NON-REPRODUCED / ROOT CAUSE NOT PROVEN`。任何未授權的啟動當機先停後續 R3/R4，不得 silent-retry。

## Redlines

- Stable display `:1` (daily driver, `com.termux.x11`) takes NO GPU or display experiments: never replace, reinstall, stop or restart `com.termux.x11` or the `:1` X server, never change how it starts, never point experimental APKs, DDX or renderer builds, or GPU test clients at it. Those run only in `com.waydefu.x11gpu` / `:3`. Routine repairs of the daily desktop on `:1` (keyboard, input method, XFCE settings, restarting an application) are allowed (user's decision, 2026-12-08).
- Closed gates stay closed: P0 / P1 / P2-A / P2-B.1 / P2-B.2 (R3 PASS) / R6 / R7 (13/13) / R8–R10 (`RESEARCH COMPLETE / PAUSED`). Do not reopen closed gates or retry frozen device cells/CIs listed in [`docs/archive/handoffs/HANDOFF-LEDGER-20260919.md`](docs/archive/handoffs/HANDOFF-LEDGER-20260919.md) and [`TEST-MATRIX.md`](TEST-MATRIX.md); Production Gate A stays BLOCKED.
- Predicate stays narrow: mask / two-pass / transform / bilinear / repeat / componentAlpha remain software.
- No `termux/termux-x11` origin PR. Docs-only `waydefu/GPU` PRs are records, not qualification. No `±1 UNORM counts as PASS`. Before any authorized kill/install, verify the experimental target and applicable lane in `HANDOFF.md`, `f8-workstation`, and the relevant qualification ledger; stop if the exact safe target or procedure is not documented. Stable is never a fallback.

## Done means

For gate qualification: add a dated gate record under an open `evidence/session/<area>/` (published evidence is append-only and closed directories reject new files), run the stress the authorization names against thresholds frozen beforehand, check current track boundaries in `HANDOFF.md`, and verify Stable untouched. For other work, meet its stated scope and acceptance criteria; a read-only result or docs-only change is not gate qualification and does not authorize stress or device work.

## 子代理分工（本專案）

- 通用規則（管道、模型、並行上限、記憶體門檻、Hermes 指令格式與 `--source tool`、writer 隔離、session 與回報格式）以全域規則與 `mem:global/dispatch-roster`、`mem:global/hermes-luna-subagent-sop` 為準，本檔不重述。
- 分工：Luna（`gpt-6-luna-900k --reasoning max`）做 Serena 符號導航、call/reference tracing、局部 source、git 溯源、build/log/benchmark 整理、文件比對、低風險 static audit；Sol 只保留 Gate A／Gate D 架構裁決、AHB／EGLImage byte contract、ownership／fence semantics、跨 thread lifecycle、高風險 root cause 與最終決策，並親自複核影響 invariant 的 decisive source。
- Serena project 用既有名稱 `gpu-f8-ahb`；source 研究先用 `find_symbol`／`find_referencing_symbols`／`get_symbols_overview`，不先全文讀大型 source 或全 repo grep。
- 子代理同受本檔全部 redlines：不碰 Stable、不擴 scope、不自行修改高風險 renderer／ownership／fence semantics。
