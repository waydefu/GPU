---
name: r9-artifact-dc94485
description: dc94485（D-02/R9-support）曾是已安裝產物；2026-09-23 已被 bfb5769（PGA-GAP-1）取代
metadata:
  type: project
---

2026-09-22。**取代 b984ded 成為已安裝產物。** — **2026-09-23 SUPERSEDED by bfb5769，見 [[artifact-bfb5769-pga-gap1]]。**

```
INSTALLED   dc94485a7ef4f74cada36ea3c1d35d0aa0f48693   CI 35673085569
            VERSION 1.03.01-dc94485-22.09.26
            APK_SHA256 1bd8bef0909249737ea43acf0a35f3c995d941e1badbfcf370e5cd854f4bb8a3
            BUILD_ID   bc993eee0c4420b9721801b06d7183ed53de487b
            SIGNER     b6da0148…（跨 b984ded/7e3a05e/dc94485 都相同，apksigner 驗過）
SMOKE       R8-D PASS · R8-P2 PASS（runtime-dc94485/）
RUNNER      p2-r8-runtime/run-r8-one-cell-dc94485.sh
APK 快取     /root/.f8-apk-cache/（三個版本都在，可回滾）
```

**b984ded 仍是所有 R7 與 2026-09-22 之前 R8 證據的權威，兩者證據不得混判。**

**最重要的教訓（7e3a05e 的失敗）：** 第一版把 renderer END 的 gate 寫成「在終端才去讀
共享 mapping」，但 `R_SURFACE_QUIESCED` 是**最後一筆** renderer 記錄，那時 X 已死、
Activity 已 `setSharedState(NULL)`、GL thread 已 munmap 並把 `state` 設為 nullptr ——
讀到 NULL，END 永遠不發（`R8_INVALID PRODUCERS_NOT_FINALIZED`）。
我當初把 publish/observe 的**順序**證得很仔細，卻沒問「終端條件湊齊時 mapping 還在嗎」。
**改用 latch**（看到就記，終端只查 latch）。`runtime-7e3a05e/r8-d/attempt-01` 維持 INVALID
凍結，它就是修正的依據。

**建 runner 時有兩個釘點，別只改一個：** runner 內的 `EXPECT_*`（APK sha/build_id/CI/
version/head），**以及** `MANIFEST=` 指向的那份 tooling manifest JSON。只改前者會得到
`R8_BLOCKED ARTIFACT_MISMATCH_PRESTART`（judge 比對 artifact-binding.json vs manifest.json）。
exit 3 不消耗 attempt，所以踩到不致命。

**smoke 範圍 2 格是有理由的，不是隨便選：** R8-D 打到 DEFER_ENQUEUE（改動 B、產量最高），
R8-P2 是**唯一**能證明新 gate 在 fatal 路徑上**不會**觸發的格子（不送 TERMINATE →
runFinalize 不發布 → END 正確被抑制）。無條件觸發的 gate 會過 R8-D 而只在 P2 失敗。

相關：[[r9-design-freeze-complete]]、[[de-reset-kills-gatea]]、[[r9-obs-terminal-one-shot]]
