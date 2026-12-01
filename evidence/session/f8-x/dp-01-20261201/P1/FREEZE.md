# DP-01 FREEZE（S4b 修訂範本；取代 s4 範本與 `dp01-FREEZE.template.md`）
# 在看到任何 DP-01 資料之前填好；計算 sha256；把雜湊記錄在 job 目錄之外（git 提交或治理紀錄）；以 F8X_FREEZE_SHA256=<雜湊> 執行。
# runner 以 f8x-guard.sh 的 freeze_num 讀取下列所有數值；INPUT_SHA256 行把 runner 與輔助檔釘進這個被外部雜湊的檔案。

日期：2026-12-01
執行者：Claude Opus 5.5（手機本機 Claude Code 會話）
授權範圍（使用者原話或授權紀錄連結）：使用者在手機本機會話：「依 docs/f8-x-runtime-research-20261201/13-DEVICE-RUNBOOK.md 執行」；手冊 §0（PR #75 `449317b`）記錄 2026-12-01「手機實驗：全部依序跑」。監看方式（電池溫度換算檔、排除 cpu-hw-trip zone）與不等熱態穩定，見 §D 末。
裝置狀態：電源模式＝平衡（cpufreq 上限 policy0 2745600／policy6 2880000 kHz，與 Stage 6.2 B1 相同；ADB 不可用，未讀設定值）；外接散熱開啟；Stable `:1` PID＝25654（starttime 248742975，X1 inode 3129097）；現役 sha256：f8-offload e0640953…5b88、f8-shard 7158e011…2e3d、shard-daemon.sh 8becae04…2c87、shard-run.sh 03a24987…0955、out8/bin/proot-fast8 4a6bc677…7660（結束時核對不變）
本次 attempt 編號：P1（先導）

## 0. 輸入檔雜湊（guard_init 逐一核對；<hash> 於凍結時以 sha256sum 填入）
INPUT_SHA256=717505af8391c0570e91a631d6db3c8e36b63ad1ec5ddd48662ee0320fd299e7  dp01-run.sh
INPUT_SHA256=e8bc82247388d4be0cdbc0cdfc48f3523a13897f628faed99da8a3ba3016666e  dp01-freq.sh
INPUT_SHA256=1a4f9c24d3bf49099a83eee80887898c2ee14a46c2d62254f3361a6f73df68b5  f8x-guard.sh
INPUT_SHA256=8e1b5d2d3f52b276abff65f56e09cd592d6e31e31dee45d65d6b28eeaeb1a31c  f8x-pin.py
INPUT_SHA256=155e3630c300f6a0b08a21e9c6e8c3362305e46dfd8bd9370c575557cb0b5e06  f8x-mechbench.c
INPUT_SHA256=6176463a2133558273ec053bbdd2955cf8be357ba5a93cae8432dfe224ebe9c0  f8x-probe.c
INPUT_SHA256=75ddb5914ccb11ae73251cd616608869ebf7bf0e8e600dade2954d1dc9d036fb  bench.py
INPUT_SHA256=f165b513f4485f1dd58d70a33744d42c3821fdb51e99f0398fe8ded50bc853ad  run-copy.sh
INPUT_SHA256=4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660  out8/bin/proot-fast8
# (dp01-judge.py 為離線判讀，不在裝置上執行；其雜湊另記於治理紀錄)

## A. 執行參數（runner 由 freeze_num 讀取；環境變數不得覆寫）
PILOT=1                      # 1＝先導 attempt：runner 只跑 U、U0、U2 與原生對照，不跑 S2/S6/C23/X23*/POSB/X26 與任何 mech／pipepp 格；不產生 D3 判決
ROUNDS=6                     # 先導時填 6 以上（>=3 個有效 U/U2 輪才能估 σ）；正式時 >= PILOT_ROUNDS_REC
ROUNDS_CAP=12                # n_needed 超過此值 → 「DP-01 統計力不足：D3 維持預設關閉，除非使用者另行授權更長的量測」
REPS=5
NATIVE_RUNS=18
MECH_N=20000
CELL_TIMEOUT_S=900
MAX_SECONDS=7200
HOUSEKEEPING_CPU=1
FREQ_INTERVAL_MS=50
# 注意：總時限 MAX_SECONDS 與格逾時由 guard 強制；HOUSEKEEPING_CPU 必須不是 2、3、6、7（測試核）。

