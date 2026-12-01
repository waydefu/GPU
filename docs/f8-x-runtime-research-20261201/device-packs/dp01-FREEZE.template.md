# DP-01 FREEZE（範本：在看到任何 DP-01 資料之前填好、計算 sha256、**把雜湊記錄在 job 目錄之外**（git 提交或治理紀錄），再以 `F8X_FREEZE_SHA256=<雜湊>` 執行）

日期：
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：電源模式＝平衡；螢幕亮、未鎖；Stable `:1` PID＝（記錄，結束時再核對不變）

## 門檻（dp01-run.sh 會檢查下列 4 個 key 是否存在）
SAME_VS_UNPINNED_STOP_RATIO_MAX=0.6
SAME_VS_UNPINNED_WALL_RATIO_MAX=0.8
CROSS_CLUSTER_RED_MIN=1.0
NATIVE_CONTROL_TOLERANCE=0.10

## 判讀（先寫死）
- H-PLACE 支持：mechbench `ptrace-secc` 同核 p50 ÷ 未綁 p50 ≤ SAME_VS_UNPINNED_STOP_RATIO_MAX，且 ≥ 3/4 輪成立；並且 `git status` 牆鐘 S2 ÷ U ≤ SAME_VS_UNPINNED_WALL_RATIO_MAX。
- H-PLACE 推翻：上述比值 > 0.85。0.6–0.85 為「弱，不足以作架構動作」。
- H-O8（虛擬化 IPI）：`pipepp` 跨核 p50 ≥ 10 µs 支持；≤ 4 µs 推翻；之間為不確定。
- 應紅：X26（tracer 在 2、tracee 在 6）÷ U ≥ CROSS_CLUSTER_RED_MIN；不成立則懷疑綁核未生效，相關格 INVALID。
- 不應變：原生 git status 三種配置之間差異 ≤ NATIVE_CONTROL_TOLERANCE；超過則記為「綁核本身改變原生成本」，判讀時扣除。
- 陽性對照：`wl-pos-burn`（tracer 與 tracee 在 cpu2，另有本包自己的 nice-19 燒核程序）相對 S2 的 git status 牆鐘必須 ≥ 1.2×；否則整包 INVALID（harness 看不到退化）。
- 原生對照以 18 輪 × 3 配置的中位數與 bootstrap 95% 信賴區間判讀；區間跨越 ±NATIVE_CONTROL_TOLERANCE 時記「不確定」，不記「不變」。
- 任一格 `cells.tsv` 為 INVALID：不重判、不補跑；整包最多一次授權重跑，且第一次紀錄保留。
