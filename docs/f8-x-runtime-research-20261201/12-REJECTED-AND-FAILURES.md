# F8-X 淘汰與失敗紀錄

> 本檔把「沒有成立的東西」集中記錄：被淘汰的候選、被推翻或撤回的主張、工具錯誤與作廢的量測、流程上的失誤與限制。依專案證據紀律，錯誤版本**不抹除**：原檔保留在研究員報告、`rounds/` 與 [`evidence/session/f8-x/cloud-lab-20261201/`](../../evidence/session/f8-x/cloud-lab-20261201/README.md)。各條目的完整理由以原文為準。

## 1. 淘汰、延後或 HOLD 的候選（Fable 裁決）

完整表與重開條件見 [`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md) §6 與 [`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) §4。摘要：

| 狀態 | 方案 |
|---|---|
| **淘汰** | 自製 NCL inotify daemon（R02、R05 兩份）；影子 index＋同步戳＋白名單；CA-5 階段 2（路由器）與階段 3（libc 站點分派）；暖 tracer／shard 池（H-WARM）；ld.so 預連結／靜態連結（H-PRELINK）；NPU（H-NPU）；長任務遠端卸載作為架構（H-REMOTE） |
| **永久關閉** | CA-6 AVF／Gunyah VM（韌體只開受保護 VM；重開條件：該 getprop 變 `true`） |
| **維持 NO-GO** | USER_NOTIF 全面取代 ptrace、proot-next 移植（裁決後雲端實測：單 tracee `git status` 1.40×，未達凍結門檻 1.5×；關掉 git 的平行 lstat 後 0.92×、stat 微基準 0.86×，即 1.4× 來自 git 多執行緒而非單 stop 變快；4 tracee 同一 supervisor 1.96–1.99×，與「只利於多 tracee」一致；對上游比較，對現役 fast9+09c 只會更小；`cloud-lab-20261201b/R07-pnext/`） |
| **HOLD** | CA-1N 原生簿記 git（拒絕清單式安全閘維護成本無界） |
| **延後** | CA-2 作為建置項（git 內建 fsmonitor 只允許使用者自行 opt-in） |
| **不在本決策** | CA-3 遷移器、F13 退場 |
| **撤銷架構身分** | CA-7 顯示（上限約 0.04 核；顯示線已暫停） |
| **降為雜項或縮限** | heap 模擬移除（H-NOHEAP，約 0.1%）；Python fork-server 泛化（5 個已驗證缺陷） |
| **不列** | O10 上游投稿；sparse-checkout（改變使用者語意） |
| **不採用為依據** | H-O8（Gunyah EL2 IPI）作為外推依據；七人 Borda 排序作為決策依據 |

## 2. 被推翻或撤回的主張

### 2.1 Opus（首席研究員）

