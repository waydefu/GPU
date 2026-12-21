# WEBGPU-BENCH-01 — 凍結（2026-12-21，執行前）

使用者 2026-12-21：「然後 Web GPU 也要安排」。之前的 WebGPU 研究（`/root/build/electron-probe/webgpu-shim/README.md`，2026-12-19/20，手機本機）只在無畫面（headless）模式下跑通：15/15 次成功、52–60 FPS，有視窗與 `:3` 都是 NOT_RUN。本實驗在實驗用 `:3` 上、有視窗，量 Chromium 的 WebGPU 能不能用 Adreno 畫出畫面，以及和同一個場景用 WebGL 畫時的速度與 CPU 用量。不碰 Stable `:1`。這是量測，不是 gate qualification，沒有及格線。

## 對象
- 瀏覽器：Playwright `chromium-1228`（Chromium 149.0.7827.0），與 EGL-BENCH-01 同一個執行檔；設定檔與 HOME 用暫存資料夾。
- `/usr/local/bin/f8-gpu`（含 `LIBGL_KOPPER_DRI2=1`，sha256 `517fa671…9a70`）。
- 每次執行的工具雜湊寫在各組的 `wb-tools.sha256`。

## 三組（每組一次 X3，由 [`wb-chain.sh`](wb-chain.sh) 依序呼叫執行器）

共用旗標：`--enable-unsafe-webgpu --ignore-gpu-blocklist --disable-gpu-watchdog --use-gl=angle`，都經 `f8-gpu`，都預載 `libnopci.so`（避免 ANGLE 載入 libpci 時結束）與 `libvaslog.so VAS_MODE=low8`（V8 sandbox 的位址空間保留）。

| 組 | 內容 | 角色 |
|---|---|---|
| `w-full` | 加上 semaphore 轉接層 ICD（`icd-shim.json`），ANGLE 走 Vulkan | 研究出來的完整配方 |
| `w-noshim` | 同上但不換 ICD，用 Turnip 自己的 | 對照：KGSL 沒有 OPAQUE_FD semaphore，預期 WebGPU 拿不到 Adreno |
| `w-egl` | 用轉接層 ICD，但 ANGLE 走 EGL（→Zink） | 資訊：WebGL 與合成改走 EGL 時 WebGPU 是否仍可用 |

每組開兩次瀏覽器：`free`（`--disable-gpu-vsync --disable-frame-rate-limit`）與 `cap`（正常限速）。每次跑兩種負載（[`bench.html`](bench.html)，同一個 4096 個打光方塊的場景）：
- `webgl`：WebGL2 畫（與 EGL-BENCH-01 相同）
- `webgpu`：WGSL 畫；`requestAdapter({powerPreference:'high-performance'})`，把 adapter 資訊寫進結果；失敗時記 `NO_WEBGPU`、`NO_ADAPTER`、`WEBGPU_ERROR` 或 `DEVICE_LOST`

每種負載的時間表、CPU 計算方式同 EGL-BENCH-01（[`wb-cell.sh`](wb-cell.sh)、[`eb-cdp.js`](eb-cdp.js)，CDP 整體 25 秒上限、外層 `timeout 40`）。

## 判讀（[`wb-judge.py`](wb-judge.py)，與本檔一起提交）
- 一組只在執行器 `CMD_CAPTURED` 時採用；否則記 `NOT_CAPTURED`／`MEM_GUARD_ABORTED`，不算消耗，可補跑一次。
- 一列**有效**＝網頁回報 `ok`、有每秒張數，**且網頁內容區**有畫面：視窗扣掉頂端 100 px 的瀏覽器介面後，`dominant < 0.95` 且 `colors ≥ 16`。這修正了 EGL-BENCH-01 補充 1 記錄的問題（分頁列與網址列讓空白畫面也通過）。
- `webgpu` 列 **ON_ADRENO**＝有效，且 adapter 的 vendor 含 `qualcomm`、不是 fallback adapter。
- 每組判決：`free` 或 `cap` 任一 `webgpu` 列 ON_ADRENO → `WEBGPU_ON_ADRENO`；否則 `WEBGPU_NOT_ON_ADRENO`。
- 倍數：同一組 `free` 模式下 `webgpu` 每秒張數 ÷ `webgl` 每秒張數（同一個場景）。只列數字，不寫「顯著」；每列只量一次，沒有量變異。
- `w-noshim` 判成 `WEBGPU_ON_ADRENO` 不算工具錯誤：表示這台機器上不需要轉接層，照實記錄。

## 應該要紅的對照組
[`judge-control.txt`](judge-control.txt)：在任何 `:3` 執行之前，用假的 `cmd.out` 餵判讀程式。
- `w-full` 的 `webgpu` 有 Adreno adapter、有每秒張數，但內容區空白：判成無效，`WEBGPU_NOT_ON_ADRENO`。
- `w-noshim` 的 `webgpu` 有畫面，但 adapter 是 fallback（SwiftShader）：列有效，但判成 `WEBGPU_NOT_ON_ADRENO`。

## 已知限制（先寫下）
- 每秒張數是網頁的 `requestAnimationFrame` 次數，不是 X 實際收到的張數。
- WebGL 與 WebGPU 的著色器不是逐行相同，只是同一個場景；倍數是「這兩條路在這台機器上畫這個場景」的比較，不是 API 本身的比較。
- X3 的 CPU 只算 PRoot 這側看得到的 X3 程序。

## 試跑
[`smoke-xvfb.txt`](smoke-xvfb.txt)：`w-full` 在 Xvfb `:93` 上，瀏覽器起來了，renderer 是 ANGLE Vulkan Turnip Adreno 840，但**整個視窗連分頁列都是單色**（`colors 1`），網頁沒載入完（`load:false`，之後 CDP 逾時）。
- 推論（未驗證）：Xvfb 沒有 DRI3，Turnip 的 X11 Vulkan 送畫面路徑在 Xvfb 上建不起來，Chromium 的合成就停住。
- `:3`（Termux:X11，有 DRI3）已在 F8-GPU-KOPPER-01 與 EGL-BENCH-01 `g-vk` 證明 Vulkan 能送畫面，所以直接在 `:3` 量。
- 這次試跑不是判讀資料。試跑結束後檢查過，沒有留下程序。

## 補充 1（2026-12-21 17:3x，run-01 之後、run-02 之前）

1. **run-01 和我的其他工作重疊**：使用者要求把 Chrome 的舊書籤搬到前面，我在 17:25–17:29 之間在 `:1` 上反覆關開 Google Chrome（用控制埠搬書籤、再正常重開），也截了 `:1` 的畫面。
   - 時間上和 `w-full`（17:24:12–17:27:13）與 `w-noshim`（17:27:37–17:30:45）重疊。
   - `w-egl`（17:31:09–17:34:12）期間，只有一個唯讀的審查子代理在跑（讀檔、`ps`、複製一個 sqlite 檔）。
2. `w-full` 被 mem-guard 中止（`MEM_GUARD_TRIPPED mem_available_mb=2990`），沒有量到任何負載。依本檔判讀規則，這種情況不算消耗。
3. 因為重疊，run-01 的 CPU 與每秒張數不能乾淨地比較。run-01 照實保留、不重判，記為 INVALID（重疊）。
4. 三組全部在 run-02 重跑（`EB_RUN=run-02`），跑的期間我不做其他裝置、瀏覽器或 GPU 工作。判讀用 `wb-judge.py run-01 run-02`；每組讀最後一個有它的目錄，所以三組都來自 run-02。判讀規則不變。
