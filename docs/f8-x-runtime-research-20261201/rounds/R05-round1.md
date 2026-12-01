# R05 第一輪報告：AI Agent 與異質運算（X06／X07）

標記：`CLOUD-x86_64-VM` = 雲端實測（絕對值不可套手機）；`推導` = 由既有紀錄或本輪數據計算；`假說` = 未驗證。雲端計時皆持 `flock $F8X/lab/.bench.lock`，hyperfine `-N`，每格 12 次取中位數。

## 1. 研究範圍與技術模型

### 1.1 一個 agent 回合的成本分解
T_turn = T_llm（網路＋推理等待）+ Σ T_tool（K 次工具）+ T_ui（Electron 繪製／`memory:snapshot`）+ T_stall（換出回填、tracer 排隊）。

| 項 | 已有證據 | 比例 |
|---|---|---|
| T_llm | 無任何裝置記錄；由網路 API 決定，工作站無法改 | `null`（常見數秒至數十秒，**未量**） |
| T_tool（六步混合） | PRoot 3760 ms → 原生分流 1371 ms（2.743×，STAGE7-3，n=10）；樹掃描 tracer CPU 1213→0.13 ms | 佔整回合比例 `null`；Amdahl 情境 10/30/50% → 1.07/1.24/1.47×（事實表 D） |
| T_ui | `memory:snapshot` 約每 60 s、單次 1.2 s（HANDOFF:65-67）；介面 tracer 80.9%→2.5% | 單次已知，頻率 1/60 s → 約 2% 時間，但落在互動路徑 |
| T_stall | 閒置後換出回填 1.1–1.5 s（疑似，**未直接證明**）；PSI／zram mm_stat 對 app UID 不可讀 | `null` |

**關鍵洞察**：工具項只是回合時間的一部分，而且 **LLM 等待期間 CPU 閒置**——所以對 agent 工作站，重要的不是單次工具快多少，而是 (a) 工具爆發出現時是否阻塞互動（尾延遲），(b) 閒置期間常駐記憶體被換出，下一個爆發要付回填成本，(c) 多個 agent 對同一工作樹**重複付相同的 O(檔案數) 成本**。

### 1.2 重複查詢模型（本輪核心）
git status／untracked 掃描／tree scan 的成本：C_scan = F·c_stat(+ D·c_readdir)，F=檔案數。裝置上 c_stat：PRoot ≈55 µs vs 原生 ≈3 µs（Step 0，事實表 C）。N 個 agent 各 q 次查詢／回合，且工作樹在兩次查詢間只變動 m 個檔案（m ≪ F），則：
- 現況：總 CPU ≈ N·q·F·c_stat，且共用 tracer 上互相放大（tracer 0.94–1.16 核、p99 71–80 ms）。
- 變更日誌：每次 ≈ c_fixed + m·c_stat；事件由原生 daemon 收集（原生 inotify，無 PRoot 成本），查詢者只付一次 socket 往返。
- 理論上限：O(F)→O(m)。下界 c_fixed = 啟動 git＋讀 index（雲端 PRoot 下 ≈30 ms）。

## 2. 盲點清單

1. **盲點：「重複相同掃描」從未被當成架構問題。** 證據：f8-offload／Hybrid 2.0 都是把同一個 O(F) 掃描搬到更便宜的地方（獨立 tracer／原生），從沒問過「為何每次都要重掃」；f8-git 每次 8.7k 檔 status 0.65–2 s、11-30 共 366 次 diff。為何沒看到：優化單位是「一條命令更快」，不是「N 個 agent 的重複總量」。
2. **盲點：PRoot 邊界給了一個結構性機會——原生側 watcher 免費。** 證據：tracer 的成本是「tracee 的 syscall」，原生 daemon 完全不經過 ptrace；`clone/socket 不陷入` 已使 tracee→daemon 的 unix socket 近乎原生。我的實測（§4）顯示 PRoot 下 git status 709→32.6 ms。為何沒看到：既有 Hybrid 把整條命令搬到原生，而不是只搬「變更偵測」這個狀態。
3. **盲點：回合成本分母未知。** T_llm、T_stall 皆 `null`；所有「×倍」都是工具局部數字。為何沒看到：基準是工具微基準，沒有 agent 端到端回合時間軸（含 LLM 等待）。
4. **盲點：多 agent 的瓶頸是記憶體駐留與換出，不是 CPU。** 證據：MemAvailable ≈2.7–3.2 GiB、ZRAM 56%、Antigravity 佔 UID PSS 76.9%（547.6/711.9 MB）、8 路 HOLD 因 PSS 理論 318.2 MiB 超標。回合中 CPU 多數時間閒置，閒置進程的匿名頁被壓縮／換出，回到前景時付回填。為何沒看到：PSI／mm_stat 不可讀，只能從結果猜。
5. **盲點：NPU 缺乏「真實工作負載」。** agent 工作站的重活（掃描、git、JSON、編譯）都不是張量運算；唯一天然候選是本地 embedding／語意索引。既有評估（R30）只問「app UID 能不能用」，沒先問「有沒有活可以丟給它」。見假說 H4。

