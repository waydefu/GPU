# F8-X Haiku 補充研究與反證報告（第一輪＋Opus 處置）

> 四位 Haiku 5.5 獨立反證（H1 引用與數據、H2 基準與統計、H3 邊界條件與紅線、H4 原創性與替代方案）。H3 原文：[`rounds/HAIKU-H3-round1.md`](rounds/HAIKU-H3-round1.md)；H1、H2、H4 的寫檔被代理工具拒絕，改以訊息交付全文，本檔逐條收錄其反證與 Opus 處置（未改寫判斷，只濃縮文字）。嚴重度依 Haiku 原判。處置：`接受`（已修正，列出修正位置）／`部分接受`／`反駁`（附證據）／`待手機`。致命反證：**0 條**。

## H1｜引用與數據核對（核對 28 項成立，8 項反證）

| ID | 反證 | 嚴重度 | 處置 |
|---|---|---|---|
| H1-1 | 成本模型「11,043 → 283」混用 STEP1（`-v 5` 停數 11,049 → 1,682）與 STEP1C（trapped calls 474 → 283）兩種口徑與階段 | 重大 | **接受**：[`06-COST-MODEL.md`](06-COST-MODEL.md) §2 已改為分階段列出 |
| H1-2 | 「四路 0.608× 根因為單一 GIL」：比較同時改了行程模型、PRoot vs 原生、工具版本，未分離 | 重大 | **接受**：事實表 D 節改為「推測」 |
| H1-3 | 「每 stop 30–38 µs」：SPIN-01 原文約 30 µs（31／63／67 µs），38 找不到來源 | 輕微 | **接受**：改為 30–34 µs |
| H1-4 | 62.8 µs 是 2026-09 `proot-fast2` 的數字，不是現役 | 輕微 | **接受**：事實表加註 |
| H1-5 | R03「跨核 29.5 µs」其實是未綁核那行；跨核五次為 28.3–30.9 µs | 輕微 | **接受**（R03 最終報告原文保留，此處更正） |
| H1-6 | R03「各綁不同核 1.46×」：E10 平均比 1.47、中位數比約 1.49 | 輕微 | **接受** |
| H1-7 | 0.6 ns/px 屬 GL-PRESENT-01 的 glx 擬合（vk 0.22），不是 GL-PRESENT-03 | 輕微 | **接受**：事實表 E 節更正 |
| H1-8 | 事實表 E 節 69 µs、89%、2.7–5 ms、rAF 16.7、RTT 68–95 ms 未定位到原檔行號 | 無法判定 | **接受**：事實表 H 節標為未驗證引用 |

H1 確認成立（節錄）：R01 CA-1 v2 16.8 ms／基線 145–151 ms／in-place 4.3 ms；R02 672 → 28.7 ms、diff 505 → 22 ms；R05 987 vs 613 ms、原生 134 vs 128 ms、`.l2s` 1054 → 0；R03 1.58／1.70×、IPI 13.7–15.5 µs、綁忙核 1.38×；**Opus O1 全組數字（643／304／617／605／293／944 ms、CPU 714 → 297 ms、mechbench 表）**；Step 0、P1、Stage 7.3 引用；`null` 與推導標示抽查正確。

## H2｜基準測試與統計方法（重大 6 條）