## A2. 先導 → 正式（PILOT=0 的正式 attempt 必填；PILOT=1 的先導 attempt 免填）
# 流程：先導（PILOT=1）→ `python3 -I dp01-judge.py --pilot <job>` 得建議 ROUNDS=max(4, n_needed) → 凍結正式 FREEZE（ROUNDS 不得低於建議）→ 正式（PILOT=0）。
# n_needed 超過 ROUNDS_CAP → 不開正式 attempt（D3 維持預設關閉），除非使用者另行授權更長的量測。
PILOT_JOB=<先導 job 目錄名／編號>
PILOT_SHA256=<64 hex>        # 先導 job 的 sha256sums.txt 的 sha256（sha256sum <pilot job>/sha256sums.txt）
PILOT_ROUNDS_REC=4           # 先導判讀器建議的 ROUNDS（pilot.json recommended_rounds）；runner 要求 ROUNDS >= 此值且此值 <= ROUNDS_CAP

## B. 判決量（工具層牆鐘：實驗副本 fast9+09c 的 `git status`；不是回合端到端）
# 每輪 R_i = wall(U)/wall(S2)，wall 取 bench.py `git_status.median_ms`。
E2E_GAIN_MIN=1.25            # R_i >= 此值 → 該輪 hi
E2E_GRAY_LOW=1.10            # R_i <  此值 → 該輪 lo；其間 mid
ROUNDS_PASS_MIN=3            # GO：hi 輪數 >= 3；NO：lo 輪數 >= 3；否則 INCONCLUSIVE
# 判讀（三態，已刪除「中位數」冗餘條款）：
#   GO           → 進 DP-E2E
#   INCONCLUSIVE → D3 維持預設關閉但不永久關閉；僅能以新 attempt（新授權、n 依 §C 重算）再量
#   NO           → D3 永久關閉
# 任何 INVALID 不重判；不得因判決為 NO／INCONCLUSIVE 而在同一 attempt 補跑。

## C. 噪音與樣本數（只用判決量之前可得的資料）
# σ_AA ：同一輪內兩個「未綁」格 U 與 U2（A/A 對照）的 ln(wall(U)/wall(U2)) 的樣本標準差（跨輪）。
# σ_NAT：原生 `git status` 未綁配置 NATIVE_RUNS 次單次牆鐘的 ln 值樣本標準差（原生對照在 E2E 迴圈之前先跑；偏保守，因單次無 REPS 中位數平滑）。
# σ_R  = max(σ_AA, σ_NAT)。不得使用 S2/U 比值本身估 σ。
# 灰區半寬 h = ln(E2E_GAIN_MIN/E2E_GRAY_LOW)/2；所需輪數 n_needed = ceil((1.96·σ_R/h)^2)。
# 若 n_needed > ROUNDS：即使 hi/lo 輪數達標，判決一律降為 INCONCLUSIVE（NOISY），並在報告寫出 n_needed 供下一個 attempt 使用。
SIGMA_NAT_MAX=0.25           # σ_NAT 超過此值 → 本包 INVALID（環境太吵，不是 FAIL）

## D. 對照與有效性（先寫死）
POS_BURN_SLOWDOWN_MIN=1.2    # 陽性對照每輪 wall(POSB)/wall(S2) >= 此值；有效輪數 >= POS_ROUNDS_MIN，否則整個 E2E 判決 INVALID
POS_ROUNDS_MIN=3
CROSS_CLUSTER_RED_MIN=1.0    # 應紅：每輪 wall(X26)/wall(U) >= 此值；有效輪數 >= RED_ROUNDS_MIN，否則判決 INVALID（綁核疑未生效）
RED_ROUNDS_MIN=3
NATIVE_CONTROL_TOLERANCE=0.10 # 原生 git status：中位數(placement 2)/中位數(未綁) 的 bootstrap 95% CI 若有任一端離 1 超過此值 → 判決 INCONCLUSIVE（綁核本身改變原生成本，無法歸因）
BOOT_SEED=20261201
BOOT_N=2000
# INVALID 的影響範圍：mech 格 INVALID 只使該格的診斷無效；任何 wl 格 INVALID（U、U2、S2、X26、POSB）使「含該格的輪」不計入 hi/lo/mid 與 POS/RED 有效輪數。
MECH_ERR_MAX=0               # 每個 mechbench 模式 err 與 mism 必須為 0，否則該 mech 格 INVALID；UNAVAILABLE 記 null（不算失敗、不算 0）