| 主張 | 結果 | 依據 |
|---|---|---|
| O1「同核配置可砍掉大半 stop 成本」，作為主槓桿 | **削弱為條件式**：雲端跨核成本主要是 IPI 虛擬化；綁忙核慢 1.38×；P1 後邊際 2.5–19% | R03 第二輪；[`OPUS-ROUND2.md`](rounds/OPUS-ROUND2.md) |
| `wait_task_inactive()` 解釋自旋矛盾 | **部分推翻**：只多 0.3–1.3 µs | R03 第二輪 |
| 「減少 stop 次數在 P1 後更值錢」；NCL 672 → 28.7 ms 可用於決策 | **基準錯置**：倍率是對沒有 fast path 的上游 PRoot 量的 | Fable §2.2 |
| CA-2 第三順位、CA-1N 第 3′ | 兩者都移出建置集合 | Fable §8 |
| CA-1 以 fd 直通為核心 | 改預設 relay（直通讓 `cmd &` 阻塞 3005 ms） | Haiku H3 F-2；Fable §3 |
| O10「tracer 死後孤兒 tracee 空轉吃滿 CPU」 | **未重現的單次觀察**，不引用 | [`OPUS-ROUND3.md`](rounds/OPUS-ROUND3.md)；Fable §2.8 |
| ↳ **更正（裁決後）**：上一列的降級本身是錯的 | **雲端重現 16／16**：O10 第一次嘗試（08:43）1 個、O10 重複實驗 KILL 臂（09:28）5 個、EXITKILL 基準版測試（10:27–10:32）10 個失去 tracer 的 tracee，全部 `TracerPid=0`、`Seccomp=2`、狀態 R，各吃約 0.25–1 顆核，直到 10:39 被結束。當初判為「未重現」是因為空轉偵測腳本比對引數而非 pid（下表工具錯誤），偵測本身失效 | [`rounds/OPUS-POST-VERDICT.md`](rounds/OPUS-POST-VERDICT.md) P5；`evidence/session/f8-x/cloud-lab-20261201b/OPUS/` |
| O9「git 2.55 內建 fsmonitor 跨 PRoot 邊界 282 → 21 ms」作為強證據 | **降級**：用的是宿主建置的 git 2.55，不是 Ubuntu rootfs 的 git；單一情境 | Haiku 第二輪 |
| O9「daemon 停止後 git 自動退回完整掃描且結果正確」（不應變對照） | **不成立**：`core.fsmonitor=true` 時 `git status` 會自動重啟 daemon，那一步其實有 daemon 在；正確性證據只剩 1 情境的一致性比對 | [`rounds/OPUS-POST-VERDICT.md`](rounds/OPUS-POST-VERDICT.md) P1 |
| 「PRoot 吞 SIGSYS」稱根因 | 措辭改為「原始碼定位的機制＋雲端重現；裝置未驗」 | Haiku H4-07 |
| 2.1× 的來源 | 與 R03 的 1.58–1.70× 分開列（兩種配置） | Haiku H2-02 |
| 雲端無法驗證 fake-chroot-ng（「只支援 AArch64，雲端跑不了」），只能用替身 | **撤回**：使用者指出，可用 ARM64 交叉編譯加 qemu 做部分功能驗證。上游 DESIGN.md 寫的建置與測試方式正是如此，只有 seccomp 行為與效能要在手機量。已補做 | `cloud-lab-20261202e-chroot-ng-qemu/` |
| App Installer「跟我們的研究無關」（對話中的說法） | **撤回**：它含 chroot-ng 的固定版本、裝置能力探針與安裝前驗收流程，已納入 DP-FCNG | `device-packs/README.md`（DP-FCNG 節） |
| fake-chroot-ng「沒提 git、node、Electron 能不能用」（只讀了 README 就下結論） | **更正**：上游 STATUS.md 列出已在 Android 實機驗證 git HTTPS clone、gcc、Go、cgo、Alpine `apk`；node 與 Electron 確實沒有列 | 上游 `docs/STATUS.md` |

### 2.2 研究員

| 來源 | 撤回或被推翻 | 原文 |
|---|---|---|
| R01 | heap 模擬移除降為雜項；暖 shard 池撤回；200 ms 原歸因於 stop 成本 → 實為編舞與輪詢；「靜態連結＝少 stop」撤回 | [`R01-FINAL.md`](reports/R01-FINAL.md) §7、[`R01-r07-cross.md`](rounds/R01-r07-cross.md) |
| R02 | 負向 ENOENT 記憶化（推翻）；ld.so 預連結（推翻）；暖 tracer（推翻）；zygote 37×（降級）；`resolve()` <0.3 µs（撤回）；NCL 第一輪 12/12 PASS（部分作廢：沒走到增量路徑）；同核為 git 主槓桿（削弱） | [`R02-FINAL.md`](reports/R02-FINAL.md) §7 |
| R03 | 同核手機預期 ≤0.6×（降級）；深層 C-state 假說（雲端無支持）；find 同核比較（作廢：兩組指令不同）；「同核縮短 200 ms」（撤回）；「`PTRACE_CONT` 8 µs 即 H-O8 證據」（撤回為弱證據）；「派送中喚醒成本 <1%」（Haiku H2-01：單位錯誤，未乘次數，實為 14–22%） | [`R03-FINAL.md`](reports/R03-FINAL.md) §6；`04` H2-01 |
| R04 | 「PRoot glibc client 沒有 SysV shm 所以走 PutImage」（原始碼推翻）；「frame clock 由 RandR 決定」（雲端無法重現）；EGL kopper 立案（撤回）；Choreographer 重掛（降級） | [`R04-FINAL.md`](reports/R04-FINAL.md) §5 |
| R05 | NCL 泛用（撤回，只對 git）；遠端卸載損益點 ≳60 s（撤回，更正為秒級公式）；F13 可退場（Fable 否決） | [`R05-FINAL.md`](reports/R05-FINAL.md) §5；Fable §8 |
| R06 | libc 站點分派比 fast path 快（撤回）；H-IDLE（VM 上推翻）；`__xstat` 缺口影響日用程式（縮限）；透明層 NCL（撤回）；遠端卸載（無證據） | [`R06-FINAL.md`](reports/R06-FINAL.md) §6 |
| R07 | 靜態連結少 stop（撤回）；`/proc/self/maps` 是唯一原因（撤回「唯一」）；LR-1 啟動 stop 預算（降為設計備註）；請求率低 ⇒ 非 GIL（撤回）；Rust 是 daemon 效能首選（推翻）；「19×」（無法重現，改引 6.8–8.2× 與 21.3×）；記憶體安全只防可靠性缺陷（Haiku H4R2-04 推翻） | [`R07-FINAL.md`](reports/R07-FINAL.md) §7 |

