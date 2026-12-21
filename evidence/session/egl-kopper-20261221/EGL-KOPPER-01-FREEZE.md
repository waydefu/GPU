# EGL-KOPPER-01 — 凍結（2026-12-21，執行前）

使用者 2026-12-21 授權「開 :3 去驗證吧」：在實驗用 `:3`（`com.waydefu.x11gpu`）驗證 EGL（Zink）程式在 `:3` 上黑屏（GL-PRESENT-03 `egl-l` 的 `PATH_NOT_PRESENTED`）的原因，以及一個候選修法。這不是 Gate 的 qualification，也不重開主線 #3 或任何已關閉的 Gate；GL-PRESENT-03 的判決不重判。不碰 Stable `:1`／`com.termux.x11`。

## 要驗證的假說（H1，出自原始碼閱讀；Mesa 26.0.6 `/root/build/mesa-kgsl/mesa-26.0.6`）
1. X3 的 DRI3 沒有 `open`（`lorie/src/main/cpp/lorie/InitOutput.c:4504-4511`），EGL 的 `x11_dri3_open` 拿到 −1，印出 `DRI3 error: Could not get DRI3 device`（`platform_x11_dri3.c:529-538`）。
2. 驅動是 zink → 走 kopper；`platform_x11_finalize` 的 `dri2_setup_device(disp, false)` 在沒有 DRM fd 時失敗（`egl_dri2.c:825-831`），`DRI2: failed to setup EGLDevice`，整個初始化失敗（`platform_x11.c:1136-1139`）。
3. `eglInitialize` 改用 `ForceSoftware` 重試（`eglapi.c:706-710`）；`f8-gpu` 設了 `GALLIUM_DRIVER=zink`，軟體載入器選到的還是 zink（`sw_helper.h:59-61`）。
4. 軟體路徑交畫面靠 `flush_frontbuffer`（`drisw.c:191-200`），zink 對不是 swapchain 的資源直接返回（`zink_screen.c:1871-1873`），所以每一幀都沒有送出。

候選修法：`LIBGL_KOPPER_DRI2=1` 讓 `force_zink` 成立，跳過 DRI3 裝置檢查，以軟體裝置設定 EGLDevice，走 kopper（`platform_x11.c:1250-1294`），由 Turnip 的 Vulkan WSI 交畫面（和 `vk` 相同的路）。

## 執行
- 執行器：`/root/projects/GPU加速/evidence/session/gl/run-gl-bench.sh`（sha256 `c5e03c2e16da5b47…`），`KIND=cmd MODE=C`，`EXPECT_VERSION=1.03.01-f592241-24.09.26`，`EXPECT_APK_SHA256=f9e35b6907df36fc…`，`EXPECT_ROOT=1200x2464`（GL-PRESENT-03 量到的）。它自己檢查 APK、Stable 前後、螢幕亮且未鎖、X3 未被追蹤，結束時以確切 pid SIGTERM X3 並 force-stop 實驗 app。
- 段落腳本：[`egl-kopper-cell.sh`](egl-kopper-cell.sh)。三段依序：`vk`（對照）、`egl-base`（原樣＋`EGL_LOG_LEVEL=debug`）、`egl-kopper`（再加 `LIBGL_KOPPER_DRI2=1`）。每段 1200×1200、6 s；像素探針在第 3 s 起取 root (300,300) 4 次。
- 工具與 GL-PRESENT-03 同一批：`vk_present` `aeb348e8…`、`gl_present_egl` `00d343ad…`、`present_count.so` `3e0299f6…`、`req_count.so` `199786b4…`、`px_probe` `f86f109e…`；`f8-gpu` `f4f6e53d…`。
- 只跑一次（attempt 01）。執行器回 BLOCKED（exit 3，例如 root 尺寸不符）不算消耗，可修正前提後再跑；其他結果都不重跑。

## 判決（client 的顏色＝`0x0080ff` 或 `0xff8000`，取 px 的低 24 位元）
- **V0 有效性**：執行器輸出 `CMD_CAPTURED`；`vk` 段 rc 0、`present_pixmap` > 0、4 個 px 至少 1 個是 client 顏色。不成立 → `EGL_KOPPER_INVALID`，H1／FIX 都不判。
- **H1**（`egl-base`）：
  - a. log 含 `failed to setup EGLDevice`；
  - b. `present_pixmap`、`pixmap_from_buffer`、`pixmap_from_buffers`、`put_image`、`shm_put_image` 全為 0；
  - c. 4 個 px 沒有 client 顏色。
  - a＋b＋c → `H1_CONFIRMED`；b＋c 但沒有 a → `H1_NOT_CONFIRMED_BLACK_OTHER_CAUSE`；b 或 c 不成立（有畫面）→ `EGL_BASE_PRESENTS`（黑屏沒有重現）。
- **FIX**（`egl-kopper`）：rc 0，`present_pixmap` > 0 或 `pixmap_from_buffers` > 0，且 4 個 px 至少 1 個是 client 顏色 → `KOPPER_DRI2_FIX_WORKS`；否則 `KOPPER_DRI2_FIX_FAILS`。
- 資訊（不判）：各段 fps、log 全文、X 請求直方圖。

## 事先寫好的讀法
- `H1_CONFIRMED`＋`FIX_WORKS`：黑屏原因確定；把 `LIBGL_KOPPER_DRI2=1` 加進 `f8-gpu` 是下一步，但 `f8-gpu` 影響每個走它的 Ubuntu 程式，改不改由使用者決定，且要先確認 `:1`（官方 termux-x11）上的行為（本 attempt 不碰 `:1`）。
- `H1_CONFIRMED`＋`FIX_FAILS`：原因確定，修法要換（例如讓 X3 的 DRI3 回一個可用的 fd，或改 Mesa）。
- 其他：回頭看原始碼，原因另找。

## 限制
- 只測官方工具程式 `gl_present_egl`（GLES 3.2、clear-only），不測 Chromium／Electron／SDL。
- 只在 `:3`（實驗版 f592241）；官方 termux-x11 `:1` 的 DRI3 是否同樣沒有 `open`，本 attempt 不驗證。

## 修訂 1（2026-12-21 12:5x，run-01 BLOCKED 之後、run-02 之前）
- run-01：執行器回 `OPSTREAM_BLOCKED x_root_size 1200x2239`（exit 3），在段落腳本之前停下，依本檔「BLOCKED 不算消耗」。手機 12-14 升到 Android 17／HyperOS 4，`:3` 的直向 root 從 1200×2464 變成 1200×2239。清理：X3 pid 17679 已由執行器 SIGTERM（`cleanup.txt`），logcat、mem-guard 皆已結束，實驗 app 無程序，Stable `:1` pid 32738 不變。
- 唯一改動：`EXPECT_ROOT=1200x2239`（run-01 量到的值）。1200×1200 視窗與 (300,300) 像素點仍在畫面內。判決規則不變。attempt 改用 `run-02`。
