---
name: completion-gate-rule
description: 使用者要求的「任務完成判定」準則已寫進四家桌面版全域 md；結案前 6 項逐項核對，能自主推進就不能回報完成
metadata:
  node_type: memory
  type: feedback
  originSessionId: 5bf7d885-d921-4efb-87d9-3925be6b6d6d
  modified: 2026-11-29T12:45:49.148Z
---

2026-11-29 使用者給了一份長期工程執行準則（完整執行、主動解決、子代理複核、逐項驗收、結案前核對、效率、授權安全），要求寫進各桌面版的全域 md，**尤其第五項「任務完成判定」**。原因：新的 GPT 6.2 模型常常偷懶、過早判定任務結束。

已寫入（同一份內容，備份後綴 `.pre-completion-rule-20261129`）：
- `~/.claude/CLAUDE.md` 的「## 任務完成判定」（在 hybrid2 段前）
- `~/.codex/AGENTS.md`（在「## 完成回報」前）
- `~/.gemini/GEMINI.md`（AGY 實際讀的那份，附在末尾）
- `~/.hermes/SOUL.md`（末段一段文字，5,830 字元，低於 Hermes 20,000 字元截斷上限）

2026-11-29 治理：這段已改成單一正本 `/root/.serena/memories/global/shared-rules/completion-gate.md`，各檔以 `<!-- f8-shared:completion-gate:begin/end -->` 框住（含 `~/.gemini/config/GEMINI.md`，SOUL.md 改成同一份區塊）。改內容只改正本再跑 `f8-rules sync`；`f8-rules check` 查漂移（26 項），`f8-rules selftest` 驗證會變紅。

**Why:** 使用者不接受用報告、待辦或「後續建議」代替執行，也不接受局部 PASS 當完成。
**How to apply:** 結案前逐項核對 6 項（原始要求、規格、測試、缺陷重驗、已授權的提交與交付、剩餘項的真實阻擋），任何一項還能自己推進就繼續做；`NOT_RUN` ≠ `BLOCKED`；子代理失敗不得算成功。部署、合併等關卡照舊。相關 [[hybrid2-readonly-first]]。