| ID | 反證 | 嚴重度 | 處置 |
|---|---|---|---|
| H2-01 | R03「派送中喚醒成本 <1%」單位錯誤：未乘次數；R01 量到 f8-offload 包裝器 539 個 sysenter stop × 2 次喚醒 × 13–20 µs ≈ 14–22 ms（雲端 p50 101.5 ms 的 14–22%） | 重大 | **接受**：成本模型 §5 第 2 點；CA-4 與 CA-1 交互改列待測（在 CA-1 v2 下此項自然縮小） |
| H2-02 | 「git status 同核 2.1×」誤歸因（R03 只有 1.58–1.70） | 重大 | **部分反駁**：2.1× 來自 Opus O1（`o1-placement.json` 643.0 ÷ 303.5 = 2.12×；`t1.json` 2.13×），H1 第 13 項已核對屬實，與 createObject 無關。**接受**兩個來源分開列：[`02-BLIND-SPOTS.md`](02-BLIND-SPOTS.md) BS-01 已改 |
| H2-03 | DP-01 凍結判準缺陷：門檻文件不存在、腳本不核對門檻、selftest 失敗只 WARN、綁核失敗靜默略過、mech 未交錯、只 2 輪、原生對照無交錯 | 重大 | **接受**：`dp01-run.sh` 已修（FREEZE key 檢查、selftest 失敗即停、INVALID 標記、mech／工作負載皆 ABAB、預設 4 輪、原生對照輪轉）；新增 [`device-packs/dp01-FREEZE.template.md`](device-packs/dp01-FREEZE.template.md) |
| H2-04 | device-packs 與雲端 mechbench 版本不一，研究員所用版本未標明 | 中 | **接受**：收錄雲端證據時記 SHA-256 與對應版本 |
| H2-05 | R01「`tail -s 0.05 → 0.005` 101.5 → 75.9 ms 可直接消去」：未交錯、範圍重疊、未存逐次樣本 | 重大 | **接受**：降為「待驗證」；CA-1 v2 本身去掉輪詢，不依賴此數字 |
| H2-06 | R03 E6／E6b：JSON 未存指令、原生綁核也慢 1.37×、持鎖無檔案佐證 | 中 | **接受**（方向成立，H2 也確認反序一致）；手機版要求逐次樣本與鎖紀錄 |
| H2-07 | R03 E6c `git grep` 各組 exit 1（無命中），1.40× 不應引用 | 重大 | **部分接受**：無命中的 `git grep` 仍完整掃描，作為同工作負載的對照並非無效；但 R03 以 `-i` 忽略 exit code 未說明，降為 `NOISY`，不再作為證據引用 |
| H2-08 | Step 0 倍率是兩輪合併比；spawn50 逐輪 4.6／2.9× | 輕微 | **接受**：事實表註明 |
| H2-09 | Step 0「程序建立不是重點」是跨二進位比較，同一 bionic bash 在 PRoot 內慢 3.5–4.6× | 重大（對既有結論） | **接受為既有證據的勘誤候選**：凍結證據不改，記於本檔，供日後勘誤檔引用 |
| H2-10 | 版本混淆：Bionic 組不受影響，Ubuntu 組不可與之相減；JSON 0.669× 歸因未解 | 中 | **接受**，維持開放 |
| H2-11 | R02「暖 exec-server 零增益」過強（差 <6%、n=10）；冷開 5 ms 未見原始檔 | 輕微 | **接受**：改寫為「未觀察到可測增益」 |
| H2-12 | R01 noheap 無紅色對照 | 中 | **接受**：不量化，維持雜項 |

H2 確認成立：Step 0 比值可由原始 JSON 重算；R03 E11 spawn 迴圈同核 1.64×（n=40）是最乾淨的同核證據之一；R01 createObject 1.6× 有原生紅色對照；R02 差異測試 12/12 與兩個紅色對照有效。

## H3｜邊界條件、失敗模式與紅線（重大 8 條）

