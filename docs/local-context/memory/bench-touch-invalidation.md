---
name: bench-touch-invalidation
description: GL-BENCH-01 放包包被觸控作廢；GL-BENCH-02（使用者不碰）GL／VK 都 BENEFIT；CPU 驅動重複波動可達 1.6×
metadata:
  type: project
---

2026-09-24 glmark2／vkmark（~40 分鐘／cell，判準 `evidence/session/gl/GL-BENCH-01-FREEZE.md`）：
- GL-BENCH-01：手機放包包，仍有 5 段判準段錄到觸控 → GL_INVALID／VK_INVALID（凍結）。包包模式擋得住 ESC／手勢，擋不住觸控本身。
- GL-BENCH-02：使用者不碰手機，8 段全有效 → **GL_GPU_BENEFIT**（5.38×／4.86× 分數，每幀 CPU 0.10×／0.11×）、
  **VK_GPU_BENEFIT**（3.93×／4.99×，0.18×）。A/A 通過（`GL-BENCH-02-RESULT.md`）。
- lavapipe 自己重複差 1.61×、llvmpipe 曾差 1.72× → 「1.5× 遠超雜訊」的假設對 CPU 驅動不成立。

**Why:** 觸控偵測是有效性條件；CPU 驅動的波動會讓只看速度的門檻誤判。
**How to apply:** 長時間裝置 benchmark 前請使用者把手機放著別碰（不要放包包）。之後凍結速度門檻時，要以 A/A 實測波動為依據，不要假設。見 [[device-run-hazards-20260923]]、[[gl-zink-turnip-feasible]]。
