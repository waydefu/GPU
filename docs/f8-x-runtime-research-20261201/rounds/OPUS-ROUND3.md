# Opus 首席研究員 第三輪後紀錄：O9、O10 與 Haiku 第一輪處置（2026-12-01）

> 全部 `CLOUD-x86_64-VM`。原始腳本與輸出收錄於 [`evidence/session/f8-x/cloud-lab-20261201/OPUS/`](../../../evidence/session/f8-x/cloud-lab-20261201/README.md)（`o9-builtin-fsm.sh`、`o9.json`、`o10-signals.sh`、`o10b-exitkill.sh` 等）。

## O9　git 2.55 內建 fsmonitor daemon 可跨 PRoot 邊界使用（回應 Haiku H4-03）

- **背景**：Haiku H4 指出 git 2.55（2026-06-29）已加入 Linux 版內建 fsmonitor daemon（inotify）。官方 RelNotes 與 LKML 公告、GitLab、LWN 均記載「The fsmonitor daemon has been implemented for Linux」。Termux 原生 git 已是 2.55；PRoot 內 Ubuntu 24.04 是 2.43（無此功能）。
- **實驗**（`o9-builtin-fsm.sh`，git 2.55.0 由原始碼建置，持量測鎖，n=15，隔離全域 git 設定）：daemon 在原生側啟動；PRoot 內的 git 2.55 以 `-b <repo>:/work/repo` 掛在**不同的 guest 路徑**，經 `.git/fsmonitor--daemon.ipc` 使用同一個 daemon。

| 情境（8.7k 檔、2 個髒檔） | 中位數 |
|---|---|
| 原生，無 fsmonitor | 9.4 ms |
| 原生，內建 daemon | 6.5 ms |
| PRoot（bind），無 fsmonitor | 282.4 ms |
| **PRoot（bind），內建 daemon** | **21.3 ms** |

- **正確性**：修改一檔＋新增一檔後，原生 fsmonitor、原生完整掃描、PRoot 側 fsmonitor 三者輸出一致；`GIT_TRACE2_EVENT` 確認 PRoot 側為 `fsm_client`。daemon 停止後 `core.fsmonitor=true` 仍在，git 自動退回完整掃描且結果正確（不應變對照）。
- **結論**：CA-2 的「原生側變更日誌」可以由 git 上游內建 daemon 提供，**不需要自製 daemon 程式**；需要的是 PRoot 內 git 升到 ≥ 2.55（套件決策）。R02 的影子 index（唯讀承諾）仍然需要；另注意內建 daemon 會在 `.git/fsmonitor--daemon/` 寫 cookie 檔，這也是一種對 `.git` 的寫入，須納入唯讀承諾的裁決。R02、R05 的自製 daemon 降為「git 2.43 的過渡橋接」或淘汰。
- **原創性**：內建 daemon 是既有技術；本研究新增的只有「原生側 daemon 經 `.git` IPC 服務 PRoot 內 git、bind 不同路徑仍可用」的組合驗證。

## O10　PRoot tracer 的死法決定 tracee 的命運；`PTRACE_O_EXITKILL` 一行補丁（回應 Haiku H3 F-1）

- **背景**：H3 F-1 指出 CA-1 v2「斷線即殺行程群組」清不掉 `setsid` 子行程。Opus 讀 PRoot 原始碼：`src/tracee/event.c:328-336` 只對 SIGQUIT、SIGILL、SIGABRT、SIGFPE、SIGSEGV 掛 `kill_all_tracees2`；`default_ptrace_options`（`event.c:536-543`）**沒有** `PTRACE_O_EXITKILL`；現役補丁 01–09c 也沒有（`core-src/` grep 0 筆）。
- **實驗**（`o10-signals.sh`、`o10b-exitkill.sh`，功能測試，n=1／格，只計非殭屍程序）：

| 對 tracer 送的訊號 | tracee（含 `setsid` 者）存活 |
|---|---|
| SIGTERM | 2 → 2（全部存活） |
| **SIGQUIT** | 2 → **0** |
| SIGKILL（上游） | 2 → 2；另觀察到孤兒 bash 以 R 狀態空轉，`strace` 顯示 `wait4(...) = -1 ENOSYS` 無限迴圈（seccomp `RET_TRACE` 在沒有 tracer 時回 ENOSYS） |
| SIGKILL（加 `PTRACE_O_EXITKILL` 的副本） | 2 → **0**；基本冒煙測試正常 |

- **結論與影響**：
  1. CA-1 的清理應對 shard 的 tracer 送 **SIGQUIT**（或 tracer 設 EXITKILL 後直接殺 tracer），而不是殺行程群組。
  2. **現役潛在風險（新盲點）**：任何讓 PRoot tracer 被 SIGKILL 的情形（Android phantom process killer、LMK、手動 `kill -9`），其 tracee 會脫離並繼續執行；凡是被 seccomp 送去 tracer 的 syscall 都回 ENOSYS，程式可能以 100% CPU 空轉。Stage 6 紀錄 UID 可見程序 83–89 個、phantom 上限 32，只是測試期間未觀察到被殺。
  3. **候選修補**：在 `default_ptrace_options` 加 `PTRACE_O_EXITKILL`（Linux ≥ 3.8），tracer 不論怎麼死，tracee 都一起結束（fail-closed）。需另行授權建置與驗證。**是否投稿上游另案依投稿政策決定，本研究不列為投稿候選**（Haiku H7-01）；觸發情境已因使用者關閉 phantom process killer 而縮小（本機總表）。
- **工具錯誤留痕**：第一次測試把標記字串當成 `sleep` 參數，且 `pgrep -f` 比對到自己的指令列；第二次 `pgrep -c` 把殭屍算成存活。兩次結論都作廢，只採用排除殭屍的第三版。

## Haiku 第一輪處置摘要

完整逐條處置見 [`../04-HAIKU-COUNTER-EVIDENCE.md`](../04-HAIKU-COUNTER-EVIDENCE.md)；H3 原文見 [`HAIKU-H3-round1.md`](HAIKU-H3-round1.md)。Opus 部分反駁的兩條：

- **H2-02（「2.1× 誤歸因到 createObject」）**：部分反駁。2.1× 的來源是 Opus O1（`o1-placement.json`：未綁 643.0 ÷ 全在 cpu0 303.5 = 2.12×；`t1.json`：610.4 ÷ 286.4 = 2.13×），Haiku H1 第 13 項已核對這組數字屬實；不是 createObject 實驗。但接受「兩個來源（R03 1.58–1.70×、Opus 2.12×）必須分開列」，已修正盲點表。
- **H4-07（「PRoot 吞 SIGSYS」稱根因超出證據）**：部分反駁。Opus 讀過 `src/tracee/event.c:832-870`（`case SIGSYS` 對所有 `si_code == SYS_SECCOMP` 呼叫 `handle_seccomp_event()`），並在雲端以 DP-00 探針重現（PRoot 內 `handler_ran=0`、原生 `=1`）。接受把措辭改為「原始碼定位的機制＋雲端重現；裝置未驗」。