| ID | 反證 | 嚴重度 | 處置 |
|---|---|---|---|
| F-1 | CA-1 v2 殺行程群組清不掉 `setsid` 子行程（實測孤兒） | 重大 | **接受並深化（O10）**：對 PRoot tracer 送 SIGQUIT 可清除全部 tracee；SIGTERM／SIGKILL 不行；加 `PTRACE_O_EXITKILL` 可讓 SIGKILL 也清除（雲端驗證）。見 [`rounds/OPUS-ROUND3.md`](rounds/OPUS-ROUND3.md) |
| F-2 | CA-1 fd 直通改變背景工作語意：`cmd &` 讓讀端阻塞到背景結束（實測 3005 ms）；現行 f8-offload 不會 | 重大 | **接受**：列為 CA-1 必須裁決的語意差異（保留 v1「背景不持有呼叫者 stdout」或明文接受 in-place 語意） |
| F-3 | `core.checkStat=minimal` 會漏報同大小、`touch -r` 還原 mtime 的改寫 | 重大 | **接受**：CA-1N／CA-2 若依賴 minimal，須列為需使用者接受的風險；O9 的內建 fsmonitor 路線不需要 minimal（除非原生與 PRoot 交替寫 index） |
| F-4 | CA-1N 合格閘未涵蓋 `.git/info/attributes`、`core.attributesFile`、`GIT_CONFIG_*` 環境注入 | 重大（靜態推論） | **接受**：CA-1N 安全閘清單擴充，須實作與紅色對照後才可評估 |
| F-5 | 影子 index 下 split index 未重現失敗 | 輕微（負面結果） | 記錄 |
| F-6 | DP-01 README 宣稱 85 °C／42 °C 停止，但腳本未實作 | 重大 | **接受**：已實作溫度閘（讀不到即停，除非操作者明示） |
| F-7 | DP-01 原生對照用 `safe.directory='*'` 並對真 repo 跑 status（會寫 index） | 重大 | **接受**：改在 job 目錄的 repo 複本、`GIT_OPTIONAL_LOCKS=0`、不放寬 safe.directory |
| F-8 | `dp01-gen-runner.py` 把現役 tracer 全部環境變數寫入 `run-copy.sh`（可能含 token） | 重大 | **接受**：改為白名單＋排除疑似機密名稱；`run-copy.sh` 標為不得發布 |
| F-9 | DP-01 在 prime 核佔核可能干擾日常 Stable | 輕微 | **接受**：FREEZE 範本要求記錄 Stable PID；實機前確認 |
| F-10 | CA-3 遷移器單向、無並行保護、未 fsync | 重大（未驗） | **接受**：遷移前確認無 git 程序、先備份、加 fsync；實機演練前不得用於真 repo |
| F-11 | CA-5 轉發 `__xstat` 時丟棄 `ver`；aarch64 的 `_STAT_VER` 不同 | 輕微 | **接受**：轉發前驗證 `ver` |
| F-12 | 同意 R02 白名單必要 | — | 記錄 |

## H4｜原創性、先前技術與遺漏的替代方案（重大 6 條）

| ID | 反證 | 嚴重度 | 處置 |
|---|---|---|---|
| H4-01 | 同核是既有手段（gVisor 郵件列表的 CPU binding 估計），不應稱「架構槓桿」 | 輕微 | **接受**：改稱「既有技術的應用量測」 |
| H4-02 | CA-1 的 fork-server＋SCM_RIGHTS 為既有技術（Nailgun、zygote） | 輕微 | **接受**：僅「每請求新 tracer＋PRoot 隔離語意」標原創組合 |
| H4-03 | **git 2.55（2026-06）已內建 Linux fsmonitor daemon**，自製 daemon 可能重複 | 重大 | **接受並驗證（O9）**：原生側內建 daemon 可跨 PRoot 邊界服務 PRoot 內 git 2.55，282.4 → 21.3 ms，正確性一致；CA-2 改以上游內建為主 |
| H4-04 | SHA-256 物件格式 repo 的 index 尾碼是 32 位元組 | 輕微 | **接受**：同步戳長度依 `extensions.objectformat` 決定或拒絕 SHA-256 repo |
| H4-05 | `core.createObject=rename` 自 2009 年起存在 | 輕微 | **接受**：設定為既有技術；原創的是 PRoot 寫入路徑歸因與 `clone --local`／`cp -al` 新來源 |
| H4-06 | `checkStat` 為既有設定，量測為原創 | 輕微 | **接受** |
| H4-07 | O4「PRoot 吞 SIGSYS」稱根因超出證據 | 重大 | **部分反駁**：Opus 讀了 `src/tracee/event.c:832-870` 並以 DP-00 探針在雲端重現（PRoot 內 `handler_ran=0`、原生 `=1`）；**接受**措辭改為「原始碼定位的機制＋雲端重現；裝置未驗」 |
| H4-08 | zpoline 的對齊假設不適用 AArch64 | 輕微 | **接受**：AArch64 只引 ASC-Hook |
| H4-09 | H-O8 不應進入 CA-4 評分 | 重大 | **接受**：H-O8 只作待判假說；本機總表（PR #73）證實裝置在 Gunyah 下，但 IPI 是否被 trap 仍由 DP-IPI 判定 |
| H4-10 | R04 的 MIT-SHM fd 傳遞只在 Xvfb 驗證 | 重大 | **接受**：限縮為「Xorg／Xvfb 成立」，Termux:X11 待實機 |
| H4-11 | 社群已有以 glibc-runner 不經 PRoot 執行官方 Claude Code 的專案（二手） | 重大 | **接受**：列入 CA-6 證據（二手、未驗證）；P-C6c 以能否重現為判準 |
| H4-12 | 社群稱 Android 上巢狀 proot 會死鎖（二手） | 輕微 | **接受**：P-CA1 加巢狀檢查 |

