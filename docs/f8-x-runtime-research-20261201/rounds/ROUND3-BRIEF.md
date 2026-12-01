# F8-X 第三輪簡報：深化研究與架構競爭（Sonnet 研究員共用）

`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`

前兩輪原文：`$F8X/work/R0x/round1.md`、`round2.md`（R04 第二輪可能晚到）；Opus：`/home/user/GPU/docs/f8-x-runtime-research-20261201/rounds/OPUS-ROUND1.md`、`OPUS-ROUND2.md`（含 O7、O8）。

## 第二輪後的局勢（Opus 整理，以原文為準）

1. **固定派送成本才是 P1 之後的主導項。** P1 上線後 Claude 簿記 git 每次約 250 ms，其中約 200 ms 是 f8-offload／f8-shard 派送。R02 雲端：冷開 PRoot 只要約 5 ms，暖 exec-server 無增益 → 200 ms 不是 PRoot 啟動。R01 雲端：f8-offload 的純 bash 編舞（空殼 shard）p50 101.5 ms vs 對照 4.9 ms，其中 `tail -f -s 0.05 --pid` 輪詢約 25 ms。Opus 核對原始碼：輸出經檔案＋兩個 `tail -f -s 0.05` 轉送（`core-src/f8-proot-fast/shard/f8-offload:60-61`）；裝置既有紀錄 shard daemon FIFO 派送約 113–128 ms（`evidence/session/proot/AUTO-SHARD-01-RESULT.md`）。裝置上 200 ms 的分解仍是 `null`。
2. **同核配置降為條件式、次要項。** 機制在雲端成立，但 R03 證明雲端跨核成本主要是 IPI 虛擬化；綁忙核更慢；多路並行須各綁不同核；P1 後邊際約 2.5–19%。Opus O8 提出：手機上的 Android 可能本身就是 Gunyah 下的 VM（IPI 經 EL2），若成立則雲端模型反而貼近手機——待 DP-00／DP-01 判定。
3. **NCL 收斂到 git，並合併為 v2。** R02：daemon 內建 refresher（≥2 s debounce，避開 racy-git），原生側寫回 index；fsmonitor 只寫 repo 本地 config；Claude Code 的 `GIT_OPTIONAL_LOCKS` 0/1 混合下增量仍成立。**未決衝突**：refresher 寫 `.git/index`，與 P1「唯讀 git」承諾衝突（需裁決）。rg／find 沒有對應協定。
4. **`.l2s` 源頭消除（`core.createObject=rename`）強化。** R05：link 模式下原生 `git fsck` 報 bad sha1；F13 可在 repo 遷移後退場，F14／F15 必須保留。
5. **覆蓋缺口的真實範圍。** R01：Ubuntu 套件（python3.12、node、git、find、rg）0 個 `__xstat`；R06：廠商預編二進位（claude 原生檔、chromium）引用 `__xstat`（雲端 x86_64 映像）。Opus 已核對 `libf8fp.c` 沒攔 `__xstat` 系。結論：對現役 P1（只 git）無影響；P2／P3 延伸到 Electron／Claude 時才是缺口。
6. **zygote 縮限**：R01 驗出 5 個缺陷（hash seed、env／argv、併發序列化、孤兒、BrokenPipe）；R02 自己降級為「只限可預載的解譯器」。
7. **負面結果**：ld.so 預連結淘汰；heap 模擬移除降為雜項；cpuidle 假說在 VM 被推翻；`wait_task_inactive` 是次要項；`resolve()` 驗證下限約 1.15 µs（<0.3 µs 做不到，工作樹不得放寬 TOCTOU）。
8. **顯示（R04 第一輪）**：顯示路徑只占 Cursor session CPU 5.3–7.6%（Amdahl 上限）；**MIT-SHM 失效疑點**：Chrome／Mesa WSI 只用 SysV `shmget`，關掉 MIT-SHM 客戶端 CPU 2.25×；PRoot sysvipc 是 PRoot 內模擬，Termux:X11 可能看不到。R04 第二輪深化中。

## 本輪任務：架構競爭

Opus 把候選整理成下列「架構層」。每位研究員負責撰寫指定候選的**完整規格**，並對其他候選給出**競爭評分**。允許推翻前兩輪結論（包括你自己的）。

