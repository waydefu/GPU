# DP-CA3 FREEZE（範本；ADR-F8X-001 V5、D2）
# 在看到任何 DP-CA3 資料之前填好；sha256 記在 job 目錄之外（例如 git commit 或治理紀錄），再以 F8X_FREEZE_SHA256 執行。
# 判決只由 ca3-summary.py 依本檔計算；看到資料後不得修改本檔。

日期：2026-12-01
執行者：Claude Opus 5.5（手機本機 Claude Code 會話）
授權範圍（使用者原話或授權紀錄連結）：使用者在手機本機會話：「依 docs/f8-x-runtime-research-20261201/13-DEVICE-RUNBOOK.md 執行」；手冊 §0（PR #75 `449317b`）記錄 2026-12-01「手機實驗：全部依序跑」。監看方式（電池溫度換算檔、排除 cpu-hw-trip zone）與不等熱態穩定，見 §D 末。
裝置狀態：電源模式＝平衡（cpufreq 上限 policy0 2745600／policy6 2880000 kHz，與 Stage 6.2 B1 相同；ADB 不可用，未讀設定值）；外接散熱開啟；Stable `:1` PID＝25654（starttime 248742975，X1 inode 3129097）；現役 sha256：f8-offload e0640953…5b88、f8-shard 7158e011…2e3d、shard-daemon.sh 8becae04…2c87、shard-run.sh 03a24987…0955、out8/bin/proot-fast8 4a6bc677…7660（結束時核對不變）
實際 `PROOT_L2S_DIR`（現役，僅記錄形狀，不發布完整路徑）：`<rootfs>/.l2s`（rootfs 內單一目錄，同一 f2fs 卷）

## A. 參數與門檻（runner 以 freeze_num 讀取；缺一即停）
CA3_PAIRS=8                 # PRoot 臂 link／rename 交錯對數（ABBA）；裁決要求 ≥8
CA3_NFILES=500              # 每個拋棄式 repo 的檔案數（與雲端 R01／R05 相同）
CA3_NATIVE_PAIRS=6          # 原生對照對數
CELL_TIMEOUT_S=300          # 單格逾時；逾時先送 SIGQUIT（PRoot 會清自己的 tracee）
CA3_SPEEDUP_MIN=1.2         # 裁決 §5.1 第 5 項：git add＋commit 的 median(link/rename) ≥ 1.2 才通過
CA3_INCONCLUSIVE_MIN=1.10   # 1.10 ≤ median < 1.2：不採納、不淘汰（Haiku H2S4-5 的灰區原則，套用到 D2）
CA3_NATIVE_TOL=0.10         # 不應變：原生 median(link/rename) 在 1±0.10 內；超出只記診斷

## B. 判讀（ca3-summary.py 的規則，先寫死）
- **INVALID**：任一 link 次的 `l2s_delta ≤ 0`（陽性對照：link2symlink 沒有被走到，例如 `PROOT_L2S_DIR` 覆寫無效）；或完整對數不足 `CA3_PAIRS`。
- **D2 ELIMINATED**：任一 rename 次產生 `.l2s`（`l2s_delta > 0`）或 `git fsck --strict` 非 0；或 median < `CA3_INCONCLUSIVE_MIN`。
- **D2 PASS**：median ≥ `CA3_SPEEDUP_MIN`，且 rename 全部 `l2s_delta = 0`，且 rename 全部 fsck 乾淨。
- **D2 INCONCLUSIVE**：其餘（median 在灰區）。
- link 臂的 fsck 失敗只記為發現（反映現役形狀），不影響 D2 判決。
- 判決量是 guest 內 `git add . && git commit` 的毫秒（`git_ms`）；含 PRoot 啟動與建檔的 `wall_ms` 只作診斷。
- **重跑**：只限基礎設施造成的 INVALID（逾時、溫度或記憶體中止、雜湊不符），且是新 attempt、新 job 目錄、新 FREEZE；原 attempt 與其判決保留。判決為 ELIMINATED 或 INCONCLUSIVE 時不得重跑。

## C. 檔案雜湊（guard_init 逐一驗證；run-copy-l2s.sh 先產生再填，**不發布**其內容）
INPUT_SHA256=d0a0a8cd447c9e8bce01011ae10fa5327b119b8328939a4db8349b4ba7f614b9  dp-ca3-run.sh
INPUT_SHA256=1a4f9c24d3bf49099a83eee80887898c2ee14a46c2d62254f3361a6f73df68b5  f8x-guard.sh
INPUT_SHA256=68c9e873f5bd80b684ccd75ab0ece67f95c725b4837ca05c5572dd5a6cc3323b  ca3-guest.sh
INPUT_SHA256=91238e81790deb041278d297d23b641f5ccff5c6ce5a3c44e6b231ee2623b4f9  ca3-summary.py
INPUT_SHA256=9ef7bc32d76c1e10c8655ae9568719dc13edebba40ae803ae6007b13d1ba300d  run-copy-l2s.sh
INPUT_SHA256=4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660  out8/bin/proot-fast8

## D. 已知限制（不是門檻）
- L2S 目錄是 job 私有、與現役同一個 f2fs 卷，但不是現役目錄本身：測的是「link2symlink 在獨立目錄的形狀」，不是現役目錄已有大量條目時的查找成本。
- 只量 add＋commit；checkout、gc、repack 未涵蓋。
- 沒有斷電／crash 測試。

## E. 本次執行條件（手機本機會話加註，看到資料前寫入）
- Attempt A1（DP-CA3 第一次）。依手冊第 5b 步，在 DP-00 之後獨立執行；拋棄式 repo 與 L2S 目錄都在 job 內。
- 電池溫度：`/sys/class/power_supply/battery/temp` 對 app UID 是 Permission denied。啟動器 `launch.sh`（不在凍結清單內，不改 runner／guard）每秒讀 type＝`battery` 的 thermal zone（m°C），除以 100 寫入 `<job>/bat_dC`，以 `F8X_BATTERY_TEMP` 交給 guard；42 °C 門檻不變。使用者 2026-12-01 選「換算檔監看」。小迴圈中途若結束，guard 會讀到舊值（已知風險）。
- CPU 溫度：本機有 `cpu-hw-trip-0`／`cpu-hw-trip-1` 兩個 zone，恆回報 95000（硬體跳脫門檻，mode=disabled），guard 的 `cpu*` 比對會把它們當溫度而在第一次檢查就中止（DP-CA1A A1，21:13:01）。啟動器把 `/sys/class/thermal` 中符合 guard 比對、但不是 `cpu-hw-trip-*` 的 zone 以符號連結放進 `<job>/thermal/`，以 `F8X_THERMAL_ROOT` 交給 guard；85 °C 門檻與其餘 CPU 感測區（cpu-0-*、cpu-1-*、cpullc-*、cpu_therm）不變。
- 熱態穩定：使用者 2026-12-01 21:0x 指示不等 `stage76_thermal_settle.py` 通過即開跑（外接散熱剛裝上、溫度仍在下降）。執行期仍由 guard 每 2 s 監看。
- `run-copy*.sh` 由 `dp01-gen-runner.py` 在本會話的 Bash 產生；Bash 經 `f8-offload` 跑在 shard tracer 內，所以複製的是 shard tracer 的參數。與桌面主 tracer 比對只差主 tracer 多一個 `--kill-on-exit`（41 對 42 個參數）。
