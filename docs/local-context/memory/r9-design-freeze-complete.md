---
name: r9-design-freeze-complete
description: R9 DESIGN FREEZE 十一題全解（2026-09-22）；擋住 R9 runtime 的已不是 trace 而是 D-02 實作
metadata:
  type: project
---

2026-09-22 完成。證據在
`evidence/session/gate-a-a1/planning-v2/r9-design-freeze/`（9 個檔，有 manifest）。
全部是 host-only read-only source trace，零實機成本。

**產出兩個決策（已寫進 plan V2.3 §23.1/§23.2）：**
- **D-01 ACCEPTED** —— V1-Core/R9 用 `-noreset` 起 X；same-process DE_RESET 列 DEFERRED。
- **D-02 DESIGN_ACCEPTED / IMPLEMENTATION_NOT_STARTED** —— R9 epoch 用普通 semantic
  phase（`R_EPOCH_BEGIN`/`R_EPOCH_END`，各自帶 epoch_id/nonce/generation/reason），
  R8 的 process BEGIN/END 不動；renderer END 的 authority 改為 explicit whole-run
  finalization。**transport 刻意不凍結**，留給 implementation packet 去 source-bind。

**現在擋住 R9 runtime 的是 D-02 的實作，不是還缺 trace。** 而且 D-02 實作＝
test-support native code 變更 ⇒ **必然需要新的 experimental artifact**
（`#ifdef LORIE_ENABLE_R8_TEST_SUPPORT` 不代表免費；rebuild 受 §2.2 管制）。
之後的鏈是：source → static/host tests → P009 → build/CI → artifact bind →
affected observation regression，**不得自動要求 R8 10/10 重跑**（待 touched-semantics
audit，方法同 GAP-4）。

**兩條 transport 硬約束（既有 host 檢查鎖住的）：**
- `verify-r8-support.py:66` 禁止 `lorieR8ObsEnd` 出現在 `ProcLorieR8Terminate` 裡
  → 不能把 finalization 接進既有 terminate control，除非同時改該檢查。
- `verify-r8-support.py:68-69` 斷言 product source 必須有
  `char dispatchExceptionAtReset = DE_RESET;` → 想改 source 預設值達成 D-01 會 fail；
  `-noreset` 啟動旗標是唯一相容機制。

**R9 evidence schema 的硬需求（Q1/Q2 得出）：** `(nonce, generation)` **無法**區分
「同一個 X、新的 Activity」與「同一個 X、同一個 Activity、新世代」—— nonce 是
per X process，只有 generation 會進。所以每筆 boundary 記錄必須額外帶 Activity 的
`(PID, starttime)`（Q7/Q8），且 D-02 的 `epoch_id` 必須獨立於 `epoch_generation`。

相關：[[de-reset-kills-gatea]]、[[r9-obs-terminal-one-shot]]、[[gatea-nonce-generation-lifetimes]]