### 2.3 原創性降級（Haiku H4、H6；Fable §9）

沒有任何候選可主張全球首創。CA-1 從「原創組合（窄）」再降為「既有技術的工程整合」（tgcompatd 已是同模式）；CA-4 的原創性撤回（DroidDeck 在同 SoC 已記錄）；CA-2、CA-5、CA-6、CA-7、O10 為既有技術或其重現。保留為原創的只有診斷與量測：派送成本拆解、`.l2s` 歸因到 `core.createObject=link`、uid 翻轉導致全量重算的量測。

## 3. 工具錯誤與作廢的量測

| 誰 | 錯誤 | 處置 |
|---|---|---|
| Opus | mechbench 一組未持量測鎖（`flock` 放在迴圈之後） | 標 `NOISY` 保留（`OPUS/o2-mechbench-NOISY-unlocked.txt`），持鎖重跑 |
| Opus | mechbench USER_NOTIF 監聽迴圈少算一次 `stat()`，造成卡住 | 改為輪詢＋完成旗標 |
| Opus | 自送訊號測試的變數未宣告 `volatile`，產生錯誤結果 | 修正並保留紀錄 |
| Opus | O6 原跑 6 格中 2 格因中斷 `NOT_RUN` | 不補成 0；O6 只作上限交叉核對 |
| Opus | O10 第一版把標記字串當 `sleep` 參數、`pgrep -f` 比對到自己；第二版 `pgrep -c` 把殭屍算成存活；空轉偵測比對到引數而非 pid | 前兩版作廢（`OPUS/o10-exitkill-first-attempt-INVALID.txt`），以排除殭屍的第三版每臂 n=5 重做 |
| Opus | 比較矩陣中位數表誤貼逐人評分列 | Haiku H1R2-2 抓到；以 `aggregate_matrix.py` 輸出重寫並加更正註記 |
| Opus | O9 腳本在「停止」對照後留下自動重啟的 fsmonitor daemon，常駐約 80 分鐘未被察覺 | 撰寫 ET-11 探針時發現；以 `fsmonitor--daemon stop` 正式停止並拿掉設定；重現存 `OPUS-POST/o9-respawn.*` |
| Opus | 合併 S4b 後重跑 R03 的離線測試時漏複製 `f8x-guard.orig.sh`，測試卡住超過 120 s | 以工具停止背景工作；殘留的測試 shell（pid、指令列已記錄）收到 TERM 後自行結束；補檔後重跑 0 失敗 |
| Opus | 第一輪 t1–t3 原始檔未收進證據 | Haiku H1R2 指出；補收 `OPUS/lab/` |
| R01 | `strace -k` 普查漏處理 `<unfinished>`；noheap 把 filter 條目改成終止符；`strace -f` 無法追蹤 PRoot 的 tracee（計數作廢）；`setpriv` 實驗因目錄權限失敗；一次無作用的 `pkill -f` | 皆已修正或作廢並留痕；之後一律用明確 pid |
| R01 | 第一版 fuzz 訊息組裝多一次切片 | 修正後才開始計數 |
| R01 | S1／S2 第一版 `setsid` 測試以 `$!` 殺了背景 subshell 而非 client，且把 zombie 算成存活；socket 路徑超過 108 字元被截斷 | 第一版作廢，以 `setsid-test.sh` 重做；截斷兩端一致仍可用，偽造 T 測試改短路徑 |
| R01 | S1 計時期間其他代理的 CPU 負載使 loadavg1 約 7–8（量測鎖擋不住沒持鎖的負載；後查主因是 Opus 的孤兒 tracee） | 毫秒值標 `NOISY`；孤兒清掉後以 loadavg1 < 1.5 閘門重跑（`cloud-lab-20261201b/S1Q/`）：v1 141.7、v1.5 106.0、v2 17.4 ms（p50，各 n=30），v1.5／v2 = 6.1× |
| Opus | **程序衛生**：O10 與 EXITKILL 測試只清掉帶標記的 `sleep`，沒清它們的父行程 `sh`／測試程式；16 個孤兒 tracee 空轉最長約 2 小時，把共用機器的 loadavg 推到 7–16。R01 S1 計時被標 NOISY、S2b 的安靜時段重跑記 NOT_RUN，主因是這批孤兒（R01 報告原把負載歸給「其他代理」，其中這部分是 Opus 造成） | R01 回報後於 10:39 UTC 以明確 pid、核對啟動時間後結束；證據 `cloud-lab-20261201b/OPUS/orphan-spin-evidence.txt`；請 R01 在負載降下後重跑 |
| Opus | DP-EXITKILL 第一版 runner 用 `read -d ''` 讀 `/proc/<pid>/cmdline`，只讀到第一個 NUL，存活數會恆為 0（紅色對照會被誤判為失效）；同一寫法也讓一次手動殘留檢查無效 | 寫完自查發現；改用 `mapfile -d ''` 並重查（無殘留）；另修 `CPPFLAGS` 引號與函式前環境變數賦值；雲端乾跑通過後才收錄 |
| R01 | S2 relay 原型 `fork()` 失敗未檢查（Opus 依程式碼推論「客戶端斷線時會 `kill(-1, SIGQUIT)` 廣播」；R01 以故障注入實測，**實際後果是靜默成功**：client 收到 `rc 0`、命令 0 次執行，因 `waitpid(-1)` 恰回 −1 與 `ch` 相等；kill 路徑在觀察中未走到，守衛保留為縱深防禦）；另無並行上限、SIGPIPE 忽略被子行程繼承、送 pid 前斷線會重跑腳本、socket 路徑截斷使 daemon 無聲退出（Haiku H3S2-1～8，H3S2-5 已重現） | S2 驗收項雖過，判為不可放行；S2b 修正中，測試以編譯期故障注入＋kill 斷言進行，不在雲端實際廣播 |
| R01 | 撰寫 P-CA1 任務包時曾打出一個不該有的 `rm -rf /dev/null`（被自動模式分類器擋下，**未執行**）；S2b 階段用過一次 `pkill -P 1 -f "sleep 301"` 這類樣式比對的批次結束（雲端，但違反「不用 broad kill」的精神） | 記錄於 `CA1-PACKS/packs-report.md` §5；後續一律以明確 pid |
| R01 | 乾跑找到 f8d3 的 SCM_RIGHTS fd 洩漏進 tracee（`recvmsg` 未設 `MSG_CMSG_CLOEXEC`，`cmd &` 被卡 2 s；S2b 的測試環境沒顯現）、v1.5 在行程群組 TERM 下永久卡住（hold FIFO 無讀端）、daemon 計數與 SIGCHLD 交錯、一個盲測（環境變數覆蓋使「daemon 不在」測試失效） | 全部在 `f8d4`／`ca1-gen.py` 修正；S1 的 v1.5 數字受此影響的部分在報告中說明 |
| R07 | S3 第一批修正版 9 格因 harness 自己的記憶體洩漏 OOM | 判 `INVALID` 並保留（`S3/R07-coverage-fuzz/v1/`），修 harness 後 12 組全部重跑；乾淨語料紅對照為事後增補並標明；雲端 FREEZE 未在 job 外記雜湊 |
| R02 | `shadow.sh` 把函式命名為 `tr` 遮蔽系統指令，無限遞迴約 60 個程序 | 以明確路徑 `SIGSTOP`＋`SIGKILL` 清除，改名；第一輪曾誤寫入共用 `lab/repo` 後自行清除（Opus 確認乾淨） |
| R02 | 未 refresh 的影子 49.8 ms 易誤讀為「影子較慢」；`uidtest.sh` 目錄權限失敗 | 前者重測為 28.7 ms；後者不採用，改 chown 模擬並標明 |
| R03 | find 同核比較的兩組指令不同 | 作廢 |
| R04 | rAF 記錄器儀器成本實驗 `NOISY` | 不作證據 |
| R06 | `cov_v1_missing64.c` 漏 `*64`；`stc.c` 緩衝重複排出造成 SIGSEGV；`svc_census.py` 只匹配 `w8`；`rg -c main` 無路徑引數卡住 | 皆在原檔或報告留痕 |
| Opus | **任務包來源錯誤（誤判，已撤回）**：以為 DP-EXITKILL v1／v2 用的 git 標籤比現役 zip 多了上游 `6c8b9ad`（P7），據此寫了 `f8d5`、補丁 16 與 v3。**手機審閱（PR #77）證實 zip 本來就有 `6c8b9ad`**；首輪的 SIGPIPE 差異來自 `termux-bg-run` 讓測試環境阻擋 SIGPIPE；而補丁 16 用 `patch --batch` 套用時會被反向套用，靜默移除現役的重設。Opus 沒核對 zip 內容就接受「忽略」的解讀，又用移除 `6c8b9ad` 的替身 zip 驗證，兩個應紅對照都建立在同一個錯誤前提上 | P7、P8 撤回（原文保留），`f8d5`、補丁 16、`S16` 撤回；啟動器 v3、EXITKILL v4（`--forward`）、提案 A 只留 15（P10）；雲端核對 `cloud-lab-20261201c/PR77-VERIFY/`；首輪證據加 `dp-ca1b-20261201/CORRECTION-20261201.md` |
| Opus | 手機建議的修法 (a)（以 Python 清空遮罩後 `execv`）照字面寫，會讓 runner 改成**忽略** SIGPIPE，因為 Python 啟動時會忽略 SIGPIPE 與 SIGXFSZ，而且會跨 exec 保留 | 雲端實測發現（`PR77-VERIFY/sig.txt` B 段）；v3 啟動器在 exec 前重設，並加「仍阻擋或忽略就拒絕開跑」的檢查與應紅對照（P11） |
| Opus | 任務包 v1 在手機上的工具缺陷 1–5（溫度 trip 點、電池路徑、DP-GITCFG 以祖先行程辨識 Claude、`read` 錯誤訊息、`termux-bg-run` 只收一個路徑；見 `evidence/session/f8-x/DEVICE-RUN-20261201.md`），雲端乾跑都沒抓到 | 首輪判決不改；修進任務包 v2（[`device-packs/README.md`](device-packs/README.md) 修訂紀錄），各附離線測試 |
| Opus | `f8d5` 雲端驗證前三輪其實都在原地執行（`CLAUDE_PROJECT_DIR`、PRoot 內相對 `AF_UNIX` 路徑、tracer 缺 `PROOT_L2S_DIR` 被 daemon 依規格拒絕） | 以「guest 的 TracerPid 不等於呼叫端」判定；三份結果標 `INVALID` 保留（`cloud-lab-20261201c/F8D5/`），修正環境後重做 |
| Opus | 以 `setsid` 啟動 daemon 時 `$!` 指到已結束的父行程，`kill $!` 沒結束 daemon；模擬來源樹上誤用 `git stash`，讓補丁 15＋16 的第一次套用測試對到乾淨來源 | daemon 以 pid 結束（留下一個不吃 CPU 的殭屍）；來源樹還原後重測（P9） |
| R01／Opus | `f8d4` 的 `recvmsg` 之後少了 `buf[n]=0`：R01 寫 CA1 任務包時（雲端乾跑 B6，加 `MSG_CMSG_CLOEXEC` 那次），這句被併進行尾註解。Opus 收錄與審閱時都沒有發現；而 S3 fuzz 測的是更早的 `f8d-fixed`，`f8d4` 從未被 fuzz 過 | 2026-12-02 寫 `f8d6` 時發現。逐行檢查後確認：現行解析的每一步都有長度界限（4 個 NUL 必須落在 n 之內、`elen` 不得超過剩餘長度、`split0` 以長度切），所以沒有越界讀取，手機的 DP-CA1B 結果不受影響。`f8d6` 已恢復；ET-04 也對 `f8d4` 補跑 fuzz（`cloud-lab-20261202-hardening/ET04-FUZZ/`），但 ASan 本來就偵測不到這類棧內未初始化讀取 |
| Opus | **`f8d6` 的身分閘可被 comm 偽造**：`peer_tracer()` 沿用 S2b 起的 `strstr(sb,"TracerPid:")`，沒有錨定行首。同 UID 的程序把 comm 設成 `TracerPid:<pid>`，Name 行就會先被命中（`f8d4` 起就有）。Opus 的雲端審查沒抓到；第一次 ET-04 的 harness 假 status 只有 `Name:\tx`，comm 不受 fuzz 控制，也沒有「閘被繞過」的判斷，所以「0 報告」不涵蓋這類問題 | 手機審查（PR #81）實證，PR #82 修正（錨定 `"\nTracerPid:"`）。雲端再核對：端到端冒充測試中，修正前 daemon 執行了冒充者的指令，修正後回 `rc 125`；ET-04 第二次重跑改用 harness v4（comm 由 fuzz 控制，加身分檢查），見 `cloud-lab-20261202b-f8d6fix/` |
| Opus | **client 在拒絕路徑被 SIGPIPE 殺掉**：daemon 在讀請求前拒絕（記憶體閘、並行上限）並關閉連線時，`f8c3` 若之後才 `sendmsg`，會以 rc 141 結束，指令沒有執行（雲端 36/40、19/20）。並行上限這條路徑從 S2b 就有，只是從沒被觸發；記憶體閘讓它浮現。另外，第一次加固時「記憶體閘 1 GB → 拒絕、原地執行」只跑了 1 次，碰巧成功，結論下得太早 | `f8c4` 改用 `MSG_NOSIGNAL`（40/40、20/20，每次剛好執行一次；強制競爭的紅綠對照 40/40）。第一次加固的證據目錄新增更正檔，原檔不改 |
| Opus | B2 雲端驗證的 G5（SIGPIPE）量錯兩次：第 1 次在指令結束後才讀 tracer 的 `/proc`，tracer 已經不在；第 2 次讀 PRoot tracer 的 `SigIgn`，但 PRoot 自己會忽略大部分訊號，看不出 daemon 傳了什麼。兩次的應紅對照都沒有紅 | 兩次都判 INVALID 並保留輸出；第 3 次先在原生端確認 strace 會原樣傳遞訊號處置，再改用 strace 當 tracer，紅綠對照有效（`cloud-lab-20261202c-rust-b2/behaviour/`） |
| Opus | F3 用 `kill -SEGV` 結束 Rust 的 handler：Rust 執行期裝了 SIGSEGV 處理器，不是 guard page 引起的 SIGSEGV 不會結束程序 | 改用 SIGABRT（`panic=abort` 的實際當掉方式）重量，SIGSEGV 的行為照實記錄 |
| Opus | DP-FCNG 乾跑：用 `sed` 拿掉 `-xdev` 時，替換文字裡的 `#` 與分隔符衝突，指令失敗，第一批乾跑用的是舊腳本；相容性檢查回報的是 `tr` 的結束碼（永遠 0），所以「B 沒有相容性失敗」不成立；L2S 目錄放在 rootfs 外，guest 看不到硬連結的目標 | 三處都已修正，四種替身以最終版腳本重跑，新增「相容性失敗」的應紅對照（`cloud-lab-20261202d-packs-dryrun/`）。第一批輸出不發布，只在此留痕 |
| Opus | DP-CA1B 乾跑的雲端替身 `run-copy-l2s.sh` 少了 `"$@"`：參考原版時用 `cut` 截斷了顯示，看不到最後的 `"\$@"`。結果 PRoot 沒收到指令，開了預設的 `sh` 讀 stdin，第一次乾跑全部空跑；我起初誤判成上游 PRoot 的問題 | 第一次 attempt 判 INVALID 並保留（`ca1b-f8d7/invalid-attempt/`）；補上 `"$@"` 後重新凍結並完整重跑。卡住的那支測試 tracer 是我自己啟動的，已依 pid 結束並記錄 |

