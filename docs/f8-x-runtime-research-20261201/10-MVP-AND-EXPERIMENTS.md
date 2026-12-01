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
| S1 v1.5 shell 瘦身版，與 v1、v2 交錯 ABBA | R01 | n≥20、持量測鎖、**保存逐次樣本**；另報每條指令在介面 tracer 上的 stop 數；語意測試同 v2 清單 | 進行中 |
| S2 v2 relay 模式＋差異測試 | R01（Haiku H3 複核） | `cmd &` 不阻塞讀端；背景工作不收 SIGPIPE；30 萬行雜湊一致；`setsid` 子行程在 SIGQUIT 後 0 存活（n≥5）；relay 對直通的計時差 | 進行中 |
| S3 `f8d-fixed.c` 與 fuzz 輸出補收；覆蓋導向 fuzz | Opus（歸檔）、R07（fuzz） | 新增檔案、更新雜湊；修正前版本為紅色對照且必須報 | 歸檔完成（[`S3/`](../../evidence/session/f8-x/cloud-lab-20261201/S3/README.md)）；覆蓋導向 fuzz 進行中 |
| S4 mechbench 跨核自旋臂；DP-01 記錄 `scaling_cur_freq`；FREEZE 門檻統一 | R03（Haiku H2 複核） | 雲端自測通過；門檻單一版本 | 進行中 |

**V0 淘汰條件**：relay 無法同時滿足「不阻塞」與「背景不收 SIGPIPE」→ v2 退回設計，V3 只比 v1.5。

### V1　DP-00 能力探針（已有任務包）

- 問題：app UID 下 seccomp、cpuset、`sched_setaffinity`、inotify 上限、hypervisor 節點的實際狀態。
- 操作：[`device-packs/README.md`](device-packs/README.md) 的 DP-00 段。
- 判準：`--red` 必須出現 `killed`，否則整包 `INVALID`。
- 輸出：`probe-native.jsonl`、`probe-guest.jsonl`。

### V2　P-CA1(a) 派送分解（任務包待寫，見 [`11-ENGINEERING-TASKS.md`](11-ENGINEERING-TASKS.md) ET-07）

- 問題：裝置上約 200 ms 派送由哪幾段組成（雲端關掉了 `am` 後備路徑，數字不能外推）。
- 做法：只在**副本**的 `f8-offload`／`f8-shard` 加時間戳（不改現役）；五段：client 進入 → 請求寫出 → shard 端開始 → 指令結束 → 輸出轉送完成。另報介面 tracer 的 stop 數（`-v` 或 seccomp 計數）。
- 判準：五段皆有值，否則 `INVALID`；保存逐次樣本，n≥20。
- 轉向條件：主體是 Android 專屬項（例如 `am` 或 binder）而不是編舞 → D1 改為針對該項，v2 不進 V3。

### V3　P-CA1(b) v1.5／v2 對現行同場 ABBA（任務包待寫，ET-08）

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
- 主判準：實驗副本 `fast9+09c` 的 `git status`，同核對未綁 **≥ 1.25×** 才進 DP-E2E；`< 1.25×` → D3 永久關閉。
- 陽性對照：`wl-pos-burn` 未使綁忙核變慢 ≥ 1.2× → 整包 `INVALID`。
- 紅色對照：跨叢集 X26 不應快於未綁。
- 否決：GUI 延遲退步 > 5%；5 分鐘內單核 > 85 °C；頻率被砍 > 20%。
- `DP-IPI`／`DP-PP`（`pipepp`）只作診斷，不作決策依據；H-O8 維持未證實。

### V5　CA-3 link vs rename，與 system 層設定核對（任務包待寫，ET-10、ET-11）

- 問題：`.l2s` 成本取決於裝置 `PROOT_L2S_DIR` 佈局與 f2fs；Claude 的 git 是否讀 `/etc/gitconfig`。
- 做法：副本 repo、實驗副本 PRoot，交錯 ≥ 8 對；另在同環境以 `git config --show-origin --get core.createObject` 核對設定來源，並讀 Claude 的 git 子程序 `/proc/<pid>/environ` 是否含 `GIT_CONFIG_NOSYSTEM`。
- 判準：rename ≥ 1.2×，**且**新增 `.l2s` 為 0，**且** guest `git fsck` 乾淨；否則 D2 淘汰。system 層不生效 → 改為逐 repo 設定，需使用者逐一同意。

### V6　EXITKILL 回歸（任務包待寫，ET-12）

- 做法：由凍結基準 `fast9-09c-20261127` 複製實驗副本、核對雜湊，加 `PTRACE_O_EXITKILL`，跑 `fast9+09c` 既有回歸與 gate。
- 判準：0 失敗；SIGKILL tracer 後 0 存活 tracee（n ≥ 5，目標 pid 與 cmdline 記入證據）。任一回歸失敗 → D4 淘汰。
- 注意：kill 是 **construction**，只能對本任務建立的 tracer，不得用 broad kill。

## 4. 共通停止條件（所有裝置實驗）

MemAvailable < 1500 MB；CPU ≥ 85 °C 或電池 ≥ 42 °C；任一溫度感測器讀不到（除非操作者以 `F8X_ALLOW_NO_THERMAL=1` 明示改用其他方式監看）；雜湊不符；探針或自測紅色對照未紅；未授權的啟動當機（依 `AGENTS.md` 的 ART JIT 處置，不得靜默重試）。不碰 Stable `com.termux.x11`／`:1`；不改現役；不重跑任何凍結 cell。

## 5. 結果歸檔

每包另開 append-only 的 `evidence/session/f8-x/<pack>-YYYYMMDD/`，只發布判決依據子集（不含 raw logcat、`run-copy.sh` 的環境變數），附 `sha256sums.txt` 與 `PUBLISHED-SUBSET.md`。結果回填 [`05-HYPOTHESIS-DB.md`](05-HYPOTHESIS-DB.md) 與 ADR 的狀態欄；**文件 PR 合併不等於資格認定**。
