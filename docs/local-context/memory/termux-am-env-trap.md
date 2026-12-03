---
name: termux-am-env-trap
description: Termux am／termux-bg-run 靜默 exit 0 不送 intent＝呼叫端環境缺 ANDROID_ART_ROOT／BOOTCLASSPATH 等 7 個變數；11-27 restart-desktop.py 造成
metadata:
  node_type: memory
  type: project
  originSessionId: 16e8504c-f343-4121-99a9-3f4f310ad43d
  modified: 2026-11-26T18:57:51.964Z
---

2026-11-27 證實：Termux `am` 是 `app_process` 包裝，缺 `ANDROID_ART_ROOT`、`ANDROID_I18N_ROOT`、`ANDROID_TZDATA_ROOT`、`ANDROID_ROOT`、`ANDROID_DATA`、`BOOTCLASSPATH`、`DEX2OATBOOTCLASSPATH` 時，app_process 啟動約 5 ms 就退出、無 log、exit 0，intent 不會送出（連 `am bogus-subcommand` 都不報錯）。11-27 00:48 的 `restart-desktop.py:178-184` 用 `env=dict(...)` 只給 5 個變數重啟 Stable 桌面，桌面內所有 `termux-bg-run` 因此失效；TermuxService 本身正常。補齊變數（可從 `/proc/<舊 tracer 或 com.termux pid>/environ` 取）後 `TERMUX_BG_RUN_DONE rc=0`。報告：`evidence/session/proot/TERMUX-BG-RUN-REPORT-INVESTIGATION-20261127.md`。

11-27 已修：`termux-bg-run` 缺變數時立即 exit 4 並列出缺哪些（備份 `.bak-20261127`）。目前桌面仍缺變數；在它修好之前，原生呼叫要向 `shard2/shard-daemon.sh` 的 `/proc/<pid>/environ` 借 7 個變數（指令在 HANDOFF 維護節第 1 步）。重啟桌面用 `restart-stable-desktop.py`（PR #44），不要再用寫死 pid 的 `restart-desktop.py`。

**Why:** am 的 exit 0 不代表送達；這種失敗看起來像 TermuxService 壞掉，很容易誤判。
**How to apply:** termux-bg-run 逾時先查 `/proc/self/environ` 有沒有 `BOOTCLASSPATH`；寫任何啟動桌面／agent 的腳本時繼承原環境再加變數，不要從空 dict 建。
