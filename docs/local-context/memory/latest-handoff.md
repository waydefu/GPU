---
name: latest-handoff
description: 交接入口現在是專案根目錄的 HANDOFF.md（≤150 行）；舊的 HANDOFF-NEXT-SESSION-*.md 已歸檔到 docs/archive/handoffs/
metadata:
  node_type: memory
  type: project
  originSessionId: 16e8504c-f343-4121-99a9-3f4f310ad43d
  modified: 2026-11-26T19:21:23.934Z
---

2026-11-27 起，交接入口是 `/root/projects/GPU加速/HANDOFF.md`，與 GitHub `waydefu/GPU` `main` 的 HANDOFF.md 逐位元組一致（PR #44 合併 `1604699`）；改一邊就要經 PR 同步另一邊。桌面 11-27 03:14 已被使用者重啟，termux-bg-run 根因修正已驗收（`evidence/session/proot/STABLE-RESTART-E2E-20261127.md`，PR #45）；HANDOFF 剩一個選做待辦：`restart-stable-desktop.py --apply` 還沒實戰過（工具在 `~/build/proot-fast/tools/restart-stable-desktop.*`，dry-run 已 PASS）。AGENTS／WORKTREE-MAP／README／TEST-MATRIX 在 GitHub 用相對路徑、手機用絕對路徑，刻意不同，只同步狀態文字。`SHARD-DAEMON-FIX3-20260927.md` 含私有 ADB 端點、`docs/archive/handoffs/` 是凍結路徑，兩者只在本機。入口檔 `/root/projects/GPU加速/HANDOFF.md`（總表＋現役 fast9+09c 事實＋紅線＋文件索引）。09-19～09-27 的舊交接檔（含 `HANDOFF-NEXT-SESSION-20260927.md`）已無損歸檔到 `docs/archive/handoffs/`，只在碰歷史 Gate A／GL／PRoot 產物時才讀。

2026-11-27 狀態：fast9+09c 現役並凍結為效能基準（[[tracer-shard-v7]] 的 out8 路徑不變）；Gate A 與主線 #3 都是 PAUSED（GPU 剩餘槓桿盤點見 `docs/GPU-PIPELINE-LEVER-INVENTORY-20261127.md`（`evidence/session/gl/` 是已結案路徑，治理 CI 拒絕新增檔案；後續說明一律放 `docs/`），上限約 0.05–0.11 核）；Stage 6 進行中：11-27 已做 ADB 唯讀基線，6.2 電源模式對照門檻已凍結並合併（PR #46）；下一步是寫量測與判定工具（凍結文件 §7 要求先用含紅色案例的合成資料驗證），細節在 HANDOFF.md「待辦：Stage 6.2 接手清單」。

**Why:** 交接檔很多，新 session 容易讀到舊的。
**How to apply:** 開新對話先讀 HANDOFF.md；量測數字（RAM／磁碟）現場重量，別引用舊值。見 [[termux-am-env-trap]]。
