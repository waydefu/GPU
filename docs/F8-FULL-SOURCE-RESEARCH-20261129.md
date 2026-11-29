# POCO F8 Ultra 非 Root 工作站｜全域原始碼深度研究

日期：2026-11-29（台灣時間）  
研究性質：唯讀、原始碼架構與效能研究；非新裝置資格驗收、非部署授權。

## 0. 一頁結論

現有工程最值錢的成果已由「所有桌面繪圖上 GPU」轉為 **快速 PRoot + Electron/terminal 自動分流 + 有選擇的 Termux 原生 MCP 工具**。這條架構方向有實測支持，不應為了追求更多補丁、更多 relay 或更高圖形加速比例而犧牲日用穩定性。

- 保留 fast9+09c 與四路 Hybrid 2.0（Stage 7.6）為日用基準。四路是四個 relay 租約，兩個全域工具執行槽；不是四個 GPU 通道或四個全並行 worker。
- 優先做「Stage 7.7：量測可信度、冷啟動與工具分流效能、生命週期韌性」，其後才做多行程/原生 worker 候選。
- Gate A 2D、GL/VK Present 維持既有 PAUSED，不重開 frozen cells；僅保留真正零拷貝的條件性研究方向。
- 已有 2D GPU、PRoot 與 Hybrid 既有實測結果應按其原始資格與候選 SHA 引用，不能外推成整個 AI 模型推理或所有 app 加速。
- 本輪僅以 docs-only PR 交付研究報告，不修改原始碼、不合併、不建置/安裝、不連接手機、不觸碰 Stable :1。安全議題集中於附錄，按證據等級與修正方向列出；不含攻擊操作或真實敏感資料。

## 1. 來源、範圍與追溯

| 來源 | 本次實際讀取版本 | 用途 |
|---|---|---|
| waydefu/GPU main | 68d60fd097c33f77b198ab567d2e85dddcd8457d（Merge PR #55） | 現役補丁、部署、Hybrid、腳本、治理、驗收證據 |
| waydefu/termux-x11 feat/exa-async-proto-20260923 | a8ce01889e04e3865250674b6dcd2761cdf7515a | 最新遠端 EXA async 和 GL 可行性研究源碼 |
| waydefu/termux-x11 feat/gatea-r8-lifecycle-support-20260918 | a462b4095f178f241dbdbf4ab7175b54de333f99 | Gate A lifecycle 研究源碼 |
| waydefu/proot stat-at-enter | edc33195c461ef11c70a4a657813f998dcaa067f | 上游移植原理、extension 分層、限定比較 |

主倉庫 8,650 tracked files，其中 evidence 8,480；scripts/core-src/patches/.github 下非 Markdown/ignore 的 98 個核心檔案，約 23,994 行。evidence 下另有 236 個歷史程式/測試/補丁類檔案。本次覆蓋活躍工程模組與代表性歷史實作/凍結證據，**不是逐一重審所有歷史 raw capture、第三方 Xorg 子模組、或手機本地未推送工作樹**。X11 兩個遠端頭與 WORKTREE-MAP 的 8423f0a、5d9c433 不同，不能將其冒充舊實機資格 SHA。兩個使用者附上的九月 PDF 只作歷史脈絡，權威以 11 月 HANDOFF 與 7.6 證據為準。四棵原始碼工作樹均為唯讀研究，未更改 tracked source。

專案規範以 HANDOFF.md、WORKTREE-MAP.md、AGENTS.md 為入口；同時最多兩位代理、分批獨立工作。手機本地 Serena 全域規則檔和本地未推送 worktrees 在此環境不可取得；Hermes CLI 不在此環境，故本次使用聊天代理執行研究，不冒稱在手機 Hermes 實際跑過。

五位代理皆已回報，主控再做源碼及合成測試交叉核對：

