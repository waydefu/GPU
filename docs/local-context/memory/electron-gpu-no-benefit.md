---
name: electron-gpu-no-benefit
description: Cursor 開 GPU（Turnip）安全但無收益：捲動＋打字 CPU 只少 3.5%；Cursor 的 CPU 幾乎全在 JS，閒置就吃 0.33 核
metadata:
  node_type: memory
  type: project
  originSessionId: 2662c27a-0cd0-4e4d-862f-534d26ec49e2
  modified: 2026-09-24T06:25:06.700Z
---

2026-09-24 ELECTRON-BENCH-01（`evidence/session/gl/ELECTRON-BENCH-01-RESULT.md`）：V2（ANGLE→Vulkan→Turnip＋libnopci＋mesa-kgsl）對 V0（`--disable-gpu`），
兩次重複全部有效 → **ELECTRON_GPU_NO_BENEFIT**：S 0.963×／0.966×（門檻 ≤0.80），幀、閒置、正確性都 OK。
Cursor session 每 30 s 捲動≈28 s、打字≈39 s CPU，X3 <1.1 s——JS 為主，畫圖只佔一小部分；閒置 0.33 核兩組相同。

**Why:** 使用者問「平常的程式能不能用 GPU」——答案是能（路已通），但對 Electron 編輯器類負載沒有實質好處。
**How to apply:** 不要再以「開 GPU 讓 Cursor／Claude 變順」為目標；若要繼續，換成 WebGL／影片／動畫類負載，或改追 Cursor 閒置 0.33 核與 PRoot 追蹤器。
改日常啟動器前一定先問使用者。見 [[electron-gpu-libpci-exit]]、[[proot-tracer-saturation]]。
