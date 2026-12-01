## DP-01 tracer／tracee 同核配置（`dp01-run.sh`＋`dp01-judge.py`）——S4c 替換文字（取代 README 的 DP-01 整段）

目的：以**工具層牆鐘**（實驗副本 fast9+09c 的 `git status`，非回合端到端）判定「同核(S2) 對 未綁(U)」是否值得進 DP-E2E。判決只由此量決定；mech、`pipepp`、自旋臂、頻率、cpuidle 皆為診斷。雲端 `git status` 1.58–2.12×、單 stop 約 7.3× 只證明機制；VM 的跨 vCPU 喚醒比裸機貴，手機幅度未知。

準備（新 job 目錄，例如 `~/f8x-dp01-<日期>-A1/`；guest 內同路徑可見）：
1. 複製凍結基準 `~/build/proot-fast/baselines/fast9-09c-20261127/out8/` 到 `<job>/out8/`，`bin/proot-fast8` SHA256 = `4a6bc677…`。**不使用現役 `out8/`。**
2. 複製 `evidence/session/proot/ptrace-step0-20261201/bench.py`、本目錄的 `f8x-pin.py`、`f8x-mechbench.c`（含自旋臂版）、`f8x-probe.c`、`f8x-guard.sh`、`dp01-freq.sh`、`dp01-run.sh` 到 `<job>/`；`dp01-judge.py` 與 `test-*.{py,sh}` 留在離線電腦。
3. 在 PRoot guest 內 `python3 dp01-gen-runner.py <job>` 產生 `run-copy.sh`（含過濾後的環境，**不得發布**）。
4. 依 `dp01-FREEZE.template.md` 寫 `<job>/FREEZE.md`：填 §A 執行參數（ROUNDS／REPS／NATIVE_RUNS 等；環境變數不得覆寫）、§0 的 `INPUT_SHA256=<hash>  <file>`（runner、輔助檔、`bench.py`、`run-copy.sh`、`out8/bin/proot-fast8` 都要）、§B–§G 門檻。算出 FREEZE.md 的 sha256，**記錄在 job 目錄之外**。
5. 熱態穩定（沿用 `scripts/stage76_thermal_settle.py`）；設 `F8X_HOUSEKEEPING_CPU` 不需手動（由 FREEZE 的 `HOUSEKEEPING_CPU` 讀取，不得為 2、3、6、7）。

**兩段式：先導 → 凍結 ROUNDS → 正式。**（σ 未知時，預設 ROUNDS=4 幾乎必為 INCONCLUSIVE；所以先量噪音，再決定輪數。）
1. **先導 attempt（`PILOT=1`）**：FREEZE 設 `PILOT=1`、`ROUNDS`≥6、`ROUNDS_CAP`（建議 12）。runner **只跑 U、U0、U2 與原生對照**，完全不跑 S2、S6、C23、X23、X23B、X23F、POSB、X26 與任何 mech／`pipepp` 格（先導看不到判決量）。離線 `python3 -I dp01-judge.py --pilot <job>` → `pilot.json`：σ_AA、σ_NAT、取大者 σ、`n_needed=ceil((1.96σ/h)²)`、建議 `ROUNDS=max(4, n_needed)`。若 `n_needed > ROUNDS_CAP`：輸出「DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測」，**不開正式 attempt**。先導本身**不產生 D3 判決**（`d3_verdict: null`）；`--pilot` 會拒絕含任何 S2／mech 檔或格名的 job（rc=2）。
2. **凍結正式 FREEZE**：`PILOT=0`；`ROUNDS`≥建議值；填 `PILOT_JOB=<先導 job 編號>`、`PILOT_SHA256=<sha256sum <先導 job>/sha256sums.txt>`、`PILOT_ROUNDS_REC=<建議值>`；其餘照 `dp01-FREEZE.template.md`。runner 的 `pilot_check` 缺任一項、或 `ROUNDS<PILOT_ROUNDS_REC`、或建議值超過 `ROUNDS_CAP` 即 `die 3`。
3. **正式 attempt（`PILOT=0`）**：執行與離線判讀如下。

執行（Termux 原生，非 PRoot 內）：`F8X_FREEZE_SHA256=<雜湊> termux-bg-run bash <job>/dp01-run.sh <job>`（先導與正式相同指令，差別只在 FREEZE 的 `PILOT`）。正式判讀（離線）：`python3 -I dp01-judge.py <job>` → `verdict.json`；先導判讀：`python3 -I dp01-judge.py --pilot <job>`（對 `PILOT=1` 的 job 不加 `--pilot` 會被拒絕）。

格與順序：原生對照先跑（取得 σ_NAT）；每輪（ABAB，偶數輪反序）：mech（未綁、2,2、2,3、2,6、6,6；含 `ptrace-*-spin` 自旋臂，同核／未綁自動 UNAVAILABLE＝null）、`pipepp`(2,3) 無燒核／測試核燒核／freq-only 燒核、工作負載 U、U2（A/A）、S2、S6、C23、X23、X23B（X23＋雙核 nice-19 燒核）、POSB（S2＋cpu2 燒核，陽性對照）、X26（應紅）、X23F（freq-only 燒核；cpu2／cpu3 不同 cpufreq policy 或無非測試核則 NOT_RUN）。每格記 `scaling_cur_freq`（每 50 ms，取樣器以 bash 內建、綁 housekeeping 核）、cpuidle `usage/time` pre/post、`related_cpus`／`scaling_governor`。

守護：`f8x-guard.sh`（執行期每 2 s 監看 CPU ≥85 °C、電池 ≥42 °C、MemAvailable <1500 MB、STOP 檔、總時限；EXIT trap；每格 `run_cell` 逾時先送 SIGQUIT；只訊號自己登記且啟動時間相符的 pid）。**本包沒有 GUI 延遲量測與 5 分鐘持續熱測：該兩項否決條件為 NOT_MEASURED，留給 DP-E2E。**

判決：GO（≥3 輪 R=U/S2 ≥1.25 且 σ 允許）→ 進 DP-E2E；INCONCLUSIVE（含 1.10–1.25 灰區、σ 過大、原生對照受綁核影響）→ D3 預設關閉但不永久關閉，只能以新 attempt（新授權、依 FREEZE §C 的 n_needed）再量；NO（≥3 輪 <1.10 且 σ 允許）→ D3 永久關閉；INVALID（陽性對照看不到、應紅格未紅、感測器／原生對照失效）→ 不重判，只有基礎設施 INVALID 才可另開新 attempt，原判決保留。

回退：無部署；刪除 job 目錄即可。綁核被拒（`f8x-pin` 64／65）、輸出缺檔或逾時的格記 INVALID，不補跑。`run-copy.sh` 與 `native-repo/` 不得發布。Stable `:1` 的 PID 為不同 app UID，本包無法自動檢查，仍是 FREEZE 的人工步驟。

修訂紀錄：S4c（2026-12-01）加入先導 attempt（`PILOT`、`ROUNDS_CAP`、`PILOT_JOB`／`PILOT_SHA256`／`PILOT_ROUNDS_REC`、`--pilot`）。S4b（2026-12-01）依 Haiku H2S4-1～18 重寫：共用 `f8x-guard.sh`、灰區三態、燒核與 X23 交錯並升頻檢查、cpuidle／freq-only／`pipepp` 燒核對照、取樣器去 fork、判決量改名工具層牆鐘、離線判讀器與測試。
