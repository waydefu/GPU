---
name: gatea-no-reachable-generation-boundary
description: Gate A 每個 X process 只 bump 一次 generation，第二次到不了；x-bump-unterminal 與 x-share-in-lease 是純防禦碼。
metadata:
  type: project
---

Gate A 的 generation bump 路徑（`InitOutput.c:565-589`）**每個 X process 只會跑一次**：
第一次 Activity 連上走 `generation == 0` 分支設成 1。第二次到不了，所以
`lorieGateARegistryCloseGeneration`（`cmdentrypoint.cpp:380`）沒有 runtime caller，
`x-bump-unterminal`（`:391`）和 `x-share-in-lease`（`InitOutput.c:570`）是純防禦碼。

三條路全部封死：
- X 只有在 `lorieGateAActive()` 已經 false 時才活得比 Activity 久（`InitOutput.c:620-624`）
- clean close 連 `sessionNonce` 一起歸零（`:3334-3335`），而 bump 以 nonce 非 0 為前提（`:567`）→ 終點
- 每個能把 gate 關掉的 fatal publisher 都在同一口氣裡結束 X process：X 側是
  `lorieGateAFatalHalt` 的 `_exit(127)`（`lorie.h:1414-1416`）；renderer 側 14 個 publish 點
  全在 X 卡於 `gateAWaitTerminal` 等同一 serial 時才觸發（`:3539` → `lorie.h:296-297` → `:3546` → `:3212-3217`）

**Why:** 這推翻了先前「只是沒有乾淨的 same-process boundary」的說法，也直接讓
R9-COLD-2 變成 RUNTIME-NOT-CONSTRUCTIBLE。旁證（非證明）：`evidence/` 下 201989 行
`GATEA_EVENT`，`generation` 從沒超過 1。

**How to apply:** 任何要跨 generation 的設計先假設做不到，除非產品先長出
warm reconnect/rebind 入口，或一個在 X terminal wait **之外**就能 publish 的
renderer fatal。逐行證明在 `evidence/session/gate-a-a1/planning-v2/r9-fixture/COLD2-ROUTE-SEARCH.md`。
相關：[[de-reset-kills-gatea]]、[[gatea-nonce-generation-lifetimes]]、[[r9-complete-2-of-2]]
