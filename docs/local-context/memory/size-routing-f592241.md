---
name: size-routing-f592241
description: 使用者 2026-09-24 選「依尺寸分流」；f592241 預設 ≤64×64 不升級 AHB，XFCE 尖峰消失（ROUTING_REMOVES_SPIKES），但 2D 桌面仍無 GPU 收益
metadata:
  type: project
---

f592241（fork feat/exa-async-proto-20260923）：`TERMUX_X11_GPU_MIN_PIXELS` 預設 4097，0 = 舊行為。使用者在 PGA-GAP-5 的選項中選了「依尺寸分流」（非 buffer 池）。
XFCE C0 同一 artifact：G0 p99 63–72 ms／>100 ms 3–4 次 → GT p99 9–10 ms／0 次；C p99 10–11 ms。
但 GT p50 仍約 C 的 2–3 倍、X3 CPU 0.5 核 > C 0.34 核：2D 桌面 GPU 路徑不再拖累，也還沒贏。
代價：預設下 Gate A 直通只剩 >64×64 的來源；oracle V3 在預設下 event5=0（FAIL_ATTRIBUTION，預期），G0 下 ORACLE_PASS。

**Why:** 決定是使用者做的、有凍結判準；不要再回頭把小 pixmap 送 GPU 而不先解決升級成本。
**How to apply:** 驗 Gate A 直通要用 >64×64 的案例或 GPU_MIN_PIXELS=0。相關：[[async-exa-prototype]] [[pga-gap4-bgra-destination]]
