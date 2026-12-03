---
name: gl-zink-turnip-feasible
description: PRoot 的 GL 程式預設是 llvmpipe（CPU）；Termux Mesa 26.0.6 的 Zink+Turnip 可在 Adreno 840 上跑，但要 VK_LOADER_LAYERS_DISABLE=*
metadata:
  type: project
---

2026-09-24 實測（evidence/session/gl/GL-FEASIBILITY-01.md）：`/dev/kgsl-3d0` 在 PRoot 可開；Termux 原生 Mesa 26.0.6 的 Turnip
認得 Adreno 840（Vulkan 1.4）。GL client 預設 llvmpipe。Zink 會因 PRoot 裡 Ubuntu 的隱式 layer 清單
（/usr/share/vulkan/implicit_layer.d/VkLayer_MESA_device_select.json，Termux loader 載不到 .so）而 vkCreateInstance 失敗；
設 `VK_LOADER_LAYERS_DISABLE=*` 後 GL 渲染器變成 `zink Vulkan 1.4(Adreno (TM) 840 (MESA_TURNIP))`。
demo 數據（非結論）：glxgears Zink 537 fps／0.40 核 vs llvmpipe 482 fps／0.82 核；vkcube Turnip CPU 0.83 s vs lavapipe 4.68 s（都約 60 fps）。
Zink 走 drisw，sys 時間高，推測每幀 CPU 複製上屏（未證實）。

**Why:** GL/VK 是「GPU 真正有收益」最可能的地方（GL-BENCH-02 已證 4–5×）；上屏（drisw）是剩下的瓶頸 → DRI3＋AHB client 端是主線第 3 項（[[mainline-priority-20260925]]）。
**How to apply:** 跑 GL 測試記得關隱式 layer；效能結論需要代表性負載（glmark2 等要先取得下載同意）。相關：[[size-routing-f592241]]
