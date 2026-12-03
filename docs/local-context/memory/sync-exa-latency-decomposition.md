---
name: sync-exa-latency-decomposition
description: 同步 EXA 1–3 ms 的組成已拆出（2026-09-23，atrace）：主因是 renderer 忙於畫面迴圈沒來拿工作，不是 GPU；最好情況仍 1.2 ms > CPU
metadata:
  type: project
---

報告：evidence/session/gate-a-a1/planning-v2/pga/PGA-GAP-2-DECOMPOSITION-01.md（g-02/g-03、c-01/c-02，產品 83d45a9）。
- 典型 G solid 64（2.8 ms）：X 發佈 0.15 → **等 renderer 1.56**（renderer 在收尾前一幀，X 的 cond signal 叫不醒）→ 送出 0.33 → GPU 0.27 → 發佈 0.11 → X 回覆 0.14。
- renderer 閒著時 1.2–1.7 ms、忙時 2.7–3.3 ms；C 模式 0.13–0.6 ms。**只修交接也贏不了 CPU，X 必須不等（非同步完成）。**
- GPU 閒置後喚醒：間隔 120 ms 的操作 GPU 等 7.65 / 10.92 ms（已重現）。
- 執行緒：X dix = X3 內被 client 叫醒最多者（X3 leader 是 Android Looper）；renderer = Activity 程序的 `Thread-7`（跨程序）。
- 工具：fork tests/pga/p_opstream.c + opstream_decompose.py（--x3-pid/--act-pid 自動判定 tid）；runner p2-pga-rca/run-opstream-trace.sh。

**Why:** 決定下一步架構（非同步 EXA）的依據；避免再以「GPU 太慢」解讀。
**How to apply:** 原型比較時用同一套 opstream + atrace；結論強度照報告標示引用。相關：[[gpu-path-slower-than-cpu]] [[device-run-hazards-20260923]]
