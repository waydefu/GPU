# F8-GPU-KOPPER-01 — 結果（2026-12-21）

判準：[`F8-GPU-KOPPER-01-FREEZE.md`](F8-GPU-KOPPER-01-FREEZE.md)，與 `f8-gpu` 修改一起提交於 `471896e`（16:24:40），執行在那之後。判讀：[`judge.py`](judge.py) → [`judge.txt`](judge.txt)。

## 判決

```
V0  VALID
EGL F8_GPU_EGL_PRESENTS
GLX F8_GPU_GLX_NOT_WORSE
```

| 段 | wrapper | 送出（present_pixmap） | client 顏色 px | fps（資訊） |
|---|---|---|---|---|
| vk | 新版 | 13238 | 4/4 | 2206 |
| egl | 新版 | 5866 | 4/4 | 978 |
| glx-old | 舊版 | 4411 | 4/4 | 735 |
| glx-new | 新版 | 4484 | 4/4 | 747 |

- 裝好的 `/usr/local/bin/f8-gpu`（sha256 `517fa671…9a70`）不另外加任何環境變數，EGL 測試程式就能在 `:3` 上交出畫面。EGL-KOPPER-01 同一支程式在舊設定下 `present_pixmap` 是 0、畫面全黑。
- GLX 新舊兩版行為相同：Termux:X11 這個 X3 有 DRI3 multibuffer，`glxext.c:1032` 那個條件本來就不會關掉 zink，加了變數也沒差。fps 差距（735 對 747）只有一次量測，不當成效能結論。

## 應該要紅的對照

[`judge-control.txt`](judge-control.txt)：在暫存複本把 `egl` 與 `glx-new` 的 px 改成黑色後重跑 `judge.py`，判成 `F8_GPU_EGL_BLACK` 與 `F8_GPU_GLX_REGRESSED`。複本已刪除。

## 安全與收尾

- 執行器 `CMD_CAPTURED`，rc 0。Stable `:1`：`stable-before.json` 與 `stable-after.json` 相同。
- X3 pid 22882，由執行器以確切 pid SIGTERM 結束（construction）。執行器回報 logcat pid 22782 在 TERM 後仍在；事後查已不存在。
- mem-guard 沒有觸發；前後 `Thermal Status: 0`。
- 結束後掃過，沒有 `vk_present`、`gl_present_*`、`termux-x11gpu` 殘留程序。ADB 5038 已 `kill-server`。

## 公開範圍

不含 `raw-logcat.txt`、`*.json.raw`、`activity-threads.txt`、`x3-threads.txt`（完整清單在手機本機 `run-01/sha256sums.txt`）。

## 部署紀錄

- `/usr/local/bin/f8-gpu.bak-20261221`：舊版備份（`f4f6e53d…7c47`），要還原就把它複製回 `/usr/local/bin/f8-gpu`。
- `f8-gpu` 不在 `f8-deploy` 的 `release.json` 裡，這次和以前一樣用手動複製安裝。

## NOT_RUN

`:1` 上的行為；Electron 等實際程式透過新版 wrapper 的再次確認（EGL-KOPPER-03 已用相同變數測過）；長時間、CPU 與耗電；SDL、遊戲等其他程式。
