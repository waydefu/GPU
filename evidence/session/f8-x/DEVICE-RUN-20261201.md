# F8-X 手機實驗總表（2026-12-01，依 `13-DEVICE-RUNBOOK.md`）

執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。任務包取自 `main` `3ce4fa4`；手冊在 PR #75（`449317b`，執行時尚未合併）。**這些是實驗判決，不是部署授權，也不是資格認定**；現役完全沒動（每包前後的 Stable `:1` PID、X1 inode 與現役五檔加 `f8-git` 的 sha256 都一致）。

| 步 | 包 | 判決 | 目錄 |
|---|---|---|---|
| 1 | DP-00 能力探針 | VALID；ADB `getprop` NOT_RUN（無線偵錯關閉） | `dp-00-20261201/` |
| 2 | DP-CA1A 派送分解 | `CHOREO_DOMINANT`（A2；A1 INVALID） | `dp-ca1a-20261201/` |
| 3 | DP-CA1B v1／v1.5／v2 | `NOT_GO`（v2 0.199× p50、0.015× stops，2 項 SIGPIPE 語意差異） | `dp-ca1b-20261201/` |
| 4a | DP-01 先導 | `UNDERPOWERED`（n_needed 50 > 12）→ 4b 不跑，D3 維持關閉 | `dp-01-20261201/` |
| 5a | DP-GITCFG | `null`（`f8-offload` 讓祖先鏈看不到 claude） | `dp-gitcfg-20261201/` |
| 5b | DP-CA3 | `D2 INCONCLUSIVE`（1.178×） | `dp-ca3-20261201/` |
| 6 | DP-EXITKILL | `D4 PASS`（A3；A1、A2 INVALID） | `dp-exitkill-20261201/` |

## 執行條件（各 FREEZE §E，看到資料前寫入）

- **電池溫度**：`/sys/class/power_supply/battery/temp` 對 app UID 是 Permission denied。使用者選擇改用 `battery` thermal zone 換算檔監看，42 °C 門檻不變。
- **CPU 溫度**：排除恆為 95000 的 `cpu-hw-trip-0/1`（見下方工具缺陷 1）。
- 外接散熱開啟。使用者指示不等熱態穩定。

## 任務包在裝置上的工具缺陷（雲端乾跑沒抓到；凍結檔都沒改，修正方式記在各 FREEZE §E）

1. **`f8x-guard.sh` 的 CPU 溫度**：`cpu*` 比對會把 `cpu-hw-trip-*`（硬體跳脫門檻，恆為 95000）當成溫度，導致每一包都在第一次檢查就中止（DP-CA1A A1）。暫時解法：用 `F8X_THERMAL_ROOT` 指向排除這兩個 zone 的鏡像目錄。
2. **`f8x-guard.sh` 的電池溫度**：預設節點讀不到。暫時解法：用 `F8X_BATTERY_TEMP` 指向換算檔（使用者決定）。
3. **`dp-exitkill-run.sh` 用 Termux clang 編 `fast9_regress`**：產出 Bionic 執行檔，guest 執行不了（rc=127，DP-EXITKILL A1）。暫時解法：PATH shim 改裝 guest 內 gcc 預編的 glibc 版，與現役資格認定的做法一致。
4. **`dp-gitcfg-probe.py` 的 Claude 歸因**：靠祖先鏈判斷，但 2026-11-30 起 Bash 經 `f8-offload` 送到 `shard-daemon.sh`，祖先鏈看不到 claude，結果恆為 `null`。這需要新版本的探針。
5. **`termux-bg-run` 只接受一個腳本路徑**：手冊寫的 `termux-bg-run bash <runner> <job>` 不能照抄。每個 job 都改用一個 `launch.sh` 去呼叫凍結的 runner。

另有語意發現（不是工具缺陷）：fast9+09c 的 guest 繼承了被忽略的 SIGPIPE。`waydefu/proot` 的 `6c8b9ad` 已有修正，但 fast9+09c 沒收。這就是 DP-CA1B v2 語意差異的來源。

## 需要使用者決定的後續事項（本次都沒有做）

- D1／v2：要讓 v2 保留繼承的 SIGPIPE 處置，還是先把 PRoot 的 SIGPIPE 修正收進來再重量（新 attempt、新授權）。
- D3：要不要授權更長的 DP-01（至少 50 輪，約 2 小時以上）。
- D2：要不要以新 attempt 重量（灰區），或直接以「rename 不產生 `.l2s`」的機制面理由另案評估。
- D4：要不要把 EXITKILL 套用到現役 `out8/`（部署授權）。
- DP-00 的 ADB `getprop`：要開無線偵錯後才能補跑。
- 任務包的工具缺陷 1–5 要不要修進 `device-packs/`（新版本）。
