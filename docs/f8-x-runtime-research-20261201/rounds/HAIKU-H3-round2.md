# H3 第二輪反證：清理方式（O10）、內建 fsmonitor（O9）、CA-1 新閘門、DP-01 修補版

標記：`CLOUD-x86_64-VM`；功能驗證，未計時。工具：git 2.43（沙箱）、git 2.55.0（Opus 建置，`work/OPUS/git255/inst/bin/git`）、PRoot 原始碼 `lab/termux-proot/src`（唯讀）。工作目錄 `$W/o9/`。

## 一、O10：清理方式在真實使用下怎麼壞
已用原始碼確認機制（不需重跑 Opus 的實驗）：
- `tracee/event.c:328-336`：只有 **tracer 本身**收到 SIGQUIT／SIGILL／SIGABRT／SIGFPE／SIGSEGV 時才呼叫 `kill_all_tracees2`；tracee 收到這些訊號不會觸發。
- `tracee/tracee.c:1127-1136`：`kill_all_tracees()` 對所有 tracee 送 **SIGKILL**（不是送 pgid）；其中 SIGQUIT 路徑結束時走正常 event loop，SIGSEGV 等路徑 `_exit`。
- `event.c:312` 的 `atexit(kill_all_tracees)`：tracer 正常結束時已會清 tracee。
- `default_ptrace_options`（`event.c:536`）確實沒有 `PTRACE_O_EXITKILL`；PRoot 原始碼無 `pthread_create`，tracer 為單執行緒，所以 EXITKILL 的「附掛執行緒結束即殺」陷阱不適用。

| ID | 主張 | 結果 | 嚴重度 | 建議 |
|---|---|---|---|---|
| O10-a | SIGQUIT 清理是否會被 tracee 的 SIGQUIT 處理器或繼承影響 | **不會**：handler 只在 tracer 行程；tracee 的 disposition 與繼承不相關。我因此撤回先前的擔心 | 無（撤回） | 無 |
| O10-b | SIGQUIT 清理的實際副作用 | 任何能對 tracer 送 SIGQUIT 的人（終端 Ctrl-\ 若 tracer 在前景 pgrp、`kill -QUIT` 誤指）會殺掉整個 shard 的所有 tracee（含長駐工作）。是 fail-closed 設計的代價，需文件化 | 輕微 | 派送器只對自己啟動的 tracer 送 SIGQUIT；禁止外部 `-QUIT` 指向 tracer |
| O10-c | EXITKILL「斷線即殺」 | 只改變 tracer **異常死亡**（SIGKILL、LMK／phantom killer、OOM）時的結果；SIGTERM 仍不清（O10 表 TERM 2→2，與原始碼一致，因 SIGTERM 預設動作不走 atexit）。對 LMK 殺 shard tracer 的情況，原本會孤兒空轉，EXITKILL 後會連使用者的長駐服務（dev server、MCP、daemon）一併殺掉 | 重大（生命週期變更） | 需使用者決策：fail-closed（EXITKILL）vs 保活；建議同時給 tracer 的 SIGTERM 處理器呼叫 `kill_all_tracees`（O10 未測） |
| O10-d | 與 f8-shard／autoshard 的互動 | 原始碼上沒有直接衝突（shard tracer 正常結束時 atexit 已清）；但 f8-shard 的 `app.pid`／job 目錄在 tracer 被殺時會殘留，清理只在正常路徑執行（f8-offload 的 `rm -rf` 只在 wrapper 存活時） | 輕微（未實測） | 殘留 job 目錄的回收需納入驗收 |
| O10-e | O10 的 ENOSYS 空轉（`wait4 = -1 ENOSYS` 無限迴圈） | 我未重現，只採信 Opus 的 strace 記錄，n=1 | 未驗證 | 補重現 |
| O10-f | O10 表的樣本數 | 每格 n=1（tracee 數 2） | 重大（統計） | 上游補丁前需 n≥10 與紅色對照 |

