# 發布子集說明（DP-CA1B）

- 發布：A1 的 FREEZE、執行紀錄、`cells.tsv`、`thermal.log`、判讀輸出、`ca1b/` 下的逐次樣本與語意結果（`abba.csv`、`semantic.tsv`、`sem-*.out`、建置紀錄、daemon 存活、stop 數摘要）、`ca1/*.diff`、job 自己的雜湊清單 `sha256sums.job.txt`。
- 未發布：
  - `ca1b/stops-raw.log`（7.7 MB 的 `--verbose=5` 原始追蹤，含本機路徑），sha256 `1c83ab0ab6e642d3286cac6cc68efe54565d60b1306bb8564c944fc45d8de425`。
  - `ca1b/tmp-*`（語意測試的暫存目錄）。
  - `run-copy*.sh`（含 tracer 環境），`run-copy-l2s.sh` 的 sha256 `eafdc92be18a566443ff61a3fd1db1ee638825b4c501fb10565d74daa73ac82e`（FREEZE §C 也有釘住）。
  - `out8/`、`src/` 副本，以及在 job 內建置的 `f8d4`、`f8c3`、`monots` 執行檔。
