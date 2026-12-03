---
name: x3-direct-feasibility
description: "主線 #3 X3 端可行性（09-26 FEAS-01..03）：Android EGL／GLES 不收 dma-buf（不能零複製）；系統 Vulkan 可匯入 dma-buf 並 GPU 複製進 AHB，但驅動對 external 資源固定 +5300 bytes"
metadata:
  node_type: memory
  type: project
  originSessionId: 27bc55fd-0449-44d1-9716-b07475b8f9f7
  modified: 2026-09-26T05:34:28.357Z
---

2026-09-26 唯讀調查＋獨立 bionic 探針（結果 `evidence/session/gl/X3-DIRECT-FEAS-RESULT.md`，素材 `x3-direct-feas/`）：
- **FEAS-01 `DMABUF_IMPORT_UNAVAILABLE`**：Adreno 840 系統 EGL 沒有 `EGL_EXT_image_dma_buf_import`；`EGL_LINUX_DMA_BUF_EXT` 一律 `EGL_BAD_MATCH`（驅動認得 token，未知 target 是 BAD_PARAMETER）。
  `GL_EXT_memory_object_fd` 有：dma-buf 當 opaque fd 匯入不報錯，但 BufferStorageMem／TexStorageMem2D 全 `GL_INVALID_VALUE` → 不能用。
- **FEAS-02 `VK_DMABUF_GPU_COPY_FAIL`（凍結）**：Adreno Vulkan 對帶 external-memory 資訊的 buffer／linear image 固定要 **size+5300 bytes**；Turnip BO 只 page 對齊，剛好大小時綁不上。
- **FEAS-03 `VK_DMABUF_GPU_COPY_OK`**：`VK_EXT_external_memory_dma_buf` 匯入 → VkBuffer（`bufferRowLength`=pitch/4，任意 pitch）→ `vkCmdCopyBufferToImage` 進 AHB（`VK_ANDROID_external_memory_android_hardware_buffer`）逐像素正確；剛好大小時 GPU 蓋前 R 列、CPU 補最後 1–2 列。
  系統 Vulkan **沒有** `VK_EXT_image_drm_format_modifier`；linear rowPitch 64 bytes 對齊。
- 數字（PRoot 被追蹤，資訊）：1200×2464 memcpy 0.82 ms（0.28 ns/px）；Vulkan CPU ≈0.28 ms（submit 0.22），GPU 1.19 ms/幀。收益小：全螢幕 60 fps 省約 0.03–0.09 核，GPU 多 1.2 ms/幀。
- 原始碼：flip 尺寸判斷 `root.width != pixmap.height`（InitOutput.c:4101，上游同）→ 非正方形 root 永不 flip；FORCE_FLIP 對 FD 只是把 CPU 上傳搬到 renderer。
  **X3 已支援 client 交 AHB（DRI3 modifier 1255/1256）**，那條才可能真零複製＋flip（但要 client 端做）。

**Why:** 決定主線 #3 值不值得做 X3 端 Vulkan 複製；避免下次重查 EGL dma-buf（已證實不行）。
**How to apply:** 09-26 已把四個選項（Vulkan 原型／先查 X3 複製為何比 memcpy 慢／client 端 1255／先做 EGL 黑畫面）交使用者決定，照使用者選的做。相關：[[gl-present-paths-on-x3]]、[[mainline-priority-20260925]]、[[latest-handoff]]。