| 代理 | 覆蓋範圍 |
|---|---|
| hybrid_boundary | Policy、MCP tool、Git 元資料/一般檔案 confinement、雙路與安全測試 |
| proot_core | 11 份 PRoot 輸入補丁、build/deploy/rollback、auto-shard、desktop lifecycle |
| gpu_pipeline | AHB/EXA/renderer/Present/fence、兩個 X11 fork 及 GPU 已結案證據 |
| perf_runtime | Daemon、Relay、Budget、Ctl、Launcher，MCP lifecycle、路由、併發、效能優化 |
| perf_roadmap | Stage 6–7.6 量測/統計、worker/熱態、桌面端到端實驗、下一階段矩陣 |

## 2. 架構拆解

1. Android/Termux 非 Root 層：以同 UID 透過 TermuxService 啟動原生工具，非任意提權或 kernel bypass。
2. Ubuntu PRoot：以 ptrace/seccomp 做路徑、系統呼叫翻譯。fast9+09c 限縮不必攔截的 ioctl/close 等路徑，代答 stat 類 syscall，修復 FD identity 問題。
3. Auto-shard：將特定 Electron/Chromium/terminal 執行路徑移到獨立 tracer，降低單一 tracer 排隊瓶頸。
4. Hybrid 2.0：MCP stdio relay→原生 UDS daemon 或本地 fallback；原生掃描、文字搜尋、Git，純 Python JSON 保留 PRoot。四路 2 執行槽、全組合作式租約、有限 request/output/解析成本。
5. 顯示管線：Termux:X11 的 Stable 顯示 :1 與 Experimental APK :3 必須分開。EXA/AHB/GLES GPU 研究與工作站 CPU 效能並非同一條線。

## 3. 量化已證明的成果（既有 F8 實測）

來源：evidence/session/proot/STAGE7-3-ABBA-BENCHMARK-20261127.md；n=10 配對比較，非本輪雲端測試。

| 工作負載 | PRoot 中位 ms | 原生中位 ms | 倍率 |
|---|---:|---:|---:|
| 大型目錄掃描（4,469 files） | 1876.79 | 327.07 | 5.738× |
| Git grep | 54.25 | 14.23 | 3.814× |
| 混合 AI 工具序列 | 3760.51 | 1370.87 | 2.743× |
| 固定字串搜尋 | 1494.83 | 592.62 | 2.522× |
| Git log stat | 399.09 | 199.58 | 2.000× |
| 正則 worker 搜尋 | 1598.60 | 836.59 | 1.911× |
| Git ls-files | 11.46 | 9.91 | 1.156× |
| JSON 大檔 | 150.80 | 225.29 | 0.669× |
| 4 路混合重負載 (n=5) | 4557.82 | 7495.55 | 0.608× |

原生常駐的效益不是普遍來自 warm cache：A1/A2/B 比較表明，目錄掃描主要省去 ptrace；CPU JSON 則主要受 Python 版本/編譯設定和 GIL 影響。現有混合工具序列 2.74× 並非 LLM token/s 或端到端對話 2.74×。四路並行重負載量測的單 GIL 成本、較高 PSS，支持選擇性路由而非全原生。以 Amdahl 定律示例，若混合工具序列 2.743× 加速僅佔原本整回合耗時的 10%／30%／50%，理想整回合倍率分別約 1.07×／1.24×／1.47×；這是排除額外成本的情境計算，非裝置實測或效能承諾。

基準詮釋限制：ABBA 與輸出 SHA parity 適合辨認大效應；15 個工作負載各自檢定未做多重比較校正，四路僅 n=5，雙側符號檢定 5/5 最小 p=0.0625；單一呼叫內 p95 不是完整尾延遲分布。Termux Python 3.14.6 / PRoot 3.12.3、Git 2.55 / 2.43 亦為 confounder，先呈現「整條路徑」效果，若要分離 ptrace 成因再固定工具版本。

