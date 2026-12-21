# EGL-KOPPER-02 — 凍結（2026-12-21，執行前）

使用者 2026-12-21「先在 :3 驗證」：在實驗用 `:3`（`com.waydefu.x11gpu`）用一個實際程式，驗證 EGL-KOPPER-01（PR #282）找到的修法 `LIBGL_KOPPER_DRI2=1`，作為要不要把它加進 `/usr/local/bin/f8-gpu` 的依據。這不是 Gate qualification；不碰 Stable `:1`／`com.termux.x11`；不改 `f8-gpu`（只在指令前加環境變數）。

## 為什麼選這個程式
- Antigravity Hub（`/opt/antigravity-hub/antigravity-app`，Electron 44.9.1，sha256 `cf5c8d9e…e06a`）。Chromium 系程式是這台機器上實際會開 GPU 的桌面程式。原本用的 Cursor 已不在機器上。
- ELECTRON-GPU-PROBE（2026-09-24）只證明 ANGLE→EGL→Zink 這條路「Chromium 回報 GPU 啟用」，沒有看 X 上的畫面；ELECTRON-BENCH-01 只測了 ANGLE→Vulkan。所以 EGL 這條路在實際程式上有沒有黑屏，從沒量過。

## 執行
- 執行器：`/root/projects/GPU加速/evidence/session/gl/run-gl-bench.sh`（sha256 `c5e03c2e…4e16`），`KIND=cmd MODE=C`，`EXPECT_VERSION=1.03.01-f592241-24.09.26`，`EXPECT_APK_SHA256=f9e35b69…075c`，`EXPECT_ROOT=1200x2239`，`CMD_TIMEOUT=600`。
- 段落腳本 [`egl-kopper-02-cell.sh`](egl-kopper-02-cell.sh)，顏色統計 [`xwd_window_stats.py`](xwd_window_stats.py)（由環境變數 `EGL_KOPPER_02_STATS` 指向本目錄的這份）。四組依序，每組用新的暫用 `--user-data-dir`（`/root/build/electron-probe/k2/<組>`，不碰使用者自己的設定）：

| 組 | 啟動方式 | 角色 |
|---|---|---|
| `c0-sw` | `--disable-gpu`，不經 `f8-gpu` | 對照：軟體繪圖，一定要有畫面 |
| `c2-vk` | `f8-gpu` + `libnopci.so`，ANGLE→Vulkan | GPU 對照：已知會出畫面的路 |
| `v1-egl` | `f8-gpu` + `libnopci.so`，ANGLE→EGL（→Zink） | 黑屏的情況 |
| `v1k-egl-kopper` | 同 `v1-egl`，再加 `LIBGL_KOPPER_DRI2=1` | 候選修法 |

- 每組：啟動後等 30 s → 用 DevTools 協定讀 Chromium 自己的 GPU 報告（`glRenderer`）→ 用 `xdotool search --onlyvisible --pid` 找程式的頂層視窗、`xwininfo` 取它在 root 上的位置 → `xwd -root` → 統計該矩形的顏色 → 以確切 pgid 結束該組（construction，記在 `k2-kills.txt`），再殺掉任何帶該組 profile 路徑的殘留程序。
- 只跑一次（attempt 01）。執行器 BLOCKED（exit 3）不算消耗；其他結果不重跑。

## 判準（凍結）
「有畫面」＝視窗矩形找得到（`rect` 不是 null），且最多的顏色佔比 `dominant < 0.95`、相異顏色 `colors ≥ 16`（沿用 ELECTRON-BENCH-01 的 CORRECT 門檻）。

- **V0 有效性**：執行器 `CMD_CAPTURED`；`c0-sw` 有畫面。不成立 → `EGL_KOPPER_02_INVALID`，其餘不判。
- **PATH**（各自判）：`v1-egl`、`v1k-egl-kopper` 的 `glRenderer` 含 `zink`，且量測當下有 GPU 程序；不成立 → 該組 `PATH_NOT_ENGAGED`（Chromium 沒走 EGL→Zink，這組不提供資訊）。
- **R（實際程式上的黑屏）**：`v1-egl` PATH 成立時，沒有畫面 → `REAL_APP_BLACK_REPRODUCED`；有畫面 → `REAL_APP_EGL_PRESENTS`。
- **FIX**：`v1k-egl-kopper` PATH 成立且有畫面 → `REAL_APP_KOPPER_FIX_WORKS`；PATH 成立但沒有畫面 → `REAL_APP_KOPPER_FIX_FAILS`。
- **GPU 對照**（資訊、不擋判決）：`c2-vk` 是否有畫面、`glRenderer` 是否為 Vulkan／Turnip。
- 資訊：每組 stderr 中的 `DRI3 error`、`failed to setup EGLDevice`、GPU 程序退出訊息；視窗半尺寸截圖 `<組>.window.png`。

## 事先寫好的讀法
- `BLACK_REPRODUCED`＋`FIX_WORKS`：實際程式也中，修法也有效 → 建議把 `LIBGL_KOPPER_DRI2=1` 加進 `f8-gpu`（使用者決定；`f8-gpu` 只在 `:3` 跑 GPU 程式時用）。
- `EGL_PRESENTS`：Chromium 的 EGL 路不受影響（例如它自己用 X11 交畫面），修法對它不必要；`f8-gpu` 是否加變數，看 `FIX` 是否至少不破壞（`v1k` 仍有畫面）。
- `FIX_FAILS`：修法在實際程式上不成立，不加進 `f8-gpu`。
- `PATH_NOT_ENGAGED`：這次沒資訊，回頭查為什麼 Chromium 沒走 Zink。

## 限制
- 一個程式、一次、各 30 s，只判「有沒有畫面」，不判順暢度、CPU 或穩定性。
- 沒有錄觸控；畫面若跳通知、對話框，仍算有畫面（判準只看黑或單色）。
- 官方 termux-x11 `:1` 上的行為不驗證（`NOT_RUN`）。
