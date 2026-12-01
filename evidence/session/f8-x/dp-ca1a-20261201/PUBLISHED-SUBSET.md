# 發布子集說明（DP-CA1A）

- A2 發布：runner／啟動器紀錄、`cells.tsv`、`thermal.log`、判讀輸出、`ca1a/` 下的逐次樣本（`*.ts`、`walls.csv`、`clock.tsv`、紅色對照、stop 數摘要）、`ca1/*.diff`（副本插樁差異），以及 job 自己的雜湊清單 `sha256sums.job.txt`。
- 未發布：
  - `ca1a/stops-raw.log`（9.6 MB 的 `--verbose=5` 原始追蹤，內含本機路徑），sha256 `c6e74e1b2338a87012d32ea72a2870f94ab274a3f22509c58253fb556d6050a2`。
  - `run-copy-l2s.sh`／`run-copy.sh`／`run-copy-v.sh`（含 tracer 環境，任務包規定不得發布），A2 的 `run-copy-l2s.sh` sha256 `dfe0d30f68c7364366389a7e93a0650827197eb351bdee995b86c2a2bf868640`（FREEZE §C 也有釘住）。
  - `out8/` 副本（與凍結基準逐檔雜湊一致）、`src/` 副本（與 `core-src/f8-proot-fast/shard/` 一致）、`monots` 執行檔。
- A1 只發布 FREEZE、執行紀錄與中止紀錄。
