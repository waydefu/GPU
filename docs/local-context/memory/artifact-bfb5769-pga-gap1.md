---
name: artifact-bfb5769-pga-gap1
description: 現行已安裝實驗產物 bfb5769＝PGA-GAP-1 修補（p2a2 診斷 stamp 預設關，TERMUX_X11_P2A_DIAG=1 才開）
metadata:
  type: project
---

2026-09-23 安裝。`bfb576940ded333f49d29a8910a785f8d680261c` · CI 35811368916 ·
APK `ff7b9309…8472` · 1.03.01-bfb5769-23.09.26 · Build ID 890db760… · signer 不變。
smoke R8-D / R8-P2 = R8_PASS；R0–R10 由 touched-semantics audit CARRY_FORWARD（產品 diff 只有
`patches/dix-config.h.in`）。**不可與 b984ded / dc94485 證據合併判讀。**

**Why:** dc94485 的 `p2a2_emit` 每行都 open+fsync 一個 snap 檔（PRoot 下 ≥332 µs，天花板 ~3000/s），
XFCE 下 X 被自己的診斷輸出餓死（xfce-c1-03）。

**How to apply:** 工具不得再依賴 `Probe ENTER` / `Gcomp FDCLONE` 等 stamp（預設不印了）；
composite 數用 5 s 行的 `xrender_ops`。需要 stamp 時明確設 `TERMUX_X11_P2A_DIAG=1` 並當成診斷組態。
PGA-GAP-1 的第 8 步（requal）還差一組有效的 XFCE-FREEZE-V3 系列。相關：[[x3-must-run-untraced]]
