# F8-X 原創假說資料庫（第三輪後，Haiku 反證前）

> 性質標記：`既有`＝既有技術；`組合`＝原創組合（先前技術查證不完整時不宣稱首創）；`實作`＝本研究的原創實作（原型）；`假說`＝未驗證。狀態：`支持（雲端）`／`削弱`／`推翻`／`待手機`／`淘汰`。所有「支持」都只到 `CLOUD-x86_64-VM` 層級。原創性最終查核見 Haiku H4 報告。

| ID | 假說（可反駁形式） | 提出 | 性質 | 狀態 | 推翻條件（摘要） | 主要證據 |
|---|---|---|---|---|---|---|
| H-DISP | f8-offload 的約 200 ms 主要是 shell 編舞與輪詢，不是 PRoot 啟動；事件驅動派送可把派送降到「新 tracer＋exec」的下限 | R01、R02（Opus 整合） | 組合＋實作 | 支持（雲端，151 → 16.8 ms）；**裝置 12-01**：分解為 `CHOREO_DOMINANT`（編舞 0.576、交接 0.329、am 0）；v2 p50 41.87 ms 對 v1 210.55 ms（0.199×），但 V3 判 `NOT_GO`（2 項 SIGPIPE 語意差異，見 `dp-ca1b-20261201`；**12-01 更正**：差異來自 `termux-bg-run` 測試環境阻擋 SIGPIPE，不是 PRoot，也不是日常行為，見該目錄 `CORRECTION-20261201.md`） | 裝置時間戳分解顯示主體是 Android 專屬項，v2 仍 ≥100 ms | R01 final §2 |
| H-NATGIT | 合格 repo 的唯讀簿記 git 直通原生 git，可同時移除派送與 ptrace；`checkStat=minimal` 可消除 uid 翻轉重算 | Opus 提出、R01 評估 | 組合 | 部分支持（雲端）；安全閘未實作 | 安全閘紅色對照失敗、或原生 git 執行 repo 內程式 | R01 final §3 |
| H-NCL | 原生 inotify 變更日誌＋fsmonitor v2＋untrackedCache 讓 PRoot 內 `git status` lstat 降到 <3% 且輸出逐字相同 | R05、R02 | 組合＋實作（自製 daemon **已被 H-BUILTIN-FSM 部分取代**，降為 git 2.43 的過渡橋接） | 支持（雲端，約 22–25×） | 任一差異測試漏報；`max_user_watches` 不足；手機 <3× | R02 final §2、R05 round1 |
| H-SHADOW | 影子 index＋檔尾 SHA-1 同步戳＋子命令白名單可在不寫真 index 下維持 fsmonitor token | R02 | 組合＋實作 | 支持（雲端，真 index 20 次讀取前後 sha256 不變；兩個紅色對照變紅） | split-index／racy／多寫入者競態下出錯 | R02 final §2.5.1 |
| H-RENAME | `.l2s` 大宗來自 git `core.createObject=link`；改 rename 消除 `.l2s` 且 PRoot 內寫入更快 | Opus O3、R01、R05 | 既有設定＋組合診斷 | 支持（雲端，1.61×，原生對照 1.05×）；**裝置 12-01**：`D2 INCONCLUSIVE`（PRoot 1.178×，原生對照 1.202×；rename 0 個 `.l2s`、fsck 乾淨，見 `dp-ca3-20261201`） | 手機 link vs rename 無差，或 rename 造成任何 git 異常 | R05 final |
| H-L2SMIG | 既有 repo 的兩跳 `.l2s` loose object 可安全轉回真檔，fsck 乾淨、HEAD 不變 | R05 | 實作 | 支持（雲端，339 物件） | 斷電原子性、pack 內物件、裝置 rootfs 差異 | R05 final |
| H-PLACE | 同核配置大幅降低 PRoot 每 stop 成本 | Opus O1、R03 H1 | **既有技術**（同 SoC 的 DroidDeck 已記錄並建議「不要把 tracer 與 tracee 分開」；gVisor 亦提過 CPU binding）；F8-X 新增的只有雲端 IPI 拆解與只用於 CLI shard 的策略 | **同 SoC 第三方手機證據支持**（DroidDeck：stat 25.8 → 14.0 µs、ptrace 15.5 → 6.2 µs，adb shell 條件）；雲端主要是 IPI 虛擬化；P1 後邊際 2.5–19%（推導）；GUI 綁核掉幀；F8 app UID 下待 DP-01。**裝置 12-01**：DP-01 先導 `UNDERPOWERED`（σ 0.228，需 50 輪），仍未驗證，D3 維持關閉 | 手機（app UID）同核／未綁比 > 0.85 | R03 final、R04 round2、Haiku H5-1 |
| H-O8 | SM8850 上 Android 是 Gunyah primary VM，跨核 IPI 經 EL2，雲端 VM 反而貼近手機 | Opus | 假說 | 待手機；與「手機自旋無效」有張力。**裝置 12-01**：DP-00 看到 `/dev/gunyah`、`/sys/hypervisor/type` 存在、`/dev/kvm` 不存在（依任務包說明，這些不決定 H-O8）；`pipepp` 沒有量到（DP-01 先導統計力不足） | DP-IPI 跨核 ≤4 µs | OPUS-ROUND2 |
| H-WTI | `wait_task_inactive()` 是跨核 ptrace 成本與手機自旋無效的主因 | Opus | 既有機制的假說 | **部分推翻**（雲端只多 0.3–1.3 µs，無 jiffy 峰） | — | R03 round2 |
| H-SPIN | 手機自旋無效有六種候選解釋（含核心路徑、IPI 型態、cpuidle） | R03 | 假說 | 待手機（D1′ 決策表） | 見 R03 final | R03 final |
| H-IDLE | cpuidle 退出是跨核成本主因 | R06 | 假說 | **推翻（雲端）**：燒核後 stop 反而變慢 | — | R06 round2 |
| H-COV | 名稱攔截漏掉 `__xstat` 系；補上後涵蓋廠商預編二進位 | R06 | 既有符號＋組合 | 支持（雲端，0 → 219）；對 P1 零影響（R01：Ubuntu 套件 0 個 `__xstat`） | 補上後語意差異 | R06 final、R01 round2 |
| H-LIBC | 改 libc 路徑類 `svc` 站點分派取代 LD_PRELOAD | R06 | 既有（zpoline／ASC-Hook 類）＋組合 | **淘汰為預設路線**：`resolve()` 下限約 1.15 µs，不比現役快；只保留為覆蓋保險 | — | R06 final、R03 round2 |
| H-TIER | 以 ELF 分類在 execve 時選攔截機制 | R06 | 組合 | 降為唯讀稽核工具（階段 1） | 分類錯誤率 >1% | R06 final |
| H-GLIBC | 原生 glibc 被 app seccomp 殺的 syscall 可由 ptrace 取 `si_syscall` 一次定位 | R01 | 既有手法的診斷組合 | 待手機（探針已有紅色對照）；**裝置 12-01** DP-00：原生被 SIGSYS 殺的有 io_uring_setup、fanotify_init、rseq、faccessat2、openat2（PRoot 內都回 ENOSYS 或模擬成功） | filter 為 KILL 型無法觀察 | R01 round1 |
| H-AVF | AVF／Gunyah VM 可作為相容性最高的逃生口 | R06 | 既有技術 | 待手機唯讀查詢；**記憶體可能致命**（VM 上限約 1.2–1.7 GiB，Electron 不可能）；GUI 只能 headless | `vm.supported` 屬性或 virt APEX 不存在 | R06 final、R04 round2 |
| H-ZYG | Python fork-server 可吃掉 import 型啟動成本 | R02 | 既有（Zygote／forkserver） | **縮限**為可預載解譯器；R01 驗出 5 個缺陷 | — | R02 final、R01 round2 |
| H-WARM | 常駐暖 tracer／暖 shard 池可消 200 ms | R02、R01 | 既有 | **推翻**（雲端冷開 PRoot 約 5 ms；v2 派送已把新 tracer 壓到 12.5 ms） | — | R02 round2、R01 final |
| H-NOHEAP | 移除 PRoot heap 模擬（brk/mremap 不陷入） | R01 | 既有（Pons `PROOT_NO_HEAP`） | 降為雜項（同核下約 0.1%） | — | R01 round2 |
| H-PRELINK | ld.so 預連結／靜態連結是槓桿 | R02（自我否定） | 既有 | **淘汰**（PRoot 下 6.2 vs 6.4 ms） | — | R02 round1 |
| H-SLACK | 縮小 timer slack 降低短逾時尾延遲 | R03 | 既有 API | 小項；待手機 | 手機 slack 被覆寫或功耗上升 | R03 round1 |
| H-SHM | MIT-SHM 在 PRoot 客戶端與 Termux:X11 之間失效 | R04 | 假說 | **R04 自我修正**：設計上相通（libandroid-shmem）；實際路徑待手機 T1′；修好的上限僅約 0.04 核（文字負載） | — | R04 round2／final |
| H-RESID | 多 agent 的真正瓶頸是記憶體駐留與換出，不是 CPU | R05 | 假說 | 待手機（PSI 不可讀） | — | R05 round1 |
| H-NPU | NPU 在 agent 工作站只有增量 embedding 可能是真工作負載 | R05 | 推導 | 負面預測維持 | app UID 可用 FastRPC 且有實際語意索引需求 | R05 round1 |
| H-REMOTE | 長任務遠端卸載有損益點 `W* = (RTT + D/B) / (1 − 1/k)` | R06、R05 | 既有 | 公式成立；RTT、k 皆 `null` | — | R05 final |
| H-SIGSYS | PRoot 吞掉 tracee 自己的 seccomp SIGSYS | Opus O4 | 根因分析 | 根因已定位（原始碼＋雲端重現） | — | OPUS-ROUND1 |
| H-SELFSIG | 自送訊號 handler 在 PRoot 下不執行 | 既有開放問題 | — | 上游 x86 不重現；縮小到 arm64／fast 補丁 | — | OPUS-ROUND1 |
| H-EXITKILL | PRoot 未設 `PTRACE_O_EXITKILL`：tracer 被 SIGKILL 時 tracee 脫離；加上後 tracee 一起結束 | Opus O10 | **既有技術**（ptrace 選項，Linux 3.8 起）＋對 PRoot 上游未設此選項的觀察 | 支持（雲端，n=5／臂）；「孤兒以 ENOSYS 空轉」降為未重現的單次觀察；回歸僅冒煙測試；觸發情境因 phantom killer 關閉而縮小；**不列上游投稿**（Haiku H7-01）；**裝置 12-01**：`D4 PASS`（實驗副本；基準 3×5 存活、EXITKILL 0×5；兩版 `fast9_regress` OK，見 `dp-exitkill-20261201`） | 手機上 tracer 被殺仍無孤兒 | OPUS-ROUND3；**裁決後**：孤兒 tracee 空轉在雲端重現 16／16（`rounds/OPUS-POST-VERDICT.md` P5）；DP-EXITKILL 雲端乾跑：基準 2×5 存活、EXITKILL 0×5 |
| H-BUILTIN-FSM | git 2.55 內建 fsmonitor daemon（原生側）可經 `.git` IPC 服務 PRoot 內 git 2.55 | Opus O9（Haiku H4-03 觸發） | 既有技術（上游功能）＋組合驗證（單情境） | 計時支持（雲端，282.4 → 21.3 ms，n=15）；**正確性只 1 情境、未在 Ubuntu rootfs 內測**；**與「不得自動寫 `.git`」紅線衝突待裁決**（Haiku H5-6） | 手機 inotify 上限不足或漏事件 | OPUS-ROUND3；**裁決後更正**：daemon 停止的對照無效（`git status` 會自動重啟 daemon），正確性只剩 1 情境的一致性比對（`rounds/OPUS-POST-VERDICT.md` P1） |
| H-FREQ | 同核時兩個交替工作把負載疊在一顆核上，調頻器給較高頻率；跨核時每核負載低而被降頻——這是 Android 調頻特有、有利同核的機制，與 IPI 是否虛擬化無關 | Fable（裁決 §2.5） | 假說 | 未驗證；DP-01 以燒核格（X23B）＋升頻檢查＋cpuidle 計數＋freq-only 對照判別（S4b）；燒核同時阻止閒置，未分離前不得以燒核結果單獨支持 H-FREQ（Haiku H2S4-1） | 燒核格確認升頻後跨核仍不變快；或 freq-only 對照無效而測試核燒核有效（則為 H-IDLE） | `08-FABLE-VERDICT.md` §2.5；`evidence/.../S4b/` |
| LP-1 | 熱路徑短命 Python 工具依「實際工具、雙方硬化旗標、扣除啟動基線的端到端比值」逐個編譯化 | R07（Opus 裁決判準） | 既有手段的決策規則 | f8-redline 一例：PRoot 原始比值 8.2×（未硬化）／6.8×（硬化），原生 21.3×；**R07 的「19×」點估計不可重現且對基線極敏感，不得引用**（Haiku H1R2-3、H2R2）；R02：空程式比值 4.2× | 手機實際工具比值 < 5× | R07 final、R02 r07-cross |
| LP-2 | 常駐 daemon：先定信任邊界與並行模型（多行程 vs 多執行緒），最後才選語言 | R07、R05 | 決策規則 | R05 雲端：同行程 4 執行緒 vs 4 行程慢 6.4–13.5×（GIL 足以造成 0.608× 量級，但未證就是成因） | — | R07 final、R05 r07-cross |
| LP-3 | 常駐 daemon 的記憶體安全閘：sanitizer fuzz＋`SO_PEERCRED`／`TracerPid` 身分閘；C 加 fuzz 是**帶殘餘風險的承受決策**（daemon 以原生身分處理 guest 可控輸入，記憶體錯誤即沙箱外程式碼執行），Rust 解析層是替代方案 | R07、R01、Haiku H4R2-04 | 既有技術組合 | 雲端：C 版 `f8d` fuzz 899／1074 筆 sanitizer 報告（修正後 0）；Rust 慣用寫法 0 panic（未觀察到，非證明）、直譯 C 寫法 110–146 次 panic（輸出未存檔，Haiku H1R2-7）；confused deputy 與語言無關 | 使用者裁決風險承受 | R07 final、R01 r07-cross |
| LP-4 | Hybrid 2.0 四路 0.608× 的成因需四因子分離：直譯器建置、分配器、版本、GIL | R07、R02、R05 | 實驗設計 | 未分離；R02：`PYTHONMALLOC=malloc` 讓 `json.loads` 慢 36–40% | — | R07 final |
| H-GLIBC-PIN | 版本釘選的原生 Claude Code（glibc-runner，不經 PRoot）可整段取消 PRoot 派送（範圍大於 CA-1N） | Haiku H4-11、H4R2 | 社群既有做法（二手） | 未評估；社群 issue 指 v2.1.113 起原生 Termux 需 glibc、升級會打破 | 裝置無法重現社群成功 | 04-HAIKU |
| H-NEST | Android 上巢狀 proot 可能死鎖（社群二手） | Haiku H4-12 | 二手 | 未測；P-CA1 須加巢狀檢查 | — | 04-HAIKU |
| ALT-SPARSE | sparse-checkout 直接減少 N（lstat 數） | Haiku H4 | 既有 git 功能 | 未評估；改變使用者語意，需使用者決策 | — | 04-HAIKU |
| ALT-MANYFILES | `feature.manyFiles`／index v4 等零風險 git 設定 | Haiku H4 | 既有 git 設定 | 未測；低成本，建議在副本上量 | — | 04-HAIKU |
