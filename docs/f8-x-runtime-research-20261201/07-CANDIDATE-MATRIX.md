# F8-X 候選架構比較矩陣（七位研究員評分，Fable 裁決前）

> 原始評分：[`reports/R0x-matrix.json`](reports/README.md)；彙整腳本：[`reports/aggregate_matrix.py`](reports/aggregate_matrix.py)（`null` 不計入中位數、不當 0）。評分是研究員判斷，不是量測；量測證據見各最終報告。手機數字全部 `null`。

## 1. 候選定義

| 代號 | 候選 | 主筆 | 攻擊的成本項 |
|---|---|---|---|
| CA-1 | 派送路徑重構：靜態 client＋原生 C daemon，stdout／stderr 以 SCM_RIGHTS 直通，無輪詢，保留 in-place 退路 | R01 | `T_dispatch`（f8-offload／f8-shard 約 200 ms） |
| CA-1N | Claude 簿記唯讀 git 直通 Termux 原生 git（合格 repo、白名單子命令） | R01（Opus 提出） | `T_dispatch`＋全部 ptrace |
| CA-2 | NCL v2：原生 inotify 變更日誌＋git fsmonitor v2＋untrackedCache＋影子 index | R02（R05 協作） | O(檔案數) 的 stat 次數 |
| CA-3 | 源頭消除：repo 本地 `core.createObject=rename`＋`.l2s` 遷移器；F13 退場、F14／F15 保留 | R05 | `.l2s` 解析、原生 git 拒讀 |
| CA-4 | 條件式同核：只用於 CLI shard、每 shard 一顆閒核、可重挑、不碰 GUI | R03 | 每 stop 會合成本 |
| CA-5 | 攔截覆蓋演進：階段 0 libf8fp 補 `__xstat` 系、階段 1 唯讀覆蓋稽核；階段 2–3（路由器、libc 站點分派）預設不做 | R06 | 名稱攔截漏網 |
| CA-6 | 逃生口：glibc 原生閘門（`sigsys-probe`）、AVF／Gunyah VM；只查不建 | R06 | 整個 PRoot 翻譯層 |
| CA-7 | 顯示：MIT-SHM 實際路徑判定（T1′）與互動延遲分解（T3）；只量不改 | R04 | 客戶端 PutImage 複製 |
| CA-8 | Agent 層資源治理：記憶體駐留量測、並行上限與 CA-1／CA-4 交互、長任務遠端卸載損益點、NPU 負面預測 | R05 | 換出回填、並行 |

## 2. 七位研究員評分中位數（R01–R07；括號內為實際評分人數）

`perf_ceiling`、`evidence`、`reversibility` 越高越好；`compat_risk`、`impl_cost`、`maint_cost` 越高越差。

| 候選 | 效能上限 | 證據強度 | 可回退性 | 相容風險 | 實作成本 | 維護成本 | 需手機（是／否） |
|---|---|---|---|---|---|---|---|
| CA-1 | 4/3 | 5/3 | 4/3 | 4/3 | 4/3 | 4/3 | 4/3 |
| CA-1N | 5/2 | — | — | — | — | — | 5/2 |
| CA-2 | 4/3 | 4/4 | 5/4 | 5/4 | 5/4 | 5/3 | 5/4 |
| CA-3 | 3/4 | 3/3 | 3/3 | 3/4 | 2/4 | 3/4 | 3/4 |
| CA-4 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| CA-5 | 1/3 | 3/3 | 2/3 | 2/3 | 3/3 | 2/3 | 2/3 |
| CA-6 | 4/2 | 3/1 | 4/1 | 3/1 | None/1 | 3/1 | 3/1 |
| CA-7 | 2/2 | None/None | 3/2 | 1/3 | 2/2 | 2/2 | 2/2 |
| CA-8 | 2/1 | 3/2 | 2/1 | 2/1 | 1/2 | 3/2 | 2/2 |
| LP-1 | — | — | — | — | — | — | 2/3 |
| LP-2 | — | — | — | — | — | — | 1/3 |
| LP-3 | — | — | — | — | — | — | None/2 |

CA-1N 只有 R01、R07 評分（第三輪中途才加入），不能與其他候選等權比較。LP-1～LP-3 是 R07 的語言政策條目（只有 R07 評分）：LP-1 熱路徑短命 Python 工具依「實際工具、雙方硬化、扣除啟動基線的端到端比值」編譯化；LP-2 常駐 daemon 先定信任邊界與並行模型、最後才選語言；LP-3 記憶體安全閘（sanitizer fuzz＋`SO_PEERCRED`／`TracerPid` 身分閘）。**注意**：多數評分早於 Haiku H5 的同 SoC 證據，CA-4 的證據分數可能偏低。

