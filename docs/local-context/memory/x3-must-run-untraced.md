---
name: x3-must-run-untraced
description: 從 PRoot 內啟動的實驗 X 會被 proot ptrace 追蹤；效能量測必須用 start-x3-untraced.sh（TermuxService）啟動
metadata:
  type: project
---

PRoot 只有一個 tracer，從裡面啟動的一切（含 start-x3-noreset.py 起的 X3）都 `TracerPid != 0`，
產品 log 會印 `Tracer detected`。XFCE 負載下被追蹤的 X 往返 p50 15–18 ms（idle 0.25 ms），
全 CPU 對照組也一樣——凍結的 XFCE choreography 因此在任何產品版本都跑不動（RCA-XFCE-2）。
Stable :1 **不被追蹤**（shell 先 fork X 再 exec proot）。從 PRoot 內部任何方式（setsid、double fork、
/proc/<pid>/root）都逃不出 ptrace。

可行做法：`evidence/session/gate-a-a1/p2-runtime-phase1/runner/start-x3-untraced.sh`——用 Termux 的
app_process 版 `$PREFIX/bin/am`（**不是** termux-am socket 版，那個 socket 在 PRoot 看不到）啟動 app 內部
`com.termux/.app.TermuxService` 的 `com.termux.service_execute`，X3 成為 com.termux 的子程序，TracerPid 0。
用 `bash -c`（不可 `-lc`：login shell 會讀使用者 profile，可能自動起桌面）。

**Why:** 被追蹤的 X 量到的是 harness，不是產品；tracer 偵測在產品內只影響子程序的 LD_PRELOAD
（cmdentrypoint.cpp:458-460），所以 R7–R10 的正確性證據不受影響。

**How to apply:** XFCE / oracle / B.3 / Gate W 的 runner 一律用 untraced launcher，並在 XFCE 前檢查
`/proc/<x3>/status` 的 TracerPid 為 0。相關：[[artifact-bfb5769-pga-gap1]]

2026-09-25：通用版 `tests/xfce_v6/untraced_run.sh`（fork 96c0b26）可把任何 Termux 端程式經 TermuxService 不被追蹤地啟動（不需 adb）；實測 bionic `x_rtt2` 經它 → `TRACER 0`，同一執行檔在 PRoot 內直接跑 → `TRACER 15010`。
