# Opus 首席研究員報告（2026-12-01，提交 Fable 版本；§7 為第三輪後更新）

> 雲端結果一律 `CLOUD-x86_64-VM`；本研究沒有任何手機實測。原文：三輪紀錄 [`../rounds/`](../rounds/README.md)、研究員最終報告 [`./`](README.md)；Haiku 反證完成後加入 `04-HAIKU-COUNTER-EVIDENCE.md`。

## 1. 總結論

1. **P1 上線後，Claude 工作站的主導成本已經不是 ptrace，而是「派送」。** Claude 的簿記 git 每次約 250 ms，其中約 200 ms 是 f8-offload／f8-shard 的 shell 編舞（約 24 次 exec、檔案中轉、`tail -s 0.05` 輪詢、FIFO 取件），不是 PRoot 啟動（雲端冷開 PRoot 約 5 ms）。R01 在雲端原樣重建整條鏈量到 p50 151 ms，改成「靜態 client＋原生 C daemon、fd 直通、無輪詢」後 16.8 ms（約 8.6×），語意與紅色對照通過。**這是本研究證據最強、風險最低、受益面最廣的候選（CA-1）。** 前三輪之前，倉庫裡沒有任何文件把這 200 ms 拆開過。
2. **「減少 stop 次數」與「降低 stop 單價」是兩條正交的軸，而前者在 P1 之後更值錢。** NCL v2（原生 inotify 變更日誌＋fsmonitor＋影子 index）讓 PRoot 內 `git status` 672 → 28.7 ms，且不動真 `.git/index`；`core.createObject=rename` 從源頭消掉 `.l2s`，讓 PRoot 內 git 寫入快 1.6× 並使原生 git 不再把物件判為損壞。
3. **我自己第一輪的主要主張（同核配置）被團隊正確地降級。** 機制在雲端成立，但 R03 證明雲端的跨核成本主要是 IPI 虛擬化；P1 後邊際只剩約 2.5–19%；GUI 綁核會掉幀。它現在是「只用於 CLI shard、由手機 IPI 量測決定」的條件式次要項。
4. **現役分層方向（Bionic 原生＋PRoot＋fast path＋分流）仍在帕累托前緣上**，沒有證據支持整體替換；但「哪一層最貴」已經移動：從 syscall 攔截移到派送與重複掃描。替代路線（glibc 原生、AVF VM、libc 站點分派）在本輪都降為「只查不建」，各有凍結的開啟／永久關閉條件。

## 2. 首席研究員親自完成的研究

| ID | 內容 | 型態 | 結果與後續 |
|---|---|---|---|
| 實驗室 | 在雲端以 `termux/proot` `c0b2d09`（裝置補丁基底）建 x86_64 PRoot、8.7k 檔合成 repo、`f8x-mechbench`（8 種攔截機制＋`pipepp`）、`f8x-probe`（25 項核心能力探針，含應紅自測）、aarch64 交叉編譯檢查 | 工具 | 所有研究員共用；探針與 mechbench 已寫成實機任務包 DP-00／DP-01 |
| O1 | 同核配置：單 stop 同核 3.7 µs vs 跨核 27.4 µs；真 PRoot `git status` 643 → 304 ms | C | R03 獨立重現（1.58–1.70×）後又削弱；**接受降級為 CA-4 條件式** |
| O2 | 單一 tracer 下 git preload 執行緒的收益來自攤薄喚醒而非平行（未綁 943.6 → 643.0 ms；同核無差） | C | 成立，作為成本模型的一部分 |
| O3 | `core.createObject=rename` 消除 `.l2s` | C | R01、R05 加強（1.6×、fsck、遷移器）；**成為 CA-3 核心** |
| O4 | PRoot 吞掉 tracee 自己的 seccomp SIGSYS：`src/tracee/event.c` 把所有 `SYS_SECCOMP` SIGSYS 交給 `handle_seccomp_event()` | S＋C | 根因已定位；相容性修補候選（未列為本輪架構） |
| O5 | 「自送訊號 handler 在 PRoot 下不執行」在上游 x86 PRoot 不重現 | C | 範圍縮小到 arm64／fast 補丁；列入實機任務 |
| O6 | fsmonitor null hook 上限 28.3 ms | C | R02、R05 以真 watcher 量到 28.7–32.6 ms，O6 只作上限核對 |
| O7 | Claude Code 2.1.333 二進位：git 讀取 `GIT_OPTIONAL_LOCKS=0`、一條 status 為 `1`、部分呼叫私有 `GIT_CONFIG_GLOBAL` | S | 決定 NCL 設定必須寫在 repo 本地；R02、R05 已據此驗證 |
| O8 | 假說：SM8850 上 Android 本身是 Gunyah primary VM，跨核 IPI 經 EL2，因此雲端 VM 反而貼近手機 | 假說 | R03 指出張力（若 IPI 虛擬化，手機自旋應有效，實測無效）；R06 認為不該用來外推。**維持未證實，只由 DP-IPI 判定，不作外推依據** |
| 補充 | 提出被三輪遺漏的競爭選項 CA-1N（簿記 git 直通原生 git） | 推理 | R01 雲端驗出 index uid 翻轉全量重算（70.2 vs 19.6 ms），`core.checkStat=minimal` 可消；R02 指出 CA-1N 會讓 NCL 對簿記那一路只省約 10 ms |
| 理論 | 成本模型 [`../06-COST-MODEL.md`](../06-COST-MODEL.md)：`T = T_native + N_stop·(c_rdv + c_hdl) + N_extra·c_io + T_queue`，三條正交軸 | 推導 | 第三輪後需加入第四項：派送固定成本 `T_dispatch` |

