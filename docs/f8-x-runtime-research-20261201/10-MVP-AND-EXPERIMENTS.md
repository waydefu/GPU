# F8-X MVP 與實驗計畫（依 Fable 裁決與 ADR-F8X-001）

> 依據：[`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md) §5、§7；[`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) §6、§7。本檔把裁決轉成可執行的實驗序列，**不新增裁決**；兩者衝突時以裁決與 ADR 為準。
> **這不是部署授權，也不授權任何實機操作。** 每個裝置實驗（V1–V6）都需使用者另行授權，並由手機上的代理依 `AGENTS.md`、`HANDOFF.md`、`mem:global/f8-workstation` 確認目標與 lane 後執行。

## 1. MVP 的定義

MVP 不是「把新架構裝上手機」，而是**用最少的裝置時間，讓 ADR 的每個決策層各自通過或被自己的淘汰條件否決**。完成 MVP 時，每一層只會落在三種狀態之一：`GO（待部署授權）`、`條件式`、`淘汰`。

| 決策層 | MVP 交付物 | 位置 | 決定它的實驗 |
|---|---|---|---|
| D1 派送層（CA-1） | v1.5（只改 shell）與 v2（`f8d`／`f8c`，relay 模式、身分閘、SIGQUIT 清理、准入上限）兩個原型，加 fuzz 閘 | 雲端 → 裝置實驗前綴 | V0、V2、V3 |
| D2 源頭設定（CA-3 向前） | 一行 `core.createObject=rename`，放 guest `/etc/gitconfig` 或副本 repo | 副本 rootfs／副本 repo | V5 |
| D3 同核開關（CA-4） | `f8d` 內預設關閉的親和性開關；DP-01 量測包 | 裝置實驗前綴 | V4 |
| D4 EXITKILL（O10） | 實驗副本 PRoot 的一行補丁 | 由凍結基準複製的實驗副本 | V6 |
| D6 只量不建 | `sigsys-probe`、四因子歸因、記憶體駐留 | 雲端／裝置唯讀 | 不在 MVP 關鍵路徑 |

**不在 MVP 內**：CA-2（含 git 內建 fsmonitor 的自動啟用）、CA-1N、CA-3 遷移器與 F13 退場、CA-5 階段 2–3、CA-6 AVF、CA-7、任何現役檔案替換、Production Gate A。

## 2. 執行順序與相依

```
V0 雲端補件（S1–S4）──► 原型凍結 ──► V1 DP-00 ──► V2 派送分解 ──► V3 v1.5／v2 對現行
                                         │
                                         ├──► V4 DP-01／DP-PT（同核、自旋臂、頻率）
                                         ├──► V5 link vs rename ＋ system 層設定核對
                                         └──► V6 EXITKILL 回歸
```

V0 → V1 → V2 → V3 必須依序；V4、V5、V6 在 V1 之後各自獨立，可在不同授權批次執行。

## 3. 實驗卡

每張卡的門檻是裁決的**建議值**，必須在該包的 `FREEZE.md` 定稿、在 job 目錄外記下雜湊、以 `F8X_FREEZE_SHA256` 傳入後才可量；看到受判資料後不得調整。量不到寫 `null`；未走到路徑記 `INVALID`（無資訊，不是失敗）。

### V0　雲端補件（原型凍結前；不需實機授權）

| 補件 | 負責 | 驗收 | 狀態 |
|---|---|---|---|
| S1 v1.5 shell 瘦身版，與 v1、v2 交錯 ABBA | R01 | n≥20、持量測鎖、**保存逐次樣本**；另報每條指令在介面 tracer 上的 stop 數；語意測試同 v2 清單 | **完成**：v1.5 未達「v2 的 1.5 倍以內」（介面 tracer stop 444 對 19；p50 4.3×，NOISY）→ V3 比 v2 對 v1，v1.5 留作「使用者拒絕原生 daemon」時的保守選項（[`S1S2/`](../../evidence/session/f8-x/cloud-lab-20261201/S1S2/README.md)） |
| S2 v2 relay 模式＋差異測試 | R01（Haiku H3 複核） | `cmd &` 不阻塞讀端；背景工作不收 SIGPIPE；30 萬行雜湊一致；`setsid` 子行程在 SIGQUIT 後 0 存活（n≥5）；relay 對直通的計時差 | 驗收項全過（`setsid` 子行程 SIGQUIT 後 0/10 存活，紅色對照 6/6；relay 比直通多約 3.8 ms），但 **Haiku H3 找到阻擋性缺陷**：`fork()` 失敗未檢查，客戶端斷線時會 `kill(-1, SIGQUIT)`（裝置上等於對 Termux app UID 全部行程廣播）；另有無並行上限、子行程繼承 SIGPIPE 忽略、送 pid 前斷線會重跑腳本等。**S2b 已修正**（`f8d3`：fork 失敗回 125、kill 守衛、並行上限 32、常駐 TTL 3600 s、送 pid 前斷線不重跑、sun_path 檢查、SIGPIPE 重設、紅色對照改編譯期；實測 H3S2-1 的實際後果是「靜默成功」），常駐時限的政策題已由**使用者裁決（2026-12-01）：不限時間**——背景服務在指令回傳後可一直存活（與現行 v1 行為一致），只靠並行上限 32 控制記憶體（全滿約 130 MB，待 R01 實測），滿了改原地執行（[`rounds/HAIKU-H3-S2-review.md`](rounds/HAIKU-H3-S2-review.md)） |
| S3 `f8d-fixed.c` 與 fuzz 輸出補收；覆蓋導向 fuzz | Opus（歸檔）、R07（fuzz） | 新增檔案、更新雜湊；修正前版本為紅色對照且必須報 | **完成**：紅色對照在乾淨語料下 120 s 內自行找到兩個缺陷；修正版（含身分閘）9 格 0 報告；限定解析層（[`S3/`](../../evidence/session/f8-x/cloud-lab-20261201/S3/README.md)） |
| S4 mechbench 跨核自旋臂；DP-01 記錄 `scaling_cur_freq`；FREEZE 門檻統一 | R03（Haiku H2 複核） | 雲端自測通過；門檻單一版本 | **完成**：S4 → Haiku H2 複核 18 條 → S4b 重寫 → S4c 先導 attempt；三版皆已合併進任務包 |

