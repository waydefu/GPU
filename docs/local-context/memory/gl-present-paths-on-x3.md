---
name: gl-present-paths-on-x3
description: GL-PRESENT-03 判決 PRESENT_COST_IS_X3_PER_PIXEL_COPY：Ubuntu VK/GLX 走 DRI3 LINEAR，上屏 CPU 在 X3 Present 複製；EGL/Zink PATH_NOT_PRESENTED（黑畫面）
metadata:
  node_type: memory
  type: project
  originSessionId: 2b576e5c-9ca6-4d82-b667-0e3596c80caa
  modified: 2026-09-26T03:35:30.192Z
---

2026-09-26 GL-PRESENT-01 的 dry-01-r2／diag-egl-01（不進判準，證據 `evidence/session/gl/gl-present-01/`）實測，產品 `f592241`，MODE=C：
- **Vulkan（Turnip）與 GLX（Zink kopper）**：DRI3 `PixmapFromBuffers` modifier **0（LINEAR）**，stride 4864（1200 px），外加每幀一次 `PresentPixmap`；畫面有到 root。
  和原始碼預測一致：X3 只宣告 LINEAR（`lorieGetModifiers`）→ `LorieBuffer_wrapFileDescriptor` mmap → `loriePresentFlip` 對匯入 FD 一律不 flip（除非 `TERMUX_X11_FORCE_FLIP=1`）→ 每幀 Present 走 CPU 複製。
  → 舊記憶「Zink 走 drisw、client 端 CPU 複製」**對 Ubuntu 程式不成立**。複製在 X3 端。
- **EGL（Zink kopper，/opt/mesa-kgsl）**：每幀只送 1 個 `GetGeometry`，沒有 Present／PutImage／CopyArea；視窗中心像素一直 `0x00000000`。**GPU 在畫但畫面沒交給 X**（856 fps 是空轉）。Chromium／Electron／WebGL 走的就是 EGL。
- 工具：`tests/gl_present/`（fork `bb45c12`）的 `present_count.so`（上屏呼叫）、`req_count.so`（libc 層 X 協定 major 直方圖；libxcb 自己的 core request 不經 PLT，只有這層看得到）、`px_probe`（root 像素）。
  shim 必須連結被包的函式庫，否則 glvnd `RTLD_LOCAL` 載入的驅動讓 `dlsym(RTLD_NEXT)` 回 NULL → SIGSEGV。

**Why:** 主線 #3 的方向取決於複製在哪一端；EGL 不上屏是另一個獨立問題（影響 Electron／WebGL 目標）。
**GL-PRESENT-01 判準結果（2026-09-26）＝ `GL_PRESENT_INVALID`**（J0 規則漏洞，凍結不重判）：Zink kopper 在 `glXMakeCurrent` 就建 swapchain，
`glx-off` 有 3 次 DRI3 匯入但 0 次 PresentPixmap，被「off 除 dri3_open 外計數全為 0」判成工具無效；另 J1x 在 J1 無效時誤報 CONTRADICTS。
描述值（非判決，2 rep 一致）：X3 vk-l 0.75 核、glx-l 0.49 核 vs off 0.012；每幀 L/M 比 vk 2.07–2.10（門檻 2.0 邊際薄）、glx 3.6–3.8；
擬合 vk ≈0.14 ms＋0.22 ns/px、glx ≈0.03 ms＋0.64 ns/px；egl 兩 rep 都 NOT_PRESENTED；xdbg X3 log 證實 vk/glx 匯入 modifier 0。
結果文件 `evidence/session/gl/GL-PRESENT-01-RESULT.md`。要判決需另開 GL-PRESENT-02（修規則、門檻不變、新 cell）。
**GL-PRESENT-03（2026-09-26 12:27–12:41）判決 `PRESENT_COST_IS_X3_PER_PIXEL_COPY`**：J1 vk/glx `PATH_DRI3`、egl `PATH_NOT_PRESENTED`；J1x X 端 log 證實；
J2 vk 0.98/0.90 核、glx 0.48/0.48 核 vs 基準 0.016；J3 r vk 4.26/4.36、glx 3.23/3.49。結果 `evidence/session/gl/GL-PRESENT-03-RESULT.md`。
限制：vk-l 每幀 X3 成本跨 attempt 差近 2 倍（01/02 0.45 ms、03 0.86 ms，原因未查）→ 每像素只能給範圍 0.22–0.64 ns/px；120 fps 1200×2400 外推 X3 約 0.08–0.23 核。
→ 主線 #3 第 2 步重點移到 **X3 端**（renderer 匯入 client dma-buf／讓匯入 buffer 可 flip），名稱與範圍待使用者確認；EGL 不上屏是另一個阻礙（Electron／WebGL）。
**How to apply:** 寫「off 對照」規則時只數交出畫面的 request（PresentPixmap、put），不要數 swapchain 建立的匯入。相關：[[gl-zink-turnip-feasible]]、[[mesa-kgsl-ubuntu]]、[[electron-gpu-no-benefit]]、[[mainline-priority-20260925]]。
