# EGL-BENCH-01 — 凍結（2026-12-21，執行前）

使用者 2026-12-21 問：EGL 程式具體是哪些、用 GPU 跑什麼、具體快多少。之前的紀錄（`evidence/session/gl/ELECTRON-GPU-PROBE-RESULT.md`）只證明 Chromium 能用 Adreno，沒有量過任何負載。本實驗量：使用者日常的 Chromium 在實驗用 `:3` 上，CPU 與 GPU 兩種畫法的畫面更新速度與 CPU 用量。不碰 Stable `:1`。這是量測，不是 gate qualification，沒有及格線。

## 對象
- 瀏覽器：使用者日常 `chromium-f8` 用的同一個執行檔（Playwright `chromium-1228`，Chromium 149.0.7827.0）。設定檔與 HOME 用暫存資料夾，不碰使用者自己的。
- `/usr/local/bin/f8-gpu`：已含 `LIBGL_KOPPER_DRI2=1`（F8-GPU-KOPPER-01，sha256 `517fa671…9a70`）。

## 四組（每組一次 X3，由 [`eb-chain.sh`](eb-chain.sh) 依序呼叫執行器）

| 組 | 畫法 |
|---|---|
| `c-cpu` | 使用者日常的旗標 `--disable-gpu`，全部由 CPU 畫 |
| `c-swiftshader` | CPU 模擬 GPU（SwiftShader），加 `libnomemfd.so` 讓它的 JIT 能在這台機器跑；用來當 3D 的 CPU 基準 |
| `g-egl` | `f8-gpu`＋`libnopci.so`，ANGLE→EGL→Zink→Adreno（這次修好的路） |
| `g-vk` | `f8-gpu`＋`libnopci.so`，ANGLE→Vulkan→Turnip→Adreno |

每組開兩次瀏覽器：`free`（`--disable-gpu-vsync --disable-frame-rate-limit`，量最多能畫多快）與 `cap`（正常限速，量一般使用下的 CPU 用量）。每次跑三種負載（[`bench.html`](bench.html)）：
- `webgl`：4096 個打光的 3D 方塊（WebGL2）
- `canvas`：3000 個漸層圓的 2D 動畫
- `scroll`：400 張文字卡片的長頁連續捲動

每種負載：載入、熱身 5 秒、取 CPU、第 12 秒截取視窗畫面、第 20.5 秒再取 CPU、讀網頁自己算的每秒張數。CPU＝瀏覽器整棵程序樹加 X3 的 utime＋stime 除以經過秒數（核心數）。腳本 [`eb-cell.sh`](eb-cell.sh)、[`eb-cdp.js`](eb-cdp.js)。

## 判讀（[`eb-judge.py`](eb-judge.py)，與本檔一起提交）
- 一組的結果只在執行器 `CMD_CAPTURED` 時採用；否則記 `NOT_CAPTURED`／`MEM_GUARD_ABORTED`。這種情況不算消耗，可補跑一次。
- 一列負載**有效**＝網頁回報 `ok`、有每秒張數，**且**視窗有畫面（`dominant < 0.95` 且 `colors ≥ 16`，同 EGL-KOPPER-03）。無效列的每秒張數記 `null`，不拿來比。
- 倍數＝`free` 模式下 GPU 組每秒張數 ÷ CPU 基準。`canvas`、`scroll` 的基準是 `c-cpu`；`webgl` 的基準是 `c-swiftshader`，因為 `c-cpu` 沒有 WebGL（Xvfb 試跑已看到 `NO_WEBGL2`）。
- `cap` 模式的 `cores_all` 是一般使用下的 CPU 代價，照列不另算。
- 每列只量一次，沒有量變異；結果只寫數字，不寫「顯著」。

## 已知限制（先寫下）
- 每秒張數是網頁的 `requestAnimationFrame` 次數，不是 X 實際收到的張數。截圖只保證有畫面，不保證每張都送到。
- X3 的 CPU 只算 PRoot 這側看得到的 X3 程序。
- `free` 模式的數字是上限；實際螢幕更新率會再限住。

## 試跑
[`smoke-xvfb.txt`](smoke-xvfb.txt)：`c-cpu` 在 Xvfb `:93` 上兩段都跑完，沒有殘留。這次試跑不是判讀資料。
