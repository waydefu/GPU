# R03 補件 S4 報告（Fable 裁決 §2.5、§2.6、§7）

產出目錄：`$F8X/work/R03/s4/`（`F8X=/tmp/claude-0/-home-user-GPU/ac438e39-9fff-5545-8da5-74847b604f1b/scratchpad/f8x`）。未修改 `/home/user/GPU`、`$F8X/lab/`。所有雲端數字 `CLOUD-x86_64-VM`，計時持 `.bench.lock`。

## 1. `f8x-mechbench` 跨核 tracer 自旋臂
- 檔案：`s4/f8x-mechbench.c`（副本）、`s4/s4-mechbench.diff`（對原檔的差異）、`s4/f8x-mechbench.orig.c`（原檔副本，供比對）。
- 新增模式：`ptrace-secc-spin`、`ptrace-secc2-spin`、`ptrace-sys-spin`，tracer 以 `waitpid(__WALL|WNOHANG)` 迴圈自旋，其餘與非自旋臂完全相同（同一 `run_ptrace`，只多一個 `spin` 參數）。已加入 `all` 與 `selftest`。
- 設計選擇：同 CPU 或未綁核時自旋臂回報 `UNAVAILABLE`（EINVAL）而非給出誤導數字（自旋者佔住 tracee 的核會餓死它）。`selftest` 的自旋臂在預設未綁核時暫借「啟動時 affinity 的前兩顆 CPU」，結束後還原；少於 2 顆則 SKIP 並明講。
- 雲端自測（`s4/selftest-S4.txt`）：`selftest: PASS (0 failing modes)`；自旋三臂攔截計數 7001／14002／14005，結果比對 0 不符，與非自旋臂同。
- 紅色對照（`s4/redcontrol-S4.txt`）：`-c 1,1` 與 `-c -1,-1` 下自旋臂皆 `UNAVAILABLE (Invalid argument)`（應紅，成立）。
- 雲端量測（`s4/spin-arm-cloud.txt`、`run.sh`；`-n 20000`，跨核 (0,1)(1,0)(0,1) × 3 輪 = 9 組，持鎖）：`ptrace-secc` p50 中位數 51.0 µs → `-spin` 27.4 µs，**r_spin = 0.54**；`ptrace-secc2` 100.7 → 54.1 µs，**0.54**。與我的模型一致（自旋只省 2 次喚醒中的 1 次，理論 ≈0.5–0.6）。誠實：本批絕對值（51 µs）高於第一輪 E4（≈30 µs），同一台 VM 不同時段漂移，所以只引比值。
- 手機上只能由 DP-01 回答：這個臂的用途是把「SPIN-01 無效」與「DroidDeck 有效」放在同一支程式、同一裝置狀態下，一次重現。

## 2. DP-01 每格記錄 `scaling_cur_freq`
- 檔案：`s4/dp01-freq.sh`（可 `source` 的片段：`cpu_expand`、`freq_snap`、`freq_start/freq_stop`、`freq_summary`）、`s4/dp01-run.s4.sh`（把片段掛進原 `dp01-run.sh` 的整份副本）、`s4/dp01-run.s4.diff`（`diff -u` 對原檔，94 行）。原檔不動，由 Opus 審閱後收錄。
- 行為：每個 mech 格與 workload 格，於 tracer 與 tracee 所在核（未綁 `-` 則全部核）記錄 pre／每 50 ms／post，寫入 `$J/freq.tsv`（epoch_ms、格名、階段、cpu、kHz）；讀不到寫 `null`（不是 0）；`freq_summary` 產生 `freq-summary.tsv`（平均 kHz、樣本數、null 數）。只讀 sysfs、只殺自己啟動的取樣 pid。
- 自測（離線假 sysfs，`s4/freq-offline-test-summary.tsv`）：cpu2=1.2 GHz、cpu3=1.3 GHz 正確、故意不可讀的 cpu4 → `null` 且 `null_samples=6`，結束後無殘留取樣程序。`bash -n dp01-run.s4.sh` 通過。**未在 Termux 實跑**（雲端沒有 cpufreq，也不能碰手機）。
- 新增兩個格以回答 H-FREQ：`X23`（tracer 2、tracee 3，雙綁）與 `wl-x23-burn`（同配置，另在 cpu2、cpu3 各放一個 nice-19 燒核程序，以明確 pid 結束）。燒核維持兩核高頻但不改變喚醒路徑：若跨核因此變快，H-FREQ 成立；若否，與調頻無關（雲端 E8 的 VM 版燒核對照也沒降低 C1）。

## 3. 門檻統一（FREEZE 修訂建議）
- 檔案：`s4/dp01-FREEZE.s4.template.md`（取代原範本）；§D 有逐項差異表供 Haiku H2 複核。
- **單一版本**：判決量只有 `wall(U)/wall(S2)`（實驗副本 fast9+09c `git status`），`E2E_GAIN_MIN=1.25`（等價於原 `WALL_RATIO_MAX=0.8`），≥3/4 輪且中位數成立；二元，無灰區。陽性對照 `POS_BURN_SLOWDOWN_MIN=1.2` 升為 key；`CROSS_CLUSTER_RED_MIN=1.0`、`NATIVE_CONTROL_TOLERANCE=0.10` 不變。
- 降為診斷（不決定 D3）：stop 比值（原 0.6／0.85）、`pipepp` W、自旋比 `r_spin`（≤0.70 有效、≥0.95 無效）、H-FREQ（`r_freq≥1.15` 且 `r_burn≤0.85` 支持；`r_burn≥0.95` 否決）。這些診斷閾值是我新增的建議，**也在看資料前凍結**，需 Opus／Haiku 接受。
- 與 `dp01-run.s4.sh` 的檢查 key 一一對應（已用 `grep "^KEY="` 驗證 10 個 key 皆存在；先前縮排導致的不匹配已修正）。
- 未改 ADR／裁決的 GUI 延遲、5 分鐘熱、頻率砍 20% 條件。

## 4. 誠實界限
- 自旋臂只在 x86 KVM 上驗證機制與計數；手機是否「無效」由 DP-01 回答。
- 診斷閾值 0.70／0.95／1.15／0.85／0.95 是我依 VM 模型與裁決意圖設定，沒有手機先驗。
- `dp01-run.s4.sh` 只做語法與 key 檢查，沒有在 Termux 實跑；`f8x-pin.py` 對燒核格的 tracee 次級釘選沿用原 workload 迴圈的模式。
- 自旋臂在手機上會佔滿一顆核（CPU +100% 該核），DP-01 的熱閘門（85 °C／電池 42 °C）仍適用；自旋格建議一律單格 ≤ 20 s。