## 4. 流程失誤與限制

| 項目 | 說明 | 處置 |
|---|---|---|
| 獨立性 | Opus 的 t1–t3 放在共用 `lab/`，研究員可見 | 第一輪相同發現只算「可能的獨立重現」 |
| 寫檔被拒 | Haiku H1、H2、H4 第一輪的寫檔被工具拒絕（Fable 的兩個檔案寫入成功） | 原文以訊息交付，由 Opus 收錄；收錄處註明 |
| proot-next 建置 | R07 嘗試建置 proot-next 被權限分類器拒絕（兩次）；使用者在選單授權後子代理仍被擋，Opus 也無法代為修改權限設定（同樣被擋） | **未繞過**；最後由使用者切離 Auto 模式、逐步親自核准後完成 |
| R07 | pnext 的 `bench.py` 缺 `git4p` 分支，改一行並重算雜湊；`stat4a` 持量測鎖約 10 分鐘，超過自訂的 5 分鐘 | 皆在 `FREEZE-AMENDMENT-1.md` 與報告留痕；之後每次只跑 2 個區塊 |
| R02 排序不一致 | R02 最終報告兩處排序不同 | 矩陣保留原文並註明，Borda 以最終回覆計 |
| 語言政策編號 | LP-3／LP-4 在 R07 報告與假說庫、矩陣中相反 | 裁決與後續文件一律用描述性名稱 |
| CA-4 門檻三處不一致 | 成本模型 >0.6、假說庫 >0.85、R03 <1.25× | S4 統一為單一判決量；Haiku H2 複核（H2S4-1～18）後 S4b 改為三態：≥1.25 GO、1.10–1.25 INCONCLUSIVE（不永久關閉）、<1.10 NO，並加 σ 規則 |
| S4 燒核格的判別力 | 燒核同時維持高頻與阻止閒置，無法區分 H-FREQ 與 H-IDLE；只量一次、排在最後；無升頻檢查 | Opus 審閱提出、Haiku H2S4-1～4 確認；S4b 加 cpuidle 計數、freq-only 對照、`pipepp` 燒核前後、升頻檢查、每輪交錯 |
| 統計力 | 主判準 1.25 在 4 輪下，真實 1.15 的通過率 0–12%，卻會永久關閉 D3（Haiku 模擬） | 灰區＋先導 attempt 估 σ 後凍結 `ROUNDS`（S4c 完成） |
| CA-1 計時只存彙總 | 五個計時檔只有一行 `n=20 min/p50/p90/max` | S1 要求保存逐次樣本 |
| 修正後 daemon 未入證據 | 證據目錄只有修正前 `f8d.c` | 已以新檔案補收：[`S3/`](../../evidence/session/f8-x/cloud-lab-20261201/S3/README.md) |
| 修正前 ASan 日誌過大 | 1.7 MB 與 2.0 MB，超過收錄上限 | 只收計數、原檔 sha256 與第一份報告摘錄；兩份日誌各對應哪個 seed 未留存 |
| 治理 CI | PR #73 合併後 CI 報「checkout does not match the pull request base」 | 合併 `main` 後重跑通過 |
| 斷鏈 | `rounds/`、證據目錄等連結多次寫錯 | 每次提交前以治理腳本檢查並修正 |
| 雲端驗證的前提 | 標籤版 PRoot 已重設 SIGPIPE，無法重現手機的洩漏，`f8d5` 在它上面驗不出差別 | 以「標籤移除 `6c8b9ad` 再加 01–09c」的模擬來源驗證，並確認它和手機一樣洩漏；只代表雲端模擬，不是手機實測 |
| 雲端替身的風險 | 用「移除 `6c8b9ad`」的替身重現手機現象，等於先假設了成因；替身行為和手機一樣，不代表成因一樣 | 之後先核對手機上的實際輸入（如 zip 內容與雜湊），再造替身；替身結果一律標示前提 |

## 5. 本研究**沒有**做的事（避免被誤讀為已驗證）

- 沒有任何手機實測；沒有建過 `fast9+09c`、fast path 或任何 ARM64 版本；所有 PRoot 數字都是上游 x86_64 版。
  - **2026-12-01 更新**：上面一句描述的是雲端研究結束時的狀態。之後手機已依使用者授權跑完首輪任務包（`evidence/session/f8-x/DEVICE-RUN-20261201.md`）；雲端數字仍然只是雲端數字。
- 沒有部署、沒有改現役檔案、沒有碰 Stable `:1`、沒有重跑任何凍結 cell。
- 沒有做斷電／crash 測試（`createObject=rename` 在 f2fs 上的原子性）。
- 沒有量「工具時間占整個 agent 回合的比例」；CA-1 對使用者可感時間的改善可能只有個位數百分比（`null`）。
