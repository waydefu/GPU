# F8-X 手機實驗執行手冊（給手機上的 Claude Code 會話）

> 本檔給**在手機上執行**的代理使用。雲端研究會話無法連上手機（Remote Control 的 `projects` 資料夾不對雲端會話開放），所以實機實驗必須在手機本機的會話執行。
> 任務包本身的操作細節在 [`device-packs/README.md`](device-packs/README.md) 與 [`device-packs/ca1/README-ca1-packs.md`](device-packs/ca1/README-ca1-packs.md)；判準在各包的 FREEZE 範本；順序與理由在 [`10-MVP-AND-EXPERIMENTS.md`](10-MVP-AND-EXPERIMENTS.md)。

## 0. 授權紀錄

- **2026-12-01，使用者在雲端研究會話中選擇「手機實驗：全部依序跑」**。範圍：
  - 依本檔順序執行 DP-00、DP-CA1A、DP-CA1B、DP-01（先導＋正式）、DP-GITCFG、DP-CA3、DP-EXITKILL。
  - 只在各包自己的 job 目錄內使用實驗副本：在 job 內建置與執行實驗程式（含 `f8d4`／`f8c3`、proot 實驗副本、`f8x-mechbench`、`f8x-probe`），並以 `termux-bg-run` 啟動。
  - DP-CA1B 含原生 C daemon，其殘餘記憶體安全風險由使用者在選擇時接受（ADR D1）。這只涵蓋**實驗**，不涵蓋部署。
- **不在授權內**：任何現役變更（`out8/`、`shard2/`、`f8desk*`、`/usr/local/bin/f8-shard`、`/root/.local/bin/f8-offload`、`/root/.local/bin/git`、Hybrid 2.0、Production Gate A），碰 Stable `com.termux.x11`／`:1`，重跑任何凍結 cell，部署。
- 若手機上的 `AGENTS.md`、`HANDOFF.md` 或 `mem:global/f8-workstation` 與本檔衝突，**以它們為準並停下來問使用者**。

## 1. 開始前（每次、每包）

1. 讀 `AGENTS.md`、`HANDOFF.md`、`mem:global/f8-workstation`；確認本檔與任務包都在你手上的 `waydefu/GPU` main（含 PR #72、#74）。
2. 記錄 Stable `:1` 的 PID 與現役 `f8-offload`／`f8-shard`／`shard-daemon.sh`／`shard-run.sh`／`out8/bin/proot-fast8` 的 sha256；每包結束時再核對一次，**不一致就停**。
3. 資源閘：MemAvailable ≥ 1500 MB；CPU < 85 °C、電池 < 42 °C；任一溫度讀不到就停（除非使用者明示改用其他方式監看）。熱態穩定後才開始（`scripts/stage76_thermal_settle.py`）。
   - **計時包的前置條件（2026-12-02 新增）**：開跑前請使用者確認手機的「效能模式」已關閉。這個模式不改 `scaling_max_freq`，從 cpufreq 看不出來；開著時，突發負載會讓熱點感測器在 2 秒內衝到 87–93 °C，有沒有半導體製冷都一樣，guard 的 85 °C 停止條件就會讓整包 INVALID（第二輪 DP-CA1B A2、A3）。確認後先跑一次 `python3 docs/f8-x-runtime-research-20261201/device-packs/burst-probe.py preflight 2`（cpu6＋7 各燒 3 s），兩次峰值都 < 85 °C 才開跑。85 °C 門檻本身不放寬。依據：`evidence/session/f8-x/dp-ca1b-r2-20261201/BURST-CONDITIONS.md`。
4. 需要 ADB 時（只有 DP-00 的 `getprop` 查詢）：endpoint 每次用 `$PREFIX/bin/f8-adb-port` 重探，只用 lane 5038，從 Termux 那側執行，結束 `adb -P 5038 kill-server`。
5. FREEZE：照範本填好，算 sha256，**把雜湊記在 job 目錄之外**（例如先 commit 到證據 PR，或貼給使用者），再以 `F8X_FREEZE_SHA256` 執行。看到資料後不得改 FREEZE。
6. 不用 broad `pkill`／`killall`。任務包裡的 kill 都是 construction，目標 pid 與指令列會寫進 log。