## 3. 跨研究員統整

### 3.1 修正後的成本分解（Claude 簿記 git 一次，裝置 P1 現況）

```
T_call ≈ T_dispatch（≈200 ms，裝置分解 null；雲端模擬 151 ms 中 ≈96–101 ms 是 f8-offload 編舞、≈25 ms 是 tail 輪詢）
       + T_git_under_proot-fp（78–84 ms；其中 O(檔案數) 的 stat 約 9,403 次 × 每次單價）
```
- CA-1 攻擊 `T_dispatch`；CA-2 攻擊 9,403 這個**次數**；fast path（已上線）攻擊**單價**；CA-4 攻擊單價中的會合項；CA-1N 同時移除兩項（不進 PRoot、不開 shard），但只適用於合格 repo 的唯讀子命令。

### 3.2 已解決的矛盾

| 矛盾 | 解法 |
|---|---|
| R06「廠商二進位用 `__xstat`」vs R01「Ubuntu 套件 0 個 `__xstat`」 | 兩者皆真：只影響廠商預編檔（Electron／Claude／Chromium），對只服務 git 的 P1 零影響；P2／P3 延伸前必須先補（CA-5 階段 0） |
| NCL 寫 index vs P1 唯讀承諾 | R02 影子 index（選項 C）：真 index 位元組不變；需檔尾 SHA-1 同步戳＋子命令白名單（兩個紅色對照證明兩者都必要） |
| 「200 ms 是 PRoot 啟動」（事實表預設）vs 雲端 | R02、R01 推翻：冷開 PRoot 約 5 ms；主體是編舞 |
| R04 第一輪「PRoot 客戶端沒有 SysV shm」 | R04 自己推翻：現役以 libandroid-shmem 編譯，設計上相通；實際路徑需手機 T1′ |

### 3.3 未解的矛盾與關鍵未知（交給 Fable 與實機）

1. **手機「tracer 自旋無效」**：VM 上自旋省一次喚醒；手機無效。可能解釋有六種（R03 final 的 D1′ 決策表），H-O8 與其互有張力。
2. **裝置上 200 ms 的分解**：是 `null`。若主體是 Android 專屬項（TermuxService、SELinux、冷 page cache），CA-1 的倍率會小於雲端的 8.6×。CA-1 的實機任務 P-CA1 必須**先量再改**。
3. **index 寫入權的統一政策**：CA-2（影子 index）與 CA-1N（原生唯讀 git 讀真 index、`checkStat=minimal`）對 `.git/index` 的假設不同，需要一致的裁決。
4. **CA-1N 的安全面**：原生 git 在宿主執行 repo 內的 hook／filter／textconv／fsmonitor 設定；R01 只有靜態推理的安全閘，未實作。
5. **agent 回合分母**：LLM 等待、換出回填都是 `null`，所有倍率都只是工具層的。

