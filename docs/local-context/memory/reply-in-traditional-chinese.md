---
name: reply-in-traditional-chinese
description: 使用者要求用繁體中文回覆；技術識別字（file:line、counter 名、verdict token）保持原文。
metadata:
  type: feedback
---

使用者在這個專案裡多次要求中文回覆（2026-09-21「中文」×2、2026-09-22「繁中」）。
**預設用繁體中文寫所有面向使用者的說明、報告與摘要。**

**Why:** 這是閱讀偏好，不是翻譯需求。使用者要能快速讀懂進度與判斷理由；
英文長報告會拖慢他驗收的速度。

**How to apply:**
- 散文、結論、決策理由、handoff 摘要 → 繁體中文
- **不要翻譯**：`file:line`、函式名、counter 名（`c18 X_REGISTRY_CURRENT`）、
  verdict token（`R10_PASS`、`x-bump-unterminal`）、env var、commit message、
  PR 標題與內文、程式碼註解 → 一律保持原文英文
- commit / PR 維持英文（repo 既有慣例，PR #9–#14 都是英文）
- 表格標題可中英混排，以好讀為準

相關：[[r9-complete-2-of-2]]、[[gatea-no-reachable-generation-boundary]]
