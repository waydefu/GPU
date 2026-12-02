# F8-X 工程任務與驗收標準（依 ADR-F8X-001）

> 依據：[`09-ADR-F8X-001.md`](09-ADR-F8X-001.md)、[`08-FABLE-VERDICT.md`](08-FABLE-VERDICT.md)、[`10-MVP-AND-EXPERIMENTS.md`](10-MVP-AND-EXPERIMENTS.md)。
> **授權欄的意義**：`研究`＝本次研究授權可涵蓋（雲端隔離環境、文件、任務包撰寫）；`實機`＝需使用者另行授權的裝置操作；`部署`＝需使用者另行授權的現役變更。**本檔不授權任何實機或部署工作。**
> 所有任務共用紅線：不碰 Stable `com.termux.x11`／`:1`；不寫入 `out8/`、`shard2/`、`f8desk*`、`/usr/local/bin/f8-shard`、`/root/.local/bin/f8-offload`、`/root/.local/bin/git`、Hybrid 2.0；不重跑凍結 cell；不用 broad kill；量不到寫 `null`；未走到路徑記 `INVALID`。

## 1. 任務總表

| ID | 任務 | ADR | 負責 | 授權 | 依賴 | 狀態 |
|---|---|---|---|---|---|---|
| ET-01 | v1.5 shell 瘦身版原型與同場計時（S1） | D1 | R01 | 研究 | — | 完成（未達 1.5 倍準則） |
| ET-02 | v2 relay 模式與差異測試（S2） | D1 | R01（Haiku H3 複核） | 研究 | — | 完成：S2 → Haiku H3 → S2b（`f8d3`）修正 H3S2-1～8、11 並測過 |
| ET-03 | v2 規格硬化（身分閘、允許清單、准入、清理、建置旗標、親和性開關） | D1、D3 | R01（R07 複核） | 研究 | ET-02 | 雲端完成（2026-12-02，`f8d6`）：S2b 與 f8d4 已有的項目之外，加了 `/proc/<T>/exe` 允許清單（含應紅對照）、讀完後再驗 TracerPid、記憶體閘（fork 前；含應紅對照）、恢復 `buf[n]=0`；發行建置旗標由 `build-f8d6.sh` 以 `readelf` 驗 6 項（含應紅對照）。親和性開關不做（D3 使用者決定不追）。手機建置與檢查尚未做（`cloud-lab-20261202-hardening/`）。**更正（2026-12-02）**：手機審查發現身分閘可被 comm 偽造（PR #81），PR #82 已修；client 拒絕路徑的 SIGPIPE 競爭由 `f8c4` 修正（`cloud-lab-20261202b-f8d6fix/`） |
| ET-04 | 覆蓋導向 fuzz 閘（S3） | D1、D5 | R07 | 研究 | ET-03 | 對現有修正版完成（9 格 0 報告、紅色對照會紅）；**ET-03 硬化後重跑完成（2026-12-02）**：`f8d4`、`f8d6` 各 3 種子 × 120 s 皆 0 報告，紅對照仍會紅，允許清單閘會擋（`cloud-lab-20261202-hardening/ET04-FUZZ/`）；**第二次重跑（2026-12-02，harness v4：comm 由 fuzz 控制＋身分檢查）**：修正前 `f8d6` 3／3 種子都被找到繞過，修正後 3 種子 × 120 s 0 報告（`cloud-lab-20261202b-f8d6fix/ET04B-FUZZ/`） |
| ET-04b | B2：Rust 重寫 daemon（`f8d7`）與 Fable 閘門 G0–G7 | D1 | Opus（雲端）、手機會話 | 研究 | ET-03 | 雲端 G1–G6 與 F1–F5 PASS（2026-12-02，`cloud-lab-20261202c-rust-b2/`）；手機 G0、G2、G6、G7 待做（`15-HANDOFF-PHONE-20261202.md`） |
| ET-05 | mechbench 跨核自旋臂、逐格頻率、FREEZE 統一（S4） | D3 | R03（Haiku H2 複核） | 研究 | — | 完成（S4、S4b、S4c） |
| ET-06 | S3／S4 證據補收與雜湊 | — | Opus | 研究 | ET-04、ET-05 | 完成（S1S2、S3、S4、S4b、S4c、OPUS-POST） |
| ET-07 | 撰寫 P-CA1(a) 派送分解任務包 | D1 | R01 | 研究 | ET-01 | 完成（`device-packs/ca1/dp-ca1a`；雲端乾跑判 `CHOREO_DOMINANT`，應紅對照會紅） |
| ET-08 | 撰寫 P-CA1(b) v1.5／v2 對現行 ABBA 任務包 | D1 | R01 | 研究 | ET-01～04、ET-07 | 完成（`device-packs/ca1/dp-ca1b`；判讀自測涵蓋每個分支；乾跑找到並修正 f8d3 fd 洩漏等 3 個缺陷） |
| ET-09 | DP-01 任務包改版（納入 S4 與 Haiku 複核結果） | D3 | Opus | 研究 | ET-05 | 完成（S4b＋S4c 已合併，測試 61 項全過） |
| ET-10 | 撰寫 CA-3 link vs rename 任務包 | D2 | Opus | 研究 | — | 完成（`dp-ca3-run.sh`；雲端乾跑＋4 個應紅對照） |
| ET-11 | 撰寫 Claude git 設定來源核對任務包（唯讀） | D2 | Opus | 研究 | — | 完成（`dp-gitcfg-probe.py`；selftest PASS＋雲端試跑） |
| ET-12 | 撰寫 EXITKILL 實驗副本建置與回歸任務包 | D4 | Opus | 研究 | — | 完成（`dp-exitkill-run.sh`＋補丁 15；01–09c 乾淨套用、雲端乾跑 D4 PASS） |
| ET-13～18 | 執行 V1～V6 | 全部 | 手機上的代理 | **實機** | 各自任務包 | 未授權 |
| ET-20 | 依 V3～V6 結果提出部署提案 | 全部 | Opus | **部署**（提案本身為研究） | V3～V6 | 未開始 |
| ET-30～33 | 只量不建：`sigsys-probe`、Hybrid 2.0 四因子歸因、Agent 記憶體駐留、`feature.manyFiles` | D6 | R06、R07、R05、R02 | 研究／實機 | — | 未排程 |