## 2. 執行順序

| 步 | 包 | 前提 | 通過 → | 否則 |
|---|---|---|---|---|
| 1 | **DP-00** 能力探針（`f8x-probe.c`） | — | 進第 2、4、5、6 步 | 紅色對照沒出現 `killed` → 整包 INVALID，停下來問使用者 |
| 2 | **DP-CA1A** 派送分解（`ca1/dp-ca1a-run.sh`） | 第 1 步完成 | 判 `CHOREO_DOMINANT`／`MIXED`／`HANDOFF_DOMINANT` → 進第 3 步 | 判 `HANDOFF_DOMINANT+ANDROID_AM_PATH` → D1 轉向，**不跑第 3 步**，回報 |
| 3 | **DP-CA1B** v1／v1.5／v2 同場（`ca1/dp-ca1b-run.sh`） | 第 2 步允許 | 依判讀：GO／條件式（改採 v1.5）／淘汰原生 daemon | INVALID → 只在基礎設施原因下另開新 attempt |
| 4a | **DP-01 先導**（`PILOT=1`） | 第 1 步完成 | `dp01-judge.py --pilot` 給出建議 `ROUNDS` | 建議值 > `ROUNDS_CAP` → DP-01 統計力不足，D3 維持關閉，**不跑 4b**，回報 |
| 4b | **DP-01 正式** | 4a 的 `PILOT_JOB`／`PILOT_SHA256`／`PILOT_ROUNDS_REC` 填入 FREEZE | 三態判決（GO／INCONCLUSIVE／NO） | — |
| 5a | **DP-GITCFG**（唯讀，PRoot guest 內） | — | 使用者照常用 Claude Code 期間觀察 300 s | 沒抓到會建立物件的 git 呼叫 → `null`，延長觀察 |
| 5b | **DP-CA3** link vs rename | 第 1 步完成 | PASS／INCONCLUSIVE／ELIMINATED | link 次沒有產生 `.l2s` → INVALID |
| 6 | **DP-EXITKILL** | 第 1 步完成 | D4 PASS | 回歸失敗或有存活者 → D4 淘汰；本 job 留下孤兒 → INVALID |

第 2→3 必須依序；第 4、5、6 在第 1 步之後各自獨立，可以分批。**一次只跑一包**（它們會互相干擾計時，也共用熱預算）。

## 3. 停止條件（任何一包、任何時候）

MemAvailable < 1500 MB；CPU ≥ 85 °C 或電池 ≥ 42 °C；溫度讀不到；雜湊不符；紅色對照沒紅；Stable `:1` 的 PID 或現役檔案雜湊改變；未授權的啟動當機（依 `AGENTS.md` 的 ART JIT 處置：先停、不得靜默重試）；任何需要碰現役或 Stable 才能繼續的情況。

## 4. 結果