## 3. 候選假說

### H1：原生變更日誌服務（Native Change-Log Service，NCL）
1. **問題**：多 agent 對同一工作樹反覆做 O(F) 重掃，每次在 PRoot 付 ≈55 µs/檔。
2. **根因**：Linux 檔案語意「無狀態」，git／grep／tree scan 每次從零驗證；PRoot 把每個驗證放大 ~18×；多 agent 再乘以 N·q。
3. **可反駁假說**：在裝置上，NCL 的 `git status` 中位數相對 PRoot 現況不到 3×，或 4 agent 混合回合端到端 <1.2×，或出現任何漏報（見 §4 紅色對照準則），或 inotify 對 app UID 的 `max_user_watches`／`max_queued_events` 不足以涵蓋 8.7k 檔 repo（雲端 582 dir=582 watch）→ 推翻。
4. **標示**：元件為**既有技術**（inotify、git `core.fsmonitor` v2 hook、`core.untrackedCache`、Watchman 概念）。**原創組合**：把 watcher 放在 PRoot 邊界外的原生側、tracee 只經 socket 取增量（利用 clone/socket 不陷入）。**原創實作**：本輪 `f8watchd.c`（~90 行 C，無外部依賴）。先前技術未做系統查證（未查證 Watchman 在 Android/PRoot 的使用）。
5. **成本模型與上限**：t_query ≈ t_git_fixed + m·t_dirty。雲端 PRoot 實測：t_git_fixed≈32 ms，每個髒檔 ≈0.24 ms（m=2000 時退到 2.0×）。上限＝ F→m；m 大（checkout 分支、批次格式化）時退化回全掃，**不會更差**（fail-safe 回 "/"）。
6. **最小原型**：已做（§4）。裝置版：同一支 C 檔以 Bionic 編譯放 Termux 原生側，`core.fsmonitor` 指向 hook client。
7. **正／負／差異測試**：正：修改／刪除／新增子目錄內檔案／目錄改名／chmod／touch／mmap 寫入（皆與無 fsmonitor 結果逐項相同）。負（應紅）：null hook 漏報，實測 fsm=1 vs truth=2 **確實變紅**；daemon 掛掉 → 退全掃仍正確；daemon 重啟 token 失配 → 退全掃仍正確；佇列溢位（8700 檔 ×3 次 touch）→ 結果正確。差異：native vs PRoot、髒檔數 0/10/200/2000。
8. **相容性／失敗**：僅 git 路徑直接受益（需 git≥2.36 的 v2 hook 與 untrackedCache）；ripgrep/find 需另包（H3）。已知限制：inotify 不看 bind mount 以外的路徑、新目錄建立到 watch 加入之間有競態窗口（本實作靠 git 的 token 寬限＋事件序，**未做高壓競態測試**）；NFS/FUSE 類不適用；重啟後首次全掃。
9. **實驗方法**：見 `bench1.sh`、`correct.sh`。
10. **回退／淘汰**：關 `core.fsmonitor` 一行設定即回；若任何漏報重現或裝置上增益 <3×，淘汰。

