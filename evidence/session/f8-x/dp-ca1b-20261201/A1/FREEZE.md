# DP-CA1b FREEZE（範本；ET-08、V3：v1／v1.5／v2 同場 ABBA）
# 在看到任何資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 ca1b-judge.py 依本檔計算。

日期：2026-12-01
執行者：Claude Opus 5.5（手機本機 Claude Code 會話）
授權範圍（使用者原話或授權紀錄連結）：使用者在手機本機會話：「依 docs/f8-x-runtime-research-20261201/13-DEVICE-RUNBOOK.md 執行」；手冊 §0（PR #75 `449317b`）記錄 2026-12-01「手機實驗：全部依序跑」。監看方式（電池溫度換算檔、排除 cpu-hw-trip zone）與不等熱態穩定，見 §D 末。
裝置狀態：電源模式＝平衡（cpufreq 上限 policy0 2745600／policy6 2880000 kHz，與 Stage 6.2 B1 相同；ADB 不可用，未讀設定值）；外接散熱開啟；Stable `:1` PID＝25654（starttime 248742975，X1 inode 3129097）；現役 sha256：f8-offload e0640953…5b88、f8-shard 7158e011…2e3d、shard-daemon.sh 8becae04…2c87、shard-run.sh 03a24987…0955、out8/bin/proot-fast8 4a6bc677…7660（結束時核對不變）
**v2（f8d3／f8c3）只安裝在 job 目錄內，沒有寫入任何現役路徑。風險接受（C 的記憶體安全殘餘風險）屬使用者，須在授權紀錄表態。**

## A. 參數與門檻
CA1B_ROUNDS=30               # 每臂 ≥30 次交錯（每輪 4 臂各 1 次）
CA1B_ROUNDS_PER_CELL=6
CELL_TIMEOUT_S=300
CA1B_MIN_SAMPLES=24          # 每臂有效樣本下限
CA1B_STOPS_N=8
SETSID_N=5                   # `setsid` 離群子行程清理次數（≥5）
NB_MS_MAX=1200               # `cmd &` 讀端不得被阻塞超過此毫秒
AA_TOL=0.10                  # A/A：|median(v1)/median(v1b) − 1| ≤ 此值，否則整批 INVALID
GO_P50_MAX=0.40              # V3：v2 p50 / v1 p50 ≤ 此值（且 stop 比與語意全過）→ GO
GO_STOPS_MAX=0.10            # V3：v2 介面 tracer stop 數 / v1 ≤ 此值
COND_P50_MAX=0.60            # V3：> 此值 → 淘汰原生 daemon；GO 與此之間 → 條件式（採 v1.5）
V15_VS_V2_MAX=1.5            # V3：v1.5 p50 ≤ 此倍 × v2 p50 → 選 v1.5（不引入新的原生解析器）
DAEMON_DEATH_MAX=1           # 每 DAEMON_REQS 次請求，daemon 被系統終止次數 > 此值 → 淘汰原生 daemon
DAEMON_REQS=100
CLOCK_STEP_MAX_MS=2
MAX_ACTIVE=32                # f8d3 並行上限（超過在啟動前回 rc 125，client 退回 in-place）
RESIDENT_TTL_S=0              # **2026-12-01 使用者裁決：不限時間**（0＝停用 TTL；f8d4 預設）。>0 時 nohup-survives-rc 降為記錄項
NOHUP_WAIT_S=30              # `nohup server &` 在 rc 後必須存活至少這麼久（semantic 的 G 項；裁決：常駐不限時間）
ORPHAN_GRACE_S=5             # 收尾中的 tracer 的寬限（秒）；之後仍存在才算孤兒（失去 tracer 的程序會空轉）
CLOUD_DRYRUN=0               # 裝置必須為 0