Stage 7.6 實機矩陣（STAGE7-6-L2S-AUTOSTART-20261128.md）：
| 模式 | relay/執行槽 | 理論 PSS/實測峰值 PSS | 判決 |
|---|---|---|---|
| 2 | 2/2 | 160.1/87.8 MiB | GO |
| 4 第一次 | 4/2 | 227.3/124.9 MiB | HOLD（熱穩態） |
| 4 A4 重跑 | 4/2 | 217.8/127.7 MiB | GO（SwapPss 峰值 62.8 MiB） |
| 6 | 6/1 | 250.0/164.3 MiB | GO，理論餘量僅 6.0 MiB |
| 8 | 8/1 | 未重跑 | HOLD |

Stage 7.6 的 S7 獨立延遲樣本（n=20，資訊用）顯示：f8-proot-fast log --stat 原生 p50 43.9 ms / PRoot 451.5 ms；upstream log --stat 404.1 ms / 1904.2 ms；而 upstream metadata 政策掃描本身約 442.7–462.3 ms（五次，1,439 個 l2s objects）。即使原生已快，Git metadata 掃描仍是剩餘主要成本；不要直接放寬檢查來換速度，先分離驗證與 Git 本體 wall/cpu，評估不可變快照或可證明的一致性策略。

保持原判決及第一次 HOLD 紀錄；四路為日用推薦、六路僅更多已連線客戶端、八路無日用依據。Stage 7.5 舊矩陣的吞吐四路 14.9 vs 六路 14.8 ops/s 幾乎相同，但 p95 四路 102–106 ms、六路 284–287 ms、八路 331–340 ms；不能將這些數字當作 7.6 新候選的即時測量。7.6 四路 600s A4 soak p95 約 116.8 ms，屬容量/穩定性觀察，非加速倍率。Stage 6 指向 Balanced 長期使用；Performance 正式效能判決受熱閘限制，觀察到短時快約 6.4% 不等於長時收益。Stage 6.2 Playwright headless、GPU 停用、Electron Node 模式屬合成工作負載，rAF 不能外推實際 XFCE/GPU 遊戲效能。Antigravity/Electron PSS 是重要系統成本，不等同 Hybrid daemon 成本。

## 4. PRoot 下層研究（代理：proot_core）

### 現有設計
- 01、02：依 compatibility 選擇必要 syscall 攔截。07：ioctl BPF 白名單；08：減少 GETEVENTMSG；09：移除不必要 close stop；09c：用 `(fd,inode)` 核對 socket。
- 03、04：`v5_stat_at_enter`、`v6_statx_at_enter` 在 seccomp entry 由 tracer 代答，native ABI、受支援路徑/旗標才走快速路；其餘應回原路徑。上游移植 edc3319 使用 `STAT_SYSCALL`、`STATX_SYSCALL` delegation 讓 extension 保留分工；上游 PR #430 已撤回，不送新 PR。HANDOFF 記錄該移植分支的微基準耗時改善 36.4%–45.4%、合計 wall time 改善 27.2%，不能直接套用到現役 fast9+09c 或所有 app。
- 06：`f8_autoshard` 自動選擇 Electron/terminal，對異常、pipe/socket stream、預設 child roles 等拒絕分流。
- deploy/rollback：版本/雜湊、native tracer guard、乾淨 stage、flock、備份、atomic per-file publish、EXIT recovery。Stable restart 用 pidfd 綁定身份並確認 X socket/server 不變。

