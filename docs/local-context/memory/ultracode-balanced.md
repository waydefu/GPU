---
name: ultracode-balanced
description: 使用者對 ultracode 的要求：正確與省額度並重；workflow 每個代理依難度動態選模型與思考程度，不要全用同一個
metadata:
  node_type: memory
  type: feedback
  originSessionId: 91f5b128-e752-4ac3-b3cf-82f261606229
  modified: 2026-12-01T17:25:38.438Z
---

ultracode 開著時，不是「token 不計成本、全部用同一個模型」。使用者 2026-12-02 更正：**正確與省額度並行**，每個 agent() 依該階段的難度**動態決定 model 與 effort**。

**Why:** 使用者在意額度；全域規則也寫明「只依難度挑模型，不為省額度降級，也不為保險升級」。

**How to apply:**
- 機械性階段（找檔、盤點、整理 log、格式固定的核對）→ haiku，effort 用 low。
- 讀程式、比對文件、規格明確的寫碼 → sonnet，effort 用 medium。
- 跨檔根因、安全、權限、審查、反證 → opus，effort 用 high（審查一律 opus，見 [[review-model-opus]]）。
- fable 只在極端難題或整體一次總審時用，不分段送（見 [[review-model-opus]]）。
- 代理數量依任務需要決定：簡單任務用 1 個代理反證；高風險的決定才用 3 票。不要為了表面上「徹底」而多開代理。
- 給代理的 brief 要寫清楚已驗證的事實，避免它重新研究。

相關：[[claude-team-pilot]]、[[f8x-device-run-20261201]]