# 取樣器擾動 A/B（H2S4-9）：U0 與 U 相同但不啟動頻率取樣器；每輪 ln(wall(U)/wall(U0)) 的中位數絕對值 > SAMPLER_EFFECT_MAX → GO/NO 降為 INCONCLUSIVE（量測本身擾動判決量）。
SAMPLER_EFFECT_MAX=0.05

## E. 重跑規則（對齊 frozen attempt 紀律）
# 只有「基礎設施 INVALID」（綁核被拒、輸出缺檔、感測器／守護中止、逾時）才可重跑，且必須是新 attempt（新編號、新授權）；
# 原 attempt 的判決與原始檔永久保留。E2E 判決為 NO 或 INCONCLUSIVE 不構成重跑理由（INCONCLUSIVE 的後續見 §B，新 attempt 須依 n_needed 增加輪數）。

## F. 診斷（不決定 D3）
# F1 stop 比值：mech `ptrace-secc` 同核(2,2) p50 ÷ 未綁(-1,-1) p50。
# F2 W：`pipepp` (2,3) 與 (2,6) 的 p50。≥10 µs／≤4 µs 僅作旁證。
# F3 自旋（按放置 (2,3)、(2,6) 分別判，每放置各自需 >= ROUNDS_PASS_MIN 輪）：r_spin = p50(ptrace-secc-spin)÷p50(ptrace-secc)。
SPIN_EFFECTIVE_MAX=0.70      # r_spin <= 此值的輪數 >= ROUNDS_PASS_MIN → 該放置「有效」
SPIN_INEFFECTIVE_MIN=0.95    # r_spin >= 此值的輪數 >= ROUNDS_PASS_MIN → 該放置「無效」；兩者皆非 → 「部分」
#   SPIN-01 型 ＝ (2,3) 與 (2,6) 皆「無效」；DroidDeck 型 ＝ 兩者皆「有效」；其他組合 ＝ 「混合／部分」，不得硬歸一型。
# F4 H-FREQ／H-IDLE 判別（燒核格每輪與 X23 交錯、每輪都量）：
FREQ_RATIO_MIN=1.15          # (a) r_freq = mean_khz(cpu2 @S2) ÷ mean_khz(cpu2,cpu3 @X23) >= 此值 → 同核頻率較高；(b) 燒核升頻檢查：mean_khz(測試核 @X23B) ÷ mean_khz(測試核 @X23) >= 此值才算「升頻成功」；freq-only 格同理（對測試核頻率）
BURN_RECOVER_MAX=0.85        # r_burn = wall(X23B)÷wall(X23)；r_F = wall(X23F)÷wall(X23)；<= 此值 → 「回復」
BURN_NORECOVER_MIN=0.95      # >= 此值 → 「未回復」
IDLE_SUPPRESS_MAX=0.20       # 燒核格測試核的 cpuidle 進入次數率 ÷ X23 的同值 <= 此值 → 「idle 被壓制」（讀不到 → null，H-IDLE 不可評）
W_DROP_MAX=0.50              # pipepp(2,3) p50 在燒核（或 freq-only 燒核）下 ÷ 無燒核 <= 此值 → 「W 下降」
# 無資訊規則：燒核格若升頻檢查未過（b），該格 r_burn 無資訊，不得用來否決 H-FREQ 或 H-IDLE；freq-only 格 NOT_RUN（拓撲不允許）亦同。
# 結論表（逐列對應觀測組合；Bw＝X23B 升頻成功且 r_burn<=BURN_RECOVER_MAX；Fw＝X23F 升頻成功且 r_F<=BURN_RECOVER_MAX；
#         Wb＝燒核下 W 下降；Wf＝freq-only 燒核下 W 下降；Ib＝X23B idle 被壓制）：
#   H-FREQ        ：Bw 且 Fw 且 非(Wb 且 非Wf)
#   H-IDLE        ：Bw 且 X23F 有效且 X23F 未回復（r_F>=BURN_NORECOVER_MIN）且 Wb 且 非Wf 且 Ib
#   混合          ：Bw 且 Fw 且 Wb 且 非Wf
#   無法區分      ：Bw 且 X23F 為 NOT_RUN（拓撲不允許 freq-only 對照）
#   兩者皆不支持  ：X23B 升頻成功且 r_burn>=BURN_NORECOVER_MIN
#   無資訊        ：X23B 升頻檢查未過，或其他組合
# 「VM 燒核無效 → 與調頻無關」的推論已刪除：VM 無深度 C-state，且 VM 燒核使 ptrace 變慢（干擾主導）。

