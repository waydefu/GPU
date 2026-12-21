# EGL-KOPPER-03 — 凍結（2026-12-21，執行前）

目的與 EGL-KOPPER-02 相同（使用者 2026-12-21「先在 :3 驗證」）：在實驗用 `:3` 上，用實際程式 Antigravity Hub（Electron 44.9.1，`/opt/antigravity-hub/antigravity-app` sha256 `cf5c8d9e…e06a`）驗證 `LIBGL_KOPPER_DRI2=1`。EGL-KOPPER-02 判 `EGL_KOPPER_02_INVALID`（工具錯誤，見 [`../egl-kopper-02-20261221/EGL-KOPPER-02-RESULT.md`](../egl-kopper-02-20261221/EGL-KOPPER-02-RESULT.md)），它的判決不改；本檔是修好工具後的新 attempt，不是重跑 02。不是 Gate qualification；不碰 Stable `:1`；不改 `f8-gpu`。

## 相對 02 的改動（只改工具，判準沿用）
1. 每組各自一次 `run-gl-bench.sh`（各自的 X3 與 mem-guard 基準），由 [`k3-chain.sh`](k3-chain.sh) 依序執行；每組開始前等 MemAvailable ≥ 4700 MB 連續 20 s（最多 600 s）、且沒有 X3。
2. 段落腳本 [`k3-cell.sh`](k3-cell.sh) 用程式本身的 pid 找視窗與 GPU 程序：argv[0] 在 `/opt/antigravity-hub/` 底下、帶本組 `--user-data-dir`、沒有 `--type=` 的那一個（`f8-shard` 會把 Electron 放進另一個 PRoot tracer，`$!` 只是外層包裝；`/proc/<pid>/exe` 跨 tracer 對不上；Chromium 會把 cmdline 改寫成空白分隔）。
3. 收尾：以確切 pid SIGTERM 外層包裝與程式（`f8-shard` 會轉送），再把程式整棵子程序樹裡還活著、argv[0] 在 `/opt/antigravity-hub/` 底下的 pid 以 SIGKILL 結束；全部記在 `k3-kills.txt`（construction）。最後列出不在開始前清單裡的殘留 pid。
4. `HOME` 指向本組的暫用資料夾（`/root/build/electron-probe/k3/<組>/home`），程式不會碰使用者自己的 `~/.gemini`、`~/.config`。
5. 選面積最大的可見視窗。不再指定視窗大小與位置（沒有視窗管理員時 Electron 不照指定）。
6. 工具試跑：[`smoke-xvfb.txt`](smoke-xvfb.txt)，在暫用的虛擬顯示器 Xvfb `:93` 上跑最終版 `k3-cell.sh` 的 `c0-sw`（只有軟體繪圖，不碰手機、不碰 `:1`）：找到程式、GPU 程序、視窗，`dominant 0.4656`、`colors 1450`，收尾沒有殘留。顏色統計工具另以合成檔測過全黑（`dominant 1.0, colors 1`）與多色。

## 執行
- 執行器：`/root/projects/GPU加速/evidence/session/gl/run-gl-bench.sh`（sha256 `c5e03c2e…4e16`），`KIND=cmd MODE=C`，`EXPECT_VERSION=1.03.01-f592241-24.09.26`，`EXPECT_APK_SHA256=f9e35b69…075c`，`EXPECT_ROOT=1200x2239`，`CMD_TIMEOUT=240`。
- 順序：`c0-sw` → `v1-egl` → `v1k-egl-kopper` → `c2-vk`。每組：找到程式後等 30 s → Chromium 自己的 GPU 報告（`glRenderer`）→ 視窗截圖統計 → 收尾。

| 組 | 啟動方式 | 角色 |
|---|---|---|
| `c0-sw` | `--disable-gpu`，不經 `f8-gpu` | 對照：軟體繪圖，一定要有畫面 |
| `v1-egl` | `f8-gpu` + `libnopci.so`，ANGLE→EGL（→Zink） | 黑屏的情況 |
| `v1k-egl-kopper` | 同 `v1-egl`，再加 `LIBGL_KOPPER_DRI2=1` | 候選修法 |
| `c2-vk` | `f8-gpu` + `libnopci.so`，ANGLE→Vulkan | GPU 對照（資訊） |

- 只跑一次（attempt run-01）。某組的執行器 BLOCKED（exit 3）不算消耗，可以只補跑那一組；其他結果不重跑。

## 判準（凍結；與 02 相同，改成逐組讀）
「有畫面」＝視窗矩形找得到，且 `dominant < 0.95`、`colors ≥ 16`。

- **V0 有效性**：`c0-sw` 的執行器輸出 `CMD_CAPTURED`，且有畫面。不成立 → `EGL_KOPPER_03_INVALID`，其餘不判。
- **PATH**（各自判）：該組執行器 `CMD_CAPTURED`、`glRenderer` 含 `zink`、量測當下有 GPU 程序。不成立 → 該組 `PATH_NOT_ENGAGED`（若是 mem-guard 中止則記 `MEM_GUARD_ABORTED`），不提供資訊。
- **R**：`v1-egl` PATH 成立時，沒有畫面 → `REAL_APP_BLACK_REPRODUCED`；有畫面 → `REAL_APP_EGL_PRESENTS`。
- **FIX**：`v1k-egl-kopper` PATH 成立且有畫面 → `REAL_APP_KOPPER_FIX_WORKS`；PATH 成立但沒有畫面 → `REAL_APP_KOPPER_FIX_FAILS`。
- **GPU 對照**（資訊）：`c2-vk` 是否有畫面、`glRenderer` 是否為 Vulkan／Turnip。
- 資訊：視窗半尺寸截圖 `<組>.window.png`、stderr（auto-shard 下可能是空的）。

## 事先寫好的讀法
- `BLACK_REPRODUCED`＋`FIX_WORKS`：實際程式也中、修法也有效 → 建議把 `LIBGL_KOPPER_DRI2=1` 加進 `f8-gpu`（使用者決定）。
- `EGL_PRESENTS`：Chromium 的 EGL 路不受這個黑屏影響；`FIX` 若仍有畫面，表示加這個變數至少不破壞它。
- `FIX_FAILS`：修法在實際程式上不成立，不加進 `f8-gpu`。
- `PATH_NOT_ENGAGED`／`MEM_GUARD_ABORTED`：該組沒資訊。

## 限制
一個程式、一次、各 30 s，只判有沒有畫面；不判順暢度、CPU、穩定性；不錄觸控；`:1` 上的行為不驗證（`NOT_RUN`）。
