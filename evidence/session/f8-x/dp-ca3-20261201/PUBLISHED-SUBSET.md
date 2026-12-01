# 發布子集說明（DP-CA3）

- 發布：FREEZE、`ca3.tsv`、`ca3-summary.txt`、`cells.tsv`、各次 `ca3-p*-*.out`／`native-p*-*.out`、執行紀錄、`thermal.log`、job 自己的雜湊清單 `sha256sums.job.txt`。
- 未發布：
  - `run-copy*.sh`（含 tracer 環境），`run-copy-l2s.sh` 的 sha256 `9ef7bc32d76c1e10c8655ae9568719dc13edebba40ae803ae6007b13d1ba300d`（FREEZE §C 也有釘住）。
  - 拋棄式 repo（`ca3/`、`native/`）、job 私有 `l2s/`、`out8/` 副本。