遺漏的替代方案（H4 登記）：版本釘選的原生 Claude Code（glibc-runner，範圍大於 CA-1N）、git 內建 fsmonitor（已由 O9 驗證）、sparse-checkout（改變使用者語意，需決策）、`feature.manyFiles`／index v4（零風險設定，未測）、App 內純 Java 唯讀 status（只登記）。

重複研究（H4 登記）：NCL 兩組獨立實作（R02、R05，最嚴重）；createObject 三處量測；uid／checkStat 兩處；syscall 普查三次；Gunyah 探針三份任務包；200 ms 派送任務三份。處置：**接受**，最終實驗規劃合併為單一版本。

## 特派 Haiku：使用者試算表研究（H5–H8，使用者 12-01 追加）

> 對象：使用者的 Google 試算表「POCO F8 Ultra｜GPU 加速總工程進度與 Fork 研究追蹤」（私人文件；本節只引用分頁名、列號與摘要，不轉載原始列）。分工：H5 移植裁決 R01–R40＋同 SoC 外部數據；H6 候選索引與外部 Fork；H7 上游投稿與三張 11-29 分頁；H8 進度、效能數據與 Astra 重算。四位的寫檔都被代理工具拒絕，原文以訊息交付，以下為濃縮與 Opus 處置。

### H5｜同 SoC 外部數據與移植裁決

| ID | 發現 | 嚴重度 | 處置 |
|---|---|---|---|
| H5-1 | 試算表「深度研究｜移植裁決」R01／R07 引用的 DroidDeck 數字與原文逐格相符。DroidDeck 在**同 SoC SM8850**（Android 16、6.12.38、經 adb 量測）另有 CPU 放置表：stat 未綁 25.8 → 綁單核 14.0 µs（1.84×）、exec 750 → 370 µs；ptrace 未綁 15.5 vs 同核 6.2 µs；跨核同叢集 34–36 µs；原文明言「每次 trap 兩次跨核喚醒」「不要把 tracer 與 tracee 分開」 | 重大 | **接受**：H-PLACE 由「削弱」改為「**同 SoC 第三方手機證據支持；F8 自有裝置（app UID、Termux seccomp 下）待 DP-01 驗證**」；同核概念在本 SoC 已有先例，**原創性撤回**，F8-X 新增的只有雲端 IPI 拆解與「只用於 CLI shard」策略 |
| H5-2 | 15.5 µs vs F8 30–34 µs／stop 差距：最可檢驗的解釋是 F8 的 stop 多為跨核（DroidDeck 跨核同叢集 34–36 µs 同量級）；另有 adb vs app seccomp、Doze、量法差異 | 重大 | **接受**：DP-01 記錄 tracer／tracee 實際 CPU 與螢幕狀態 |
| H5-3 | DroidDeck 原文跨核自旋可降到約 20 µs，與 F8 SPIN-01「自旋無效」方向不同 | 重大 | **接受為待解矛盾**（H-SPIN） |
| H5-4 | DroidDeck 原文「同核 14 µs 中 tracer 工作約 8 µs」與 F8 事實表「stop 成本與 handler 工作量無關」衝突；成本模型又把 `c_hdl` 列為獨立項 | 中 | **接受**：成本模型以分項為準，事實表該句標為「SPIN-01 條件下的觀察」 |
| H5-5 | 重複：CA-1 daemon 與 Hybrid 2.0 已完成的 daemon 准入／frame 上限（R36、R37、7.5）；CA-1N 與 R38 `git_ro` 政策；CA-3 與 7.6／上游 L2S 修補；CA-5 與 R02／R04（stat shim）；CA-8 與 7.5 實測 PSS | 重大 | **接受**：CA-1 規格改為沿用 Hybrid 2.0 的准入與 frame 上限，原創性限縮到「每請求新 tracer＋SCM_RIGHTS 直通」；CA-8 以 7.5 實測為起點；CA-1N 併入 R38 政策並補 H3 F-4 的缺項 |
| H5-6 | O9 內建 fsmonitor 會在 `.git` 內建 IPC socket 與 cookie，與試算表 R21「不得自動寫 `.git`」及 `git_ro` 唯讀紅線衝突 | 重大 | **接受**：列為 Fable／使用者裁決題 |
| H5-7 | O10（EXITKILL）、O9、SIGQUIT 清 tracee、O4 原始碼定位、Gunyah 實查：試算表沒有，屬 F8-X 新增 | — | 記錄 |