### H2：記憶體感知的 agent 駐留排程（Residency Scheduler）
1. 問題：多 agent 閒置時匿名頁被換出，回合爆發時回填，造成 1.1–1.5 s 卡頓類事件。2. 根因：Android 對 app UID 無 cgroup／PSI 可見度，核心只用 LRU 猜；工作站沒有「這個進程下一秒會被用」的資訊，但 agent 框架有（回合邊界）。3. 可反駁：若在裝置上，將閒置 agent 以 `madvise(MADV_PAGEOUT)` 主動換出／回合開始前預取，對互動卡頓（rAF／鍵擊 p99）無改善或讓回合起始延遲增加 >100 ms → 推翻。4. **既有技術**（madvise、延遲啟動 Serena 5.65 s→0.21 s 已是同類）＋**未驗證假說**（回合邊界驅動的換入換出）。5. 模型：stall ≈ R_set / BW_zram_decomp；R_set 與 BW **皆 `null`**（mm_stat 不可讀），不給數字。6. 原型：包裝器在回合結束對自身 `madvise PAGEOUT`，開始前 `MADV_WILLNEED`。7. 需負對照（不 PAGEOUT）與差異（單 agent vs 4 agent）。8. `process_madvise` 對他人進程需 CAP_SYS_NICE，app UID 多半不可 → 只能自請；未驗證。9/10. 以 `/proc/<pid>/smaps_rollup`（Rss/Swap）前後比對；退回＝不啟用。**這項雲端不能驗證，列實機任務包 T2。**

### H3：共享內容索引（grep/列檔從 O(bytes) 到 O(命中)）
用 H1 的日誌餵增量 trigram／檔名索引，agent 的 grep/glob 先走 socket。**既有技術**（Zoekt、ripgrep、codesearch）＋H1 組合；本輪**未做原型**，雲端 `git grep` 在 PRoot 下的 O(F) 量可由 Hybrid 數據（git_grep 3.81×）推估，索引收益 `null` 待測。可反駁：索引查詢在 8.7k 檔 repo 相對 Hybrid 原生 `git grep` <2×，或索引記憶體 >30 MiB／repo（吃掉 8 路預算）則淘汰。

### H4：NPU 於 agent 工作站＝只有「增量 embedding」有正當工作負載（多半負面預測）
推導：MiniLM 級 22M 參數、每檔 ~300 token → ≈ 2·22M·300 ≈ 13 GFLOP/檔；全 8.7k 檔 ≈ 115 TFLOP；CPU int8 假設有效 100–200 GFLOPS → 10–20 分鐘一次性建立，之後靠 H1 日誌每次只重算 m 檔（毫秒到秒級）。**因此一次性建立可由 CPU 完成，NPU 的邊際價值取決於持續功耗／熱而非延遲**。可反駁：若 app UID 無法開 FastRPC／HTP domain（事實表：SELinux 與 vendor namespace 未知），H4 直接淘汰；GPU（OpenCL/Vulkan）同理要先量 J/token 與對桌面卡頓。標示：**假說，數字為推導，未查證任何裝置數據**。結論傾向：**不立項，除非 H3 證明語意索引有人用**。

## 4. 雲端實驗紀錄（`CLOUD-x86_64-VM`，皆持鎖）

原始檔（皆在 `/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x/work/R05/`）：`f8watchd.c`/`f8watchd`、`bench1.sh`、`bench1.out`、`b1-{0,10,200,2000}.json`、`correct.sh`、`correct.out`、`r/`（`cp -a` 自 lab/repo，8.7k 檔 582 目錄）。

**E1 功能正確性（不計時）** `./correct.sh`：9 種變異後逐項與 `-c core.fsmonitor= -c core.untrackedCache=false` 的 `git status --porcelain` 比對，全 PASS；紅色對照：null hook 漏報 fsm=1 vs truth=2（如預期變紅）。重啟／daemon 掛掉／溢位 burst → 皆退全掃且正確（手動指令見對話，結果：burst fsm=1 truth=1；restart fsm=2 truth=2；daemon-down fsm=2 truth=2）。**留痕**：①我第一版測試因 `GIT_OPTIONAL_LOCKS=0` 令 token 沒寫入、永遠全髒，結果「PASS」但無鑑別力，已廢棄並重測；②第二版基準因未開 `core.untrackedCache`，PRoot 仍要 readdir 全樹，只得 3.3×（189 ms 對 639 ms）——結論必須含 untrackedCache；③`correct.sh` 的 `git mv` 一步因目標已存在而未執行（輸出有 fatal），該項不算數。

**E2 計時** `flock .bench.lock ./bench1.sh`，hyperfine -N -w2 -r12，中位數 ms（scan＝無 fsmonitor 且無 untrackedCache）：

| 髒檔數 | native scan | native NCL | PRoot scan | PRoot NCL | PRoot 加速 |
|---|---|---|---|---|---|
| 0 | 16.9 | 9.7 | 709.3 | 32.6 | 21.8× |
| 10 | 15.3 | 9.9 | 668.9 | 37.8 | 17.7× |
| 200 | 18.0 | 9.0 | 711.7 | 92.9 | 7.7× |
| 2000 | 26.7 | 17.4 | 1039.4 | 514.9 | 2.0× |