### 非安全方向中的重要可靠性問題
| 優先 | 問題與證據 | 建議 |
|---|---|---|
| P1 | `shard/f8-shard:120–134`。daemon 已 claim 但未產生 app PID，約 10s 後 exit 3；與自動分流永不阻止啟動的目標不完全一致。 | 以可追溯 job state / owner lease / heartbeat 管理交接。必須先確認新程序沒有執行，才可合法 fallback；不盲目重啟，避免雙開。以 claim-before-start、claim-after-start、daemon 崩潰、慢啟動等合成故障測試。 |
| P1 | `restart-stable-desktop.py:219–245`，新桌面 24s readiness 失敗沒有對新啟動樹補償清理。 | 僅在另行授權的測試環境建立可回復、pidfd 綁定的失敗清理；不觸碰 Stable。 |
| P2 | `f8-shard:52–58` 以第一個非 option token 找 guest 命令，若 argv 有獨立 option value 可能截斷。實際 launcher 形式未證實。 | 先採集已脱敏的實際 argv 形狀再對 PRoot option grammar 建模；未知格式直接拒絕分流，不猜測。 |
| P2 | `fast9_regress.c:72–97` 的 early-close 測試沒有涵蓋目標管道提前關閉情境；09/09c 尚需覆蓋多執行緒 FD reuse、dup/fork、pipe shadow。 | 建立原生與現役 tracer 的差異測試；不先修改 C patch 或宣稱有現役故障。 |
| P2 | stat fast path 對 native ABI 特殊 flags、deleted FD、O_PATH、dirfd、AT_EMPTY_PATH、extension 順序、kernel pidfd 需要更多語義 parity。 | 先測正確性與 fallback 命中率，再量測可能效益。 |
| P2 | `patches/01,02` 使用環境變數存在與否而非數值 1，而 README 描述 =1。 | 明確 文件/測試環境：unset/0/1 各模式；不直接破壞現役相容行為。 |
| P2 | `build/build8.sh:1–17` 舊自備 v8 tree 未完整套 07–09c，與 `deploy/deploy-proot-candidate.sh:110–149` 正式 build 不同；core README 還說 09b live。 | 明確標記 historical builder；維護一個 source-of-record build 入口及 artifact manifest。 |

其中 auto-shard 啟動與專案建置治理可能是比增加 syscall patch 更穩健的投資。完整 Android kernel 效果非本輪可驗證。

## 5. GPU 渲染研究（代理：gpu_pipeline）

已查兩個遠端 X11 分支以及主庫 core-src GPU 片段，而非所有上游第三方 gitlinks。

- `InitOutput.c:221–257` CPU regular pixmap 轉 AHB；DRI3 Linear import 走 mmap FD，1255/1256 接收 AHB handle（4011–4068）。`buffer.c:594–678`：FD texture 通常 glTexSubImage2D 上傳；BGRA AHB 在此裝置的 EGLImage sampling 黑畫面需保守 fallback。
- `lorie.h:215–235,1562–1585` shared queue 8 entries，每個最多 16 rect。 `lorieTryScheduleGpuBlit` (InitOutput.c:1779–1918) 管引用與 pending-use，再喚醒 renderer。queue consumed 並不代表 fence completed；`renderer.cpp:2011–2069` fence 後才發布完成 serial。
- Gate A 只允許窄 predicate（PictOpOver、ARGB→XRGB、無 mask/transform/repeat/component alpha；InitOutput.c:2907–2952）。識別 buffer pair，unlock/publish，renderer 驗證 serial/ownership，GPU fence，X relock、repair X byte、ACK 後才釋放 lease。Generation/nonce、release/acquire 語義和 fatal propagation 必須保留。
- XFCE-NOTEL-01 量測：關 telemetry 後 GPU/CPU latency 與 X CPU 無可辨識差異；約 89% pixmap <=64×64 留 CPU。EXA async prototype 並沒有改善 XFCE p99；不因 GPU 本身強就假定值得 offload。
- X3 GL/VK：完整 X3 copy 約 0.82–1.9 ms/幀，系統 Vulkan 的估計額外約 1.19 ms GPU 工作，收益不足支持在 renderer 內新增同步複雜度。EGL/Zink 另有 PATH_NOT_PRESENTED 結果。
- 若日後得到重新研究授權，先查 X3 copy 與 memcpy 差異；只有真 client AHB WSI 跨程序 allocation/ownership/fence/上屏證據才能評估零拷貝。大型視窗及明確 GPU headroom 才值得對 Vulkan copy 做新的 ABBA；不重跑舊 frozen cells。

## 6. 測試、驗收與版本追溯