### H6｜外部 Fork 與候選索引

| ID | 發現 | 嚴重度 | 處置 |
|---|---|---|---|
| H6-1 | CA-5 的行程內攔截已有多個先例：tedin7/pons（預載呼叫帶標記、seccomp 放行，stat 161 → 2.1 µs，作者自報）、neoproot（`libstatfast.so`，288.7 → 8.1 µs）、sylirre/fake-chroot-ng（AArch64、RET_TRAP→SIGSYS、無 ptrace） | 重大 | **接受**：CA-5 標「重現既有技術」 |
| H6-2 | 「USER_NOTIF ≈ ptrace」只對單執行緒 supervisor 成立；neoproot 裝置上 notify 96.6 vs ptrace 288.7 µs（約 3×），proot-next 以執行緒池服務 | 重大 | **接受**：結論加條件，執行緒池列為未量變數 |
| H6-3 | **selkies-project/proot-next：Rust 獨立重寫的 PRoot 替代品**（USER_NOTIF＋執行緒池，execve 等保留 ptrace；Android 未確認） | 重大 | **接受**：已轉交 R07 作 Rust 基準 |
| H6-4 | huntergdavis/termux-glibc-compat：原生 glibc＋每 UID socket 代理，Galaxy Tab S8+ 上 Steam 首視窗 58.3 vs 407.2 s（作者自報 6.99×，多項改動綜合） | 重大 | **接受**：列為 CA-6 的外部裝置級數據點（非 F8 量測） |
| H6-5～H6-10 | neoproot UML 後端（每指令 0.54–0.68 s）；tgcompatd 與 CA-1 同模式（不傳 fd）；neoproot 以 `/proc/<pid>/fd` 模擬硬連結；termux-x11 PR #1178 仍 open、lfdevs Mesa present-wait fence、tawc（替換顯示伺服器，未評估路線）；EXITKILL 無外部先例；Proroot「閉源」無來源 | 輕微～中 | **接受**，補入各候選的先前技術欄 |

### H7｜上游投稿與 11-29 複審

| ID | 發現 | 嚴重度 | 處置 |
|---|---|---|---|
| H7-01 | O10 EXITKILL 不應列為上游投稿候選（投稿政策：補丁至多一案、無授權不送出；觸發情境已因 phantom killer 關閉而縮小；未找到 termux/proot 既有 issue） | 重大 | **接受**：O10 只列為研究發現與本地強韌性補丁候選；上游投稿另案依政策 |
| H7-02 | O4 不應稱「根因已定位」並作為投稿依據 | 重大 | **接受**（與 H4-07 同處置） |
| H7-03～H7-06 | 試算表內部：UP-01a 門檻三版並存且後版較寬；UP-01a 未吸收 P01 HOLD（syscall 79 映射為 `PR_fstatat64`）；Hybrid 預設路數 2 vs 4 互斥；NOT_RUN vs PASS 狀態不同步 | 重大 | **轉交使用者**：屬試算表自身的一致性問題，F8-X 不修改試算表 |
| H7-07 | CA-3、O9 未進任何投稿／開源分頁；UP-07「不向 Git 提交重複功能」方向正確，O9 可作依據 | 重大 | 記錄 |
| H7-08 | 試算表的 P01／P05 要求兩台 Android、兩個核心族；F8-X 實機任務包只有單機；DP-01 未列入試算表的替代方案 | 重大 | **接受**：實驗規劃註明單機限制 |
| H7-09～H7-11 | 措辭與證據錨點重用等 | 輕微 | 轉交使用者 |

### H8｜進度、效能數據與 Astra 7.3 重算