CPU（user+sys，ms）：dirty=0 PRoot scan 774 → NCL 30；dirty=200 794 → 81。Opus 的 null-stub 上限 28 ms（lab/t2.json）與我 dirty=0 的 32.6 ms 一致，說明真 watcher 的額外成本 ≈ 4 ms。daemon 常駐 RSS 2.1–3.7 MB、單執行緒、閒置 0 CPU。

**推導（多 agent）**：N=4 agent × q=3 次 repo 查詢／回合 → PRoot 現況 ≈ 12×0.77 = 9.3 CPU-s，NCL（m≈10）≈ 12×0.03 = 0.36 CPU-s（≈25×，**雲端 x86 數字，裝置只能參考相對**）。這是 CPU 時間，不是牆鐘；實際受共用 tracer 排隊放大。

## 5. 實機任務包草稿（本研究不執行）

**T1 NCL 裝置驗證**：目的＝驗 H1 增益與 inotify 限制。步驟：Termux 原生側以 Bionic 編譯 `f8watchd.c`；先讀 `/proc/sys/fs/inotify/max_user_watches`、`max_queued_events`（app UID 可讀性＝`null` 待量）；對隔離前綴下的 8.7k 檔 repo（非 Stable、非現役 shard）跑 §4 E1 全套＋E2 髒檔 0/10/200/2000；ABBA 交錯 n≥10；紅色對照同 E1。控制：平衡模式、同核集合、不動 governor。預期：PRoot 下 ≥10× 於 dirty≤10。失敗：任何漏報、watch 加入失敗（ENOSPC）、增益 <3×。回退：停 daemon、移除 `core.fsmonitor`。

**T2 駐留排程**：量 `/proc/<pid>/smaps_rollup`（Rss/Swap）、4 agent 模擬回合（sleep 20 s＋CPU 爆發）前後回合起始延遲，有／無 `MADV_PAGEOUT`／`WILLNEED`；同時記 rAF p99。失敗：互動 p99 惡化或回合起始 +100 ms。回退：不啟用。

**T3 NPU／GPU 能力探針（只讀）**：app UID 對 `/dev/kgsl-3d0`（已知 rw）、`/dev/adsprpc-*`、`libcdsprpc.so` 的 `access`／`dlopen` 結果；不改 SELinux。任一不通即停。

## 6. 想挑戰其他研究員的問題

- **R01**：NCL 把 watcher 放原生側，但 tracee 對 `inotify_add_watch` 自己做會怎樣？PRoot 對 inotify 路徑翻譯後，事件路徑（host 路徑 vs guest 路徑）是否一致？bind 異動（fd 900）與 watch 失效如何整合？
- **R02**：能否把「檔案掃描結果」視為可預計算的部分求值，與 NCL 的 token 語意（單調偏移）合併成通用「增量掃描」ABI？
- **R03**：我的 daemon 以單執行緒＋socket 處理查詢；在 WALT 下，tracee→daemon 喚醒是否會落在慢核而吃掉 30 ms 固定成本？請量跨核喚醒。
- **R04**：agent 工作站日常 GPU 無淨收益（事實表 E），這是否意味 X07 異質運算的主要目標應是 CPU 排程而非 GPU？
- **R06**：若 glibc 原生化成功（無 PRoot），NCL 的增益只剩原生 1.7×（9.7 vs 16.9 ms）——你的替代架構是否讓「多 agent 重複成本」更低？

## 7. 誠實界限

- 所有雲端數字為 x86 VM；PRoot 開銷在本機（~18×）與裝置（55 vs 3 µs）倍率相近但**不等同**；增益絕對值需 T1。
- 回合的 LLM 等待、T_stall、記憶體駐留集 `null`，因此「整回合加速」只給情境不給結論。
- inotify 在建立目錄與加 watch 之間的競態窗口只有功能測試，無壓力測試；mmap 寫入我的測試通過（msync/關閉會觸發事件），但純 mmap 寫入未 flush 的情形核心不保證事件，**未獨立驗證**。
- git v2 hook 的行為只在 git 2.43 測；Termux git 2.55 未測。
- 先前技術（Watchman、git fsmonitor--daemon、Zoekt）未做系統查證；因此不主張首創，只主張「原生側 watcher＋PRoot 邊界」這個組合在本專案語境下的適用性。
- H2／H3／H4 為假說；H4 的 FLOP 與 CPU 吞吐為估計，非量測。
