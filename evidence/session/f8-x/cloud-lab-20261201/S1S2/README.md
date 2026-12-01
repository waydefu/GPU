# S1／S2 補件（Fable 裁決 §2.7、§3 1d、§7）：v1.5 shell 瘦身版與 v2 relay 模式

> `CLOUD-x86_64-VM`，上游 PRoot `c0b2d09`（非 fast9+09c、非 ARM64），`am` 後備路徑關閉。R01 產出，2026-12-01。新增檔案。

## 結論

| 項目 | 結果 | 可信度 |
|---|---|---|
| 介面 tracer 每條指令的 sysenter stop（中位數，各 8 次） | v1 **663**、v1.5 **444**、v2 直通 **19**、v2 relay **19**、in-place `bash -c true` 32 | 確定性計數，與負載無關 |
| 派送 p50（run2＋run3，各臂 n=80，交錯，持鎖） | v1 202.9、v1.5 154.7、v2 直通 35.9、v2 relay 39.8、in-place 4.4 ms；v1.5／v2 直通 **4.30×** | **NOISY**：量測期間其他代理的 CPU 負載使 loadavg1 約 7–8（4 vCPU）；只作排序。Opus 以逐次樣本重算，數字相同 |
| 裁決 §2.7「v1.5 在 v2 的 1.5 倍以內」 | **不成立**（p50 4.3×、stop 23×） | — |
| relay 驗收（裁決 §7 S2） | `cmd &` 不阻塞（40 ms；直通 2036 ms）；背景不收 SIGPIPE；30 萬行與 200 萬行雜湊一致；`setsid` 子行程在 SIGQUIT 清理後 0/10 存活；紅色對照（不送 SIGQUIT）6/6 存活；偽造 T → `rc 125`；ASan 實跑 0 報告；relay 比直通多約 3.8 ms、stop 同為 19 | 全部通過 |
| **附帶發現** | 現行 v1 與 v1.5 在 client 被 SIGKILL 後，`setsid` 子行程 **5/5 存活**（只靠行程群組 TERM 清理） | 雲端複本；裝置未驗 |

## 檔案

- `R01/s1s2-report.md`：R01 報告原文（含工具錯誤留痕：第一版 `setsid` 測試殺錯行程、把 zombie 算成存活，已作廢並以 `setsid-test.sh` 重做）。
- `R01/f8d2.c`（relay／直通 daemon）、`R01/f8c.c`（client）；解析與身分閘與 `S3/R01-blackbox-fuzz/f8d-fixed.c` 相同。
- `R01/bin15/`：v1.5 的四個 shell 檔；`R01/bin1-vs-bin15.diff`：對 v1 複本的差異（v1 複本只改路徑）。
- `R01/abba.sh`、`stops.sh`、`count-stops.py`、`semantic.sh`、`setsid-test.sh`、`thr.sh`、`summarize.py`、`run-semantic.sh`、`gp.sh`：腳本。
- `R01/results/`：逐次樣本 `abba-run1.csv`（n=30）、`abba-run2-loaded.csv`、`abba-run3-loaded.csv`（各 n=40，含每次的 loadavg1）、各 run 彙總、`stops-per-command.json`、`stops-summary.txt`、語意測試輸出、`setsid-*.txt`、`throughput-2M-lines.csv`、`gate-test.txt`。
- `stops-raw.log`（4.7 MB）未收錄，只收雜湊（`results/stops-raw.NOT-PUBLISHED.txt`）。

Haiku H3 複核 S2（裁決 §7）完成後另收於本目錄。