| ID | 發現 | 嚴重度 | 處置 |
|---|---|---|---|
| H8-S | 試算表多處落後 HANDOFF（12-01）：缺 P1 LIVE 列；PR #56 仍寫 OPEN／部署 `6504b30`（HANDOFF：11-30 合併 `e43c868`、再部署 `838135b`）；「Codex CLI 尚未驗收」（HANDOFF：11-29 重測 PASS）；「R35 阻擋」與「R35 已處理」兩處矛盾；P2「stat shim」與已交付的 libf8fp 重複 | 重大 | **轉交使用者**（F8-X 不修改試算表） |
| H8-P | 效能抽查 24 項：15 完整確認、3 部分、1 倉庫無法判定（Stage 5 原始檔只在手機）、1 無來源（「常駐記憶體 +19 MB」）；7.4 的「原生 git grep 4.50×」是異載具比較，與 7.3 同載具 3.81× 並列未說明；0.638×（純 `_json.loads`）與 0.669×（ABBA 端到端）是不同量測 | 重大（口徑） | **轉交使用者**；F8-X 只引用 7.3 同載具數字 |
| H8-A | Astra 7.3 重算（`python3 -I` 讀公開 JSON）：15 個單工作負載的中位比、勝場、精確符號檢定與試算表一致；Holm 校正（m=16）後仍全部 <0.05；四路 0.608× 的 n=5 最小可達 p=0.0625，只能作描述性結論 | — | **確認**：F8-X 對 0.669×、0.608×、2.743× 的引用正確；0.608× 維持「描述性、成因推測」 |
| H8-N | 「下一步」與 F8-X 未對齊：CA-3 讓 F13 退場，試算表把 F13 列為現役保護項（衝突）；H8 認為 CA-1 會重寫已部署的 7.6 daemon 派送層 | 重大 | **部分反駁**：CA-1 改的是 f8-offload／f8-shard 的指令派送（Claude Bash 與簿記 git），不是 Hybrid 2.0 MCP daemon；兩者可共用准入與 frame 上限設計（見 H5-5）。F13 去留列為裁決題 |
| H8-Q | 未找到 `~/.local/bin/git` 改由 proot-fp 執行的明確授權句 | 需確認 | **已解答**：`evidence/session/proot/FASTPATH-P1-LIVE-20261201.md:3` 記錄使用者授權原話「完成後沒問題就上線，我用診所專案體驗」 |

## Haiku 第二輪（H1–H4；複核 Opus 處置、O9、O10、R07）

> H3 原文：[`rounds/HAIKU-H3-round2.md`](rounds/HAIKU-H3-round2.md)；H1、H2、H4 寫檔被拒，以訊息交付，以下為濃縮與處置。致命：0。