| 代號 | 候選架構層 | 主筆 | 協作／挑戰 |
|---|---|---|---|
| CA-1 | **派送路徑重構**：f8-offload／f8-shard 的事件驅動化（去掉輪詢、去掉檔案中轉；可評估把呼叫者 stdout／stderr fd 以 SCM_RIGHTS 直接交給 shard、常駐 shard 池＋條件式同核） | R01 | R03（同核策略）、R02（暖程序經驗） |
| CA-2 | **NCL v2**：原生 inotify 變更日誌＋git fsmonitor v2＋untrackedCache；必須給出解決「寫 `.git/index` vs 唯讀承諾」的設計選項（例如 daemon 自有影子 index `GIT_INDEX_FILE` 只給唯讀 git 用、或只依賴 locks=1 的 status、或經使用者授權寫回），並比較正確性風險 | R02 | R05（agent 整合、部署條件） |
| CA-3 | **源頭消除**：`core.createObject=rename`、pnpm `package-import-method`、既有 repo 的 `.l2s` 遷移、F13 退場條件 | R05 | R01 |
| CA-4 | **配置策略（條件式同核）**：每 shard 一顆閒核、可重挑、不碰 GUI；把 H-O8 納入外推；凍結手機判準 | R03 | R06、R04 |
| CA-5 | **攔截覆蓋演進**：libf8fp 補 `__xstat` 系＋覆蓋稽核工具（ELF 分類 Tier Router）→ 必要時 libc 站點分派；明確寫出各階段的淘汰條件 | R06 | R01 |
| CA-6 | **逃生口評估**：glibc 原生閘門（`sigsys-probe`）、AVF／Gunyah VM；寫成「什麼證據出現就開這條路／就永久關閉」 | R06 | R04（顯示後果） |
| CA-7 | **顯示：MIT-SHM 修復與互動延遲分解** | R04 | — |
| CA-8 | **Agent 層資源治理**：記憶體駐留、並行上限與 CA-1／CA-4 的交互、長任務遠端卸載的損益點、NPU 負面預測 | R05 | R02 |

## 每位研究員的產出（兩個檔案）

### A. `$F8X/work/<代號>/final.md` ——你的**獨立研究報告最終版**（交付物，繁體中文）
1. 摘要（5–10 行：你的最終立場）
2. 你主筆候選的完整規格：章程十項（盲點、根因、可反駁假說、技術性質標記、理論上限與成本模型、最小原型、正／負／差異測試、相容性與失敗條件、可重現實驗、回退與淘汰條件）
3. 實機任務包（若需要）：目的、指令、控制變因、**先凍結的判準**、預期、失敗條件、回退；明確標出需要哪一種授權
4. 你對其他候選的評分（見 B 的欄位），並寫出你最不同意的一點
5. 三輪中你被推翻或自己撤回的主張（淘汰紀錄）
6. 誠實界限

### B. `$F8X/work/<代號>/matrix.json` ——比較矩陣的你這一份評分
```json
{"rater":"R0x","scores":{"CA-1":{"perf_ceiling":0-5,"evidence":0-5,"compat_risk":0-5,"impl_cost":0-5,"maint_cost":0-5,"reversibility":0-5,"needs_device":true,"note":"..."}, "...":{}}}
```
（`compat_risk`、`impl_cost`、`maint_cost` 數字越大越**差**；其餘越大越好。評不了的填 `null`，不要填 0。）

## 規則
- 同前兩輪：雲端計時持鎖、`CLOUD-x86_64-VM` 標記、`null ≠ 0`、工具錯誤留痕、不宣稱未查證的首創、不寫入 `$F8X/lab/`、不改 `/home/user/GPU`。
- 不修改任何現役元件；凡是需要改現役（例如 f8-offload 的 `-s 0.005`）一律寫成「需另行授權的工程任務」。
- 本輪是最後一輪 Sonnet 研究；之後 Haiku 反證、Fable 裁決。請把證據寫到 Fable 能獨立複核的程度（指令、原始檔路徑、樣本數）。

## 最終回覆
**必須使用繁體中文**，不超過 300 字：你主筆候選的一句話結論、最強與最弱的證據、你給各候選的總排序、兩個檔案路徑。