本輪雲端隔離測試（不等於手機即時結果）：
- Hybrid 64 tests 中 53 直接 PASS；其餘 11 受 AF_UNIX socket 建立 EPERM 環境限制，其中 10 為 error、1 為依賴 daemon 啟動的 assertion failure。另以最小主機測試確認 socket() 操作 EPERM，不能定性為 Hybrid 程式回歸。
- Governance tests 8/9 pass；1 項 AF_UNIX EPERM。
- zlogs-safe 6/6、Stage 6.2 judge 13/13、Stage6 ADB mock 4/4、deploy 6/6、autoshard judge 1/1，Android env guard、restart 靜態/模擬檢查 exit 0。
- shard judge 乾淨 clone 缺 xfce_v6_judge 及 rca_report 模組；明確加入 archive tools 與 X11 fork tests/pga 路徑後 28/28 PASS。此為 cross-repo 測試包裝/依賴問題，不是判定器 28 項邏輯失敗；需固定相依版本或提供可重現 test entrypoint。
- 敏感內容現行 active scan 通過，HANDOFF 行數 54 小於 150。CI 已執行 Hybrid test，但未把上述 PRoot host-side suite 全部納入。

判定完整性：
- `stage75_judge.py:21–61` 未嚴格要求完整 C1 三輪、C2–C6、四路 600 秒 soak 與必要欄位；本輪以合成資料證實不完整紀錄可得到 GO。這不否定歷史完整實測，只說明判定器需要嚴格完整性驗證。
- `stage75_matrix.py:194–201,381–402,619–649` host stop flag 只記錄，負載 loop 未實時停機。應在合成 sampler 錯誤與資源閘觸發時驗證工作被實際中止並妥善排空；sensor 權限缺失或 sampler 失效需標 INVALID，而非當 0 或繼續負載。
- HANDOFF 7.5 段仍顯示未合併/未部署，但 7.6 段與實際 main 已是 PR #55 merged；core README / worktree-map 同樣存在舊版本。建議新增單一 machine-readable source-of-record，歷史數字及舊文保留，入口摘要不矛盾。
- 安全相關議題集中於附錄 A；優先要求安全邊界修正與合成負面測試，不提供利用步驟，亦沒有實機外洩證據。

## 7. Hybrid 2.0 執行機制與效能研究

### 7.1 由程式碼追溯一次工具呼叫

- `f8_hybrid2_launch.py:46–66`：固定治理目錄、信任根、暫用 Android 環境 allowlist；僅補缺值，以 exec 進入 relay。
- `f8_hybrid2_relay.py:102–120,1175–1282`：預設三原生工具；禁用或連線失敗走同一工具引擎本地 fallback。首次 EOF 有界重試，已可能執行的 Git 請求不盲目重送。中途 daemon 消失目前恢復在下一個 relay 啟動，非無縫 hot reconnect。
- `f8_hybrid2_daemon.py:152–192,467–538`：每 session 佇列與 backpressure、全局 worker token、輪轉派工、finally 釋放容量。兩個 exec slots 可並行外部子程序或 I/O；不能保證兩倍 Python CPU 吞吐。
- `f8_hybrid2_budget.py:40–84,161–257`：relay leases 與 exec slots 分開，flock 跨 native/PRoot，共享 profile 2/4/6/8。四路 governed 限 512KiB request、2MiB parse estimate、約 2MiB+64KiB response，合作式限制不是核心 cgroup 硬上限。
- `f8_hybrid2_tools.py:462–615,701–767`：scan/search 的 Python walk/排序/檔案讀取與 Git metadata 驗證/子程序。當 metadata 驗證比 Git 命令重，需優化驗證成本，而非冒然多開 daemon。純 Python JSON 預設留本地。
- `f8_hybrid2_ctl.py:294–360`：native/TermuxService daemon 啟動與 probe；應分開計量 TermuxService 跨層啟動、daemon warmup/ready 與首次 tool completion。7.3 原生 auto-start cold n=10 中位約 1.125s、p95 1.184s，常駐能攤銷成本。
- `f8_hybrid2_daemon.py:96–123,152–174`：慢 reader 可能將執行槽保留在發送背壓階段，最長等待預設 30s；對 6/8 mode 僅單一執行槽尤其敏感。可研究將有界完成結果的儲存配額和計算槽生命週期分開，但不能削弱總資源限制。
- `f8_hybrid2_launch.py:62–66` 預設未開 persistent route-log，故只由工具已設定或連線健康不能推論真正使用率。Stage 7.6 的 4 家桌面接入：Claude Code、Codex app-server、Hermes 有 MCP 層驗證，Claude 一般與 AGY 尚待重新開啟後實機確認；完整已登入對話/GUI blind test 不等於 MCP health。第五個 relay 會因四路 lease 用完被拒絕。

