---
name: gatea-only-accelerates-pictopover
description: Gate A 只加速 PictOpOver，用別的 operator 會靜默走 CPU fallback 且不留任何 trace
metadata:
  type: project
---

```c
// InitOutput.c lorieCanAccelCompositePictures()
if (op != PictOpOver) return FALSE;      // 在任何 trace 之前就 return
```

Gate A 的 direct EXA pair-lease 路徑**只接受 `PictOpOver`**，而且這個檢查發生在
任何 observation 之前 —— 所以用 `PictOpSrc` 之類的 operator 會**靜默**走 CPU fallback，
`DIRECT_ADMIT_REJECT` 也是 0，看起來像「路徑沒被拒絕」，實際是「根本沒被嘗試」。

2026-09-21 實測：R8 fixture 的 `pair_composite()` 一直用 `PictOpSrc`，
所以**整套 R8 從頭到尾測的都是 CPU fallback**。改成 `PictOpOver` 之後，
ring 立刻出現完整 Gate A 生命週期（REGISTER_READY → LEASE_RESERVED → UNLOCK →
**LEASE_GPU_OWNED** → PUBLISH → CONSUME_DIRECT → DRAW_SUBMIT → FENCE_SATISFIED →
SEMANTIC_SUCCESS → RELOCK → ACK → PENDING_DEC → LEASE_RELEASE → UNREGISTER →
RESOURCE_DESTROY → GENERATION_CLOSE），P1/P2 才能構造出 GPU_OWNED 狀態。

同時要求的格式：src = `a8r8g8b8`、dst = `x8r8g8b8`、無 mask、無 transform/repeat、
filter = Nearest、無 componentAlpha/alphaMap、src 與 dst 不同 drawable。

**Why:** 「事件沒出現」有兩種完全不同的成因——路徑被拒絕，或路徑沒被進入。
這裡是後者，而且沒有任何 log 會告訴你。當初據此誤判成環境限制，差點把 P1/P2 列為
不可達的 DESIGN_REQUIRED。

**How to apply:** 任何宣稱「測過 Gate A GPU 路徑」的結果，先確認 composite 用的是
`PictOpOver`，並在 `gatea-ring.txt` 裡確認有 `event=5`（LEASE_GPU_OWNED）。
沒有 event=5 就是沒走到 GPU 路徑。**v10 之前的所有 R8 結果都是 CPU fallback 結果。**

**但這條規則只適用於「應該被加速的 composite」。** 2026-09-21 實測 R8 十格 PASS 證據，
event=5 數量跟 `p_r8_lifecycle.c` 各 cell 的 `pair_composite()` 次數一一對應，三個例外都是
設計上的正常結果，不是缺陷：

- `cell_c4`（0 次 composite）、`cell_c5_full`（0 次）→ event=5 為 0 是**真空成立**。
- `cell_c5_overflow`（2 次 composite）→ event=5 仍為 0，因為 registry 已滿，
  fixture 註解寫明 `New dest while full: composite should fallback, not lease`。
  這裡 **event=5 缺席才是 PASS 條件**。ring 完整（`overflow=0`、seq 0..160 無斷號），
  不是 ring 被覆蓋造成的假象。

把「沒有 event=5 就是沒走到 GPU」無條件套用，會誤判這三格 PASS 為無效。

相關：[[master-plan-version-authority]]