## 2. 任務規格與驗收

### ET-01　v1.5 shell 瘦身版（S1）

- **內容**：保留現有 bash daemon 與協定，只改 `f8-offload`／`f8-shard` 的編舞：bash 內建取代外部命令，去掉 `tail -f -s 0.05` 輪詢，減少檔案中轉。
- **驗收**：
  1. 與 v1、v2 交錯 ABBA，n ≥ 20，持量測鎖；**保存逐次樣本**（不是只存彙總）。
  2. 另報每條指令在呼叫者（介面）tracer 上的 sysenter stop 數，口徑固定且同時報 `-v` 計數與 wait4 計數（R01 對 LR-1 的口徑提醒）。
  3. 語意差異清單（見 ET-08）在雲端全過。
- **淘汰**：無（它是 v2 的對照組；結果只影響 V3 選哪個）。

### ET-02　v2 relay 模式（S2）

- **內容**：daemon 持有管道讀端，`splice` 到 client 經 `SCM_RIGHTS` 傳來的 fd；主程序結束並排空後回報 exit code；之後不關讀端、改為丟棄。
- **驗收**：`cmd &` 不阻塞讀端；背景工作不收 SIGPIPE；30 萬行雜湊一致；`setsid` 子行程在 SIGQUIT 後 0 存活（n ≥ 5）；報 relay 對 fd 直通的計時差。
- **淘汰**：relay 無法同時滿足「不阻塞」與「背景不收 SIGPIPE」→ v2 退回設計，V3 只比 v1.5。

### ET-03　v2 規格硬化

逐條對應裁決 §3 的 C 語言閘門：