### 7.2 實用優化：優先序，而非承諾幅度

| 方向 | 預期收益來源 | 驗收條件和不做的事 |
|---|---|---|
| 固定資源配置 + 真實客戶端採用率 | 減少實際呼叫落回 PRoot 及冷啟動；避免多 agent 把 lease 耗盡 | Claude Code、Claude 一般、Codex、AGY、Hermes 各記錄工具載入、命中、排隊、fallback、失敗與完整回合；同一時間最多四 relay。 |
| 原生 Git 可證明的 metadata 快速檢查 | S7 顯示大型物件庫成本可能幾乎全花在驗證 | 比較 validation/Git/serialize 三段；不可變快照或有明確失效證明的方式對照，不採用不受控 TTL cache，不削弱路徑/命令政策。 |
| 掃描/搜尋 worker 熱點下沉 | Python walk/排序/regex 固定成本、GIL 與多路排隊；現行每次 os.walk 又做 dirent_links/scandir（tools.py:479–486,590–600；policy.py:425–443,502–504） | 第一優先試合併重複目錄列舉、每請求有效快取並保持 native/PRoot link 語義；再比較受控 rg 類 backend 或 Rust/C worker，相同結果/順序/截斷/拒絕語義，只採納實測改善者。 |
| 分離 CPU-bound 和 I/O-bound 調度 | 多客戶端負載不應被單 Python GIL 阻塞 | 先測單一程式 worker 分段 wall/CPU、排隊；有清楚瓶頸再製作小型 bounded worker pool，不能直接將 mode 4 改成 4 個 native worker。 |
| 啟動可靠性/日誌/重試 | 減少 MCP 冷啟動及 daemon 消失的使用者停頓 | cold/warm 和 mid-session disconnect 逐類造成的恢復成本；C5/C6 類測試維持結果語義，不重送不確定的請求。 |
| 宿主資源規劃 | Electron/AGY 是較大 PSS 成本；長時間效能受熱與換出限制 | 維持 Balanced、記錄 app PSS+SwapPss、rAF p95/p99、CPU 熱和工時；不硬塞 512MB V8 heap、不改 Android 系統。 |

### 7.3 真實程度分級的 Stage 7.7 建議研究矩陣

先凍結、再跑隔離候選；本表是規劃，非新的現役授權。

| 階段 | A / B | 必要輸出及判定 |
|---|---|---|
| Q0 依賴與可信度 | clean main / candidate | 所有現有 host-side tests、synthetic negative tests、judge schema/完整性、測量不可讀與停止事件；無缺項。 |
| Q1 單工具 | 現役 selective Hybrid / 單一優化候選 | 小/中/大 repo，冷與暖各自分組，探索至少 n=10 成對 ABBA、正式候選至少 n=20 paired AB/BA；完全相同 tool oracle、p50/p95/p99、wall/CPU/PSS/SwapPss、各階段延遲。消除 warm/cache/熱狀態混淆。 |
| Q2 混合工具序列 | 現役四路 / 新 backend 或 worker policy | 現役 6 步混合序列及實際 repo 工作型態（查檔、Git、摘要、自然思考間隔/突發重工具）；1/2/4 連線，區分兩全局 slot。記錄公平性、等待、取消、route/fallback 和輸出等價。 |
| Q3 隔離壓力 | 7.6 四路 / candidate 四路 | 新候選按既有凍結 256MiB／64 threads／192 FD 上限、C1 三輪、C2–C6、600s soak（有效熱穩態）；保留所有嘗試，超標立即中止。6/8 路不是日用預設。 |
| Q4 真實 AI 盲測 | 同手機同一 prompt/worktree 模型、同客戶端無 Hybrid / 現役或 candidate | MCP-ready、任務至首工具、tool-call wall/CPU、首 token、LLM 等待與總回合分開，route 命中/採用率、成功率、輸出一致、UI 可用性、frame time p95/p99；模型/網路抖動單獨記錄，不能把生成差異當本地加速。 |
| Q5 部署裁決 | 只在使用者另行授權後 | source/artifact SHA、dry-run、隔離 runtime、rollback、Stable :1 與現役程式保護。全部通過才可建議 GO；任何缺項標 BLOCKED/INVALID，不以文件 PR 替代。 |

