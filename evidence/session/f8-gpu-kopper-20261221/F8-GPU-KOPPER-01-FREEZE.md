# F8-GPU-KOPPER-01 — 凍結（2026-12-21，執行前）

使用者 2026-12-21「加進 f8-gpu」。`/usr/local/bin/f8-gpu` 已加上 `export LIBGL_KOPPER_DRI2=1`（正本 `core-src/f8-tools/usr-local-bin/f8-gpu`，sha256 `517fa671…9a70`），原檔備份為 `/usr/local/bin/f8-gpu.bak-20261221`（`f4f6e53d…7c47`）。`f8-gpu` 不在 `f8-deploy` 的 `release.json` 裡，向來以手動複製安裝。本檔驗證裝好的新版在實驗用 `:3` 上的行為。不碰 Stable `:1`。

依據：EGL-KOPPER-01（`evidence/session/egl-kopper-20261221/`，測試程式）、EGL-KOPPER-03（`evidence/session/egl-kopper-03-20261221/`，Electron 程式）。Mesa 26.0.6 讀這個變數只有兩處：EGL `platform_x11.c:1251`（本修法）與 GLX `glxext.c:1032`（server 沒有 DRI3 multibuffer 時不關掉 zink）。所以 GLX 也要比對新舊。

## 執行
- 執行器 `run-gl-bench.sh`（sha256 `c5e03c2e…4e16`），`KIND=cmd MODE=C`，`EXPECT_ROOT=1200x2239`，其餘參數同 EGL-KOPPER-01。段落腳本 [`f8-gpu-check-cell.sh`](f8-gpu-check-cell.sh)。工具同 EGL-KOPPER-01（`gl_present_glx` sha256 `27fd211f…bbd9`）。
- 四段依序：`vk`（新版）、`egl`（新版）、`glx-old`（舊版）、`glx-new`（新版）。除了 wrapper 本身，不另外加任何環境變數。
- 只跑一次；執行器 BLOCKED（exit 3）或 mem-guard 中止不算消耗，可補跑。

## 判準（client 顏色 `0x0080ff`／`0xff8000`，取 px 低 24 位元）
「交出畫面」＝rc 0，`present_pixmap > 0` 或 `pixmap_from_buffers > 0` 或 `put_image > 0` 或 `shm_put_image > 0`，且 4 個 px 至少 1 個是 client 顏色。
- **V0**：執行器 `CMD_CAPTURED`，且 `vk` 交出畫面。不成立 → `F8_GPU_CHECK_INVALID`。
- **EGL**：`egl` 交出畫面 → `F8_GPU_EGL_PRESENTS`；否則 `F8_GPU_EGL_BLACK`。
- **GLX**：`glx-old` 交出畫面時，`glx-new` 也交出畫面 → `F8_GPU_GLX_NOT_WORSE`；`glx-old` 有而 `glx-new` 沒有 → `F8_GPU_GLX_REGRESSED`；`glx-old` 本來就沒有 → `F8_GPU_GLX_OLD_NO_PRESENT`（新版有沒有都只記錄）。
- 資訊：各段 fps、log、X 請求分布。

## 讀法
- `EGL_PRESENTS`＋`GLX_NOT_WORSE`（或 `GLX_OLD_NO_PRESENT`）：保留新版，正本走 PR 合併。
- `EGL_BLACK` 或 `GLX_REGRESSED`：裝回 `f8-gpu.bak-20261221`，回報使用者。
