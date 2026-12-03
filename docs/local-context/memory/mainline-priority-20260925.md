---
name: mainline-priority-20260925
description: 使用者 2026-09-25 定的主線順序：v6 日常 CPU 收尾 → Gate A／EXA 非同步（XFCE 卡頓）→ DRI3＋AHB client 端（GL/VK 上屏）
metadata:
  node_type: memory
  type: project
  originSessionId: 792e3b10-728e-4b2c-aa42-5ebd5a98b0c8
  modified: 2026-09-25T02:09:09.795Z
---

使用者 2026-09-25 親定主線順序：
1. proot-fast v6／statx → 日常 CPU 路徑收尾（v6 09:46 已上線）。
2. Gate A／EXA 非同步化 → XFCE 桌面卡頓。**使用者決定繼續**，取代我先前「為 CPU 目標凍結 Gate A」的建議。
3. DRI3＋AHB client 端 → GPU 已經畫快、但上屏仍吃 CPU（GL-BENCH：上屏時 X3 55–74 CPU 秒 vs 畫面外 4–5 秒）。
   **不要寫成「沒排進計畫」**，它留在主線。glibc Mesa 不能直接呼叫 bionic `AHardwareBuffer_*` 只是風險點，不是阻斷：
   可用 bridge／shim、Unix socket 傳 fd、讓 Android 端代辦 AHB。

**2026-09-26 使用者決定（依 XFCE-NOTEL-01）：#2「XFCE 2D 的 GPU 加速（Gate A／EXA）」暫停，主線移到 #3（DRI3＋AHB client）。**
理由：關掉 telemetry 後 GT 對 C 在延遲與 X3 CPU 全 `NO_SEPARATION`（X3 只 ~0.3 核；送 GPU 的只有 >64×64 的 53 張，小圖升級成本抵掉收益）。
程式碼與實驗 APK 保留、可回頭；Production／Gate A 狀態不變。#1 的日常卡頓已由追蹤器分流（[[tracer-shard-v7]]）處理。

**2026-09-26 下午使用者決定（依 GL-PRESENT-03 判決 `PRESENT_COST_IS_X3_PER_PIXEL_COPY`）：**
- **主線 #3 改方向**：從「DRI3＋AHB client 端」改成 **X3 端**——讓 X3 直接把 client 交來的 GPU buffer 拿去顯示（renderer 匯入 dma-buf／讓匯入 buffer 可 flip），不再每幀用 CPU 複製。
- **另開一條「EGL 不上屏」**：Ubuntu 程式經 /opt/mesa-kgsl 開 EGL 視窗在 :3 是黑畫面（Chromium／Electron／WebGL 走這條）。
- GL-PRESENT-01～03 證據推 waydefu/GPU。見 [[gl-present-paths-on-x3]]。

**Why:** 使用者要把 Ubuntu 做成真正的 GPU 工作站（Blender viewport、GL/VK、WebGL），不只追 Electron 收益；見 [[user-goal-unleash-phone]]。
**How to apply:** 提下一步時照這個順序排；支線（搖桿熄屏、外接鏡像、證據壓縮）另列，等使用者條件。
做第 2 項前先在 v6 下重量 XFCE 卡頓基線：09-24 XFCE C0 八格追蹤器 0.55–0.69 核、都高於 X3（0.34–0.60），[[proot-tracer-saturation]] 現已解。
日常 XFCE 跑在 Stable `:1`（官方 termux-x11，沒有 Gate A）——基線要分 (a) 日常 :1 還卡不卡、(b) 實驗 :3 C vs GT；runner 要記 client 追蹤器 exe。
相關：[[async-exa-prototype]]、[[size-routing-f592241]]、[[gl-zink-turnip-feasible]]、[[latest-handoff]]。

**2026-09-26 傍晚**：X3 端可行性做完（[[x3-direct-feasibility]]）；使用者說平常不跑 3D、基本跑 agent、可能剪片 → #3 對日常收益小（使用者未明確下令暫停，也沒選 #3 的任何選項）。
使用者同意方向：**自動分流**（proot 層認 Electron 自動分＋終端機也分；見 [[tracer-shard-v7]]），但說「等等處理，我可以了再叫你」——**等使用者叫才開始**。計畫在 `HANDOFF-NEXT-SESSION-20260926-AUTOSHARD.md`。
