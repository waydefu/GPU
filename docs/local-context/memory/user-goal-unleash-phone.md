---
name: user-goal-unleash-phone
description: 使用者的總目標：解放手機效能，讓日常程式的 CPU 與 GPU 收益最大化（GPU 加速、PRoot 開銷都只是手段）
metadata:
  node_type: memory
  type: user
  originSessionId: 51abd7ec-317c-4214-a1cf-baf7e20cd9c5
  modified: 2026-09-24T10:15:30.699Z
---

2026-09-24 使用者親口確認：目標是「讓手機效能解放，CPU 和 GPU 能收益最大化」——對象是平常在 PRoot Ubuntu 桌面用的程式
（Codex、Claude、Hermes、Cursor 與之後所有程式）。

**Why:** 一路從「讓程式用 GPU」轉到「查開銷」再到 PRoot 追蹤器（[[proot-tracer-saturation]]、[[proot-socket-syscalls-trapped]]），
都是為了這個總目標；Electron 開 GPU 沒收益（[[electron-gpu-no-benefit]]）但 GL/VK 程式有（[[bench-touch-invalidation]]）。
**How to apply:** 每個子測試（例如 PROOT-BENCH-01）都要回答「對日常程式的實際 CPU/GPU 收益有多少、值不值得換進日常環境」；
別把測試本身當終點。提方向時，以「哪個瓶頸對日常程式收益最大」排序。

2026-09-25 補：使用者也要把 Ubuntu 做成**真正的 GPU 工作站**（Blender 3D viewport、Linux GL/VK、WebGL／GPU 重的 Chromium）。
搖桿玩的主力遊戲（鳴潮、AFS 飛行模擬器）是 **Android App**，不經 Ubuntu／Mesa／X11；**目前不打算在 Linux 玩遊戲**。
主線順序見 [[mainline-priority-20260925]]。

2026-09-26 使用者補：**平常不跑 3D，基本都在跑 agent**（Claude Desktop／Claude Code、Hermes、Codex、Cursor 這類），**可能會剪片**。
→ GPU 上屏（主線 #3）與 XFCE 2D GPU 對日常收益小；排優先順序時以 agent 工作負載（CPU、PRoot 追蹤器、記憶體）與剪片（編解碼）為準。
09-25 那句「GPU 工作站（Blender 等）」是願景，不是日常負載。見 [[x3-direct-feasibility]]。

2026-11-30 使用者更新優先順序：**剪片編解碼、Blender 暫緩**。現在要的是：① **Claude 不要一直卡頓**（要解決）；② **Chromium 播影片要順**；③ **Hermes「程式好像很重」**。排待辦以這三項為準，其他 GPU 工作站願景擱置。

2026-11-30 Chromium 影片基準（`chromium-f8`＝Playwright chromium-1228，`--disable-gpu`，自己一條 tracer）：**不支援 H.264**（缺專利編碼，YouTube 只會給 VP9／AV1）。合成測試片 1080p30 VP9 掉 1/450、AV1 0/450（0.8／1.0 核）；1080p60 VP9 3/900、AV1 1/900（約 1.2 核）。解碼與 Chromium 合成在合成片上不是瓶頸；Android 端 Termux:X11 的顯示成本沒量到。量測腳本：獨立 profile、靜音、`F8_NO_SHARD=1`（否則自動分流會把 console log 改寫進 f8-shard 工作目錄）。