熱/能耗量測附加要求：固定螢幕、亮度、供電、起始熱態，balanced 為基線；若以 charge counter 報功耗，至少累積五倍已知解析步階（約 80,000 µAh）才報，否則標 null。系統 pgmajfault 不可代替單一 workload major faults。對配對差值提供信賴區間，預先指定主要負載；p95/p99 低樣本描述性呈現。

建議事前凍結「實質改善」為目標工作型態 paired median wall time 至少 10%，p95 不退化超過 5%，正確性零差異、資源上限不超標；這些是新研究的提案門檻，不改寫現有 frozen 判決。若候選的收益只有 microbenchmark、沒有混合或真正桌面價值，就不部署。

## 8. 研究裁決

目前不建議移除 PRoot、改成全 native daemon、改為 8 路、或重新打開 Gate A。採 **有界、分階段、以 workload 決策內容** 的路線：先解決可重現治理與啟動可靠性；其次證明實際工具採用率與 E2E 增益；只在確認 GIL 是主因、且 PSS/thermal 餘量充裕時試點多行程。保持 fast9+09c / Stage7.6 現役與 rollback 完整。

## 附錄 A：安全與完整性風險清單（供維護者處理）

分類原則：**確認**＝靜態控制流明確或在隔離合成 fixture 已重現；**待實機驗證**＝具體語義/競態假說，沒有實機事件證據；**覆蓋缺口**＝已有正向結果，但測試未覆蓋所述情境。本附錄僅供修補、風險管理和驗收，無利用指令、外洩資料、實際憑證或裝置端點。P1 是應先於進一步效能擴充的工程優先序，不是 CVSS 分級。

