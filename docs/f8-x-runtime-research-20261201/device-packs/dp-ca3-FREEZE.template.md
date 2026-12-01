# DP-CA3 FREEZE（範本；ADR-F8X-001 V5、D2）
# 在看到任何 DP-CA3 資料之前填好；sha256 記在 job 目錄之外（例如 git commit 或治理紀錄），再以 F8X_FREEZE_SHA256 執行。
# 判決只由 ca3-summary.py 依本檔計算；看到資料後不得修改本檔。

日期：
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：電源模式＝平衡；Stable `:1` PID＝（記錄，結束時再核對不變）
實際 `PROOT_L2S_DIR`（現役，僅記錄形狀，不發布完整路徑）：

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
INPUT_SHA256=<填入>  dp-ca3-run.sh
INPUT_SHA256=<填入>  f8x-guard.sh
INPUT_SHA256=<填入>  ca3-guest.sh
INPUT_SHA256=<填入>  ca3-summary.py
INPUT_SHA256=<填入>  run-copy-l2s.sh
INPUT_SHA256=4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660  out8/bin/proot-fast8

## D. 已知限制（不是門檻）
- L2S 目錄是 job 私有、與現役同一個 f2fs 卷，但不是現役目錄本身：測的是「link2symlink 在獨立目錄的形狀」，不是現役目錄已有大量條目時的查找成本。
- 只量 add＋commit；checkout、gc、repack 未涵蓋。
- 沒有斷電／crash 測試。
