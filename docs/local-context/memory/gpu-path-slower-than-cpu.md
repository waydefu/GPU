---
name: gpu-path-slower-than-cpu
description: bfb5769 上 GPU EXA 路徑（含 Gate A direct）幾乎所有形狀都比 CPU 慢；V1 方向待使用者決定
metadata:
  type: project
---

2026-09-23 證據（evidence/session/gate-a-a1/planning-v2/xfce-baseline/RCA-XFCE-3.md、p2-pga-rca/、p2-b3-runtime/）：
- OPLAT（預測先凍結、replication 確認）：solid / copy_pix / over_argb 在 16..1024 每個尺寸 G 都輸 CPU（3–20x），
  原因是 Done* 同步等 renderer（PGA-GAP-2），每 op 1–3 ms、不 pipeline。
- B.3：凍結判決 UNJUDGED_NOISE（雜訊帶 ≥1.25），描述上 223 格有 219 格 G 慢（中位 15x），只有全螢幕／外接尺寸
  ＋immediate readback 的 4 格 G 較快。
- XFCE：G 設定 INVALID（視窗查找逾時），C 設定 BASELINE_VALID。

**Why:** 這決定 V1-Core 的方向（production 預設送不送 GPU、Gate H 要不要 router、PGA-GAP-2 值不值得大改）。
**How to apply:** 不要自己決定 production 預設或 Gate H 狀態；帶證據問使用者。PGA-GAP-2 的「非同步完成」修法屬於
「大改架構」停止條件。相關：[[artifact-83d45a9-pga-gap3]] [[gatea-only-accelerates-pictopover]]
