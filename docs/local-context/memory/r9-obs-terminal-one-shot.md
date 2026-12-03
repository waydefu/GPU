---
name: r9-obs-terminal-one-shot
description: R8 的 renderer 觀測終結器一個 process 只能觸發一次，擋住 R9 的跨世代觀測
metadata:
  type: project
---

2026-09-22 R9 DESIGN FREEZE Q4 source trace（tree `f8-ahb-gatea-r7-p1-arm` @ `14caa7b`）。

`lorieR8ObsEnd("r")` **一個 APK process 最多只會觸發一次**：
```
renderer.cpp:147      static int r8RendererEndEmitted;     從不清除
renderer.cpp:149-159  lorieR8MaybeFinalizeRendererObs()
                        :150  已發過就 return
                        :152  需要 r8RendererGenerationUnbound && r8RendererSurfaceQuiesced
                        :156  需要 r8RendererLoopDrained
                        :158  r8RendererEndEmitted = 1; lorieR8ObsEnd("r")
renderer.cpp:820      r8RendererGenerationUnbound = 1      從不清除
renderer.cpp:1644     r8RendererSurfaceQuiesced   = 1      從不清除
renderer.cpp:2398     r8RendererLoopDrained = 0            每圈清除（唯一會清的）
```

**Why:** R9 的定義就是在**同一個 process 內**跨多個 generation。三個前置條件裡有兩個是
永不清除的 latch，所以第二個 generation 開始，終結條件光靠第一個 generation 的歷史就已經
滿足了 —— 等於沒有 per-generation 的 renderer 觀測終結點。這些 latch 全部在
`#ifdef LORIE_ENABLE_R8_TEST_SUPPORT` 底下（renderer.cpp:143/:819/:1643），
所以是 **tooling 限制，不是 product 缺陷**。

**How to apply（2026-09-22 已解決，D-02）：** 不要去動那個 one-shot 終結器。
D-02 的做法是**另外加** per-epoch 的 `R_EPOCH_BEGIN` / `R_EPOCH_END`，當成普通的
semantic phase record，不是第二組 BEGIN/END producer，所以碰不到 `r8Ended[]` latch，
R8 既有的 process 級 BEGIN/END 契約原封不動（touched-semantics audit：offline judge
replay 10/10 完全一致）。epoch record 帶自己的 tuple（`epoch_nonce`/`epoch_generation`），
**絕不寫進 `original_nonce`/`original_generation`** —— `judge-r8-v2.py:243-248`
`tuple_bind()` 會丟掉 `original_nonce == 0` 的列，而 renderer 的列現在全是 (0,0)。
實作在 artifact `dc94485`，R9 兩格都用它跑出 `R_EPOCH_BEGIN epoch_id=1`。

注意：實際上每個 X process 只會有一個 epoch，因為 generation 根本 bump 不了第二次
（見 [[gatea-no-reachable-generation-boundary]]）。D-02 仍然值得留著——它是未來產品
長出 warm reconnect 時唯一已經備好的觀測面。

相關：[[gatea-nonce-generation-lifetimes]]、[[gatea-no-reachable-generation-boundary]]、[[r9-complete-2-of-2]]