## 二、O9：內建 fsmonitor（git 2.55）
我以 git 2.55.0 在隔離副本重現（`GIT_CONFIG_GLOBAL=/dev/null`）：
- `fsmonitor--daemon start` 後 `.git` 內出現 `fsmonitor--daemon.ipc`（socket）與 `fsmonitor--daemon/cookies/` 目錄。
- `GIT_OPTIONAL_LOCKS=0 git status` 前後 `.git/index` 的 sha256 不變 → index 唯讀承諾在此成立。
- 重複 status 後 `cookies/` 為空（cookie 為暫存）；`stop` 後 socket 消失、`fsmonitor--daemon/` 目錄殘留。
- 同時兩個 `start`：兩者都回報 already running（我的測試因先前已有 daemon，只驗到互斥檢查，未驗證冷啟動競態）。

| ID | 主張 | 結果 | 嚴重度 | 建議 |
|---|---|---|---|---|
| O9-a | 「不需自製 daemon」 | 成立為功能（我只確認 index 不變與基本一致性；O9 的 282→21 ms 未重跑） | 無 | 採信 |
| O9-b | 唯讀承諾 | 對 **index** 成立；但 daemon 會在 `.git` 內建立 socket、cookies 目錄與 `core.fsmonitor` 設定，每次啟停留下殘留。這是 `.git` 寫入，P1「唯讀」若定義為整個 `.git` 則不成立 | 重大（需裁決定義） | 在承諾條文中明寫：唯讀指 index／objects／refs，`.git/fsmonitor--daemon*` 為明列例外 |
| O9-c | 與 CA-1N 閘門衝突 | 我先前 F-4 的閘門拒絕 `.git/config` 內任何 `fsmonitor` 鍵；O9 需要 `core.fsmonitor=true`。閘門需區分布林值（允許）與路徑（hook 指令，拒絕） | 重大（規格不一致） | 閘門規則改為「值必為 true/false」 |
| O9-d | 多 PRoot 與原生 git 同時連一個 daemon 的競態、bind 不同 guest 路徑 | **未測**（O9 只測單一 status 序列） | 重大（未驗） | 補：並行 4 個 client、daemon 殺掉後重啟、路徑 >108 bytes 的 socket（`sun_path` 限制） |
| O9-e | daemon 生命週期 | 無 idle 超時的我未確認；若常駐，每 repo 一個 daemon 的 RSS 與 inotify watch 計數未量 | 輕微 | 補 |

## 三、CA-1 新閘門（R07 LP-4、R01 r07-cross）能否封住 F-1／F-2 與 confused deputy
- **confused deputy（client 自報 T）**：SO_PEERCRED＋`/proc/<peer>/status` 的 TracerPid＝T，可把 client 綁到「T 的直接 tracee」。這封住了「任意自報 T」。**殘餘**：(i) 讀 TracerPid 與 SO_PEERCRED 之間可 pid 重用（小）；(ii) 閘門只證明「在某個 tracer 之下」，不證明「允許用該 tracer 的環境與身分執行任意 argv」；(iii) daemon 會以 T 的 environ 啟動新 proot，若 T 是日常 Claude 的 tracer，環境內可能有 token（我的 F-8 同類問題在 daemon 端重現）。
- **未見閘門對應的 F14／F15**：R07 閘門只列解析與身分，沒有列「daemon 啟動的 proot 是否走同一路徑防護、與 f8-shard 的 CANON／`F8_SHARD_PROOT` 允許清單相同」。R01 原型尚未做 `/proc/<T>/exe` 允許清單（r07-cross 也未提）。依紅線不得放寬 F14／F15，這一條必須補並紅色對照。
- **每連線 fork 無准入上限**：閘門沒有並行上限，guest 內 fork 迴圈可讓 daemon 無限 fork；與 CA-8 的並行預算、Hybrid 2.0 准入（H5-5）不一致。
- **fuzz 0 報告**：黑箱突變，非覆蓋導向（R01 自承）；只覆蓋解析層。
- **F-1（清理）**：由 O10 的 tracer 層清理解決，**不是**由這些閘門解決（閘門與清理無關）。
- **F-2（背景語意）**：**這兩組閘門都未處理**。Opus 已列為「必須裁決」；目前沒有任何閘門、測試或 DP 項目驗證 `cmd &` 的管道行為。結論：F-2 仍開。