## G. 否決與未量項
# 熱／記憶體：由 guard 在執行期每 F8X_WATCH_S 秒監看（CPU >=85 °C、電池 >=42 °C、MemAvailable <1500 MB、STOP 檔、總時限）；觸發即訊號登記的 pid 並中止。
# 頻率被砍：FREQ_CUT_MIN=0.80 — 基準＝同一 CPU(2) 在第 1 輪 S2 格的 mean_khz；任一輪 S2 格 mean_khz／基準 < 此值 → 記「熱降頻」旗標，該輪不計入 hi/lo/mid（DP-01 為短格，5 分鐘持續熱測屬 DP-E2E，NOT_MEASURED）。
FREQ_CUT_MIN=0.80
# GUI 延遲退步 >5% 的否決：本包沒有任何 GUI 延遲量測 → NOT_MEASURED，留給 DP-E2E；本包通過不代表該項通過。

## E. 本次執行條件（手機本機會話加註，看到資料前寫入）
- 先導 attempt P1（PILOT=1，ROUNDS=6）。只跑 U、U0、U2 與原生對照，不產生 D3 判決。螢幕狀態：ADB 不可用、sysfs backlight 讀不到，記 null；使用者在場操作手機。
- 電池溫度：`/sys/class/power_supply/battery/temp` 對 app UID 是 Permission denied。啟動器 `launch.sh`（不在凍結清單內，不改 runner／guard）每秒讀 type＝`battery` 的 thermal zone（m°C），除以 100 寫入 `<job>/bat_dC`，以 `F8X_BATTERY_TEMP` 交給 guard；42 °C 門檻不變。使用者 2026-12-01 選「換算檔監看」。小迴圈中途若結束，guard 會讀到舊值（已知風險）。
- CPU 溫度：本機有 `cpu-hw-trip-0`／`cpu-hw-trip-1` 兩個 zone，恆回報 95000（硬體跳脫門檻，mode=disabled），guard 的 `cpu*` 比對會把它們當溫度而在第一次檢查就中止（DP-CA1A A1，21:13:01）。啟動器把 `/sys/class/thermal` 中符合 guard 比對、但不是 `cpu-hw-trip-*` 的 zone 以符號連結放進 `<job>/thermal/`，以 `F8X_THERMAL_ROOT` 交給 guard；85 °C 門檻與其餘 CPU 感測區（cpu-0-*、cpu-1-*、cpullc-*、cpu_therm）不變。
- 熱態穩定：使用者 2026-12-01 21:0x 指示不等 `stage76_thermal_settle.py` 通過即開跑（外接散熱剛裝上、溫度仍在下降）。執行期仍由 guard 每 2 s 監看。
- `run-copy*.sh` 由 `dp01-gen-runner.py` 在本會話的 Bash 產生；Bash 經 `f8-offload` 跑在 shard tracer 內，所以複製的是 shard tracer 的參數。與桌面主 tracer 比對只差主 tracer 多一個 `--kill-on-exit`（41 對 42 個參數）。
