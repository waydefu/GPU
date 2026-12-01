# DP-EXITKILL FREEZE（範本 v4；ADR-F8X-001 V6、D4）
# 在看到任何資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 runner 內的規則依本檔計算。

日期：
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：Stable `:1` PID＝（記錄，結束時再核對不變）

## A. 參數與門檻
EK_TRIALS=5               # 每個建置的 tracer SIGKILL 次數（裁決 §5.1 第 7 項：n ≥ 5）
EK_SURVIVORS_MAX=0        # EXITKILL 版每次存活 tracee 數上限
BASE_SURVIVORS_MIN=1      # 紅色對照：基準版每次至少 1 個存活（雲端：sh 父行程＋2 個 sleep＝3 個；舊版只數 sleep 為 2 個）
CELL_TIMEOUT_S=900        # 單格逾時（含建置）；逾時先送 SIGQUIT

## B. 判讀（先寫死）
- **INVALID（程序衛生）**：試驗結束後仍有本 job 建置產生、失去 tracer（`TracerPid=0`）卻帶 seccomp（`Seccomp=2`）的孤兒——它們會空轉吃 CPU（BS-23）。先以 pid 清掉，再開新 attempt。
- **INVALID**：基準版本身沒通過 `fast9_regress`（工具或環境壞了，不是補丁 15 的問題）；或試驗次數不足；或基準版任一次沒有存活者（紅色對照沒紅）。
- **D4 ELIMINATED**：EXITKILL 版沒通過 `fast9_regress`；或任一次有存活者。
- **D4 PASS**：兩版都通過 `fast9_regress`，EXITKILL 版每次 0 存活，基準版每次都有存活。
- PASS 只代表「實驗副本可行」；套用到現役 `out8/` 是另案授權（ADR D4）。
- **重跑**：只限基礎設施 INVALID（逾時、溫度或記憶體中止、雜湊不符），新 attempt、新 job、新 FREEZE；原判決保留。

## C. 檔案雜湊（guard_init 逐一驗證）
INPUT_SHA256=<填入>  dp-exitkill-run.sh
INPUT_SHA256=<填入>  f8x-guard.sh
INPUT_SHA256=<填入>  fast9_regress.c
INPUT_SHA256=<填入>  proot-5.1.107.92.zip
INPUT_SHA256=<填入>  patches/01-proot-fast-bwrap-compat.patch
INPUT_SHA256=<填入>  patches/02-proot-fast2-kompat-lean.patch
INPUT_SHA256=<填入>  patches/03-proot-fast5-stat-at-enter.patch
INPUT_SHA256=<填入>  patches/04-proot-fast6-statx-at-enter.patch
INPUT_SHA256=<填入>  patches/05-proot-fast7-peercred.patch
INPUT_SHA256=<填入>  patches/06-proot-fast8-autoshard.patch
INPUT_SHA256=<填入>  patches/07-proot-fast9-ioctl-bpf.patch
INPUT_SHA256=<填入>  patches/08-proot-fast9-geteventmsg.patch
INPUT_SHA256=<填入>  patches/09-proot-fast9-no-close-stop.patch
INPUT_SHA256=<填入>  patches/09b-terra-claude-host-fix.patch
INPUT_SHA256=<填入>  patches/09c-netlink-socket-identity.patch
INPUT_SHA256=bdaff1c922183ff7a04397d6c9c5fd609021cc2b72e7cd283c93cfd9deba3483  patches/15-f8x-exitkill.patch

## D. 已知限制
- 實驗副本在 job 內由**現役部署所用的同一份 zip**（`deploy-proot-candidate.sh` 的 `BASE_ZIP`）重建，不是現役 `out8/` 的位元組副本；比較只在同一次建置的兩版之間。v1／v2 由 git 標籤 `v5.1.107.92` 重建；手機已確認 zip 的 `src/tracee/event.c` 與標籤逐位元相同（都含上游 `6c8b9ad`），其餘檔案未比對。
- v3 的補丁 16 與 `S16` 已撤回：zip 本來就有 `6c8b9ad`，`patch --batch` 會把 16 **反向**套用（`rounds/OPUS-POST-VERDICT.md` P10）。v4 每個補丁都加 `--forward`，已套用過的補丁會直接失敗。
- `source-sigpipe-reset.tsv` 只記錄來源是否已含 SIGPIPE 重設，不參與判決。
- 只測 tracer 被 SIGKILL；lmkd 殺整個 Termux 的情境不在本包（那時 tracee 也會被殺）。
- 回歸只用既有的 `fast9_regress`；`claude-desktop` 非 SIGTRAP 冒煙測試不在本包。
