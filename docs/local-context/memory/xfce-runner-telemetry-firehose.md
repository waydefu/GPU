---
name: xfce-runner-telemetry-firehose
description: XFCE runner（run-xfce-v4-v6.sh 等 R 系列衍生）X3 帶 GATEA_TELEMETRY=1＋R8_ARM，每秒 5.4 萬行 log；Part B 的 X3 CPU 因此被灌水，不能代表產品
metadata:
  type: project
---

2026-09-25 查 XFCE-V6-BASELINE-01 Part B（runtime-f592241-v6）：`run-xfce-v4-v6.sh:359-360` 寫死
`TERMUX_X11_GATEA_PROTO=1 TERMUX_X11_GATEA_TELEMETRY=1 TERMUX_X11_R8_ARM=1 TERMUX_X11_R8_CASE=R8-C1`。
c-01（C 組，GPU 關）X3 在 190 s 寫 1022 萬行 `gatea-telemetry`＝**53,690 行/s**，98% 是 event 30（CALLBACK_EXECUTED）xop 5（PREPARE_ACCESS）：
EXA 每次 CPU 存取 pixmap 都 trace；`lorieGateATrace`（lorie.h:1738）在 telemetry 開時每次都 `__android_log_print`（7 欄格式化＋送 logd），關時第一行就 return。
→ Part B 的 X3 核數 0.5–0.65（兩組都有）含大量 log 成本；判決照凍結維持，但**不能當產品 X3 CPU 引用**。
Part B 判定器不依賴 telemetry（共享次數、GPU min pixels 是一般 log）；runner 的 K 快照（r10_sample --summary/--ring）依賴，關 telemetry 要做 runner 新版並上機驗。
simpleperf 需要 `setprop security.perf_harden 0`（系統安全設定，只能使用者自己下，重開機恢復）。

**Why:** 主線 B（EXA 值不值得）的 CPU 比較若帶著 telemetry 洪水，量到的是 log 成本不是繪圖成本。
2026-09-26 **XFCE-NOTEL-01 結果（PR #33）**：`TELEMETRY_COSTS_X_CPU`——X3 核 C 0.293／0.300／0.300 vs CT 0.453／0.456／0.520（telemetry 約 +0.18 核、+60%）；
關 telemetry 後 GT 對 C：N1 `GT_NO_TAIL_STALLS`、N2 p50／p99 `NO_SEPARATION`、N3 `NO_SEPARATION`（GT 0.29–0.30 核＝C）。
**偏差 1**：R8 arm 必須同時開 telemetry（`lorie_r8_obs.c:130`，否則 X 啟動即 `x-r8-env` 停機）→ 三組都不 arm R8，乾淨關閉失敗、由 runner cleanup SIGTERM X3。
凍結 §7 事先寫的讀法：XFCE EXA 暫停、移到主線 #3（DRI3＋AHB）——**待使用者決定**。CT 三格 raw-logcat 各 1.31 GB 未壓縮（壓縮要同意）。
**How to apply:** 往後 X CPU 量測預設關 telemetry（且不 arm R8）；見 [[xfce-v6-baseline-results]]、[[tracer-shard-v7]]。
