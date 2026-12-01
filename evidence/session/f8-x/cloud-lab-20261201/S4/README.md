# S4 補件（Fable 裁決 §2.5、§2.6、§7）：跨核自旋臂、逐格頻率記錄、DP-01 門檻統一

> 全部 `CLOUD-x86_64-VM`（x86 KVM、4 vCPU），不是手機實測。R03 產出，2026-12-01；新增檔案，不改本證據目錄既有檔。任務包本身（`docs/f8-x-runtime-research-20261201/device-packs/`）是否改用這些版本，待 Haiku H2 複核後另行處理並記錄。

| 檔 | 內容 |
|---|---|
| `s4-report.md` | R03 的補件報告原文 |
| `f8x-mechbench.c`、`s4-mechbench.diff` | 新增 `ptrace-secc-spin`、`ptrace-secc2-spin`、`ptrace-sys-spin`：tracer 以 `waitpid(__WALL\|WNOHANG)` 自旋。同核或未綁時刻意回 `UNAVAILABLE` |
| `selftest-S4.txt` | 全部模式自測 PASS；自旋三臂攔截計數 7001／14002／14005，與非自旋臂相同 |
| `redcontrol-S4.txt` | 應紅：自旋臂在 `-c 1,1` 與 `-c -1,-1` 下皆 `UNAVAILABLE` |
| `run.sh`、`spin-arm-cloud.txt` | 跨核 (0,1)(1,0)(0,1)×3 輪＝9 組、每組 20,000 次，持量測鎖 |
| `dp01-freq.sh`、`dp01-run.s4.sh`、`dp01-run.s4.diff` | 逐格記錄 tracer／tracee 所在核的 `scaling_cur_freq`（讀不到寫 `null`）；新增 `X23` 與 `wl-x23-burn` 格 |
| `freq-offline-test-summary.tsv` | 以假 sysfs 離線驗證頻率記錄（不可讀的 cpu4 → `null`，不是 0）。**未在 Termux 實跑** |
| `dp01-FREEZE.s4.template.md` | 門檻統一版：唯一判決量 `wall(U)/wall(S2) ≥ 1.25`；陽性對照 1.2× 升為 key；stop 比值、自旋、頻率降為診斷 |

## 雲端結果與口徑

自旋比 `r_spin = p50(spin) ÷ p50(非自旋)`：

| 模式 | R03 的口徑（9 組 p50 的中位數相除） | Opus 重算（9 組逐組比值的中位數，範圍） |
|---|---|---|
| `ptrace-secc` | 51.0 → 27.4 µs，0.54 | 0.556（0.40–0.57） |
| `ptrace-secc2` | 100.7 → 54.1 µs，0.54 | 0.532（0.51–0.65） |

兩種口徑都落在「只省兩次喚醒中的一次」的預期（約 0.5–0.6），與 Fable §2.5 的機制推論一致。本批非自旋臂的絕對值（約 51 µs）高於第一輪（約 30 µs），同一 VM 不同時段漂移，**只引比值**。這只證明自旋臂在雲端的機制與計數正確；手機上「有效或無效」由 DP-01 回答。

## 已知限制

- `wl-x23-burn` 的燒核程序同時維持高頻與阻止閒置，可能無法單獨區分 H-FREQ 與 H-IDLE（Opus 審閱時提出，交 Haiku H2 複核）。
- R03 新增的診斷閾值（0.70／0.95／1.15／0.85／0.95）是看資料前的建議值，沒有手機先驗。