## 四、DP-01 修補版（對照 F-6／F-7／F-8／F-9）
| 反證 | 修補 | 我的判定 |
|---|---|---|
| F-6 溫度閘 | 新增 `cpu_temp_mc`、`bat_temp_dc`、`gate()`，CPU≥85°C／電池≥42°C 中止；讀不到須 `F8X_ALLOW_NO_THERMAL=1` | **部分解決**：`gate()` 只在 `[ c -lt 0 ] && [ b -lt 0 ]` 才擋讀不到；若 CPU 區域名稱不匹配（`cpu*`／`*cpuss*`／`*cpu-*`）而電池可讀，會**靜默通過 CPU 閘**。另閘門只在格與格之間執行，單格可跑數分鐘。（重大） |
| F-7 native control | 改在副本 repo、`GIT_OPTIONAL_LOCKS=0`、不再 `safe.directory='*'` | **解決**。殘留：控制組仍用 `core.checkStat=minimal`（R02 F-3 風險），僅影響控制組本身，可接受但需註明 |
| F-8 secrets | 環境變數白名單（`KEEP`）＋名稱關鍵字排除；提示 run-copy.sh 不得發布；sha256sums 不含它 | **大部分解決**。殘留：`PROOT_`、`ANDROID_` 整個前綴放行（值可能含敏感資料，機率低）；run-copy.sh 仍為明文且未 chmod 600，建議 600 並寫入 FREEZE 的「不發布」清單 |
| F-9 prime 核干擾 | 未改動；FREEZE 範本只「記錄」Stable PID，沒有任何閘門依它判斷 | **未解決**（輕微→中度）。`mech` 與 S6、X26 仍佔 cpu6–7；Stable `:1` 的 GUI 是否在同批核上運行未檢查 |
| 新：執行時限 | `f8x-mechbench -n 20000` 與 workload 無 `timeout` 包裝；`termux-bg-run` 背景執行，無外部停止機制 | 重大（紅線運作面）。建議 `timeout` 包裝每格、加停止檔案 |
| 新：`inputs.sha256` | 含 `run-copy.sh` 的雜湊 | 可接受（雜湊不回推內容）|

## 五、確認成立（核對方式）
- PRoot tracer 訊號表與 `kill_all_tracees` 送 SIGKILL：原始碼讀取（event.c 162–173、328–336、312；tracee.c 1127–1136）。
- PRoot 無 `pthread_create`：`grep -rln pthread_create lab/termux-proot/src` 無結果。
- O9 index 不變與 socket／cookies 位置：本輪重現（見二）。
- F-8 白名單與 F-7 副本控制：讀 `dp01-gen-runner.py`、`dp01-run.sh` 修補版原文。

## 六、無法判定（需手機或再實驗）
- EXITKILL 在 Android（LMK／phantom 殺）下的實際頻率與使用者服務的損失。
- O9 在裝置上的 inotify 限制、bind 路徑下 socket 長度、多 client 競態。
- R07 閘門在 aarch64 `cmsghdr` 佈局上的 fuzz 覆蓋。

## 七、對其他 Haiku 的挑戰
- 我尚未逐條複核 H1／H2／H4 的第一輪報告，不作判定；只確認：H4-03（O9 來源）的 git 2.55 在沙箱可用且行為與 Opus 一致（我的重現支持）。
- 我第一輪 F-1 的建議（cgroup／subreaper）與 Opus 的 O10 解法不同；O10 的方案在原始碼層面較簡單，我撤回「需 cgroup」的建議。

## 八、紅線檢查
- 無 Stable `:1` 操作；無 broad kill；O9 測試僅以 `fsmonitor--daemon stop` 停止自己啟的 daemon。
- 未寫入 `$F8X/lab/`、`/home/user/GPU`、他人工作目錄；所有檔在 `$W/o9/`。
- 工具留痕：無新的作廢測試。第一輪 T1 的錯誤（殺自己的 shell）已在第一輪留痕。