## B. 判讀（ca1b-judge.py，先寫死；優先序由上而下）
- **INVALID（整包）**：任一臂有效樣本 < CA1B_MIN_SAMPLES；timing cell 有非零 rc；**A/A 差超過 AA_TOL**；**應紅對照沒紅**（v2x＝客戶端故意把 rc 0 改成 1，語意清單必須在 G 類至少一項 FAIL）；G 類語意出現 INVALID（子行程沒啟動等）；stop 數或 daemon 死亡次數缺；`orphan-check` 發現失去 tracer 的程序；先決條件失敗（guest 無編譯器）。
- **ELIMINATED_NATIVE_DAEMON**：v2/v1 p50 比 > COND_P50_MAX；或 daemon 死亡次數 > DAEMON_DEATH_MAX；或 v2 的 `exactly-once`／`daemon-absent-fallback` 任一 FAIL（重複執行或錯誤退回）。
- **V15_PREFERRED**：v1.5 p50 ≤ V15_VS_V2_MAX × v2 p50 → 選 v1.5。
- **GO**：v2/v1 p50 ≤ GO_P50_MAX，且 stop 比 ≤ GO_STOPS_MAX，且 v2 的 G 類語意全 PASS（含 `nohup-survives-rc`）。
- **CONDITIONAL_V15**：p50 比在 GO_P50_MAX 與 COND_P50_MAX 之間 → 採 v1.5。
- **NOT_GO**：其餘（p50 過關但 stop 比或語意未過 → 先修）。
- **記錄項（不判 FAIL）**：`late-output-after-rc`（rc 後背景輸出：v1／v1.5／relay 丟棄、in-place／直通保留，這是設計差異）；v1／v1.5 的 `cleanup-*`（現役行為：`setsid` 離群子行程 client 被殺後存活）。
- **重跑**：只限基礎設施造成的 INVALID，新 attempt、新 job、新 FREEZE；原判決保留。ELIMINATED／NOT_GO 不得重跑。

## C. 檔案雜湊（ca1-freeze-fill.sh 計算後填入；`run-copy-l2s.sh` 不發布）
INPUT_SHA256=d44a8aaadf3e7465c45acf081e3f9248ac5e942311b52aa8b4168010eeaecf87  dp-ca1b-run.sh
INPUT_SHA256=1a4f9c24d3bf49099a83eee80887898c2ee14a46c2d62254f3361a6f73df68b5  f8x-guard.sh
INPUT_SHA256=b89aca0fddbbe59cfa72349fbf173d94790d5a77d6dda76e9a420b0800658afb  ca1-gen.py
INPUT_SHA256=720c1d66b25e1e638c6454464d8338890b003ae3db676b5626165b2443000bf5  ca1b-semantic.sh
INPUT_SHA256=b1af38315c24403517a4449aedd18444b0d21b5046a17c02ec518db26b0a9c8f  ca1b-abba-guest.sh
INPUT_SHA256=c313434ce2e6d0587b655c6269a6896fb9df76acf72bde858db5b2f2a91ad73e  ca1b-stops-guest.sh
INPUT_SHA256=d3277a7f47d010fc8878b64e0555be1944966deebbe14cc73ebf97adef5ef17a  ca1b-daemon-guest.sh
INPUT_SHA256=074e4774c0c1d1863f57c1cf8178b89bab0ad0d23eba9eb7be6eb5fc82fe3710  ca1b-judge.py
INPUT_SHA256=c76a81f174f5962ab6aba799566b6fd4568f6556bddddf4798f5c162bc8c4302  count-stops.py
INPUT_SHA256=1818e5593d723d2fbe5aabcdd9b8421e380d8f143ccec9acaa18a8895a4d1888  monots.c
INPUT_SHA256=33bb7c0803ce88e6a6a6a392206c65797295d4425069644c2406ec92a9686b6b  f8d4.c
INPUT_SHA256=7983f5d9062c100f11f82e09aa1b143831cb2a1bab089f4889f374814441ae23  f8c3.c
INPUT_SHA256=e0640953ebbb9b2bbccc5f0c5f47b2cebbf111be86e88b2811e6a4b9ff5b5b88  src/f8-offload
INPUT_SHA256=7158e011aa07db1c4b5031dd64b3e2529e6aace3c99445768bda830d96fa2e3d  src/f8-shard
INPUT_SHA256=03a249873b4e29a04546d78ab96fbb1a4b4f04330f104c168dcbc9d490a35955  src/shard-run.sh
INPUT_SHA256=8becae04d2d1e58b544727741f87b6af8fd7d72a230d56dd138ab63af9bd2c87  src/shard-daemon.sh
INPUT_SHA256=eafdc92be18a566443ff61a3fd1db1ee638825b4c501fb10565d74daa73ac82e  run-copy-l2s.sh
INPUT_SHA256=4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660  out8/bin/proot-fast8

