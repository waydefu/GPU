# DP-EXITKILL 修正版雲端乾跑（2026-12-01，`CLOUD-x86_64-VM`）

修正內容（見 `rounds/OPUS-POST-VERDICT.md` P5）：存活計數涵蓋整個試驗程序樹（`sh` 父行程＋2 個 `sleep`），清理同樣涵蓋整棵樹；試驗後檢查本 job 建置產生的 seccomp 孤兒，有則整包 INVALID。乾跑改動同第一次（`dryrun-runner.diff`）。

結果：兩版 `fast9_regress` 皆 OK（雲端略過僅 Android 才有的 memfd 項）；tracer 被 SIGKILL 後存活數：基準 3／3／3／3／3（紅色對照會紅；舊版只數 `sleep` 為 2）、EXITKILL 0／0／0／0／0；孤兒檢查 ok → `D4 PASS`（雲端）。只證明流程可用，裝置須另行授權。
