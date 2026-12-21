# WEBGPU-BENCH-01 — 結果（2026-12-21）

判準見 [`WEBGPU-BENCH-01-FREEZE.md`](WEBGPU-BENCH-01-FREEZE.md)（含補充 1）。判讀輸出在 [`judge.txt`](judge.txt)，用 `wb-judge.py run-01 run-02` 產生，所以三組都讀 run-02。應該要紅的對照組在 [`judge-control.txt`](judge-control.txt)。這是量測，不是 gate qualification。

## 判決
| 組 | 判決 | 說明 |
|---|---|---|
| `w-full`（完整配方） | `MEM_GUARD_ABORTED`，兩次都是 | 補跑機會已用完，沒有 WebGPU 數字 |
| `w-noshim`（對照，不用轉接層） | `WEBGPU_NOT_ON_ADRENO` | 和預期一樣 |
| `w-egl`（ANGLE 走 EGL） | `WEBGPU_NOT_ON_ADRENO` | |

`judge.txt` 的 `VERDICT w-full NOT_RUN` 是判讀程式的寫法：沒有任何列時就印 NOT_RUN。同一個檔案的 `VARIANT w-full MEM_GUARD_ABORTED` 才是這組的實際狀態。

**WebGPU 在有視窗的 `:3` 上，這次沒有任何一組拿到 Adreno 並畫出畫面。** 先前「無畫面模式下 15/15 次成功」的結果，沒有延伸到有視窗的情況。

## `w-full`：一開視窗記憶體就暴增
| 執行 | 時間 | mem-guard 觸發原因 | 情況 |
|---|---|---|---|
| run-01 | 17:24–17:27 | `mem_available_mb=2990<3000` | 和我在 `:1` 開關 Chrome 重疊（補充 1），不能單獨歸因 |
| run-02 | 17:35–17:38 | `swap_growth_mb=1631>1536` | 沒有其他工作 |

run-02 的經過：
- 瀏覽器啟動正常，renderer 是 ANGLE Vulkan Turnip Adreno 840。
- 載入第一個負載（webgl）時，記憶體約 7 秒內從 4582 MB 掉到 3588 MB，swap 從 6695 MB 漲到 8159 MB，觸發 mem-guard。執行器中止後，瀏覽器也不在了。
- `cmd.out` 裡：
  - `free` 段的 CDP 讀取 `fetch failed`。
  - `cap` 段的主程序沒有起來，記為 `MAIN pid=none`。
  - 兩段都沒有量到負載。

GPU 程序的轉接層紀錄在 `run-02/w-full/w-full.free.shimlog/shim-5005.log`，最後一行是：
`create_fake=4154 getfd_fake=4154 import_fake=4153 submit=4224 submit_with_fake=4202 waitidle=4201`

- 意思是：每次 queue submit 都新建一個假的 semaphore（計數是 submit 次數，不一定等於畫面張數）。轉接層用 eventfd 代替 KGSL 沒有的 OPAQUE_FD。新建的數量一路線性增加。
- 推論（未驗證）：送畫面的路徑上有資源沒有釋放，或是累積得比釋放快。這和記憶體暴增有關，但這次沒有量 GPU 程序自己的記憶體，所以無法確定是哪個程序在漲。

## 其他兩組
| 負載 | 模式 | w-noshim（ANGLE→Vulkan） | w-egl（ANGLE→EGL→Zink） |
|---|---|---|---|
| webgl | free | 278.5 fps／1.56 核 | 無效（NO_PICTURE）／1.48 核 ‡ |
| webgl | cap | 59.9 fps／0.51 核 | 60.0 fps／0.32 核 |
| webgpu | free／cap | adapter 是 `google/swiftshader`（fallback），之後 `DEVICE_LOST`（A valid external Instance reference no longer exists），畫面空白 | 同左 |

‡ 人工看圖（看到資料之後才加的，凍結檔沒有預告；不改判讀）：
- 截到的是方塊陣列轉到側面的那一瞬間，畫面只剩一條細帶，所以內容區的主色比例是 0.9613，判讀程式判成沒有畫面。
- 實際上有畫出東西。依紀律不改判讀結果。
- run-01 同一組同一段有效，812.8 fps，但 run-01 因為重疊不採用。

人工看圖的範圍：run-02 兩組的四段 webgl 都有方塊，四段 webgpu 都是空白頁。截圖只留在手機本機。

`w-noshim` 的 WebGL 走 ANGLE→Vulkan 有畫出方塊；EGL-BENCH-01 的 `g-vk` 是空白。兩者的差別之一是 `g-vk` 開了 `VulkanFromANGLE`，這裡沒開。之前研究的歸因是 `--disable-vulkan-surface` 與 `VulkanFromANGLE` 一起，所以這只是可能的線索，屬推論，見 EGL-BENCH-01-RESULT。

## 白話結論
- WebGPU 現在還不能在桌面上用 GPU 跑。
- 不加轉接層時，WebGPU 只拿到 CPU 模擬的 SwiftShader，一開始就斷線。
- 加了轉接層，有視窗時記憶體會暴增，十幾秒內就被防護機制停掉。
- 要往下走，得先查清楚轉接層在有畫面時哪裡漏了。這需要另外一個實驗。

## 已知限制與 NOT_RUN
- NOT_RUN：
  - `w-full` 的所有負載。
  - WebGPU 與 WebGL 的速度倍數（三組都是 `null`）。
  - Stable `:1`、重複量測、耗電。
- 每列只量一次。
- run-01 與 run-02 都照實保留。

## 公開的子集
各 `run-*` 目錄是手機本機資料的子集。排除了：
- `raw-logcat.txt`、`*.json.raw`、`activity-threads.txt`、`x3-threads*`
- 截圖 `*.png`
- 位址空間保留紀錄 `vas-*.log`

`sha256sums.txt` 仍是完整的本地清單。

## 勘誤與補註（PR #290 審查後，2026-12-21）
- 對照組 [`judge-control.txt`](judge-control.txt) 在凍結提交 `fe5076e` 裡，早於任何 `:3` 執行。它的假輸入原本沒有保留，依當時的內容重建在 [`judge-control-input/`](judge-control-input/)，可以重跑：`python3 -I wb-judge.py judge-control-input`。
