---
name: review-model-opus
description: 使用者指定：審查一律 opus；fable 只用在極端情況或整體一次總審，不要一小段一小段送 fable（12-02 更正）
metadata:
  node_type: memory
  type: feedback
  originSessionId: 91f5b128-e752-4ac3-b3cf-82f261606229
  modified: 2026-12-02T10:27:55.453Z
---

2026-12-01 使用者說「後續審查用opus」：審查子代理（f8-reviewer 等）一律用 `model: opus`。
2026-12-02 更正：「之後能用 opus 審就不用 Fable（極端才使用或總體一起，不要一小段一小段給）」。

**Why:** 使用者在意額度；D1 部署設計時我對同一份設計連送了兩次 fable（P0 前、P1 前各一次），使用者認為太零碎。
**How to apply:**
- 預設 opus，包括設計審查、修正後複審、P0／P1 前的閘門審查。
- fable 只在兩種情況用：(1) opus 明顯不足的極難判斷；(2) 一個大工作全部完成後，整體一次總審。
- 同一份工作不要分段反覆送 fable；需要複審就再派 opus。
- 舊的「中途 opus、最終 fable」兩段式仍可用，但 fable 那次只能是整體一次。相關 [[redline-hook]]、[[ultracode-balanced]]。
