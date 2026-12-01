# 發布子集說明（DP-01 先導 P1）

- 發布：FREEZE、執行紀錄、`cells.tsv`、各格 `wl-r*-*.json`／`.log`、`native-control.txt`、`idle.tsv`、`topo.tsv`、`thermal.log`、`pilot.json`、job 自己的雜湊清單 `sha256sums.job.txt`、判讀器雜湊。
- `freq.tsv` 有 3.4 MB，依專案慣例以 `freq.tsv.zst` 發布。解壓後的 sha256 是 `087e2cdd…426b`，跟 `sha256sums.job.txt` 的 `./freq.tsv` 一致。
- 未發布：
  - `run-copy.sh`（含 tracer 環境），sha256 `f165b513f4485f1dd58d70a33744d42c3821fdb51e99f0398fe8ded50bc853ad`（FREEZE §0 也有釘住）。
  - `native-repo/`（常駐 clone 的 119 MB 副本）、`out8/` 副本。
