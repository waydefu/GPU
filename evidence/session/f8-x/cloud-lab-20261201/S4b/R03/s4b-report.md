# R03 補件 S4b 報告：對 Haiku H2S4-1～18 的逐條回應

產出：`$F8X/work/R03/s4b/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。diff：`s4b/diff-runner-s4-vs-s4b.diff`、`diff-freq-s4-vs-s4b.diff`、`diff-freeze-s4-vs-s4b.diff`。未改 `/home/user/GPU`、未改 `f8x-guard.sh`（副本 `f8x-guard.orig.sh` 僅供離線測試）。雲端結果 ≠ 手機。

## 交付物
- `dp01-run.s4b.sh`：source `f8x-guard.sh`；刪掉 runner 內重複的 gate／thermal；ROUNDS、REPS、NATIVE_RUNS、MECH_N、CELL_TIMEOUT_S、MAX_SECONDS、HOUSEKEEPING_CPU、取樣間隔皆 `freeze_num` 讀取（不認環境變數）；每格 `run_cell`（逾時先 SIGQUIT）；燒核與取樣器皆 `own` 登記並以 pid 停止；`guard_init` 釘住 runner 與輔助檔（含 `out8/bin/proot-fast8`）。
- `dp01-freq.s4b.sh`：取樣路徑零 fork（`$EPOCHREALTIME`、`read < file`、`printf`、`read -t` 計時），取樣器綁 housekeeping 核；記錄 `related_cpus`／`scaling_governor`／`scaling_max`／`cpuinfo_max`、cpuidle `usage/time`（pre/post）。
- `dp01-FREEZE.s4b.template.md`：單一版本門檻、三態判決、σ 與樣本數規則、燒核判別結論表、NOT_MEASURED 聲明。
- `dp01-judge.py`：離線判讀器（可重現、bootstrap 固定種子）；`test-judge.py`、`test-runtime.sh`：離線測試。
- `README-DP01-replacement.md`：README DP-01 段替換文字（H2S4-17，由你合併）。
- `f8x-mechbench.c`：與 s4 位元組相同（`cmp` 驗證）；`selftest: PASS (0 failing modes)`（`selftest-s4b.txt`）。`run-spin-cloud.sh`：鎖在腳本內（H2S4-16）。

## 驗收結果
- `bash -n`：`dp01-run.s4b.sh`、`dp01-freq.s4b.sh` 通過；runner 與 judge 用到的每個 FREEZE key 均存在於範本。
- `test-runtime.sh`（離線假 sysfs，`test-runtime-out.txt`）：9 PASS／0 FAIL。含應紅項：不可讀的 cpu5 頻率／cpuidle 記為 `null`（非 0）；EXIT 時登記的燒核與取樣器被 trap 訊號；被竄改的輔助檔被 `guard_init` 以 rc=4 擋下；取樣路徑不含 `$(`。
- `test-judge.py`（合成資料，`test-judge-out.txt`）：18 PASS／0 FAIL。應紅項：燒核未升頻 → 判「無資訊」而不是「兩者皆不支持」（不得用來否決 H-FREQ）；陽性對照看不到 → INVALID；跨叢集應紅格未紅 → INVALID；取樣器擾動（U 對 U0 差 15%）→ 本可 GO 的判決降為 INCONCLUSIVE；σ 過大 → GO 降為 INCONCLUSIVE（NOISY）；原生對照被綁核改變 → INCONCLUSIVE。
- 雲端自旋臂（持鎖在腳本內，`spin-arm-cloud-locked.txt`）：r_spin 0.55／0.56／0.55、0.49／0.58／0.57、0.51／0.58／0.56，與 s4 的 0.54 一致。**VM 非手機。**

## 逐條回應
| ID | 回應 | 說明 |
|---|---|---|
| H2S4-1 | 採納 | 刪除「燒核不改變喚醒路徑」。新增 cpuidle 前後 `usage/time`、`pipepp` 燒核前後 W（X23B 與 freq-only 兩種）、freq-only 對照格 `X23F`（僅當 cpu2、cpu3 同一 cpufreq policy 且存在非測試核／非 housekeeping 核；否則 `NOT_RUN`）。FREEZE §F4 的結論表列出 H-FREQ、H-IDLE、混合、無法區分、兩者皆不支持、無資訊各自的觀測組合；judge 逐列實作並測過。 |
| H2S4-2 | 採納 | 刪除「VM 燒核無效 → 與調頻無關」推論，FREEZE 明寫原因（VM 無深度 C-state、VM 燒核使 ptrace 變慢）。 |
| H2S4-3 | 採納 | 升頻檢查：X23B／X23F 測試核平均頻率 ÷ X23 < `FREQ_RATIO_MIN` → 該格無資訊，不得用來否決。為簡化只用一個常數 `FREQ_RATIO_MIN=1.15` 同時管 r_freq 與升頻檢查；若你要分開再加 key。 |
| H2S4-4 | 採納 | `X23B`（與 `X23F`、`POSB`）每輪都量、與 X23 同輪 ABAB 交錯（偶數輪反序），不再放在最後單跑。代價：格數增加，總時限由 FREEZE `MAX_SECONDS` 與 `CELL_TIMEOUT_S` 管；實機時間未估（`null`）。 |
| H2S4-5 | 採納 | 三態判決（GO ≥1.25／INCONCLUSIVE 1.10–1.25／NO <1.10，以 ≥3 輪判），INCONCLUSIVE 不永久關閉，須新 attempt。σ 規則：σ_AA（同輪 U 與 U2 的 A/A）與 σ_NAT（原生未綁單次，先於 E2E 迴圈量）取大者，**不用 S2/U**；`n_needed = ceil((1.96σ/h)²)`，`h=ln(1.25/1.10)/2`；n_needed 大於 ROUNDS 時 GO/NO 降為 INCONCLUSIVE（NOISY）。**需你決策的取捨**：σ=0.10 時 n_needed=10，預設 ROUNDS=4 幾乎必為 INCONCLUSIVE；σ≤0.065 才夠。建議凍結前先以原生單次 σ 估 ROUNDS（時間允許則 10），或接受「首個 attempt 常為 INCONCLUSIVE、第二個依 n_needed 再量」。這規則偏保守（大幅勝出如 R=1.67 也會被高 σ 降級），是我刻意以「先寫死、不看判決量」換來的安全。 |
| H2S4-6 | 採納 | FREEZE §E：重跑只限基礎設施 INVALID（綁核被拒、輸出缺檔、守護中止、逾時），且為新 attempt（新編號、新授權），原判決與原始檔保留；NO／INCONCLUSIVE 不構成重跑理由。 |
| H2S4-7 | 採納 | `POSB`（S2＋cpu2 燒核）每輪量；有效輪數需 ≥`POS_ROUNDS_MIN`（3）才不 INVALID，並有噪音界（σ_NAT 超限 → INVALID）。VM 的 1.38× 不代表手機，門檻 1.2× 保留為原凍結值。 |
| H2S4-8 | 採納 | 每個 mech 格由 runner 檢查 `err=[1-9]|mism=[1-9]`，違者該格 INVALID；UNAVAILABLE 計入 note 為 `null`，不算失敗也不算 0（因 `all` 的 rc 會忽略這兩項）。judge 只讀 `err=0 mism=0` 的行。 |
| H2S4-9 | 採納 | 取樣路徑零 fork（`test-runtime.sh` 斷言原始碼不含 `$(`）；取樣器與監看程序綁 housekeeping 核（FREEZE `HOUSEKEEPING_CPU`，runner 拒絕 2、3、6、7）；新增 `U0`（U 的無取樣器孿生）每輪 A/B，`ln(U/U0)` 中位數絕對值 > `SAMPLER_EFFECT_MAX=0.05` → GO/NO 降為 INCONCLUSIVE。 |
| H2S4-10 | 採納 | 熱／記憶體由 guard 執行期每 2 s 監看，觸發即訊號登記 pid。GUI 延遲 >5% 否決：**NOT_MEASURED**，留給 DP-E2E（FREEZE §G 與 README 明寫，本包通過不代表該項通過）。「頻率被砍 >20%」基準＝同 CPU(2) 第 1 輪 S2 格平均頻率（`FREQ_CUT_MIN=0.80`），被砍的輪不計入 hi/lo/mid；5 分鐘持續熱測亦屬 DP-E2E。 |
| H2S4-11 | 採納 | 燒核、取樣器皆 `own` 登記，EXIT／INT／TERM／HUP trap 由 guard 處理；每格 `run_cell`（逾時先 SIGQUIT 再 KILL）。離線測試驗證 EXIT 時兩者被訊號。 |
| H2S4-12 | 採納 | 每格記錄 `related_cpus`、`scaling_governor`、`scaling_max_freq`、`cpuinfo_max_freq`（`topo.tsv`）；freq-only 對照格由 runner 依 `related_cpus` 自動決定，cpu2 與 cpu3 policy 不同或無可用核即 `NOT_RUN`。注意：`freq.tsv` 只作操作檢查與升頻檢查，不當跨配置的共變量（頻率與 idle 共線）。 |
| H2S4-13 | 採納 | ROUNDS、REPS 與所有門檻由 `freeze_num` 讀取；`guard_init` 把 runner（`dp01-run.s4b.sh` 本身）、`dp01-freq.s4b.sh`、`f8x-guard.sh`、`f8x-pin.py`、mechbench、probe、`bench.py`、`run-copy.sh`、proot 副本全部釘進 FREEZE 的 `INPUT_SHA256=`。INVALID 影響範圍已定義（FREEZE §D：任何 wl 格 INVALID 使含該格的輪不計入）。key 檢查在 runner 端只驗「數值存在」（`freeze_num` 缺值即 die 3）；數值合理性（如範圍）由離線 judge 與人工凍結審查負責。 |
| H2S4-14 | 採納 | 刪除「中位數」冗餘條款；SPIN「≥3/4 輪」寫成按放置 (2,3)、(2,6) 分別各自判（FREEZE §F3、judge 實作並測過「按放置混合」案例）。 |
| H2S4-15 | 採納（含保留） | FREEZE §F3 寫出 SPIN-01 型＝兩放置皆「無效」、DroidDeck 型＝兩放置皆「有效」、其他＝混合，不硬歸類。保留：0.70／0.95 閾值是在已知雲端 0.54 後設定，不是純先驗；我在 FREEZE 與此處標明，它們只是診斷分級，不決定 D3。 |
| H2S4-16 | 採納 | `run-spin-cloud.sh` 在腳本內 `flock`（可由檔案驗證）；9 組皆在 VM 的 vCPU，不推論手機拓撲。 |
| H2S4-17 | 採納（nice-19 理由部分採納） | README 替換文字已給（`README-DP01-replacement.md`，4 個 key 改為完整清單、新增 X23／X23B／X23F／POSB／U0／U2 與 `pipepp` 燒核格）。為何 nice-19 而非 R06 的 SCHED_IDLE：nice 在 app UID 下一定可設，且被計入 CPU util（調頻器會升頻）；SCHED_IDLE 任務是否被調頻器計入未知，改用可能使升頻檢查失敗。這是設計選擇，不是證明；升頻檢查會替你判定該格是否有資訊。SCHED_IDLE 變體不在本包。 |
| H2S4-18 | 採納 | 判決量改名「工具層牆鐘（git status）」，FREEZE／README／judge 輸出都寫 `scope: tool-layer wall clock … NOT end-to-end`；回合推論留給 DP-E2E。 |

## 關於 f8x-guard.sh（未改）
未發現必須修改之處。觀察（皆不阻擋）：(1) `guard_init` 以 `cd "$J"`，runner 的 `$J` 必須是絕對路徑；(2) `check_env` 每次監看都追加 `thermal.log`（2 s 一列，數小時內仍小）；(3) `freeze_num` 只認非負小數，故所有門檻不可為負；(4) `own` 的 start-time 欄取 `/proc/PID/stat` 第 22 欄，已用離線測試確認對得上；(5) 若 runner 用 `set -u`，`own` 的 cmdline 讀取失敗已有 `|| `-less 處理，測試沒出問題。

## 誠實界限
- 沒有在 Termux 實跑 `dp01-run.s4b.sh`；雲端沒有 cpufreq／cpuidle／Termux，所以 runner 只做語法、key、離線元件測試，整體流程（尤其 `run-copy.sh`、`f8x-pin.py` 與 `run_cell` 的組合）首次實機時才會被驗證。
- judge 的合成資料只證明邏輯與紅色案例，不是統計力模擬；σ 估計在 4 輪時不穩，這是 H2S4-5 的取捨。
- freq-only 對照是否可行取決於手機拓撲；若 `NOT_RUN`，H-FREQ 與 H-IDLE 在 DP-01 只能結論「無法區分」。
- 雲端數字（0.55 等）是 VM，不得外推手機。
