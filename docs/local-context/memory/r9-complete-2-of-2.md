---
name: r9-complete-2-of-2
description: R9 device packet 收在 2 格（F1/F2 都 PASS），另 6 格 source-proven 不可構造；fixture 改成不需要 R8 extension。
metadata:
  type: project
---

2026-09-22 R9 結案：device packet 只剩 **2 格，兩格都 PASS**。
- R9-F1 `r9-f1/attempt-03` — 預期 fatal `x-wrong-generation reason=6`（halt 本身就是 PASS）
- R9-F2 `r9-f2/attempt-02` — 新 nonce、registry 0/0、event=5、零 fatal
- 6 格 SOURCE-PROVEN / RUNTIME-NOT-CONSTRUCTIBLE：WARM-1/2/3、COLD-1/3、COLD-2
- 彙總 `evidence/session/gate-a-a1/planning-v2/r9-agg/V2-R9-AGG.md`；tooling commit `3a12e73`

**Why:** R9 不能用 `p_r8_lifecycle`。`parseArm()` 只准 `R8-P1`/destroy-while-gpu-owned 和
`R8-P2`/close-while-lease 兩對，其他 case 配任何 fault 就 `x-r8-env` 開機即停；
把 R8 解除 arm 又讓 `LorieR8TestExtensionInit` 提早 return，extension 沒註冊。
兩種各燒掉一次 attempt 才確認。

**How to apply:** 用 `tests/r9/p_r9_boundary.c`（純 XCB，一次 `PictOpOver` composite 就夠，
不碰 extension），runner 是 `p2-r9-runtime/run-r9-one-cell-dc94485.sh` V2。
三個會再咬人的點：X:3 的 dump sink 是**本機**路徑不是 device（別用 `adb shell cat`）；
健康的 cell 根本不會 dump，所以沒有 `GATEA_SUMMARY`／c25／c26 是正常的，要改讀
`GATEA_BIND` 和 live 的 REGISTER_READY(1)/UNREGISTER_ACK(25) 事件；
**別用 SIGTERM 逼 dump**，它到不了 CloseScreen 還會讓 renderer 吃 `r-hup`。
相關：[[gatea-no-reachable-generation-boundary]]、[[r9-artifact-dc94485]]、[[r9-design-freeze-complete]]
