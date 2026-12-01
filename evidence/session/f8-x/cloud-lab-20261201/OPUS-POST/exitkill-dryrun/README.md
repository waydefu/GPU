# DP-EXITKILL 雲端乾跑（2026-12-01，`CLOUD-x86_64-VM`）

`device-packs/dp-exitkill-run.sh` 在雲端以上游 PRoot 標籤 `v5.1.107.92`（commit `7266fb3e…`）＋現役補丁 01–09c（11 個全部乾淨套用）＋補丁 15（`PTRACE_O_EXITKILL`）重建兩版並判讀。**只證明流程可用；判決只對雲端成立，裝置須另行授權執行。**

| 檔 | 內容 |
|---|---|
| `dryrun-runner.diff` | 乾跑對正式 runner 的唯一改動：rootfs 改 `/`、`cc`／`objcopy` 取代 `clang`／`llvm-objcopy`、拿掉 `PROOT_WITH_LIBANDROID_SHMEM`、建置加 `nice -n 19`、回歸改用雲端版 |
| `fast9_regress_cloud.diff` | 雲端版回歸只多一個 `F8X_CLOUD_SKIP_MEMFD` 開關：`shared-memory-region` 的 ENOSYS 只在 Android／Bionic 建置才編入（`enter.c` 的 `#if defined(__ANDROID__) \|\| defined(__BIONIC__)`），雲端基準版與 EXITKILL 版**都**卡在這一項；裝置上用原檔 |
| `exitkill-summary.txt`、`exitkill-trials.tsv`、`cells.tsv` | 兩版回歸皆 `FAST9_REGRESS_OK`；tracer 被 SIGKILL 後存活 tracee：基準 2／2／2／2／2（紅色對照會紅）、EXITKILL 0／0／0／0／0 → `D4 PASS`（雲端） |
| `dp-exitkill.log` | 每次 SIGKILL 的目標 pid 都記錄（construction），存活者以唯一標記辨識後以明確 pid 結束 |
| `first-check-exitkill-*` | 寫任務包前的第一次手動驗證（同樣結果） |

**撰寫中的錯誤（已修正，留痕）**：第一版 runner 用 `read -d ''` 讀 `/proc/<pid>/cmdline`，只讀到第一個 NUL 就停，永遠看不到標記，存活數會恆為 0，紅色對照會被誤判為失效；同一寫法也讓 Opus 一次手動殘留檢查無效（改用 `mapfile -d ''` 重查，無殘留）。另修正 `CPPFLAGS` 的引號跳脫（須與 `build8.sh` 相同）與函式呼叫前的環境變數賦值（改用 `env`）。
