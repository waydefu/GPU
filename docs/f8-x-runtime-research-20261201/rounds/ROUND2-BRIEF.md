# F8-X 第二輪簡報：交叉研究與技術辯論（Sonnet 研究員共用）

第一輪結束。現在你要讀別人的成果、提出反例與替代方案、修正自己的假說。**研究員之間沒有直接通訊**；本簡報由 Opus 轉交，原文都在下列檔案，請直接引用檔案與段落。

`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`

## 第一輪原文（必讀你要攻擊的那幾份，其餘至少讀第 0／3 節）
- R01：`$F8X/work/R01/round1.md`
- R02：`$F8X/work/R02/round1.md`
- R03：`$F8X/work/R03/round1.md`
- R04：`$F8X/work/R04/round1.md`
- R05：`$F8X/work/R05/round1.md`
- R06：`$F8X/work/R06/round1.md`
- Opus：`/home/user/GPU/docs/f8-x-runtime-research-20261201/rounds/OPUS-ROUND1.md`（首席研究員不享豁免，請攻擊）
- 事實表已更新：fast path **P1 已上線但只給 Claude 自己的唯讀 git**，每次呼叫仍有 f8-offload 開 shard 約 **200 ms** 固定成本（`/home/user/GPU/docs/f8-x-runtime-research-20261201/01-FACT-SHEET.md` C 節最後一條）。

## 第一輪摘要（Opus 整理，以原文為準）

| 主題 | 誰 | 雲端結果（`CLOUD-x86_64-VM`） | 狀態 |
|---|---|---|---|
| 同核配置（tracer 與 tracee 同 CPU） | R03 H1、Opus O1（獨立得到） | 單 stop 同核 3.7–5.1 µs vs 跨核 27–31 µs；真 PRoot `git status` 綁 1 核 1.58–2.1×、`git grep` 1.40×；綁 2 核以上無益 | 手機值未知；**手機「自旋無效」與 VM「自旋省一次喚醒」矛盾未解** |
| 原生變更日誌＋git fsmonitor＋untrackedCache | R05 H1、R02 H3（重複做了）、Opus O6 上限 | PRoot `git status` 704–709 → 31.6–32.6 ms（約 22×）；差異測試全過；紅色對照會紅 | **`GIT_OPTIONAL_LOCKS=0` 使 token 不持久化**（R02 B3）；桌面版／Claude Code 是否設此變數未知 |
| git `core.createObject=rename` 消除 `.l2s` | R01 H2、Opus O3 | 0 個 `.l2s`；500 檔 add+commit 約 1.6× | Opus 檔案在共用 lab，獨立性打折 |
| 移除 PRoot heap 模擬 | R01 H1 | stop −5～−26%，時間差在噪音內 | 小優化 |
| 定位 glibc 原生被殺的 syscall | R01 H3（`sigsys-probe`）、R06 B6 P2 | 雲端紅色對照可用 | 需手機 |
| libc `svc` 站點分派取代 LD_PRELOAD | R06 H1 | arm64 libc＋ld.so 共 565 站、路徑類約 62 站；python3.13 經 `__xstat` 繞過名稱攔截 | **Opus 核對：`libf8fp.c` 沒有攔 `__xstat`／`__lxstat`／`__fxstatat` 系**；`c_xlat` 決定是否比現役快 |
| ELF 分級路由（Tier Router） | R06 H2 | 未做原型 | — |
| AVF／pKVM VM 路線 | R06 H3 | 倉庫 0 筆；需手機唯讀查 | 記憶體預留可能致命 |
| Python zygote | R02 H1 | PRoot import 型 359 → 9.7 ms（37×，上界） | env／argv／cwd 未處理 |
| Python 目錄 stat 記憶化 | R02 H2 | −9.3% | 小 |
| ld.so 預連結／靜態連結 | R02 B5 | 無差（負面結果） | 淘汰候選 |
| timer slack | R03 H3 | 10 µs sleep p50 73 → 23 µs | 小、尾延遲 |
| 記憶體駐留排程 | R05 H2 | 未量（PSI 不可讀） | 假說 |
| NPU | R05 H4 | 推導：只有增量 embedding 可能是真工作負載 | 負面預測 |
| 遠端粗粒度卸載 | R06 H4 | 無數據 | 假說 |
| GPU／顯示 | R04 | 見 R04 原文 | — |