## D. 已知限制
- 只量 `true` 的派送；git 等實際負載不在本包。
- v2 的 f8c3 在 guest 內以 gcc 靜態建置（沒有 gcc → INVALID 先決條件）；f8d3 以 Termux clang 建置（Bionic）。
- `exactly-once` 僅檢查正常路徑；「fork 後 daemon 被殺」的故障注入在雲端（S2b）做，裝置上不做。
- relay 在 rc 後丟棄背景輸出、對 `cmd &` 不阻塞讀端：與 v1 一致，與 in-place／直通不同（語意差異，已列為記錄項）。
- 沒有 Claude Code 真正逾時行為的紀錄（`group-term-timeout` 用 TERM 送 client 行程群組模擬）；裝置上 Claude Code 實際送出的訊號為 `null`。

## E. 本次執行條件（手機本機會話加註，看到資料前寫入）
- Attempt A1（DP-CA1B 第一次）。前一步 DP-CA1A A2 判 CHOREO_DOMINANT，依手冊允許進本包。v2 原生 daemon（f8d4／f8c3）的殘餘記憶體安全風險：使用者在選「手機實驗：全部依序跑」時接受（手冊 §0、ADR D1），只涵蓋實驗、不涵蓋部署；v2 只建置與執行於本 job 目錄。
- 電池溫度：`/sys/class/power_supply/battery/temp` 對 app UID 是 Permission denied。啟動器 `launch.sh`（不在凍結清單內，不改 runner／guard）每秒讀 type＝`battery` 的 thermal zone（m°C），除以 100 寫入 `<job>/bat_dC`，以 `F8X_BATTERY_TEMP` 交給 guard；42 °C 門檻不變。使用者 2026-12-01 選「換算檔監看」。小迴圈中途若結束，guard 會讀到舊值（已知風險）。
- CPU 溫度：本機有 `cpu-hw-trip-0`／`cpu-hw-trip-1` 兩個 zone，恆回報 95000（硬體跳脫門檻，mode=disabled），guard 的 `cpu*` 比對會把它們當溫度而在第一次檢查就中止（DP-CA1A A1，21:13:01）。啟動器把 `/sys/class/thermal` 中符合 guard 比對、但不是 `cpu-hw-trip-*` 的 zone 以符號連結放進 `<job>/thermal/`，以 `F8X_THERMAL_ROOT` 交給 guard；85 °C 門檻與其餘 CPU 感測區（cpu-0-*、cpu-1-*、cpullc-*、cpu_therm）不變。
- 熱態穩定：使用者 2026-12-01 21:0x 指示不等 `stage76_thermal_settle.py` 通過即開跑（外接散熱剛裝上、溫度仍在下降）。執行期仍由 guard 每 2 s 監看。
- `run-copy*.sh` 由 `dp01-gen-runner.py` 在本會話的 Bash 產生；Bash 經 `f8-offload` 跑在 shard tracer 內，所以複製的是 shard tracer 的參數。與桌面主 tracer 比對只差主 tracer 多一個 `--kill-on-exit`（41 對 42 個參數）。