**V0 淘汰條件**：relay 無法同時滿足「不阻塞」與「背景不收 SIGPIPE」→ v2 退回設計，V3 只比 v1.5。

### V1　DP-00 能力探針（已有任務包）

- 問題：app UID 下 seccomp、cpuset、`sched_setaffinity`、inotify 上限、hypervisor 節點的實際狀態。
- 操作：[`device-packs/README.md`](device-packs/README.md) 的 DP-00 段。
- 判準：`--red` 必須出現 `killed`，否則整包 `INVALID`。
- 輸出：`probe-native.jsonl`、`probe-guest.jsonl`。

### V2　P-CA1(a) 派送分解（任務包：[`device-packs/ca1/`](device-packs/ca1/README-ca1-packs.md) `dp-ca1a`）

- 問題：裝置上約 200 ms 派送由哪幾段組成（雲端關掉了 `am` 後備路徑，數字不能外推）。
- 做法：只在**副本**的 `f8-offload`／`f8-shard` 加時間戳（不改現役）；五段：client 進入 → 請求寫出 → shard 端開始 → 指令結束 → 輸出轉送完成。另報介面 tracer 的 stop 數（`-v` 或 seccomp 計數）。
- 判準：五段皆有值，否則 `INVALID`；保存逐次樣本，n≥20。
- 轉向條件：主體是 Android 專屬項（例如 `am` 或 binder）而不是編舞 → D1 改為針對該項，v2 不進 V3。

### V3　P-CA1(b) v1.5／v2 對現行同場 ABBA（任務包：[`device-packs/ca1/`](device-packs/ca1/README-ca1-packs.md) `dp-ca1b`；v2 為 `f8d4`）

- 判準（凍結前定稿）：
  - **GO**：派送 p50 ≤ 現行 40%，**且**介面 tracer stop 數 ≤ 現行 10%，**且**語意差異清單全過。
  - **條件式**：p50 在現行 40–60% → 改採 v1.5。
  - **淘汰原生 daemon**：p50 > 現行 60%；daemon 被系統終止率 > 1%／100 次；任何重複執行。
  - **v1.5 優先**：v1.5 達 v2 的 1.5 倍以內 → 選 v1.5（不引入新的原生解析器）。
- 語意差異清單：exit code、stdout／stderr 位元一致（30 萬行雜湊）、`cmd &`、Claude Code 逾時送 TERM 給行程群組、`CLAUDE_PROJECT_DIR` 原地執行、`F8_NO_OFFLOAD`、daemon 不在時退回 v1 鏈 → 原地執行、斷線時 SIGQUIT 清理後 0 存活。
- 控制組：v1 對 v1（A/A）差異須在凍結容差內，否則整批 `INVALID`。

### V4　DP-01／DP-PT 同核配置（已有任務包，待 S4 補強）

