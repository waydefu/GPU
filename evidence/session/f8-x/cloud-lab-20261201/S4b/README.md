# S4b：DP-01 任務包依 Haiku H2 複核重寫（2026-12-01，`CLOUD-x86_64-VM`）

| 檔 | 內容 |
|---|---|
| `HAIKU-H2-report-s4.md` | Haiku H2 對 S4 的複核全文（H2S4-1～18）；寫檔被拒，原文以訊息交付，由 Opus 存檔 |
| `R03/s4b-report.md` | R03 逐條回應（18 條全部採納，H2S4-15、17 附保留） |
| `R03/dp01-run.s4b.sh`、`dp01-freq.s4b.sh`、`dp01-FREEZE.s4b.template.md`、`dp01-judge.py` | 交付原檔；`device-packs/` 內的同名正式檔只把檔名中的 `.s4b` 去掉，內容相同 |
| `R03/diff-*-s4-vs-s4b.diff` | 對 S4 的差異 |
| `R03/test-runtime.sh`、`test-runtime-out.txt` | 離線假 sysfs 測試 9 項全過（含應紅：讀不到寫 `null`、竄改輔助檔被擋、EXIT trap 清理、取樣路徑無 fork） |
| `R03/test-judge.py`、`test-judge-out.txt` | 判讀器合成資料測試 18 項全過（含應紅：燒核未升頻 → 無資訊；陽性對照看不到 → INVALID；σ 過大 → 降為 INCONCLUSIVE） |
| `R03/run-spin-cloud.sh`、`spin-arm-cloud-locked.txt` | 自旋臂重跑，鎖在腳本內（回應 H2S4-16）；r_spin 0.49–0.58 |
| `R03/selftest-s4b.txt` | mechbench selftest PASS（與 S4 位元組相同） |

Opus 合併後以正式檔名重跑兩組離線測試，結果相同（0 失敗）。第一次重跑因 Opus 漏複製 `f8x-guard.orig.sh` 而卡住，已停止並確認無殘留程序（見 `12-REJECTED-AND-FAILURES.md`）。
