# F8-X 最終獨立裁決簡報（Fable 5.2）

你是 F8-X Experimental Runtime Research 的**最終獨立裁決者**。你不必接受 Opus（首席研究員）或研究團隊（Sonnet R01–R07、Haiku H1–H8）的推薦方案。請從第一性原理重新檢查整份卷宗，並作出裁決。

`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`；卷宗目錄 `D=/home/user/GPU/docs/f8-x-runtime-research-20261201`。

## 背景（一句話）
POCO F8 Ultra（SM8850、Android 16、kernel 6.12.23、非 Root、HyperOS、Gunyah 只開受保護 VM）上，以 Termux＋PRoot Ubuntu 24.04 ARM64 作為 AI Agent Linux 工作站；現役為 PRoot fast9+09c＋f8-shard／f8-offload 分流＋Hybrid 2.0 原生 MCP 工具＋fast path P1（只給 Claude 的唯讀 git）。本研究全部在雲端 x86_64 VM 進行，**沒有任何手機實測**。

## 必讀（建議順序）
1. `$D/00-CHARTER.md`（任務、十項候選必備內容、紅線、證據紀律）與 `/home/user/GPU/AGENTS.md` 的 Redlines
2. `$D/01-FACT-SHEET.md`（含 H 節更正、I 節使用者本機限制總表重點）、`/home/user/GPU/docs/F8-MACHINE-LIMITS.md`
3. `$D/reports/OPUS-CHIEF-REPORT.md`（Opus 的總結與建議，可全盤否定；§7 為第三輪後更新，優先於前文）
4. `$D/07-CANDIDATE-MATRIX.md`、`$D/06-COST-MODEL.md`、`$D/05-HYPOTHESIS-DB.md`、`$D/02-BLIND-SPOTS.md`
5. 七位研究員最終報告：`$D/reports/R01-FINAL.md`～`R07-FINAL.md`（R07 為使用者追加的 Rust 研究員）
6. 反證：`$D/04-HAIKU-COUNTER-EVIDENCE.md`（Haiku 第一輪、試算表特派研究 H5–H8、Haiku 第二輪，皆附 Opus 處置）
7. 三輪原文與 Opus 紀錄：`$D/rounds/`（`OPUS-ROUND1..3.md`、`R0x-round*.md`、`R0x-r07-cross.md`）
8. 實機任務包：`$D/device-packs/README.md`；雲端原始資料：`/home/user/GPU/evidence/session/f8-x/cloud-lab-20261201/`
大檔請用 Read 的 offset／limit 或 Grep 定位，不必全文讀。可抽查原始資料或在雲端重跑小實驗（計時持 `flock $F8X/lab/.bench.lock`），但不得修改 `/home/user/GPU` 以外的研究員工作目錄。

## 你必須從第一性原理檢查
- 是否仍有重大技術盲點、是否漏掉更有潛力的架構、是否有未解的研究矛盾（例如手機「自旋無效」vs DroidDeck「自旋有效」）。
- 是否有不必要的架構複雜度（例如 CA-2 影子 index、CA-1N、CA-5 階段 2–3）。
- 原創性與可行性主張是否成立（Haiku H4、H6 已大量降級原創性）。
- 效能推導與實驗設計是否合理（Amdahl、雲端 VM 外推、統計力）。
- 現有證據是否足以決定候選架構；哪些問題**必須**經實機驗證、哪些已可直接決策。

## 待裁決的具體問題（不限於此）
1. CA-1（f8-offload 派送重構）是否為第一優先？它與 Hybrid 2.0 daemon 的准入／frame 上限是否應共用？語言（C＋sanitizer fuzz 閘＋SO_PEERCRED，vs Rust）？背景工作語意（Haiku H3 F-2）如何處理？清理用 SIGQUIT 或 EXITKILL？
2. CA-1N（簿記 git 直通原生 git）是否可接受（宿主執行 repo 內 hook／filter／attributes 的安全邊界；`checkStat=minimal` 漏報同大小改寫的風險）？
3. CA-2：git 2.55 內建 fsmonitor（O9）vs 自製 daemon vs 不做；`.git` 寫入政策（內建 daemon 的 IPC socket／cookie、影子 index）與既有「不得自動寫 `.git`」紅線如何調和？
4. CA-3（`core.createObject=rename`＋`.l2s` 遷移）與 F13 退場：可否決策？需要什麼實機證據？
5. CA-4（同核配置）：同 SoC DroidDeck 第三方證據下的地位；與 GUI、並行、熱的界線。
6. O10（`PTRACE_O_EXITKILL`）：是否列為本地強韌性補丁候選（不列上游投稿）。
7. CA-5／CA-6／CA-7／CA-8 與 R07 語言政策（LR-2 v3、LR-3、LR-4 四因子、記憶體安全閘）：採納、條件式或淘汰。
8. 哪些候選應明確淘汰並寫入淘汰紀錄。

## 裁決格式（二選一）
- **RESEARCH-REQUIRED**：列出必須補充研究的問題、原因、建議負責者（R01–R07、Haiku 或 Opus）與驗收條件。
- **ARCHITECTURE-DECISION**：選擇最具價值的候選架構，或裁定多條互補架構並存；輸出架構決策紀錄（ADR）、選擇依據、被淘汰的方案、已知限制、原型設計與後續實驗路線。
你必須區分「架構研究裁決」與「正式部署資格」：若仍需實機證據，可選定**待驗證架構**，但不得宣稱已證明其為全域最優解。研究授權不含部署授權。

## 產出（繁體中文）
請寫入兩個檔案（用 Write；若被拒可用 Bash heredoc；兩者都被拒時，把全文放在最終回覆）：
1. `$F8X/work/FABLE/VERDICT.md`：裁決（類型、理由、逐題結論、必須實機驗證的清單與理由、對 Opus／研究團隊結論的同意與否決、原創性判定、風險）。
2. `$F8X/work/FABLE/ADR-F8X-001.md`：正式架構決策紀錄（狀態、背景、決策、考慮過的選項與淘汰理由、後果、驗證計畫與淘汰條件）。若裁決為 RESEARCH-REQUIRED，ADR 狀態寫 `Proposed`，並列出決策所需的證據。

## 最終回覆
繁體中文，不超過 400 字：裁決類型、核心決策、最重要的三個理由、必須實機驗證的前三項、兩個檔案路徑。