| 項目 | 驗收 |
|---|---|
| 身分 | T 取自 `SO_PEERCRED` → `/proc/<peer>/status` 的 `TracerPid`；拒絕自報 T（紅色對照：自報不符 → `rc 125`）；`/proc/<T>/exe` 必須在允許清單內（紅色對照：非允許清單的 tracer → 拒絕） |
| 評估來源 | 設計選項：daemon 直接讀 `/proc/<peer>/{cwd,environ}` 取代 client 自報欄位；若採用，需差異測試證明語意不變 |
| 解析隔離 | 父行程只做 `accept` 與 `fork`；所有解析在每連線子行程內 |
| 准入 | frame 上限與並行上限沿用 Hybrid 2.0 已記錄的規格數值（入站 frame 16 MiB、stdout 停止門檻見 [`F8-HYBRID2-STAGE74-FOLLOWUP-20261128.md`](../F8-HYBRID2-STAGE74-FOLLOWUP-20261128.md)），**不自行訂值**；並避開 Hybrid 2.0 已知的兩個缺口：未完成 frame 必須有累積上限、准入檢查必須在 fork 子行程之前（[`F8-WORKSTATION-ARCHITECTURE-REVIEW-20261127.md`](../F8-WORKSTATION-ARCHITECTURE-REVIEW-20261127.md) R09、R36）；記憶體閘 MemAvailable ≥ 1500 MB |
| 清理 | client 斷線或逾時 → 對該請求的 tracer 送 SIGQUIT → 有界等待 → 升級；不殺行程群組 |
| 退路 | 連不上 daemon → v1 鏈 → 原地執行；保留 `CLAUDE_PROJECT_DIR` 原地執行與 `F8_NO_OFFLOAD`；故障注入（daemon 在 accept 前後、fork 前後被殺）下**不重複執行** |
| 保護 | F14／F15、fake_id0 語意不放寬；並行上限、允許清單在規格中明列 |
| 常駐時限（使用者裁決 2026-12-01） | relay 在 rc 後持有讀端的常駐子行程**不設時限**；只以並行上限 32 控制，滿了回 `rc 125` 讓 client 原地執行；「`nohup server &` 在 rc 後持續存活」列為語意清單的必過項 |
| 失敗路徑（Haiku H3S2） | `fork` 失敗回 `rc 125` 且所有 `kill`／`waitpid` 前斷言 pid>0；送 pid 前斷線不重跑；子行程 SIGPIPE 回 SIG_DFL；sun_path ≥108 拒絕；rc 以 fd 3 為準；身分閘先於任何解析；紅色對照開關只能是編譯期選項；rc 後背景輸出的處理與 v1 對齊並列入語意清單 |
| 建置 | 發行建置開 `-fstack-protector-strong`、`-D_FORTIFY_SOURCE=2`（或 3）、PIE、`-Wl,-z,relro,-z,now`；以 `readelf` 或 `checksec` 驗證並存檔 |
| 親和性開關（D3） | 預設關閉；開啟時只用於 CLI shard、無閒核則不綁、預設不用 prime 核 |
| Hybrid 2.0 | 獨立行程、獨立 socket、不共用程式碼；不改已部署試點 |

### ET-04　覆蓋導向 fuzz 閘（S3）

- **內容**：libFuzzer（`-fsanitize=fuzzer,address,undefined`）或等效工具，對 daemon 的解析層與身分閘。
- **驗收**：
  1. 先凍結語料、時間預算與判準（寫入檔案、記雜湊）再跑。
  2. 修正版在凍結預算內 0 報告。
  3. **紅色對照**：修正前版本在相同語料與預算內必須報（否則 fuzz 閘無效，整批 `INVALID`）。
  4. 保存 stdout／stderr、覆蓋率統計、crash 輸入；補存 R07 Rust 版 fuzz 的 panic 計數（Haiku H1R2-7）。
  5. 可作為雲端 CI 步驟重跑。
- **Rust 重開觸發**：凍結後 fuzz 或實際使用再出現任何記憶體錯誤；或協定需要解析巢狀／變長結構。

### ET-05　mechbench 與 DP-01 補強（S4）

- **已交付**（R03，[`S4/`](../../evidence/session/f8-x/cloud-lab-20261201/S4/README.md)）：自旋三臂、雲端 `r_spin` 約 0.54、紅色對照成立；逐格頻率記錄（離線驗證）；FREEZE 單一判決量 `wall(U)/wall(S2) ≥ 1.25`。
- **待完成**：Haiku H2 複核；處理「燒核同時改變頻率與閒置」的判別力問題。