- 每包一個新的 append-only 目錄：`evidence/session/f8-x/<pack>-YYYYMMDD/`，只放判決依據子集（**不含** raw logcat、`run-copy*.sh`），附 `sha256sums.txt` 與 `PUBLISHED-SUBSET.md`。
- 判決回填 [`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) 第 7 節對應階段與 [`05-HYPOTHESIS-DB.md`](05-HYPOTHESIS-DB.md)；以新的文件 PR 提交。**文件 PR 合併不等於資格認定，也不是部署授權。**
- 任何 GO 判決之後的部署（例如替換現役 `f8-offload`、套用 EXITKILL 到 `out8/`、設定 `createObject=rename`）都需要使用者**另行**授權。

## 5. 第二輪（手機首輪之後；2026-12-01 新增）

首輪結果見 `evidence/session/f8-x/DEVICE-RUN-20261201.md`；使用者同意的決定見 [`09-ADR-F8X-001.md`](09-ADR-F8X-001.md) §7.2。**每一項開跑前都先向使用者確認一次**：首輪授權涵蓋的是首輪，第二輪是新的 attempt。首輪 attempt 與判決保留，不重判。

共同變更（任務包 v2、啟動器 v3、EXITKILL v4，見 [`device-packs/README.md`](device-packs/README.md) 修訂紀錄）：
- `f8x-guard.sh` v2 已內建首輪的兩個溫度暫時解法（略過 `cpu-hw-trip-*`、電池改讀 `battery` zone）。**不要再用首輪 `launch.sh` 裡的溫度鏡像與電池換算小迴圈。**
- 一律用 [`device-packs/launch.template.sh`](device-packs/launch.template.sh)（v3）包一層，再 `termux-bg-run <job>/launch.sh`。v3 會清空 runner 的訊號遮罩並把 SIGPIPE 設回預設，SIGPIPE 的行為因此與日常 Claude Bash 一致。開跑後先看 `launch.out` 前兩行：第二行的 `SigBlk`／`SigIgn` 都不該含 bit 12。手機上第二行預期是 `SigBlk=0000000080000000`：bit 31（signal 32）是 Bionic 保留、`pthread_sigmask` 清不掉的，不算失敗（2026-12-01 手機實測）。

| 序 | 包 | 內容 | 判讀 |
|---|---|---|---|
| 1 | **DP-CA1B 新 attempt**（`ca1/dp-ca1b-run.sh`，v2 臂維持 `f8d4`；啟動器 v3） | 首輪 DP-CA1A 的 `CHOREO_DOMINANT` 仍然有效，不必重跑 DP-CA1A。`f8d5` 已撤回（PR #77），做法與使用者當初同意的不同，**開跑前要重新確認** | FREEZE §B 不變；若兩項 SIGPIPE 轉為 PASS、其餘照首輪，預期判 GO |
| 2 | **DP-EXITKILL v4**（由現役 zip 建置 base／+15，補丁加 `--forward`） | job 內放 `proot-5.1.107.92.zip`，必須是 `deploy-proot-candidate.sh` 的 `BASE_ZIP` 那一份，並在 FREEZE 釘雜湊。**替代做法**：比對 zip 與標籤 `v5.1.107.92` 整棵樹；相同則首輪 `D4 PASS` 直接適用，本項可不跑 | `D4` |
| 3 | DP-GITCFG v2（選做，唯讀） | 以 `CLAUDECODE` 判定 Claude 衍生的 git 呼叫 | 為部署提案 B 確認 system 層可用 |
| 4 | DP-00 的 ADB `getprop`（選做，唯讀） | 需要使用者先開無線偵錯；lane 5038；測完 `kill-server` | 只補 H-O8 的旁證 |

第 2 項的結果是部署提案 A（[`14-DEPLOYMENT-PROPOSAL.md`](14-DEPLOYMENT-PROPOSAL.md)）的前提。**任何部署仍需使用者另行授權。**

## 6. 第三輪（2026-12-02 新增）

使用者同意：D1 改走 B2（Rust `f8d7`）、允許固定版本的 `libc` crate、修 client 溢位（`f8c4`）、DP-FCNG 研究包。完整步驟、注意事項與雲端結果見 [`15-HANDOFF-PHONE-20261202.md`](15-HANDOFF-PHONE-20261202.md)。**每一項開跑前都先向使用者確認**；部署仍需另行授權。

| 序 | 項目 | 判讀 |
|---|---|---|
| 1 | B2 手機建置：G0 工具鏈、G2 佈局（`cargo test layout` 對 `layout.c`）、G6 `build-f8d7.sh` 7／7 | 全部通過才進第 2 項 |
| 2 | G7：DP-CA1B 新 attempt，`V2_DAEMON=f8d7`、client `f8c4` | FREEZE §B 不變；`f8d4` 的 GO 不轉移 |
| 3 | DP-FCNG | 研究判決，不授權任何變更 |

