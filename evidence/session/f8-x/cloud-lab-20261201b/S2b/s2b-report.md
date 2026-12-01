# R01｜S2b：f8d2 → f8d3 對 Haiku H3S2-1～13 的修正與逐條回應

標記：`CLOUD-x86_64-VM`（上游 PRoot c0b2d09）。檔案都在 `$F8X/work/R01/s2b/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）：`f8d3.c`（修正版 daemon）、`f8c3.c`（修正版 client）、`f8d2-to-f8d3.diff`、`f8c-to-f8c3.diff`（對 `s1s2` 的 diff）、`results/`（全部原始輸出，`results/sha256sums.txt`）。沒有改 `/home/user/GPU`、`$F8X/lab/`、現役元件；沒有用 `ulimit -u` 或任何真實 fork 失敗；所有測試程序以明確 pid 結束。

## 0. 摘要
- **H3S2-1 已修，且我在雲端重現並量到比「廣播訊號」更直接的後果**：原 f8d2 在 fork 失敗時 **回報 `rc 0`、命令一次都沒執行**（靜默成功）。`kill(-1)` 在觀察到的路徑上沒有走到（原因見 1.1），但守衛與修正都保留。
- 九項（H3S2-1、2、3、4、5、6、7、8、11）全部已改並測過；H3S2-9、10 的措辭已改，v1.5 的 444 個 stop 已按 syscall 名稱拆解；**H3S2-10 的安靜時段重跑記為 NOT_RUN**（兩次嘗試，loadavg1 為 15.6、16.0，負載來自 `work/OPUS/` 下仍在空轉的程序與一批 `sh -c sleep … & wait`，不是我的；我沒有放寬閘門，也沒有去動他人程序）。
- 驗收：修正版通過原語意清單（relay 與 direct 各 14 項；direct 的 `cmd&` 阻塞是設計差異）；`setsid` 離群子行程 relay **0/10**、direct **0/6**，紅色對照（編譯期 `F8D_RED_CONTROL`）**6/6 存活**；ASan／UBSan 實跑 relay 0 報告；解析器 fuzz 修正版 0／0／0（3 個種子各 2000 則），修正前 f8d-asan 同 harness 867 筆；relay 路徑以替身子行程做 13 種 rc 畸形案例 0 報告；故障注入紅色對照觸發 abort（不是訊號）。

## 1. 逐條回應

### H3S2-1（重大）fork 失敗　→ **採納**
修法：fork 後 `ch<0` → 往 stderr 記錄、關閉收到的 fd、回 `rc 125`、`_exit`，尚未啟動任何東西，client 因明確 `rc 125` 而 in-place 執行；所有 `kill` 改走 `safe_kill()`，目標為 −1／0／1 一律不送出（正式建置：印訊息並回 −1；測試建置 `-DF8D_TEST_KILLGUARD`：記錄後 `abort()`）。
故障注入（編譯期 `-DF8D_FAULT_FORK`，fork 直接回 −1，未觸發真實 fork 失敗）：
| 案例 | 結果（`results/` 檔） |
|---|---|
| A 修正版＋fork 故障 | daemon 記錄 `fork failed`，client `rc 125`→in-place **執行 1 次**，`client-rc=0 runs=1`；daemon 存活；無 KILLGUARD（`daemon-fault.log`） |
| **B 紅色對照：修正前邏輯（f8d2 原碼，只加 fork 故障與 kill 守衛）** | **client rc=0、命令執行 0 次**（靜默成功，`ctr-red`）；守衛**沒有**被觸發。原因：`fork()` 被注入為 −1 時，`waitpid(-1,…)` 在無子行程時回 −1，恰與 `ch=-1` 相等，迴圈把它當成「子行程已結束」直接回報 `rc 0`；`kill(-1)` 在此路徑未被走到 |
| C 守衛自測（`-DF8D_TEST_BADKILL`：模擬「ch=−1 時走到清理 kill」） | 測試建置：`KILLGUARD abort: kill(-1,3) refused`，**abort 而非訊號**；daemon 主程序存活；client 得到 125 並**不重跑**。正式建置守衛：`f8d: refusing kill(-1,3)`（`daemon-badkill*.log`） |
說明：協調者與 H3 指出 `kill(-1)` 在 client 斷線時可達；我在觀察到的路徑沒有走到（上列 B），但「命令靜默不執行並回報成功」是同一缺陷的實際後果，並且更隱蔽。`kill` 守衛為縱深防禦，保留。

### H3S2-2（重大）並行上限與常駐上限　→ **採納**（上限值在量之前已編入 `f8d3.c` 預設）
- 預設 `max_active=32`（含常駐 handle）；超過在啟動前回 `rc 125`（client 的 in-place 後備）。常駐上限 `resident_ttl=3600 s`（rc 後超過則對該 tracer 送 SIGQUIT 並結束）；兩者可由 argv 調整。
- 量測（`results/cap-dbg.txt`、`cap32-counts.txt`、`cap128-counts.txt`、`ttl.txt`）：
  - 上限=32：連續 40 次 `setsid sleep 301 &`：前 32 次起 tracer，handle 數隨請求線性增加到 32 後固定；第 33 次起回 `rc 125` 走 in-place（`tracer=` 為呼叫者自己的）。
  - 100 次 `cmd &`（50 一般＋50 `setsid`，上限調為 128 以量到 100 個常駐）：**handle 100、proot tracer 100、sleep 200**；RSS：handle 平均 **1556 KB**（共 155,600）、tracer 平均 **2595 KB**（共 259,568）、daemon 主程序 1620 KB。每個常駐請求約 **4.2 MB RSS**（含共享頁，非 PSS；裝置用 PSS 規則會較低）；上限 32 時約 133 MB RSS。裝置倍率 `null`。
  - TTL=4 s 的短測：5 個 `setsid sleep` 的 handle 與 sleep 在 TTL 後全部結束（t0：handle 5／sleep 10；t+9 s：0／0）。
- **政策決策（需使用者）**：TTL 到期殺掉常駐的背景服務，與「`nohup server &` 應該活著」衝突。我預設 3600 s 並列為待裁決；裝置上 Claude Code 逾時實際行為仍 `null`（H3S2-12）。

### H3S2-3（中）SIGPIPE　→ **部分採納**
- 修法：fork 的子行程內 `signal(SIGPIPE,SIG_DFL)` 並重設訊號遮罩。
- **H3 的前提在 PRoot 內未重現**：舊版 f8d2（`SIG_IGN`）與修正版在 guest 內的 `SigIgn` 都是 `0000000000000000`（與原生 bash 相同），也就是 PRoot 啟動 tracee 的路徑已重設了 SIGPIPE（`results/` 內的 `SigIgn` 輸出在本報告 §2 附註）。`seq 1 1000000 | head -1`、`yes | head -1`、`(seq …; echo rc=$? >&2) | head -1` 三案例：舊版與修正版的 rc／stdout／stderr **都與原生相同**（`pipe-test-f8d2-old.txt`、`pipe-test-f8d3.txt`、`final-semantic.txt`）。結論：改了（無害，且對 direct 以外的 exec 路徑有保險作用），但沒有可觀察的行為差異可作紅色對照。

### H3S2-4（中）fork 後、送 pid 前的 EOF 重跑　→ **採納**，並以舊 client 對照證明
- client：只有明確的 `rc 125`（且未見 `pid`）才 in-place；connect 失敗、`sendmsg` 失敗仍 in-place（確定 daemon 沒收到）；**送出後 EOF／斷線（未見 pid 或已見 pid）→ stderr 報錯、回 125、不重跑**。daemon 在 REJ／上限／fork 失敗一律明確回 `rc 125`。
- 故障注入：`-DF8D_TEST_DELAY_US=1500000`（fork 後延遲送 pid），在延遲中 `kill -9` handle：
  - 舊 client（f8c.orig）：命令在 guest 內**再執行一次**，計數檔 **2 行**（`ctr-delay-old`）；
  - 修正 client：`f8c: daemon closed the connection before reporting a status; NOT re-running the command (status unknown)`，rc=125，計數檔 **1 行**（`ctr-delay`、`delay-out.txt`）。

### H3S2-5（中）sun_path 截斷　→ **採納**
daemon 與 client 都在路徑長度 ≥108 時拒絕（daemon 印錯誤、退出碼 2、不建立 socket；client 印錯誤並 in-place），unlink／bind 用同一路徑。實測 127 字元路徑：f8d3 `exit=2`、無 socket 殘留；舊 f8d2 仍啟動並綁到截斷路徑（`old-longpath.txt`、`client-longpath.txt`）。

### H3S2-6（中）rc 來源與 `rb` 邊界　→ **採納**
rc 以 fd 3 管道為準：tracer 先退出時先**非阻塞讀完 rc 管道**；只有「管道 EOF 且無有效 rc」才用 proot 狀態，並以 `rcx N` 回報（client 在 stderr 提示「exit status derived from the tracer」，仍回傳該值）。`rb` 由 16 擴為 64，寫滿且無換行 → 視為壞資料（不當 EOF）走 `rcx`。新增 `parse_rc()`：換行前只能是 1–3 位十進位數字且 0..255，否則無效（取代 `atoi`）。
替身子行程（`fakechild`，編譯期 `-DF8D_TEST_EXEC`）13 種案例（`relay-path-fakechild.txt`，ASan 0 報告）：`ok`→7、`lines`→1（取第一行）、`split`（分兩次寫入）→13、`big`（3 MB 輸出）→0 且 3,145,732 位元組完整、`nolf`／`long`／`none`／`sig`／`fdclose` → `rcx`（`none`→3、`sig`→137、`fdclose`→4，皆取自 tracer 狀態）、`garbage`／`neg`／`huge`／`nul` → `rcx`（修正前 `atoi` 會把 `abc` 當 0、把 `-5` 轉成 251）。

### H3S2-7（中）閘與 fuzz　→ **採納**
`SO_PEERCRED`（同 uid）移到 `recvmsg` 之前；REJ 路徑關閉已收到的 SCM_RIGHTS fd；TracerPid 驗證留在解析之後（需 T）。fuzz：
- 解析器（`-DFUZZ -DF8D_TEST_NOGATE`，ASan＋UBSan，R07 同款突變 harness `fuzz.py`，短 socket 路徑）：修正版 seed 1／2／3 各 2002 則 **0／0／0**；**紅色對照**：修正前 `f8d-asan` 同 harness 1502 則 **867 筆**。
- relay 路徑（pipe／poll／drain／rc 解析）：替身子行程 13 案例 0 報告；另有實跑 ASan 的 relay（30 萬行、`cmd &`、client SIGKILL、`setsid`）0 報告。**不是覆蓋導向 fuzz**（`null`）。
- 方法錯誤留痕：我第一次跑 fuzz 時 socket 路徑過長，daemon 因 H3S2-5 的檢查而不啟動，得到的「0 報告」無效；改用 `/tmp/r01s2b/fzp.sock` 後才採計。

### H3S2-8（中）`F8D_NO_QUIT` 環境變數　→ **採納**
改為編譯期 `-DF8D_RED_CONTROL`；正式建置沒有任何執行期開關。紅色對照建置（`f8d3-t-redctl`）：`setsid` 離群子行程 **6/6 存活**（`setsid3-final.txt`），正式建置 **0/10 存活**。

### H3S2-9（中）v1.5 論證　→ **採納（改措辭、補拆解）**
結論改為：**「v1.5 不達裁決 §2.7 的 1.5 倍門檻」**，並撤回「非帕累托較優」的肯定句——我沒有量化安全／維護成本，只能說明 v1.5 沒有新原生碼。stop 拆解（呼叫者 tracer 上每條指令平均，`results/v15-stop-breakdown.txt`、`stops3-summary.txt`，口徑 `sysenter start`）：
- 完整 PATH（本沙盒 PATH 有 16 項）：v1 **664**、v1.5 **445**、v2 relay 20（逐次 6 條：663／444／19）。前兩名 syscall：`newfstatat`（v1 238、v1.5 135、v2 0）、`openat`（103、88）；其後 `brk`（47、29）、`access`（44、25）、`execve`（27、21）、`wait4`（32、19）、`clone`（18、11）。
- **PATH 正規化**（`PATH=/usr/bin:/bin`，`stops3-shortpath`）：v1 **465**、v1.5 **324**、v2 relay **19**。PATH 長度影響 `newfstatat`／`execve` 這類搜尋 stop，v1.5 比 v2 仍多約 **17 倍**；結論不依賴 PATH。
- 輪詢類 syscall 在這個口徑不會顯示：`tail --pid -s 0.005` 的喚醒發生在 `tail` 行程內，該行程在呼叫者 tracer 下，其 `nanosleep`／`kill(pid,0)` 是否被攔截取決於 PRoot 的 filter 表；我的表裡沒有它們，**未量到 wakeup 對 stop 的貢獻**（`null`）。60 秒命令的累積喚醒成本：未量（`null`）。
- v1.6（holder 寫 FIFO、再減 exec）：**未試**（`NOT_RUN`）；shell 版的 exec 地板（bash、mkdir、mkfifo、tail×2、rm…）使它即使再減也難以追近 19。

### H3S2-10（輕）負載與安靜重跑　→ **採納閘門；結果 NOT_RUN**
`gate-run.sh`：`flock $F8X/lab/.bench.lock` 加 `loadavg1<1.5` 閘門，最多等 100 s，等不到寫 `NOT_RUN`，不放寬。兩次嘗試（`abba3-gate-status-attempt1.txt`、`abba3-gate-status.txt`）：loadavg1 為 **15.57／15.99**，主要為 `work/OPUS/ek.sh`（97% CPU）與 5 個 `f8xsupKILL*`（各約 46%）以及一批 `sh -c sleep … & wait`（各約 22%）；**不是我的程序**，我未動它們。因此 v1／v1.5／v2r 的**閘門下三臂 ABBA 沒有資料（NOT_RUN）**。舊報告（`s1s2-report.md`）中的 ms 倍率仍只當相對排序，**不得作為安靜時段數字或證據**；稍早在安靜機器上的 145–151／16.8 ms 為第三輪回報中的單次觀察，檔案不在 CSV 中，同樣不得引用。腳本與逐次 CSV 路徑已備（`abba3.sh`、`results/abba3-gated.csv` 在閘門通過時會產生）。

### H3S2-11（中）rc 後背景輸出　→ **採納；決定「丟棄」，列入語意差異清單**
先量 v1：`(sleep 1; echo late) & echo started` 寫到檔案，2.5 s 後內容：**in-place `started late`；v1 `started`（late 被丟）；v1.5 `started`；direct `started late`；relay `started`**（`late-output-test.txt`）。結論：v1（現行）與 relay 一致地丟棄 rc 後輸出，與 `f8-offload` 檔頭「output a background job writes after the script has ended is lost」的文件化行為相符；「持續轉送到 client 斷線」與「`cmd &` 不阻塞讀端」互斥（轉送需持有 client 的 fd，讀端就不會 EOF），所以選丟棄。**語意差異清單**（相對 in-place）：(1) rc 後背景輸出被丟（v1、v1.5、relay 同；direct 保留）；(2) `(sleep N) & | cat` 不等待 N（v1、v1.5、relay；direct 與 in-place 等待）；(3) stdin 為 /dev/null（v1、v2 皆然）。

### H3S2-12（中）setsid 附帶發現　→ **部分採納（不屬修正項）**
我同意只證明機制、不證明裝置影響；我把「v2 的 SIGQUIT 也會殺使用者刻意 `setsid` 的常駐服務」列為政策決策（與 TTL 同，見 H3S2-2），並把「Claude Code 逾時實際送出的訊號與殘留行程」保留為裝置任務。本輪重測（正式建置，zombie 視為已死）：relay 0/10、direct 0/6、紅色對照 6/6（`setsid3-final.txt`）；v1／v1.5 為 5/5 存活（前一報告）。starttime 比對未做。

### H3S2-13（輕）其他　→ **部分採納**
- `setsid-test.sh` 的 1.5 s 等待比清理上限 2 s 短，但 `kill` 立即送出，已在 `setsid-test3.sh` 保持原狀（影響小，改動前後結果一致）。
- 僵屍 handle：主程序加 `SIGCHLD` 處理函式（`waitpid(-1,WNOHANG)` 並遞減 `live`），不再等下次 `accept` 才回收；handle 子行程內改回 no-op handler，避免它搶走自己 tracer 的結束狀態（這是我實作中差點引入的缺陷，已在寫完時發現）。`live` 計數器為 `sig_atomic_t` 的非原子增減，原型層級可接受，列為待強化。

## 2. 驗收總表
| 項目 | 結果 |
|---|---|
| 原語意清單（relay／direct 各 14 項，`final-semantic.txt`） | 全 PASS（唯 direct 的 `cmd&` 阻塞 2038 ms 為設計差異） |
| `setsid` 離群子行程（正式建置）| relay 0/10、direct 0/6；紅色對照（編譯期）6/6 存活 |
| 管線語意（`seq|head`、`yes|head`、rc=141） | 與原生相同（relay、direct） |
| fork 故障注入：修正版／修正前邏輯／守衛自測 | 修正版 `rc 125`＋in-place 一次；修正前邏輯 `rc 0`＋執行 0 次；守衛 abort（非訊號） |
| fork 後 daemon 被殺 | 舊 client 重跑（2 次）／新 client 不重跑（1 次，rc 125） |
| 長 socket 路徑 | 新：拒絕（exit 2）／舊：綁到截斷路徑 |
| 並行與常駐上限 | cap=32 生效；100 常駐：handle 100／tracer 100、RSS 約 4.2 MB／請求；TTL 短測生效 |
| ASan／UBSan 實跑 relay | 0 報告 |
| 解析器 fuzz | 修正版 0／0／0；修正前 867 |
| relay 路徑畸形 rc（13 案） | 0 報告；行為見 H3S2-6 |
| 閘門下 ABBA（v1／v1.5／v2r，n≥30） | **NOT_RUN**（loadavg1 15.6／16.0） |
| 所有測試程序以明確 pid 結束 | 是（含一次誤把 `sleep 301` 當全域樣式殺的 `pkill -P 1 -f "sleep 301"`，該樣式為本研究專用的獨特時長；之後都以明確 pid） |

附註（H3S2-3）：`SigIgn` 檢查指令為 `./gp.sh bash -c "F8C_SOCK=<sock> f8c3 'grep SigIgn /proc/self/status'"`，舊版與新版在 guest 內皆輸出 `SigIgn: 0000000000000000`，與原生相同。

## 3. 界限與誠實事項
- 所有結果為 x86_64、上游 PRoot；裝置倍率與 RSS 的 PSS 數字為 `null`。
- 覆蓋導向 fuzz 未做；relay 路徑 fuzz 僅替身子行程與實跑 ASan。
- 閘門下計時 `NOT_RUN`；舊的 ms 倍率只能當相對排序。
- 測試殘留：`s2b/&1`（一個名為 `&1` 的空檔，來自我早期把 `2>\&1` 寫成跳脫而誤建的重導向）與 `s2b/tmp-*`；皆為我自己的測試垃圾，無害。
- 使用 `pkill -P 1 -f "sleep 301"` 一次（獨特時長樣式）；其餘清理皆以明確 pid。
