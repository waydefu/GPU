# EGL-KOPPER-01 — 結果（2026-12-21）

判決依 [`EGL-KOPPER-01-FREEZE.md`](EGL-KOPPER-01-FREEZE.md)（凍結 `3196579`，修訂 1 `bf56cff`，皆早於 run-02）。判讀程式 [`judge.py`](judge.py)，輸出 [`judge.txt`](judge.txt)。

```
V0  VALID
H1  a=True b=True c=True -> H1_CONFIRMED
FIX -> KOPPER_DRI2_FIX_WORKS
```

一句話：`:3` 上 EGL（Zink）程式黑屏，原因如原始碼推論——沒有 DRI3 裝置 fd → kopper 初始化失敗 → 退回軟體路徑但仍是 zink → 每幀被 `zink_flush_frontbuffer` 丟掉。加 `LIBGL_KOPPER_DRI2=1` 後改走 kopper＋Turnip WSI，畫面出現。

## attempt 紀錄
| attempt | 結果 | 說明 |
|---|---|---|
| run-01 | `OPSTREAM_BLOCKED x_root_size 1200x2239`（exit 3） | 段落腳本前停下，不消耗；見凍結檔修訂 1 |
| run-02（第一次）| `OPSTREAM_BLOCKED host_resources`（exit 3） | `safe-run.sh` 記憶體下限 4500 MB 未達，在建立 `run-02` 目錄前就停（目錄不存在，未啟動 X3），不消耗；記憶體回升後以同一參數重跑。這次的原始輸出沒有留下（`run-02.runner.log` 被重跑覆蓋），只有本表的敘述；執行器 `run-gl-bench.sh` 的 `refuse "host_resources"` 在 `mkdir -p "$EVIDENCE"` 之前，與「目錄不存在」一致 |
| run-02 | `CMD_CAPTURED`（exit 0） | 判決依據 |

## run-02 數據
| 段 | rc | `present_pixmap` | `pixmap_from_buffers` | put_image／shm_put_image | (300,300) 4 次取樣 | fps（資訊） |
|---|---|---|---|---|---|---|
| `vk`（對照） | 0 | 9944 | 4 | 0／0 | `0x0080ff` `0xff8000` ×3 | 1657.2 |
| `egl-base` | 0 | 0 | 0 | 0／0 | `0x000000` ×4 | 1875.2 |
| `egl-kopper` | 0 | 4719 | 3 | 0／0 | `0x0080ff` ×2 `0xff8000` ×2 | 786.4 |

- `egl-base.log`：`DRI3 error: Could not get DRI3 device`，接著 `EGL user error 0x3001 (EGL_NOT_INITIALIZED) in eglInitialize: DRI2: failed to setup EGLDevice`（H1 第 2 步），之後 `GL_RENDERER "zink Vulkan 1.4(Adreno (TM) 840 (MESA_TURNIP))"`（第 3 步：退回軟體路徑後仍是 zink）。程式回報 11252 幀、無 GL 錯誤，但 X 端沒有收到任何一幀（第 4 步）。
- `egl-kopper.log`：沒有 DRI3 錯誤，renderer 相同；X 端收到 4719 次 `PresentPixmap`，與程式回報的 4719 幀一致。
- X 請求分布（`req_count.so`，資訊）：`egl-base` 只有 DRI3 QueryVersion／Open 各 2 次、Present QueryVersion 2 次、MIT-SHM 探測，沒有任何交畫面請求；`egl-kopper` 與 `vk` 都有 DRI3 PixmapFromBuffers、XFIXES 與每幀一次 `Present:1`；`egl-kopper` 另有 SYNC（op 17）與 XFIXES op 10 各 3 次，`vk` 沒有。
- fps 只是資訊：`egl-base` 的 1875 fps 是沒交出去的幀，不能拿來比；`egl-kopper` 786 fps 對 `vk` 1657 fps，差在 GL→Vulkan 轉譯與 kopper 的同步，本 attempt 不判。

## 安全與清理
- Stable `:1`：`stable-before.json` 與 `stable-after.json` 相同（pid 32738、`termux-x11 com.termux.x11 :1 -legacy-drawing`、versionName `1.03.01-11b82d9-06.09.26`）。
- X3：run-02 的 pid 31967（`termux-x11gpu com.waydefu.x11gpu :3 -noreset`），由執行器以確切 pid SIGTERM 結束（construction，`run-02/x-end.txt`）；run-01 的 X3 pid 17679 由執行器清理（`run-01/cleanup.txt`）。執行器結束時 force-stop 實驗 app。
- 結束後查過：沒有殘留的 X3、logcat、mem-guard；實驗 app 沒有程序；ADB 5038 通道已 `kill-server`。
- 實驗版 APK：`com.waydefu.x11gpu` `1.03.01-f592241-24.09.26`，sha256 `f9e35b69…075c`，執行器比對通過。
- 溫度：`thermal-pre.txt` Thermal Status 0。

## 發布範圍
- 不含 `raw-logcat.txt`（依專案規則）；`run-*/sha256sums.txt` 仍是手機本機完整清單，含 `raw-logcat.txt` 的雜湊。完整證據在手機本機 `/root/projects/GPU加速/evidence/session/egl-kopper-20261221/`。

## 這代表什麼
- 主線 #3 的「EGL black-screen / no-present」條件式 TODO：原因已確認，有一個不改程式碼的修法（環境變數）。主線 #3 的關閉判決不變，本 attempt 不是 Gate qualification。
- 下一步要使用者決定：要不要把 `LIBGL_KOPPER_DRI2=1` 加進 `/usr/local/bin/f8-gpu`。它會影響每個經 `f8-gpu` 跑的 Ubuntu 程式；在官方 termux-x11 `:1` 上的行為本 attempt 沒有驗證（`NOT_RUN`），而 `:1` 不能做 GPU 實驗，所以只能用在 `:3`，或先在 `:3` 以實際程式（例如瀏覽器、遊戲）再驗一次。

## 沒做的（`NOT_RUN`）
- `:1`（官方 termux-x11）上的行為。
- GLX 路徑、Chromium／Electron／SDL 等實際程式。
- 長時間穩定性與記憶體。

## 勘誤（PR #282 審查後、合併前；凍結檔不改）
- 凍結檔修訂 1 的標題寫「12:5x」，實際提交時間是 12:49:41（`bf56cff`）；順序不變：run-01 12:49:03–12:49:16 → 修訂 12:49:41 → run-02 `logcat_since` 12:52:36。
- 同一段寫「logcat、mem-guard 皆已結束」，而 `run-01.runner.log` 有 `STOP logcat pid 17512 still alive after TERM`。結束後另外查過 `/proc/17512` 已不存在，也沒有 X3、logcat、mem-guard 程序，但這次查證沒有存成檔案。run-02 的同類查證（本檔「安全與清理」第 3 項「結束後查過…」）同樣只有當時的指令輸出，沒有檔案。
