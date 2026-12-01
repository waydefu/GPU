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

## 未涵蓋（第一輪）

R04 第三輪最終報告、Opus 首席報告草稿、O9／O10、R07（Rust）——併入 Haiku 第二輪。
