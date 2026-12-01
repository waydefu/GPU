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
- **更正（裁決後，Opus）**：上一行「daemon 停止後……git 自動退回完整掃描」不成立。`core.fsmonitor=true` 時，`stop` 之後的下一次 `git status` 會自動重啟 daemon（重現與紅色對照見 [`OPUS-POST-VERDICT.md`](OPUS-POST-VERDICT.md) P1），所以那一步其實有 daemon 在；O9 腳本也因此留下常駐 daemon 約 80 分鐘。原文保留不改。
- **證據強度（Haiku 第二輪後降級）**：PRoot 端跑的是宿主自建的 git 2.55（`proot -r /`＋bind），**不是 Ubuntu rootfs 內的 git**，跨 rootfs／libc 邊界未測；正確性只驗 1 個情境（改 1 檔＋新增 1 檔），daemon 停止的對照只比對輸出、不是會變紅的對照；`GIT_TRACE2_EVENT` 輸出已補收（`trace-proot.json`、`trace-native.json`）。計時（n=15、範圍不重疊）可信，**正確性不足以作採用依據**（Haiku H2R2、H4R2-02）。
- **結論**：CA-2 的「原生側變更日誌」可以由 git 上游內建 daemon 提供，**不需要自製 daemon 程式**；需要的是 PRoot 內 git 升到 ≥ 2.55（套件決策）。R02 的影子 index（唯讀承諾）仍然需要；另注意內建 daemon 會在 `.git/fsmonitor--daemon/` 寫 cookie 檔，這也是一種對 `.git` 的寫入，須納入唯讀承諾的裁決。R02、R05 的自製 daemon 降為「git 2.43 的過渡橋接」或淘汰。
- **原創性**：內建 daemon 是既有技術；本研究新增的只有「原生側 daemon 經 `.git` IPC 服務 PRoot 內 git、bind 不同路徑仍可用」的組合驗證。

## O10　PRoot tracer 的死法決定 tracee 的命運；`PTRACE_O_EXITKILL` 一行補丁（回應 Haiku H3 F-1）

- **背景**：H3 F-1 指出 CA-1 v2「斷線即殺行程群組」清不掉 `setsid` 子行程。Opus 讀 PRoot 原始碼：`src/tracee/event.c:328-336` 只對 SIGQUIT、SIGILL、SIGABRT、SIGFPE、SIGSEGV 掛 `kill_all_tracees2`；`default_ptrace_options`（`event.c:536-543`）**沒有** `PTRACE_O_EXITKILL`；現役補丁 01–09c 也沒有（`core-src/` grep 0 筆）。
- **實驗**（`o10-signals.sh`、`o10b-exitkill.sh`，功能測試，n=1／格，只計非殭屍程序）：

| 對 tracer 送的訊號 | tracee（含 `setsid` 者）存活 |
|---|---|
| SIGTERM | 2 → 2（全部存活） |
| **SIGQUIT** | 2 → **0** |
| SIGKILL（上游） | 2 → 2（**孤兒空轉：見下方降級說明**） |
| SIGKILL（加 `PTRACE_O_EXITKILL` 的副本） | 2 → **0**；基本冒煙測試正常 |

- **n=5 重複（Haiku 第二輪要求，`o10c-repeat.txt`）**：上游 SIGTERM 5/5 存活、SIGQUIT 5/5 清除、SIGKILL 5/5 存活；EXITKILL 副本 SIGKILL 5/5 清除。清理行為的結論因此成立。
- **「孤兒空轉」降級為未重現的單次觀察**：第一次 O10 時 Opus 在會話主控台看到孤兒 bash `State: R`、`TracerPid: 0`，`strace -p` 顯示 `wait4(-1, …) = -1 ENOSYS` 反覆出現；但當時沒有存檔，之後 `o10b` 的空轉偵測器比對的是 args 而不是 pid（偵測器本身錯誤，Haiku H4R2-03），`o10c` 的 5 次重複中孤兒腳本都沒有存活。因此「SIGKILL 後 tracee 會以 ENOSYS 空轉吃滿 CPU」**不得作為結論引用**，只保留為機制假說（seccomp `RET_TRACE` 在沒有 tracer 時回 ENOSYS 是核心既有語意）。
- **EXITKILL 的回歸只有 3 行冒煙測試**，不足以主張「無回歸」；需跑 fast9+09c 既有的回歸與 gate（Haiku H2R2）。
- **生命週期取捨（Haiku H3R2）**：EXITKILL 讓 tracer 被殺時使用者的長駐程序一併被殺；SIGTERM 仍清不掉 tracee，可另補 tracer 的 SIGTERM 處理器（未測）。
- **結論與影響**：
  1. CA-1 的清理應對 shard 的 tracer 送 **SIGQUIT**（或 tracer 設 EXITKILL 後直接殺 tracer），而不是殺行程群組。
  2. **現役潛在風險（新盲點，已依第二輪反證降級）**：任何讓 PRoot tracer 被 SIGKILL 的情形（手動 `kill -9`；phantom process killer 已由使用者關閉、lmkd 會殺整個 Termux），其 tracee 會脫離並繼續執行（n=5 確認）；之後被 seccomp 送去 tracer 的 syscall 回 ENOSYS 是核心語意，但「空轉吃滿 CPU」未重現。Stage 6 紀錄 UID 可見程序 83–89 個、phantom 上限 32，只是測試期間未觀察到被殺。
  3. **候選修補**：在 `default_ptrace_options` 加 `PTRACE_O_EXITKILL`（Linux ≥ 3.8），tracer 不論怎麼死，tracee 都一起結束（fail-closed）。需另行授權建置與驗證。**是否投稿上游另案依投稿政策決定，本研究不列為投稿候選**（Haiku H7-01）；觸發情境已因使用者關閉 phantom process killer 而縮小（本機總表）。
- **工具錯誤留痕**：第一次測試把標記字串當成 `sleep` 參數，且 `pgrep -f` 比對到自己的指令列；第二次 `pgrep -c` 把殭屍算成存活。兩次結論都作廢，只採用排除殭屍的第三版。

## Haiku 第一輪處置摘要

完整逐條處置見 [`../04-HAIKU-COUNTER-EVIDENCE.md`](../04-HAIKU-COUNTER-EVIDENCE.md)；H3 原文見 [`HAIKU-H3-round1.md`](HAIKU-H3-round1.md)。Opus 部分反駁的兩條：

- **H2-02（「2.1× 誤歸因到 createObject」）**：部分反駁。2.1× 的來源是 Opus O1（`o1-placement.json`：未綁 643.0 ÷ 全在 cpu0 303.5 = 2.12×；`t1.json`：610.4 ÷ 286.4 = 2.13×），Haiku H1 第 13 項已核對這組數字屬實；不是 createObject 實驗。但接受「兩個來源（R03 1.58–1.70×、Opus 2.12×）必須分開列」，已修正盲點表。
- **H4-07（「PRoot 吞 SIGSYS」稱根因超出證據）**：部分反駁。Opus 讀過 `src/tracee/event.c:832-870`（`case SIGSYS` 對所有 `si_code == SYS_SECCOMP` 呼叫 `handle_seccomp_event()`），並在雲端以 DP-00 探針重現（PRoot 內 `handler_ran=0`、原生 `=1`）。接受把措辭改為「原始碼定位的機制＋雲端重現；裝置未驗」。
