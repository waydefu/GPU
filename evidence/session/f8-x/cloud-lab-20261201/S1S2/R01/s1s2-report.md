# R01｜裁決補件 S1（v1.5 shell 瘦身版）與 S2（relay 模式）結果

標記：`CLOUD-x86_64-VM`（上游 PRoot c0b2d09，非 fast9+09c，非 ARM64）。腳本、逐次樣本與原始輸出都在 `$F8X/work/R01/s1s2/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。沒有改 `/home/user/GPU`、`$F8X/lab/`、任何現役元件。基礎程式為修正後的 `f8d-fixed.c`（解析器修補與 `SO_PEERCRED→TracerPid` 閘）；擴充成 `s1s2/f8d2.c`（`direct`／`relay` 兩模式）。

## 0. 結論（先給）
1. **S1：v1.5 沒有達到「v2 的 1.5 倍以內」，帕累托論證不成立。** 介面 tracer 每條指令的 stop 數：v1 **663**、v1.5 **444**（−33%）、v2 **19**（v1.5 是 v2 的 23 倍）；派送 p50（n=80/臂，交錯，持鎖，但機器被他人負載佔用，見 §4）：v1 202.9 ms、v1.5 154.7 ms（−24%）、v2 35.9 ms（v1.5 是 v2 的 **4.3 倍**）。shell 版的地板是約 8 次 exec（bash、mkdir、mkfifo、f8-shard 的 bash、mkdir、mkfifo、tail×2、rm），每次 exec 在 PRoot 下是數十個 stop；用 shell 內建消不掉這些。裁決 §2.7 的條件（≤1.5×）在此環境不成立；**v2 的原生 daemon 作為必要性主張獲得支持**，但尚未排除「裝置上排序不同」的可能（`null`）。
2. **S2：relay 模式可行，驗收項全部通過**：`cmd &` 不阻塞讀端（40 ms；fd 直通為 2036 ms 阻塞）、背景工作不收 SIGPIPE、30 萬行（及 200 萬行）雜湊一致、`setsid` 離群子行程在 client 被 SIGKILL 後以 SIGQUIT 清除 **0/10 存活**（紅色對照：只送 SIGTERM 不送 SIGQUIT → **6/6 存活**）、身分閘對偽造 T 一律回 `rc 125`。relay 相對 fd 直通多約 3.8 ms p50（n=80）／大輸出（2M 行，約 14 MB）多約 11 ms，stop 數相同（19）。
3. **附帶發現（現役 v1 的既有弱點，非本補件的目標）**：v1 與 v1.5 在 client 被 SIGKILL 後，`setsid` 離群子行程 **5/5 存活**（兩者都只靠行程群組 TERM 清理）。SIGQUIT 清理（上游 PRoot 既有行為）解決了它。

## 1. S1：三（四）方交錯計時與 stop 數

### 1.1 設計
- 臂：`v1`＝原樣複製的現行 f8-offload→f8-shard→daemon→shard-run（只改路徑、以 `sed`；`am` 後備關閉）；`v15`＝v1.5（見 1.2）；`v2d`＝`f8c`→`f8d2 direct`（fd 直通）；`v2r`＝`f8c`→`f8d2 relay`；`inplace`＝`bash -c true`（對照）。每臂有自己的 BASE／daemon，互不干擾。
- 交錯：每輪 5 臂輪轉＋偶數輪反序（`abba.sh`），腳本內 `EPOCHREALTIME` 計時，**逐次樣本**存 CSV（含每次開始時的 loadavg1）。run1（n=30）、run2（n=40）、run3（n=40）。
- 量測用的新 tracer 不繼承 `--verbose`（v1、v1.5、v2 一致）。

### 1.2 v1.5 做了什麼（`bin15/`，保留 bash daemon）
- `f8-shard`：`awk`→`read` 內建；`tr|sed` 解析環境→`read -d ''` 迴圈；`date`→`printf '%(…)T'`；`cat environ`→內建迴圈；`env -0`→讀 `/proc/self/environ`（explicit 模式，與 `env -0` 等價）；`wait.fifo` 提前建立並由 `shard-run.sh` 在 `app.pid` 寫出時喚醒，取代 `read -t 0.02` 輪詢；`shard-run.sh` 的 `$(cat)`→`read`。
- `f8-offload`：holder 迴圈收到喚醒立即結束、`tail --pid` 輪詢 `-s 0.05→0.005`（GNU `tail --pid` 無法完全去輪詢；**這是 shell 版的下限之一**）。
- 語意測試與 v1 相同（見 §3）；輸出、exit code、環境、cwd、獨立 tracer 全通過。

### 1.3 介面（呼叫者）tracer 上每條指令的 stop 數（裁決 §2.1 的主要價值指標）
方法：呼叫者 tracer 以 `--verbose=5` 執行；每條指令前後各插一個可辨識的 `[ -e /MARK-臂-i-begin|end ]`（被攔截的 stat），數兩標記之間的 `sysenter start`，每臂 8 條（`results/stops-per-command.json`、`stops-raw.log`、`count-stops.py`）。

| 臂 | 每條指令的介面 tracer sysenter stop（8 次，中位數） | 構成（前四名） |
|---|---|---|
| v1（現行） | 660–667，**663** | newfstatat、openat、brk、access（來自約 24 次 exec 的 PATH 搜尋與 ld.so） |
| v1.5 | 442–446，**444** | 同上，較少 |
| v2d（直通） | 19–21，**19** | brk、wait4、openat、clone |
| v2r（relay） | **19**（8/8 皆 19） | 同上 |
| inplace `bash -c true` | **32** | bash 自身的啟動 |
注意：v2 的 19 比 in-place 的 32 還少，因為 v2 的 client 是靜態小程式，in-place 是 bash。口徑為 `sysenter start`（不含 sysexit stop），與 round 2 的 539（f8-offload 空殼）口徑相同。

### 1.4 派送延遲（逐次樣本；`results/abba-run{1,2,3}*.csv`）
run2＋run3 合併（n=80／臂；run1 為 n=30 單獨留存），ms：

| 臂 | min | p50 | p90 | max |
|---|---|---|---|---|
| v1 | 140.4 | **202.9** | 271.1 | 382.3 |
| v1.5 | 95.5 | **154.7** | 200.5 | 242.8 |
| v2d | 17.3 | **35.9** | 49.6 | 77.2 |
| v2r | 20.8 | **39.8** | 49.3 | 102.1 |
| inplace | 2.1 | **4.4** | 7.3 | 17.3 |
比值（p50）：v1/v1.5＝1.31；**v1.5/v2d＝4.30**、**v1.5/v2r＝3.89**；v2r−v2d＝3.8 ms。run2、run3 單獨的比值（v1.5/v2d 4.00、4.54）一致。

**關於絕對數字（NOISY）**：這三個 run 都在機器被其他代理的 CPU 密集工作（R07 fuzz、Opus 的背景實驗）佔用時執行，loadavg1 約 7–8.4（4 vCPU），並且持有 `.bench.lock`（鎖只約束持鎖者，擋不住沒持鎖的負載）。因此絕對毫秒比我稍早在安靜機器上量到的（v1 145–151、v2 16.8 ms）全面偏高。**可信的是同一輪內交錯的相對排序與 stop 數（後者是確定性計數，不受負載影響）**；請不要拿這些 ms 當絕對值。逐次樣本含每筆的 loadavg，需要時可用低負載子集重算。

### 1.5 S1 判定
- 裁決 §2.7 的準則「v1.5 ≤ v2 的 1.5×」：p50 4.3×、stop 23×。**不成立**。
- 但 v1.5 並非沒有價值：相對 v1 它把介面 tracer stop 降 33%、p50 降約 24%，且**零新原生程式碼**。若使用者最終拒絕引入 C daemon（殘餘風險由使用者承擔，裁決 §1c），v1.5 是一個保守的次佳選項；但它**達不到「把編舞拿出介面 tracer」的目的**（444 個 stop 仍在介面 tracer 上）。
- 限制：只做了 explicit 模式（`--auto` 路徑不變）；`tail` 輪詢只降到 5 ms；沒做更激進的重構（例如用 `/dev/tcp`），因為那等於引入新通道。

## 2. S2：relay 模式

### 2.1 實作（`f8d2.c`，約 150 行；`f8d2 <sock> relay`）
- daemon 對每個請求建立 stdout／stderr 管道（若 client 的 fd 1、2 是同一個物件——以 `fstat` 的 st_dev／st_ino 判斷——只建一條，保持合流順序）與一條 rc 管道；新 tracer 的 fd 1、2、3 接到管道寫端。
- guest 包裝：`bash -c "$2" 3>&-; r=$?; echo $r >&3; exit $r`——**以主程序（script）結束為準回報 rc**（背景工作不持有 fd 3，所以 `cmd &` 不拖延 rc）。
- daemon 以 `ppoll`（阻塞 SIGCHLD）等待：管道可讀（讀→寫給 client 的 fd，`EAGAIN` 時 `poll(POLLOUT)`）、rc 管道、client 斷線（`POLLRDHUP`）。收到 rc：**非阻塞排空**兩條管道→送 `rc N`→關閉 client 的 fd 與 socket→**繼續持有讀端並丟棄**，直到所有寫端關閉（背景工作寫入不會 SIGPIPE）。
- 清理：client 在 rc 前斷線→對該請求的 tracer 送 **SIGQUIT**（上游 PRoot 的 `kill_all_tracees`，`tracee/event.c:162-171`），再補 SIGTERM 到群組，逾時 SIGKILL。環境變數 `F8D_NO_QUIT=1` 只用於紅色對照。
- 沒有使用 `splice(2)`（改用 `read`／`write`＋`poll`）：功能相同；`splice` 對 tty 與非 pipe 目標有限制，我未評估其必要性（`null`）。

### 2.2 驗收結果（`results/semantic-*.txt`、`setsid-*.txt`、`throughput-2M-lines.csv`、`gate-test.txt`）
| 驗收項（裁決 §7 S2） | v1 | v1.5 | v2 直通 | **v2 relay** |
|---|---|---|---|---|
| rc 0／7／127；`kill -9 $$`→137 | PASS | PASS | PASS | PASS |
| 30 萬行 stdout＋stderr 合流 md5 與原生一致 | PASS | PASS | PASS | PASS |
| 30 萬行 stdout md5 | PASS | PASS | PASS | PASS |
| `cmd &` 不阻塞讀端（`(sleep 2) & \| cat`） | PASS 212 ms | PASS 119 ms | **FAIL 2036 ms** | **PASS 40 ms** |
| 背景工作不收 SIGPIPE（讀端已走，1 s 後寫） | PASS | PASS | PASS | PASS |
| client 被 SIGKILL：一般子行程清除 | PASS | PASS | PASS | PASS |
| **`setsid` 離群子行程 client 被 SIGKILL 後存活數** | **5/5 存活** | **5/5 存活** | 0/6 | **0/10** |
| 紅色對照：relay＋無 SIGQUIT（`F8D_NO_QUIT=1`） | — | — | — | **6/6 存活**（會紅） |
| 環境／cwd／stdin=/dev/null／獨立 tracer | PASS | PASS | PASS | PASS |
| daemon 不在→in-place | PASS | PASS | PASS | PASS |
| 身分閘：偽造 T（自身 pid、1、0）→ `rc 125`，未啟動任何東西 | — | — | PASS | PASS |
| ASan／UBSan 實跑 relay（30 萬行、`cmd &`、斷線清理） | — | — | — | 0 筆報告 |
| relay 對直通的計時差 | — | — | 基準 | p50 +3.8 ms（派送，n=80）；2M 行 +11 ms（約 +10%；p50 113.3→124.8，n=20，md5 全等）；stop 數同為 19 |

**測試方法錯誤留痕（INVALID，非 FAIL）**：第一版 `semantic.sh` 的 `setsid`／一般子行程測試有兩個缺陷：(1) 以 `$!` 殺背景 subshell 而非 client（client 沒被殺→無斷線）；(2) 把 zombie（`Z` 狀態，被 SIGKILL 但容器 init 未回收）算成存活。這使 `semantic-v2r.txt`／`semantic-v2d.txt`／`semantic-nq-redcontrol.txt` 中的「setsid 存活 3/5、2/5」與紅色對照的「一般子行程存活」行**作廢**；已改用 `setsid-test.sh`（`exec` 取得 client pid、檢查 `/proc/<pid>/stat` 狀態 Z 視為已死），上表採用其結果。舊檔保留以供追查。

### 2.3 relay 的已知限制
- 每個請求多一個常駐的 daemon 子行程（持有讀端到背景工作結束）；上限需治理（裁決 §3 的並行上限）。我沒有量長時間背景工作累積下的記憶體。
- 以 `waitpid` 結束的僵屍行程由 daemon 的主迴圈在下次 `accept` 時回收；長時間無請求時會暫留（原型）。
- client 的 stdout 若是 `O_NONBLOCK` 的 pipe（Node 常見）：relay 已處理 `EAGAIN`（`poll(POLLOUT)`），**未實測**；直通模式則會讓子行程對非阻塞 fd 寫入得到 `EAGAIN`，是 relay 的另一個優勢（推導）。
- 沒做 TERM／INT 轉送測試（client 收到 TERM 後自行結束→socket 關閉→daemon 清理，路徑與 SIGKILL 相同）。

## 3. 語意測試清單（四臂共用 `semantic.sh`）
rc0／rc7／rc127、`kill -9 $$`、30 萬行雜湊（合流與單獨）、env、cwd、stdin、獨立 tracer（TracerPid 不同於呼叫者）、`cmd &` 阻塞、背景 SIGPIPE、client SIGKILL 清理（一般＋`setsid`）、daemon 不在後備。v1 與 v1.5 同樣通過上表以外的全部項目，唯 `setsid` 存活。

## 4. 未決與界限
- 所有計時是 x86_64、上游 PRoot、**高負載（NOISY）**；裝置倍率 `null`；`am` 後備路徑（裝置上的 v1 冷路徑）雲端關閉，可能讓裝置上的 v1 比這裡更慢。
- v1.5 的 stop 數（444）是確定性計數、與負載無關，是我最有信心的 S1 證據；p50 倍率（4.3×）僅作排序參考。
- 沒有重做 R07 的覆蓋導向 fuzz；`f8d2` 的解析器與 `f8d-fixed.c` 相同（`FUZZ` 巨集在 relay 之前退出），relay 路徑只做了 ASan 實跑，未做 fuzz。
- 本補件沒有回答「裝置上 200 ms 的真實分解」（仍是 `null`，任務包 P-CA1）。
- 工具錯誤與清理：測試殘留的 `sleep 300`、`f8c`、新 tracer 都以明確 pid 結束；socket 路徑超過 108 字元會被 C 端截斷（`base/*.sock` 檔名被截成 `direct.`／`relay.s`；client 與 daemon 用同一截斷所以仍可用，但 python 偽造 T 測試需改用短路徑，已改用 `/tmp/r01s/*.sock`）；`/tmp/r01s/` 內只有已停止 daemon 的 socket。

## 5. 檔案索引（`s1s2/`）
`f8d2.c`、`f8d-fixed.c`、`f8c.c`、`bin1/`、`bin15/`（含修改處）、`abba.sh`、`stops.sh`、`count-stops.py`、`semantic.sh`、`setsid-test.sh`、`thr.sh`、`summarize.py`；`results/`：`abba-run1.csv`、`abba-run2-loaded.csv`、`abba-run3-loaded.csv`（逐次樣本）、`abba-run*-summary.txt`、`stops-raw.log`、`stops-per-command.json`、`stops-summary.txt`、`semantic-*.txt`、`setsid-all.txt`、`setsid-nq.txt`、`throughput-2M-lines.csv`、`gate-test.txt`。
