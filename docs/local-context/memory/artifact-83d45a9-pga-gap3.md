---
name: artifact-83d45a9-pga-gap3
description: 現行安裝產物 83d45a9（PGA-GAP-3 修補，CI 35845935317）；取代 bfb5769，兩代證據不得混判
metadata:
  type: project
---

2026-09-23 18:0x 起實驗版 `com.waydefu.x11gpu` 裝的是 **83d45a9**（APK f4c98b8a…230f，Build ID 67e8ad53…，
versionName 1.03.01-83d45a9-23.09.26）。與 bfb5769 的產品差異只有 InitOutput.c +7：staging 上傳在
lorieExaDoneComposite 等待完成後 lorieUnregisterBuffer（排除 D0a cache）。

requal-01/-02 都是 GAP3_REQUAL_FAIL：GB 級記憶體洩漏已修（15.8 GB staging、記憶體平穩），但 Activity
mapping 仍每筆殘留 ~0.01（修補前 0.166）——PGA-GAP-3 依凍結規則「未完整」。

**Why:** oracle-03 PASS、B.3 G/C/G2/ATTR-02 都是在 bfb5769 上量的；83d45a9 的資料不得與之合併。
**How to apply:** runner 的 EXPECT_APK_SHA256 / EXPECT_VERSION 要對 83d45a9；舊 runner（run-b3.sh、run-oracle.sh、
run-xfce-v3.sh、run-oplat.sh）仍綁 bfb5769，會以 version_mismatch 拒跑，要換綁定再用。相關：[[artifact-bfb5769-pga-gap1]]