## 3. 排序

各研究員最終回覆中的總排序（CA-1N 不計入 Borda）：

| 研究員 | 排序 |
|---|---|
| R01 | CA-1 > CA-3 > CA-1N ≈ CA-2 > CA-5 > CA-4 > CA-7 > CA-8 > CA-6 |
| R02 | CA-1 > CA-3 > CA-2 > CA-5 > CA-4 > CA-8 > CA-6（CA-7 未評）；**注意：R02 最終報告 §1 第 6 點另寫「CA-1 > CA-1N > CA-2 > CA-3 > CA-4」，兩處不一致，保留原文** |
| R03 | CA-1 > CA-2 > CA-3 > CA-7 > CA-5 > CA-4 > CA-8 > CA-6 |
| R04 | CA-3 > CA-1 > CA-2 > CA-5 > CA-6 > CA-4 > CA-8 > CA-7 |
| R05 | CA-3 > CA-2 > CA-1 > CA-5 > CA-4 > CA-8 > CA-7 > CA-6 |
| R06 | CA-1 > CA-3 > CA-5 > CA-2 > CA-6 > CA-8 > CA-7 > CA-4 |
| R07 | CA-1 > CA-3 > CA-2 > CA-5 > CA-8 > CA-4 > CA-1N > CA-7 > CA-6 |

Borda 計分（8 個候選，第 1 名 7 分…第 8 名 0 分；R02 以最終回覆的排序計；CA-1N 與 LP 不計）：**七人：CA-1 46（5 人第一）、CA-3 43（2 人第一）、CA-2 36、CA-5 28、CA-4 15、CA-8 12、CA-7 9、CA-6 7**（R07 加入前六人：CA-1 39、CA-3 37、CA-2 31、CA-5 24、CA-4 13、CA-8 9、CA-7 8、CA-6 7）。

## 4. 關鍵量測（全部 `CLOUD-x86_64-VM`，持量測鎖；手機 `null`）

| 候選 | 基準 → 候選 | 樣本 | 紅色對照 | 來源 |
|---|---|---|---|---|
| CA-1 | 完整派送鏈 p50 151 ms → v2 16.8 ms（in-place 4.3 ms） | n=20 | client 被殺無孤兒、daemon 不在退回 in-place、exit code／30 萬行 md5 一致 | R01 final §2.8 |
| CA-1N | 原生 git 讀 PRoot `-0` 寫的 index：70.2 vs 19.6 ms（全量重算），`checkStat=minimal` 消除 | 見 R01 | — | R01 final §3 |
| CA-2 | PRoot `git status` 672 → 28.7 ms；`git diff --stat` 505 → 22 ms | n=15 | 不同步影子讀錯 staged 狀態、影子下 `git add` 靜默丟失（皆變紅） | R02 final §2.5 |
| CA-3 | 500 檔 add＋commit link 987 ms → rename 613 ms（1.61×）；原生對照 1.05× | 交錯 8 對 | link 模式原生 `git fsck` bad sha1；遷移器拒絕指向 `/etc/passwd` | R05 final |
| CA-4 | 真 PRoot `git status` 綁 1 核 1.58–1.70×；每 shard 各綁不同核 1.46×；P1 後邊際推導 2.5–19% | n=12×2 | 跨叢集應不快於未綁（雲端無叢集） | R03 final、Opus O1 |
| CA-5 | python3.13 stat 類攔截 0 → 219 次（補 `__xstat` 系後） | 計次 | 靜態 C 與 Go 必須漏網（變紅） | R06 final |
| CA-7 | 整窗 60 fps：MIT-SHM 開 0.30 核／關 0.68 核；小面積更新無差 | n=3+3 | — | R04 final |

## 5. Opus 讀法（供 Fable 參考，非裁決）

- **CA-1 與 CA-3 是兩個最高共識**：CA-1 受益面最廣（每條 Claude Bash 指令與每次簿記 git）；CA-3 成本最低、可逆、且是 CA-1N 與原生側工具的前提。
- **CA-2 效能上限最高但複雜度與風險也高**；其價值取決於 CA-1N 是否採用（R02：若簿記走原生，NCL 對那一路只省約 10 ms）。
- **CA-4、CA-6、CA-7、CA-8 的證據強度都 ≤2**，且全部需要手機；它們應以「量測任務」而不是「架構」的身分進入下一階段。
