# EGL-KOPPER-03 — 結果（2026-12-21）

判決依 [`EGL-KOPPER-03-FREEZE.md`](EGL-KOPPER-03-FREEZE.md)（`e3e2212`，14:54:33，早於 run-01 的 15:50）。判讀程式 [`judge.py`](judge.py)，輸出 [`judge.txt`](judge.txt)。

```
V0 VALID
PATH v1-egl=OK v1k-egl-kopper=OK
R -> REAL_APP_BLACK_REPRODUCED
FIX -> REAL_APP_KOPPER_FIX_WORKS
GPU control (info) c2-vk: captured=True vulkan_renderer=True picture=True
```

一句話：實際的 Electron 程式（Antigravity Hub）走 ANGLE→EGL→Zink 時，Chromium 回報 GPU 合成已啟用，但 X 上的視窗一片空白；加上 `LIBGL_KOPPER_DRI2=1` 後畫面正常，和走 Vulkan 的對照組一致。

## 數據（每組各自一次 X3；視窗都是 `1200x900+0+669`）
| 組 | Chromium 回報的 `glRenderer` | GPU 程序 | `dominant` | `colors` | 有畫面 |
|---|---|---|---|---|---|
| `c0-sw` | `Disabled`（`disabled_software`） | 有 | 0.4656 | 1310 | 是 |
| `v1-egl` | `ANGLE (Mesa, zink Vulkan 1.4(Adreno (TM) 840 (MESA_TURNIP)), OpenGL ES 3.2 Mesa 26.0.6)` | 有 | **1.0** | **1** | **否** |
| `v1k-egl-kopper` | 同上 | 有 | 0.4089 | 8364 | 是 |
| `c2-vk` | `ANGLE (Qualcomm, Vulkan 1.4.335 (Adreno (TM) 840 …), turnip Mesa driver-26.0.6)` | 有 | 0.4092 | 8562 | 是 |

- `v1-egl` 的視窗整片是同一個顏色 `#f6f5f4`（淺灰白），不是黑色：視窗的底色在，但 GPU 畫的內容一幀都沒到 X 上。判準只看「有沒有畫面」，結果名稱沿用凍結檔的 `BLACK_REPRODUCED`。
- 主要顏色（資訊，取自手機本機的半尺寸截圖）：`c0-sw`、`v1k-egl-kopper`、`c2-vk` 都是深色主題的 `#070708`／`#121216` 為主；`v1k` 與 `c2-vk` 的 `dominant`／`colors` 幾乎相同（GPU 繪製的漸層背景），`c0-sw` 色數較少（軟體繪圖）。
- 三組 GPU 的 `gpu_compositing` 都是 `enabled`：Chromium 自己的報告看不出黑屏，只有看 X 上的像素才看得到。這也說明 ELECTRON-GPU-PROBE（2026-09-24）的「V1 路通了」只是 Chromium 的自我回報。

## attempt 紀錄
| 紀錄 | 結果 |
|---|---|
| [`chain-skip-01.log`](chain-skip-01.log) | 四組都 `CELL_SKIP … mem_wait_timeout`（可用記憶體 3.7–4.3 GB，等了各 600 s）：沒有啟動執行器、沒有建立 `run-01`，不消耗。當時使用者自己的瀏覽器占約 2 GB；使用者關掉後重跑 |
| [`chain.log`](chain.log) | 四組都 `CMD_CAPTURED`（15:50–15:55），判決依據 |

## 安全與清理
- Stable `:1`：四組的 `stable-before.json` 與 `stable-after.json` 都相同。
- X3：每組由執行器以確切 pid SIGTERM（construction，各組 `x-end.txt`：2416、15958、24053、1837）。
- 程式：每組以確切 pid 結束外層包裝、程式本身與它的整棵子程序樹（44 個目標 pid，各組 `k3-kills.txt`）；`survivors_killed=0`、`remaining_app_pids= none`。結束後再以 argv[0] 掃過：沒有 Antigravity、Xvfb 或 X3 殘留。ADB 5038 通道已 `kill-server`。
- 程式的 `HOME` 與 profile 都在暫用資料夾（`/root/build/electron-probe/k3/`），判讀後已刪除。
- 溫度：四組 `thermal-pre.txt` 都是 Thermal Status 0。

## 發布範圍
- 不含 `raw-logcat.txt` 與視窗截圖 `*.window.png`：截圖裡有程式的歡迎詞，含使用者名稱。截圖與完整證據在手機本機 `/root/projects/GPU加速/evidence/session/egl-kopper-03-20261221/`；各組 `sha256sums.txt` 是本機完整清單（含截圖與 `raw-logcat.txt` 的雜湊）。
- 各組 `*.stderr` 是 0 行：auto-shard 之下 stderr 不回到腳本（凍結檔已註明）。

## 這代表什麼
- EGL-KOPPER-01 找到的原因在實際程式上成立：經 `f8-gpu` 跑、走 EGL 的 Chromium 系程式在 `:3` 上會沒有畫面，`LIBGL_KOPPER_DRI2=1` 修好它。
- 依凍結檔事先寫好的讀法：建議把 `LIBGL_KOPPER_DRI2=1` 加進 `/usr/local/bin/f8-gpu`，由使用者決定。日常走 Vulkan 的設定（ELECTRON-BENCH-01 的 V2）本來就有畫面，不受影響。

## 沒做的（`NOT_RUN`）
- 官方 termux-x11 `:1` 上的行為。
- 順暢度、CPU、長時間穩定性；其他程式（遊戲、SDL、GLX）。