- 問題：CA-4 的去留；手機自旋矛盾；H-FREQ。
- 操作：[`device-packs/README.md`](device-packs/README.md) 的 DP-01 段，加上 S4 的跨核自旋臂與逐格 `scaling_cur_freq`、實際落點（`sched_getcpu`）。
- 判決量：**工具層牆鐘**（實驗副本 `fast9+09c` 的 `git status`，不是整回合端到端），R = wall(U)/wall(S2)。
- 判決（S4b，依 Haiku H2S4-5 修訂裁決的二元門檻）：≥3 輪 R ≥ **1.25** 且 σ 允許 → GO（進 DP-E2E）；1.10 ≤ R < 1.25、或 σ 過大 → **INCONCLUSIVE**：D3 維持預設關閉但**不永久關閉**，只能以新 attempt（新授權、依 σ 算出的輪數）再量；≥3 輪 R < 1.10 → NO（D3 永久關閉）。理由：裁決原寫「<1.25× 永久關閉」，Haiku 模擬顯示真實 1.15 時 4 輪通過率只有 0–12%，二元門檻會把「量不準」誤判成「沒效果」。D3 在 INCONCLUSIVE 下仍是關閉，所以這個修訂不放寬任何東西。
- **先導 attempt（S4c）**：正式量測前先跑只含 A/A（U 對 U2）與原生對照的先導，估 σ 後才凍結 `ROUNDS`；先導看不到判決量。所需輪數超過 `ROUNDS_CAP` → DP-01 統計力不足，D3 維持關閉，除非使用者授權更長量測。
- 陽性對照：`POSB`（S2＋cpu2 燒核）每輪量，有效輪數不足或未變慢 ≥ 1.2× → 整包 `INVALID`。
- 紅色對照：跨叢集 X26 不應快於未綁。
- 否決：GUI 延遲退步 > 5%；5 分鐘內單核 > 85 °C；頻率被砍 > 20%。
- `DP-IPI`／`DP-PP`（`pipepp`）、自旋臂、頻率、cpuidle 只作診斷，不作決策依據；H-O8 維持未證實。H-FREQ 與 H-IDLE 以燒核格（含升頻檢查）、cpuidle 計數與 freq-only 對照判別；拓撲不允許 freq-only 對照時只能結論「無法區分」。
- 本包沒有 GUI 延遲與 5 分鐘持續熱測：這兩項否決條件為 `NOT_MEASURED`，留給 DP-E2E。

### V5　CA-3 link vs rename，與 system 層設定核對（任務包：[`DP-CA3`、`DP-GITCFG`](device-packs/README.md)）

- 問題：`.l2s` 成本取決於裝置 `PROOT_L2S_DIR` 佈局與 f2fs；Claude 的 git 是否讀 `/etc/gitconfig`。
- 做法：副本 repo、實驗副本 PRoot，交錯 ≥ 8 對；另在同環境以 `git config --show-origin --get core.createObject` 核對設定來源，並讀 Claude 的 git 子程序 `/proc/<pid>/environ` 是否含 `GIT_CONFIG_NOSYSTEM`。
- 判準：rename ≥ 1.2×，**且**新增 `.l2s` 為 0，**且** guest `git fsck` 乾淨 → PASS；1.10–1.2× → INCONCLUSIVE（同 V4 的灰區原則）；其餘 → D2 淘汰。link 次沒有產生 `.l2s` → 整包 INVALID（陽性對照）。system 層不生效 → 改為逐 repo 設定，需使用者逐一同意。
- `.l2s` 以 job 私有 L2S 目錄的前後差值計，不在 repo 內計（裝置的 `PROOT_L2S_DIR` 佈局下 repo 內恆為 0；見 [`rounds/OPUS-POST-VERDICT.md`](rounds/OPUS-POST-VERDICT.md) P3）。雲端試跑：Claude Code 的部分內部呼叫帶 `GIT_CONFIG_NOSYSTEM=1`，但 Bash 工具（實際 add／commit）沒有；裝置須確認（同檔 P2）。

### V6　EXITKILL 回歸（任務包：[`DP-EXITKILL`](device-packs/README.md)）

- 做法：由凍結基準 `fast9-09c-20261127` 複製實驗副本、核對雜湊，加 `PTRACE_O_EXITKILL`，跑 `fast9+09c` 既有回歸與 gate。
- 判準：0 失敗；SIGKILL tracer 後 0 存活 tracee（n ≥ 5，目標 pid 與 cmdline 記入證據）。任一回歸失敗 → D4 淘汰。
- 注意：kill 是 **construction**，只能對本任務建立的 tracer，不得用 broad kill。

## 4. 共通停止條件（所有裝置實驗）

MemAvailable < 1500 MB；CPU ≥ 85 °C 或電池 ≥ 42 °C；任一溫度感測器讀不到（除非操作者以 `F8X_ALLOW_NO_THERMAL=1` 明示改用其他方式監看）；雜湊不符；探針或自測紅色對照未紅；未授權的啟動當機（依 `AGENTS.md` 的 ART JIT 處置，不得靜默重試）。不碰 Stable `com.termux.x11`／`:1`；不改現役；不重跑任何凍結 cell。

## 5. 結果歸檔

每包另開 append-only 的 `evidence/session/f8-x/<pack>-YYYYMMDD/`，只發布判決依據子集（不含 raw logcat、`run-copy.sh` 的環境變數），附 `sha256sums.txt` 與 `PUBLISHED-SUBSET.md`。結果回填 [`05-HYPOTHESIS-DB.md`](05-HYPOTHESIS-DB.md) 與 ADR 的狀態欄；**文件 PR 合併不等於資格認定**。