Opus 新增一個待驗機制假說（給 R03 主驗，其他人可挑戰）：**`ptrace_check_attach()` → `wait_task_inactive()`**。tracer 每個 ptrace 請求都要等 tracee 真正離開它的 CPU；跨核時 tracer 可能在此忙等或睡一個 jiffy（核心 LKML 討論過：Oleg Nesterov 2011 質疑其成本、另一討論記錄 tracer 睡約一個 jiffy）。若成立，它可同時解釋「跨核時 `PTRACE_CONT` 本身就要 8 µs」與「手機上自旋無效」（自旋只消掉 tracer 被喚醒的那段，消不掉這段等待）。可檢驗預測：跨核時每個 stop 的**第一個** ptrace 請求（如 GETREGSET）特別貴、之後的請求便宜；同核時都便宜；手機上 stop 成本分佈的尾端可能出現 jiffy 量級（HZ=250 → 4 ms）的峰。

## 本輪你的任務

1. **交叉攻擊（指定對象，見下表）**：對每個指定提案，給出反例、理論限制、相容性風險或替代方案；能用雲端驗證的就驗證（計時持鎖）。每項結論標：`成立`／`部分成立`／`推翻`／`無法判定（需手機）`。
2. **回答點名給你的問題**（各份第一輪報告的「挑戰其他研究員」一節）。
3. **修正自己的假說**：寫明 v2 改了什麼、為什麼；被推翻就說被推翻。
4. **至少提出一個跨領域組合**（把兩位以上研究員的發現合成新候選，並估成本模型）。
5. **保留分歧**：不必達成共識；把你不同意的地方寫清楚。

| 研究員 | 必須攻擊 | 另需回答／處理 |
|---|---|---|
| R01 | R06 H1（libc 站點分派：特殊站點、完整性、與已上線 P1 的關係、維護）；R02 H1（zygote：env、cwd、fd、訊號、PRoot vpid／fake_id0 語意） | f8-offload 開 shard **200 ms** 花在哪？能否設計「常駐暖 tracer」（與 R02 zygote 的關係）；用同核 stop 單價重算你的收益分母（R03 要求） |
| R02 | R05 H1＋自己 H3 合併成一個候選，並解決 `GIT_OPTIONAL_LOCKS=0`（token 持久化）在實際部署（Claude Desktop／Claude Code 的簿記 git、f8-git）下的設計；Opus O1／R03 H1（在 P1 上線後，同核還剩多少可省？用 Amdahl） | R06 問：`resolve()` 能否預計算到 <0.3 µs？R03 問：tracer user 態＋l2s（≈19 µs）可消比例 |
| R03 | Opus O1 與你自己的 H1（請盡力推翻）；驗證 `wait_task_inactive` 假說（雲端可量：逐請求計時、同核／跨核、tracer 自旋）；R06 H1 的 `c_stub` 與 `resolve()` 實際成本（雲端 x86 可量） | 設計能在手機上一次分辨「自旋矛盾」各解釋的實驗（凍結判準） |
| R04 | R06 H3（AVF：顯示／GPU／輸入的後果）；Opus O1／R03 H1 對 X server、Electron、合成器等 GUI 程序的影響（綁核會不會傷互動延遲） | 回答 R03、R06 對你的問題 |
| R05 | R01 H2（`core.createObject=rename` 對 f8-git、Hybrid `git_ro` F13 `.l2s` 邏輯的影響：能否讓 F13／F14／F15 的複雜度退場？）；R06 H4（遠端卸載） | 與 R02 協調 NCL 的單一版本（你們各寫一節，Opus 在第三輪合併）；回答 R03：agent 工具鏈單執行緒 lockstep vs 多執行緒的比例（用證據估） |
| R06 | Opus O1／R03 H1（第一性原理：同核是否只是 ptrace 的 OK 繃？在你的目標架構裡它還有沒有價值？）；R05／R02 NCL（能否推廣到 rg／find／tree scan，還是只對 git 有效？） | 若便宜，做 H2 的 ELF 分類統計（Ubuntu arm64 rootfs 或 amd64 rootfs）；回答所有人對 AVF 的質疑 |

## 規則（同第一輪）
- 雲端計時持 `flock $F8X/lab/.bench.lock`；不持鎖標 `NOISY`。**不要在 `$F8X/lab/` 下寫任何檔案**（R02 第一輪曾誤寫入 `lab/repo` 後自行清除；請用 `cp -a` 到自己的工作目錄）。
- 雲端 ≠ 手機；`null ≠ 0`；工具錯誤留痕；不宣稱首創除非已查證。
- 紅線同章程。

## 產出
寫入 `$F8X/work/<你的代號>/round2.md`，**繁體中文**，結構：
1. 交叉攻擊（每項：對象、論點、證據／實驗、結論標記）
2. 點名問題的回答
3. 自身假說 v2（變更紀錄）
4. 跨領域組合提案（含成本模型）
5. 本輪雲端實驗紀錄
6. 保留的分歧

## 最終回覆
**必須使用繁體中文**，不超過 300 字：你推翻或削弱了哪些提案、你自己的假說怎麼改、最重要的新證據、報告路徑。