### ET-07　P-CA1(a) 派送分解任務包

- **內容**：在**副本**的 `f8-offload`／`f8-shard` 加單調時鐘時間戳（五段：client 進入、請求寫出、shard 端開始、指令結束、輸出轉送完成）；另以 PRoot `-v` 或 seccomp 計數量介面 tracer 的 stop 數。
- **驗收**：任務包含 FREEZE 範本、雜湊檢查、熱閘門、記憶體閘、`INVALID` 規則（五段缺一即 `INVALID`）、逐次樣本輸出；在雲端以 `CLOUD` 標籤乾跑一次證明腳本可用。

### ET-08　P-CA1(b) ABBA 任務包

- **內容**：v1／v1.5／v2 交錯；v2 只安裝在裝置實驗前綴；A/A 控制組（v1 對 v1）。
- **語意差異清單**（全部必須過）：exit code；stdout／stderr 位元一致（30 萬行雜湊）；`cmd &`；Claude Code 逾時對行程群組送 TERM；`CLAUDE_PROJECT_DIR` 原地執行；`F8_NO_OFFLOAD`；daemon 不在時退回；斷線清理 0 存活；無重複執行。
- **判準**：照 [`10-MVP-AND-EXPERIMENTS.md`](10-MVP-AND-EXPERIMENTS.md) V3，凍結前定稿。

### ET-09　DP-01 任務包改版

- **驗收**：`device-packs/` 的 `f8x-mechbench.c`、`dp01-run.sh`、FREEZE 範本換成 S4 版本並納入 Haiku H2 的修正；修訂紀錄寫明來源；雲端自測與 `bash -n` 通過。

### ET-10　CA-3 link vs rename 任務包

- **內容**：副本 repo（由真 repo `git clone --no-hardlinks` 或 `cp -a` 產生，不用 `--local` 硬連結）、實驗副本 PRoot（`-l` 與裝置 `PROOT_L2S_DIR` 佈局一致），交錯 ≥ 8 對；量 add＋commit 牆鐘、新增 `.l2s` 數、guest `git fsck --strict`。
- **判準**：rename ≥ 1.2×，且新增 `.l2s` 為 0，且 `fsck` 乾淨。
- **注意**：不含既有物件遷移；不動 F13–F15。

### ET-11　Claude git 設定來源核對（唯讀）

- **內容**：在 Claude 實際執行 git 的環境中，`git config --show-origin --get core.createObject`；讀 Claude 的 git 子程序 `/proc/<pid>/environ` 是否含 `GIT_CONFIG_NOSYSTEM`、`GIT_CONFIG_GLOBAL`（只記鍵名與是否存在，不發布值）。
- **判準**：system 層生效 → D2 放 guest `/etc/gitconfig`；不生效 → 改逐 repo 設定，需使用者逐一同意。

### ET-12　EXITKILL 實驗副本任務包

- **內容**：由凍結基準 `fast9-09c-20261127` 的原始碼與補丁（`core-src/f8-proot-fast/`）在隔離目錄建出副本，只在 `default_ptrace_options` 加 `PTRACE_O_EXITKILL`；跑 `fast9+09c` 既有回歸與 gate。
- **判準**：0 失敗；SIGKILL 本任務建立的 tracer 後 0 存活 tracee（n ≥ 5，目標 pid 與 cmdline 記入證據，屬 construction）。

### ET-20　部署提案（不在本研究範圍）

V3～V6 有結果後，Opus 依各層的通過／淘汰狀態寫部署提案（回退步驟、監控、殘餘風險）。C daemon 的殘餘風險接受屬使用者。**提案不是部署**；任何對現役檔案的替換需使用者明確授權。

## 3. 完成定義

- 研究任務（ET-01～12、30～33）：交付物在 PR 內、證據在 append-only 目錄、紅色對照會紅、門檻在看資料前凍結。
- 實機任務（ET-13～18）：另需使用者授權；結果存 `evidence/session/f8-x/<pack>-YYYYMMDD/`；Stable 未被觸碰（任務前後核對 `:1` 的 PID）。
- 文件 PR 合併不等於資格認定。