| ID | 優先 | 狀態 | 原始碼定位 / 風險與影響 | 修補及驗收方向 |
|---|---|---|---|---|
| A1 | P1 | 合成 fixture 已重現 | `scripts/f8_hybrid2_tools.py:768–829`；JSON summary 的 digest、摘要與解析成本判斷可能對應不同內容。 | 對同一受限快照同時執行內容成本控制、hash、摘要；以合成競態測試確認一致性、記憶體預算及變更時 fail-closed。 |
| A2 | P1 | 合成 fixture 已重現（隔離主機）；Android 待驗證 | `scripts/f8_hybrid2_policy.py:641–683,771–811`、`scripts/f8_hybrid2_tools.py:479–510,590–600`；目前路徑驗證與實際開啟未形成不可分割的 confinement，可能讀取信任範圍之外的合成資料。 | 探索以 dirfd 綁定的逐級安全開啟、host 能力允許時採 kernel-level beneath/no-magic-links 限制；Git tool 需單獨設計受信任 checkout 邊界，不把一般檔案方案直接外推至 Git。雙路與所有工具負面測試。 |
| A3 | P1 | 待實機驗證 | `f8_hybrid2_policy.py:608–632,771–811`；PRoot 隱藏連結與 Git 物件特例仍需核對語義，現在的證據只覆蓋部分合法/拒絕形態。 | 維持窄例外；以同機原生與 PRoot、合法/不合法合成物件、變動祖先目錄分級測試；未證明時拒絕，不任意擴 allowlist。 |
| A4 | P1 | 確認 | `scripts/stage76_security.py:576–606`；報告記錄失敗時 CLI 仍可回成功，外部自動化不得只用 exit status 認定驗收。 | 要求完整必測 gate 與 redline 結果，任何必測失敗、缺項、exception 返回非零；部分測試標記 PARTIAL，不產生正式 GO。 |
| A5 | P2 | 確認控制流 / 待故障注入 | `scripts/f8_hybrid2_daemon.py:248–270`、`scripts/f8_hybrid2_relay.py:427–442,958–1000`；同步 control 和 active 工具請求的 ID 管理不完全統一。 | 制定統一 request identity 生命周期與取消/重複 ID 規則；以正常/重複/control/半關閉輸入的 parity 回歸。 |
| A6 | P2 | 覆蓋缺口 | `scripts/stage76_security.py:308–337,380–418`；S4 原生 Git 物件競態 300 次零標記，是經驗性負結果；不可稱為所有工具/雙路/祖先目錄的證明。 | 建立同一候選、native/fallback 各 route、四工具與目錄生命週期的負面矩陣；測試輸出只保留合成 marker 和 verdict，不收集任何真實秘密。 |
| A7 | P2 | 啟動者配置邊界 | `scripts/f8_hybrid2_tools.py:636–641,752–758`；git executable 由受信任啟動配置指定。 | 固定本機受信任執行檔來源與版本/雜湊策略；維持 argv-only、無 shell、clean env 及窄 Git allowlist。不是 MCP 參數直接任意執行。 |
| A8 | P2 | 確認 | `core-src/f8-proot-fast/scripts/restart-stable-desktop.py:170–180,198–217,243–245`；多項 critical invariant 依賴 Python assert。 | runtime invariant 用顯式錯誤路徑和獨立測試，確認最佳化 interpreter 模式行為一致。 |
| A9 | P2 | 配置/操作風險 | `core-src/f8-proot-fast/deploy/rollback-to-fast8.sh:52–101`；rollback 與 deploy 的 native-only 前置檢查應一致。 | 統一 guarded entrypoint，驗證 native tracer/context、artifact manifest 及 rollback 故障復原。 |
| A10 | P2 | 配置邊界待驗證 | `core-src/f8-proot-fast/scripts/termux-bg-run:72–82,133–136`；包裝腳本的路徑與命令建構、既有 rc 檔案處置需更嚴格。 | 改用受限 argv、明確 canonical/output ownership、必要的原子建立；測試特殊字元與碰撞，不公開利用輸入。 |
| A11 | P2 | 治理範圍缺口 | `scripts/check-governance.py:10–14,89–106`；現行 ACTIVE allowlist 沒涵蓋整個 core-src 或所有新報告/新增證據。 | 保留 frozen policy 不改寫歷史，對新增/修改的 active 檔和新增 evidence 建立路徑分類、允許例外清單與敏感資料掃描。不宣稱目前已發生外洩。 |

保留優點：native 與 PRoot 都採 bounded frame、輸出上限、regex subprocess 監管；Git 子命令/旗標 allowlist、shell=False、敏感設定隔離；UDS peer UID、inode、lease 與背壓。這些是重要防線，不應因精簡效能而移除。當前可視為信任同 UID/協作式治理的工具，不能當成 OS 級 sandbox。

與既知限制區分：Stage 7.6 報告「殘餘限制」已明確記錄 Git metadata TOCTOU、PRoot hidden object 無法證明來源、Git child memory 無硬上限、mid-session daemon 消失及未治理 daemon compatibility。不能把這些當成首次發現、也不能寫成既有修補未有效。本輪新增的主要實證是一般檔案資料與解析成本一致性、普通路徑的合成 confinement 測試、判定完整性及相關測試覆蓋問題。S4 對純文字 fixture 的結果仍有效於其窄 scope。

安全先行驗收：合成測試不觸碰真實使用者目錄或 Stable；對每項 P1 建立應紅負例、應綠正例、雙路 parity、舊設定相容與 undo。既有凍結測試不重寫，不把本輪雲端合成測試直接升格為 Android device qualification。
