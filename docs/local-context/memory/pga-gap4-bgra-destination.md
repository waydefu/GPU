---
name: pga-gap4-bgra-destination
description: depth 32（B8G8R8A8 AHB）不能當 GPU 寫入目的地——renderer 對 BGRA 不建 EGLImage，GPU 寫入回不到 AHB；d1c86dd 已改走 CPU
metadata:
  type: project
---

2026-09-24 由 p_async_oracle 發現：G 設定下所有 depth 32 pixmap 在 GPU solid / copy 後讀回 00000000（83d45a9 既有缺陷，Gate A oracle V3 沒覆蓋）。
根因（buffer.c LorieBuffer_attachToGL）：BGRA AHB「EGLImages sample as black on this GPU」，renderer 的貼圖是 CPU 內容的私有上傳；
GPU 寫入只落在私有貼圖。當**來源**沒問題（每次綁定重新上傳）。b3e5d54 的「長期上鎖」假設被裝置推翻（凍結）。
修正 d1c86dd：PrepareSolid / PrepareCopy 拒絕 depth 32 目的地；排程函式拒絕非 RGBX 目的地（含 Present copy）。Stable :1 用 -legacy-drawing 不受影響。

**Why:** 任何「GPU 寫進 ARGB 表面」的加速設計（含日後 Vulkan／合成器）在這支手機上都要先解決 BGRA 可寫回的問題，否則結果看不到。
**How to apply:** 新增 GPU 寫入路徑時先用 tests/pga/p_depth_probe.c 在裝置上驗證 depth 32；RGBX 目的地才可走 GPU。相關：[[sync-exa-latency-decomposition]]