### 3.4 統一比較基準的實際覆蓋（誠實）

| 基準 | 雲端 | 手機 |
|---|---|---|
| 原版 PRoot（`c0b2d09`） | 已建、已量（x86_64） | 既有證據（Step 0） |
| 現役 fast9+09c | **未建**（R01 判斷 AArch64 專屬補丁無法對應，未做） | 既有證據 |
| fast path 原型／P1 | **無法**（aarch64 trampoline） | 既有證據（STEP1C、P1-LIVE） |
| Termux Native（Bionic） | 無法 | 既有證據（Step 0）；本研究未新增 |
| glibc 原生化／替代 Runtime | 只有靜態分析與探針 | `null`，由 `sigsys-probe`／AVF 唯讀查詢決定是否開題 |
功耗、溫度、持續效能、input-to-photon：本研究全部 `null`，只有任務包。

## 4. 首席研究員建議的候選架構（供 Fable 獨立裁決，可全盤否定）

**分層、互補，不是單選。** 依「證據強度 × 受益面 ÷ 風險」排序：

| 順位 | 層 | 內容 | 前提閘門（手機） | 授權需求 |
|---|---|---|---|---|
| 1 | CA-1 派送重構 | 靜態 client＋原生 C daemon、SCM_RIGHTS fd 直通、無輪詢；保留 in-place 退路 | P-CA1：先把裝置 200 ms 拆成時間戳段；v2 ≥3× 且語意差異清單全過 | 修改現役 f8-offload：**需另行授權** |
| 2 | CA-3 源頭消除 | repo 本地 `core.createObject=rename`＋`.l2s` 遷移器；F13 在遷移後退場、F14／F15 保留 | 手機 link vs rename 對照＋遷移器在裝置 rootfs 演練 | 改使用者 repo 設定：需使用者同意 |
| 3 | CA-2 NCL v2 | 原生 inotify daemon＋fsmonitor v2＋影子 index；只服務仍在 PRoot 內的 git | `max_user_watches`、inotify 漏事件差異測試、影子 racy／split-index | 新常駐程式：需授權 |
| 3' | CA-1N 原生簿記 git | 合格 repo 的唯讀子命令直通 Termux git；`checkStat=minimal`、拒絕危險 config／`.l2s`／worktree | CA-3 完成＋安全閘實作與紅色對照 | 需授權；安全審查 |
| 4 | CA-5 階段 0–1 | libf8fp 補 `__xstat` 系＋唯讀覆蓋稽核 | 只在 P2／P3 延伸前需要 | 改 libf8fp：需授權 |
| 條件 | CA-4 同核 | 只用於 CLI shard、每 shard 一顆閒核、可重挑；不碰 GUI | DP-IPI：跨核 IPI ≥10 µs 才做 | 需授權 |
| 只查不建 | CA-6、CA-7、CA-8 | glibc 原生閘門（`sigsys-probe`）、AVF 唯讀查詢；MIT-SHM 實際路徑 T1′；記憶體駐留量測 | 各自凍結決策表 | 唯讀查詢需 ADB lane 5038 授權 |

## 5. 偏誤與流程自查

- **確認偏誤**：O1 是我的發現，第二、三輪被兩位研究員削弱；我接受並把它降為條件式，且在第二輪簡報中把它列為「請盡力推翻」的對象。
- **獨立性受損**：我的 t1–t3 實驗檔在第一輪期間放在共用 `lab/`，R05 引用了它；R01 的 `createObject` 結論與我相同但未引用。已在 [`../rounds/README.md`](../rounds/README.md) 註明。
- **重複研究**：NCL 由 R02 與 R05 在第一輪各做一次（我的分派造成，簡報對兩人都提了變更日誌方向）；第二輪起合併由 R02 主筆。
- **我自己的工具錯誤**：一組 mechbench 未持鎖（標 `NOISY` 保留）；mechbench USER_NOTIF 迴圈少算一次 stat；自送訊號測試變數未宣告 `volatile`。全部留痕於 [`../rounds/OPUS-ROUND1.md`](../rounds/OPUS-ROUND1.md)。
- **模型層級**：Haiku 的反證不因模型較小而降權；見 Haiku 反證報告與我的回應。