| ID | 反證 | 嚴重度 | Opus 處置 |
|---|---|---|---|
| H1R2-1／H2R2／H4R2-03c | O10「SIGKILL 後孤兒以 ENOSYS 空轉」在存檔中沒有證據；`o10b` 的空轉偵測器比對 args 而非 pid，不可能命中 | 重大 | **接受**：O10 改做 n=5／臂重複（`o10c-repeat.txt`：TERM 0/5 清除、QUIT 5/5、KILL 0/5、EXITKILL-KILL 5/5）；空轉降為未重現的單次觀察，不得作結論引用（`rounds/OPUS-ROUND3.md` 已改） |
| H1R2-2 | `07-CANDIDATE-MATRIX.md` §2 中位數表與彙整腳本輸出不符 | 重大 | **接受，Opus 操作錯誤**：上一版以正則替換時誤把逐人評分表的列貼成中位數表；已以 `aggregate_matrix.py` 輸出重寫並加更正註記 |
| H1R2-3／H2R2 | R07 的 f8-redline「約 19×（扣基線）」不可由原始檔重現；PRoot 原始比值 8.2×（未硬化）／6.8×（硬化），原生 21.3×；扣基線的結果對基線極敏感（15.7–27×） | 重大 | **接受**：LP-1 只引 6.8–8.2×（PRoot）與 21.3×（原生），「19×」不得作點估計；R02 的空程式比值 4.2× 只作下限 |
| H1R2-4～6 | simdjson vs serde 在小 payload 只差約 1.4×（300 鍵約 7×）；E1b 的統計量應註明三輪中位數；R05「6–19×」與「13–19×」同檔不一致 | 中／輕微 | **接受**，記錄於此 |
| H1R2-7 | R07 Rust fuzz 的 panic 數沒有存檔輸出 | 無法判定 | **接受**：LP-3 標「輸出未存檔」 |
| H1R2-8／H2R2／H4R2-02 | O9 正確性只有 1 個情境；PRoot 端執行的是宿主自建 git 2.55 而非 Ubuntu rootfs 內的 git；daemon 停止的對照不是會變紅的對照；trace 輸出未收錄 | 重大（證據強度） | **接受**：O9 降為「計時可信、正確性不足以採用」；trace 輸出已補收；Ubuntu rootfs 內實測與 ≥9 情境差異測試列為採用前提 |
| H2R2（H2-02 複核） | Opus 的部分反駁成立：O1 的 2.1× 可重現；H2 持鎖 ABBA／BAAB 重跑得 1.90／1.95×（同 O1 配置）；但 README 與第二輪簡報未註明配置 | — | **接受**：DP-01 README 已分列兩種配置（R03 無 `-l` 1.58–1.70×；O1 `-l` 1.9–2.12×） |
| H2R2 N1 | DP-01 在 job 內對 FREEZE 取雜湊，無法證明先凍結 | 重大 | **接受**：改為執行前在 job 外記錄雜湊，以 `F8X_FREEZE_SHA256` 傳入並比對 |
| H2R2 N3／H3R2 | CPU 溫度讀不到、電池讀得到時靜默放行 | 重大 | **接受**：任一感測器讀不到即停，除非操作者明示 |
| H2R2 N4 | 原生對照 n=6 檢定力不足 | 中 | **接受**：改 18 輪，FREEZE 範本要求 bootstrap 信賴區間 |
| H2R2 N5 | X26「應紅」只是單邊條件，沒有會變慢的陽性對照 | 中 | **接受**：新增 `wl-pos-burn`（自己的燒核程序佔用同核），未達 1.2× 變慢則整包 INVALID |
| H3R2 | DP-01 無執行時限與停止機制；仍用 prime 核且無 Stable 閘 | 中 | **部分接受**：已加 `F8X_MAX_SECONDS` 與 `<job>/STOP`；Stable `:1` 屬不同 app UID，本包無法自動檢查，維持 FREEZE 範本的人工步驟；prime 核是 H-PLACE 的測試配置，保留 |
| H3R2 | EXITKILL 的生命週期取捨（tracer 被殺時長駐程序一併被殺）；SIGTERM 仍不清 tracee | 重大（決策） | **接受**：列為 Fable／使用者裁決題 |
| H3R2 | O9 內建 daemon 在 `.git` 內建 socket 與 cookies，停止後殘留；與 CA-1N 閘門需允許 `core.fsmonitor=true`、拒絕路徑值 | 重大 | **接受**：列為 `.git` 寫入政策裁決題 |
| H3R2 | CA-1 新閘門封住「自報 T」，但仍缺 F14／F15 與允許清單的明列要求、並行上限；背景管道語意（F-2）仍未處理 | 重大 | **接受**：CA-1 規格待 Fable 裁決 |
| H4R2-01 | Opus 對 H4-07 的部分反駁成立（H4 自行在雲端重現 `handler_ran=0`，3/3；原始碼核對；行號約偏移 10–20 行） | 輕微（已解） | 記錄；DP-00 雲端輸出建議收錄 |
| H4R2-03a | H-EXITKILL 不應標「原創診斷」 | 輕微 | **接受**：改標既有技術 |
| H4R2-04 | R07「記憶體安全只防可靠性缺陷」不成立：daemon 以原生身分處理 guest 可控輸入，記憶體錯誤即沙箱外程式碼執行；威脅來源包括 agent 執行的不可信碼（惡意 repo、prompt injection）；Google 2025 年 Android 記憶體安全報告 | 重大 | **接受**：LP-3 改寫為「C＋fuzz 是帶殘餘風險的承受決策，須使用者裁決；Rust 解析層是替代方案」 |
| H4R2-05 | R07 未提 `proot-me/proot-rs`（WIP）；Termux 上 Rust 需 NDK 交叉編譯，維護成本被低估 | 輕微／中 | **接受**，記錄 |
| H4R2-06 | 矩陣與假說庫未同步 O9、社群 glibc 路線、R07 語言政策；遺漏替代方案未登記 | 重大 | **接受**：`07` 新增 §6 原創性與先前技術；`05` 新增 LP-1～LP-4、H-GLIBC-PIN、H-NEST、ALT-SPARSE、ALT-MANYFILES |

## 未涵蓋（第一輪）

R04 第三輪最終報告、Opus 首席報告草稿、O9／O10、R07（Rust）——併入 Haiku 第二輪。
