# R03 補件 S4c 報告：DP-01 先導 attempt（σ → ROUNDS）

基準：`/home/user/GPU/docs/f8-x-runtime-research-20261201/device-packs/` 的合併版（`cmp` 確認 `s4c/a/` 與之位元組相同）。產出：`$F8X/work/R03/s4c/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）；**未改 `/home/user/GPU`**。

## 交付物
- `s4c/s4c.patch`：對 `dp01-run.sh`、`dp01-judge.py`、`dp01-FREEZE.template.md` 的 `diff -u`（`patch -p1 --dry-run` 對原檔乾淨套用）。其餘檔案（`dp01-freq.sh`、`f8x-guard.sh`、`f8x-mechbench.c`）不變。`s4c/b/` 為已套用版本。
- `s4c/README-DP01-replacement.md`：README DP-01 段（先導 → 凍結 ROUNDS → 正式）。
- 測試：`test-judge.py`、`test-runtime.sh`、`test-pilot-run.sh` 與各 `*-out.txt`。

## 對應你的 5 點
1. **`PILOT=0|1`**：FREEZE 新 key（連同 `ROUNDS_CAP=12`）。`PILOT=1` 時 runner 只跑 `PILOT_WL="U U0 U2"` 與原生對照；跳過 build／probe／topology／selftest／freq-only／所有 mech 與 `pipepp` 格／burn 格；`wl_cell` 對非 U、U0、U2 的格名 `die 3`（雙重保險）。輸出檔格式不變（`cells.tsv`、`wl-r*-*.json`、`native-control.txt`、`freq/idle/topo.tsv`、`sha256sums.txt`），另寫 `pilot.marker`。
2. **`dp01-judge.py --pilot <job>`**：只算 σ_AA（U/U2 的 ln 比樣本標準差）、σ_NAT、取大者 σ、`n_needed=ceil((1.96σ/h)²)`，輸出 `pilot.json`（`recommended_rounds=max(4,n_needed)`）。`n_needed>ROUNDS_CAP` → 狀態 `UNDERPOWERED`，訊息為你指定的原句「DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測」，且不給建議值。另有 `NOISY_ENV`（σ_NAT>SIGMA_NAT_MAX，先導 INVALID）與 `INSUFFICIENT_PILOT`（有效 U/U2 輪數 <3）。`d3_verdict` 恆為 `null`。同時報告 U 對 U0 的取樣器 A/B。
3. **正式 attempt 記錄先導**：FREEZE 新增 `PILOT_JOB`、`PILOT_SHA256`（先導 `sha256sums.txt` 的雜湊）、`PILOT_ROUNDS_REC`。runner 的 `pilot_check`：缺 job 或雜湊即 `die 3`；`ROUNDS<PILOT_ROUNDS_REC` 或建議值超過 `ROUNDS_CAP` 即 `die 3`。正式 judge 同樣檢查，缺則 `INVALID`，並把先導參照寫進 `verdict.json`。註：這些只能驗「存在、格式、不等式」，**無法證明該雜湊真的對應某個先導 job**（兩個 job 在不同目錄），需治理紀錄佐證。
4. **紅色對照（先導看不到判決量）**：
   - `test-judge.py`：先導 job 若含 `wl-r1-S2.json`、`wl-r1-S2`（格名）、`X23B`、`POSB`、`X26`、`mech-r1-2_3.txt`、`pw-r1-0.txt` 任一者，`--pilot` 以 rc=2 `REFUSED`，且不寫 `pilot.json`（7 項全紅成立）；`PILOT=0` 的 job 被 `--pilot` 拒絕；`PILOT=1` 的 job 不加 `--pilot` 被正式 judge 拒絕。
   - `test-pilot-run.sh`（先導分支的離線端到端 dry run，runner 副本只改了硬編碼的 Termux 路徑與 proot 雜湊檢查；先導邏輯未動）：實跑 3 輪，被呼叫的只有 U×3、U0×3、U2×3；job 內無任何 S2／S6／C23／X23*／POSB／X26 檔或格、無 `mech-*`／`pw-*`、未建置 mechbench；原生對照 9 列；`judge --pilot` 能讀這份輸出。
   - 靜態檢查：`PILOT_WL` 恰為 `U U0 U2`、mech 區段包在 `if PILOT = 0`、build／topology 包在 `if PILOT = 0`。
5. **README 替換文字**：已更新（見上）。

## 驗收
- `bash -n`：`dp01-run.sh`、`dp01-freq.sh` 通過。
- `test-judge.py`：38 PASS／0 FAIL（含 s4b 全部既有案例與上述先導案例；先導 σ≈0.08 → n_needed=9、σ≈0.2 → UNDERPOWERED 等）。
- `test-runtime.sh`：9 PASS／0 FAIL（對合併版的 freq／guard）。
- `test-pilot-run.sh`：14 PASS／0 FAIL（含 `pilot_check` 的 5 個應紅／應綠：缺 PILOT_JOB、缺 PILOT_SHA256、ROUNDS 低於建議、建議超過 CAP 皆 die）。
- `f8x-mechbench.c` 未變，selftest 不受影響（s4b 已 PASS）。

## 設計說明與誠實界限
- **σ 的計算在先導與正式相同**；先導以 `h=ln(1.25/1.10)/2` 反推輪數。σ≈0.10 時 `n_needed≈10`，σ≈0.2 時 ≈45（>CAP）。在手機上若 σ_NAT（單次未平滑）偏大，先導常會得到 `UNDERPOWERED`；這是 σ_NAT 偏保守（單次無 REPS 中位數平滑）的結果，使用者可選擇授權更長量測，或另案調整 σ 的估法（需新凍結，不得看過判決量後改）。
- 先導的 A/A 只用 U 與 U2，與判決量 U/S2 同批的環境，但不含 S2；先導與正式之間的環境漂移（溫度、背景）無法排除，故正式 attempt 仍須完整對照與 INVALID 規則。
- 離線 dry run 沒有真 cpufreq、PRoot、bench.py，只驗控制流與輸出格式；實機首次執行仍可能暴露 `run-copy.sh`／`f8x-pin.py` 組合問題。
- 雲端 ≠ 手機；沒有任何手機數據。