## 6. 提請 Fable 裁決的問題

1. 證據是否足以做「架構研究裁決」（選定待驗證架構），還是必須 `RESEARCH-REQUIRED`？若後者，最少需要哪幾項手機量測？
2. CA-1／CA-1N／CA-2 三者在簿記 git 路徑上的關係與先後順序。
3. `.git/index` 寫入權政策（影子 index vs 原生唯讀讀真 index vs 授權寫回）。
4. CA-1N 在宿主執行 git 的安全邊界是否可接受，或應永久排除。
5. 哪些候選應明確淘汰（例如 libc 站點分派、ld.so 預連結、heap 模擬作為架構項、cpuidle 假說）。

## 7. 第三輪後更新（使用者追加 R07、試算表特派 Haiku H5–H8、Haiku 第二輪）

本節優先於前面各節；前面的文字保留為提交當時的立場。

1. **H-PLACE（同核配置）重評**：使用者試算表引出的 DroidDeck 原文在**同 SoC SM8850** 記錄了同核效應（stat 25.8 → 14.0 µs、ptrace 15.5 → 6.2 µs，經 adb）並建議「不要把 tracer 與 tracee 分開」。同核不是原創，前一輪審查與本研究第二輪都低估了它。它仍需在 F8 的 app UID（Termux seccomp 下）以 DP-01 驗證；GUI 與並行界線不變。
2. **R07（Rust）**：語言與架構必須分開；可觀測差距幾乎都來自架構或函式庫。CA-1 維持 C，但 R01 在 R07 要求下以 ASan／UBSan fuzz 自己的 daemon，找到堆積寫入與讀取溢位、以及與語言無關的 confused deputy（已修）。Haiku H4R2-04 指出：daemon 以原生身分處理 guest 可控輸入，**記憶體錯誤是安全問題而非只是可靠性問題**；「C＋fuzz」是帶殘餘風險的承受決策，Rust 解析層是替代方案——交 Fable 與使用者裁決。
3. **O9（git 2.55 內建 fsmonitor）**：計時可信（282.4 → 21.3 ms），但正確性只 1 情境、PRoot 端跑的是宿主自建 git 2.55 而非 Ubuntu rootfs 內的 git；採用前需 Ubuntu rootfs 內實測與 ≥9 情境差異測試；並與「不得自動寫 `.git`」紅線衝突（IPC socket、cookies）。
4. **O10（tracer 死法）**：n=5／臂重複後，SIGQUIT 與 EXITKILL 的清理行為成立；「孤兒以 ENOSYS 空轉」降為未重現的單次觀察；EXITKILL 只做冒煙測試；觸發情境因使用者已關閉 phantom killer 而縮小；不列上游投稿。
5. **AVF 關閉**：使用者本機總表確認 Gunyah 只開受保護 VM，CA-6 的 AVF 分支依凍結決策表永久關閉。
6. **重複研究與 Hybrid 2.0**：CA-1 應沿用 Hybrid 2.0 daemon 的准入與 frame 上限；CA-8 以 Stage 7.5 實測 PSS 為起點；F13 去留與試算表「下一步」衝突，需裁決。
7. **Opus 自己的錯誤（本輪）**：比較矩陣中位數表誤貼（已更正）；O10 空轉主張未存證（已降級）；第一輪 t1–t3 原始檔未收錄（已補）。

新增提請 Fable 裁決的問題：
6. LP-3：常駐 daemon 是否接受「C＋sanitizer fuzz＋身分閘」的殘餘風險，或要求 Rust 解析層。
7. `.git` 寫入政策：O9 的 socket／cookies、影子 index、F13 去留，三者一併裁決。
8. O10 EXITKILL：本地強韌性補丁是否值得（生命週期取捨），或只補 SIGTERM 處理。
