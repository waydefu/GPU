# EGL-KOPPER-02 — 結果（2026-12-21）：`EGL_KOPPER_02_INVALID`

依 [`EGL-KOPPER-02-FREEZE.md`](EGL-KOPPER-02-FREEZE.md)（`2f00e7c`，早於 run-01）。只跑一次，判決不改、不重跑；後續改在新的 EGL-KOPPER-03 做。

## 判決
- **V0 不成立 → `EGL_KOPPER_02_INVALID`**：`c0-sw` 程式有啟動，Chromium 回報 `glRenderer "Disabled"`、`gpu_compositing "disabled_software"`，但腳本沒找到視窗（`WINDOW c0-sw wid=none stats=null`），所以「有畫面」無從判定。PATH／R／FIX 都不判。
- 執行器結果是 `OPSTREAM_ABORTED_MEM_GUARD`（exit 5），不是 `CMD_CAPTURED`，這一條也讓 V0 不成立。

## 發生了什麼（`run-01/cmd.out`、`mem-guard.log`、檔案時間）
| 時間 | 事件 |
|---|---|
| 14:38:07–14:38:37 | `c0-sw`：CDP 有回應，`GPU_PROC pid=none`，`wid=none` |
| 14:38:43–14:39:13 | `c2-vk`：`glRenderer "ANGLE (Qualcomm, Vulkan 1.4.335 (Adreno (TM) 840 …)), turnip Mesa driver-26.0.6)"`、`gpu_compositing "enabled"`，但 `GPU_PROC pid=none`、`wid=none` |
| 14:39:19 | `v1-egl` 啟動 |
| 14:39:28 | mem-guard 觸發：`swap_growth_mb=1568>1536`（swap 5448→7016 MB），以確切 pid SIGTERM X3（12115）並 force-stop 實驗 app（`MEM-GUARD-TRIPPED.txt`） |
| 之後 | `v1-egl`、`v1k-egl-kopper` 沒有 X 可連：`INFO … "TypeError: fetch failed"` |

## 工具錯誤（照實記錄）
1. **找錯程序**：`/usr/local/bin/f8-shard`（現役的 auto-shard）會把 Electron 程式放進另一個 PRoot tracer 執行，程式本身在新的 session／程序群組。腳本把 `setsid` 的 `$!`（外層包裝）當成程式的 pgid，所以 `xdotool search --pid`、`gpu_pid` 都找不到東西。事後在虛擬顯示器 Xvfb `:93` 上重現（不碰手機、不碰 `:1`）：程式本身的 pid 才是視窗的 `_NET_WM_PID`，用它 `xdotool search --onlyvisible --pid` 就找得到。
2. **收尾不完整的風險**：同一次重現看到程式另開一個不同程序群組的背景程序，「結束整個程序群組」會漏掉它。run-01 結束後查過沒有殘留（`f8-shard` 會把 SIGTERM 轉給程式）。
3. **stderr 是空的**：auto-shard 之下程式的 stderr 沒有回到腳本的重新導向，四個 `*.stderr` 都是 0 行。
4. **記憶體守衛**：四組放在同一次 X3 裡，swap 成長累積到門檻。
5. **碰到使用者資料**：Antigravity 的背景程序會讀 `~/.gemini/antigravity`；只換 `--user-data-dir` 隔離不了它。
6. 除錯時我的清理指令用指令文字比對 `antigravity-app`，連自己的除錯 shell 一起 SIGKILL（都是本次除錯開的程序）。之後先改用 `/proc/<pid>/exe` 比對，但它看不到 `f8-shard` 另一個 tracer 裡的程序，最後改用 argv[0] 比對（EGL-KOPPER-03 凍結檔第 2 點）。

## 安全與清理
- Stable `:1`：`stable-before.json` 與 `stable-after.json` 相同。
- X3（pid 12115）由 mem-guard 以確切 pid SIGTERM（construction）；實驗 app 事後沒有程序；沒有殘留的 Antigravity 程序。當時這項檢查用 `/proc/<pid>/exe`，這個方法看不到 `f8-shard` 另一個 tracer 裡的程序，本身不足以證明沒有殘留；之後改用 argv[0] 掃描，沒有 Antigravity 程序，EGL-KOPPER-03 四組開始前的 `PRE_EXISTING_APP_PIDS` 也都是空的。
- 暫用 profile 在 `/root/build/electron-probe/k2/`。

## 發布範圍
不含 `raw-logcat.txt`；`run-01/sha256sums.txt` 是手機本機完整清單。
