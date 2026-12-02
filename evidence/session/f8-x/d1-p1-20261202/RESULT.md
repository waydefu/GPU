# D1 P1：第 0 步實機驗證、切換現役、計時（2026-12-02，手機本機）

- 依據：`16-D1-DEPLOYMENT-DESIGN.md` §7 P1（第 0 步門檻 0a–0g 事前凍結）。
- 授權：使用者 2026-12-02「授權 P1」（含接受 §10 殘餘風險）。
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。
- **結果：第 0 步 attempt 2 全部通過；第 1 步已切換（D1 上線）；第 2 步通過；第 3 步觀察期自 2026-12-02 18:50 開始。**

## 第 0 步 attempt 1（停止，`attempt1/`）

0b 語意 22／22、0c 原因碼、0d 補啟鏈都過；**0e 沒過：daemon 卡死後沒被重啟**。unhealthy 12.6 s、長指令 120 行 rc 7、卡住期間請求 125 且未執行都過，但 supervisor 每 15 s 跑啟動腳本都以 0 結束、沒起新 daemon。原因（實機 `/proc/*/fd` 查到）：啟動腳本以 `[ -r ] && setsid … &` 帶起 supervisor，`&` 讓 bash 先 fork 一個子殼，子殼握著 `start.lock`（fd 9）並一直等 supervisor，之後每次啟動都拿不到鎖。離線測試沒抓到，因為啟動測試把 supervisor 設成不存在、supervisor 測試只跑單一週期。已修正（`176ece3`），加回歸測試並確認舊寫法會紅。依規則停在第 0 步，以 attempt 2 從頭重跑。

**清理時的工具錯誤（`attempt1/cleanup-a1.log`）**：清理指令用命令列文字比對 `*f8d7-supervise.py*`，也命中了這條清理指令自己的 `f8-offload` 包裝程序（pid 7076），對它送了 TERM，清理中斷。事後以 comm／exe 核對，沒有其他程序受影響；之後的清理一律以 pidfile、comm、starttime、environ 認定，不再比對命令列文字。

## 第 0 步 attempt 2（全部通過，`A2/`）

| # | 門檻（事前凍結） | 結果 |
|---|---|---|
| 0a | 重裝 `f8c5` v2、啟動腳本（修正版）、supervisor | `installed.sha256`：`f8c5` `f97f2e02…`、`f8d7-start.sh` `b395a160…`、`f8d7-supervise.py` `b86bf27b…`；supervisor 常駐時 `start.lock` 是空的 |
| 0b | 語意 v2 22／22；`f8c5x` 至少 1 項 FAIL | 22／22；`f8c5x` FAIL 3 項 |
| 0c | 原因碼：上限→`125`、40 KB→`125`、不存在→`conn`；每次 1 次 | 全對，都只執行 1 次；正常請求不交回 |
| 0d | 補啟鏈＋應紅對照 | 2.9 s 起來、`start.rc`=0；應紅：`pending`、`failcount`=1 |
| 0e ① | SIGSTOP 後 ≤ 20 s 出現 `unhealthy` | **15.9 s** |
| 0e ② | ≤ 75 s 重啟（新 pid） | **53.7 s**（HANG → TERM → KILL → 啟動） |
| 0e ③ | 長指令 120 行、rc 7 | 120 行、rc 7 |
| 0e ④ | 恢復後新請求 rc 0、自己的 tracer | rc 0、tracer ≠ 呼叫端 |
| 0e ⑤ | 卡住期間的請求 rc 125、150 s 時計數檔 0 行 | rc 125（「狀態不明，不重跑」）、0 行 |
| 0e-紅 | 無 supervisor：90 s 內 pidfile 不變、無 `unhealthy` | 不變、無（之後 SIGCONT＋TERM） |
| 0f | 未配對 125 → ≤ 40 s 出現 `anomaly`＋`disabled` | **15 s** |
| 0f-紅 | 先有 reject 再加 125 → 3 週期內無 `anomaly` | 50 s 內無 |
| 0g | Stable `:1` 與現役雜湊不變 | 不變 |

真 `f8d7` 對無 fd 探測的回應首次實機確認：`f8d7: reject (parse)`＋`rc 125`；`termux-bg-run` 結束後 supervisor 繼續存活。

## 第 1 步：切換（現役變更，`A2/step1.log`）

- 預檢：新版 `f8-offload` 搭配臨時開關目錄，tracer 的父程序是 `f8d7`、`exit 7` 正確傳回；未開啟時走 v1（`shard-daemon.sh`）。
- 18:50:08 備份 `f8-offload.pre-d1-20261202`（`e0640953…`），換成 D1 版（`037b9e5e…`），建立 `/root/.config/f8d7/enabled`。下一個 Claude Bash 指令即在 `f8d7` 起的 tracer 下執行。

## 第 2 步：計時與路徑（`A2/step2.*`）

| 項目 | 結果 | 門檻 |
|---|---|---|
| ON 經過 D1 | **30／30**（tracer 父程序 `f8d7`、≠ 外層 tracer） | 30／30 |
| p50 | ON **112.2 ms**／OFF（v1）**382.9 ms**＝**0.293** | ≤ 0.40 |
| 應紅：pidfile 指向不存在的 daemon | 5／5 走 v1 | 5／5 |
| 應紅：`F8_NO_OFFLOAD` | 5／5 原地執行（tracer＝外層） | 5／5 |

工具錯誤留痕：`step2.sh` 內建的分析把兩個臂都當成 `env` 開頭而分不出來（崩潰，沒有輸出判決）；改由 `step2-analyze.py` 依**事先固定的執行順序**（奇數輪先 ON、偶數輪先 OFF）標臂，重新分析同一份 `step2.tsv`，沒有重量。

## 第 3 步：觀察期（進行中）

自 2026-12-02 18:50 起 24 h。停止條件（任一 → `disabled`、回報）：`anomaly`；使用者回報重複執行、rc 錯誤或輸出遺失；supervisor 恢復 > 3 次；`fallback.log` 的 `125` 一天 > 50 行。開始時的正式狀態見 `live/`。

## 回退

- 立即：Termux 執行 `touch $PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/root/.config/f8d7/disabled`。
- 完全還原：先 `disabled`，結束 supervisor 與 daemon（依 pidfile），`cp -p /root/.local/bin/f8-offload.pre-d1-20261202 /root/.local/bin/f8-offload` 並核對 `e0640953…`。
