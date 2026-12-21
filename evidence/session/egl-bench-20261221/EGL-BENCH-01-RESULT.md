# EGL-BENCH-01 — 結果（2026-12-21）

判準見 [`EGL-BENCH-01-FREEZE.md`](EGL-BENCH-01-FREEZE.md)（含補充 1、2）。判讀輸出 [`judge.txt`](judge.txt)（`eb-judge.py run-01 run-03`），應該要紅的對照組 [`judge-control.txt`](judge-control.txt)。這是量測，不是 gate qualification。

## 用了哪些執行
| 組 | 採用 | 其他嘗試 |
|---|---|---|
| `c-cpu`、`g-egl`、`g-vk` | run-01（16:41–16:57） | — |
| `c-swiftshader` | run-03（17:07:47–17:12:59，期間沒有其他裝置或 GPU 工作） | run-01 INVALID：工具錯誤，少了 `libnopci.so`（補充 1）。run-02 INVALID：CDP 卡住，且和 Xvfb 試跑重疊（補充 2） |

四組都是 `CMD_CAPTURED`，mem-guard 沒有觸發，Stable `:1` 前後相同（每組的 `stable-before.json` 與 `stable-after.json` 一致），結束時只收掉自己開的程序（`eb-kills.txt`）。

## 判讀表（`free`＝不限速，`cap`＝正常限速；fps＝網頁每秒畫的張數；核心＝瀏覽器程序樹加 X3 的 CPU 用量）

| 負載 | 模式 | c-cpu | c-swiftshader | g-egl | g-vk |
|---|---|---|---|---|---|
| webgl | free | 無效（NO_WEBGL2） | 無效（讀結果逾時）／5.94 核 | 707.1 fps／1.52 核 | 315.9 fps／1.54 核 † |
| webgl | cap | 無效（NO_WEBGL2） | 6.7 fps／2.72 核 | 60.0 fps／0.36 核 | 60.0 fps／0.30 核 † |
| canvas | free | 29.4／0.99 | 無效（讀結果逾時；頁面仍停在 webgl，這 5.73 核量的是 webgl）| 31.4／1.76 | 45.0／1.85 |
| canvas | cap | 28.3／0.89 | 1.8／3.99 | 11.7／0.76 | 14.9／0.76 |
| scroll | free | 364.5／0.77 | 507.0／2.42 | 513.0／1.18 | 546.2／0.95 |
| scroll | cap | 60.0／0.62 | 48.4／1.97 | 60.0／0.50 | 60.0／0.43 |

凍結的倍數（`free` 模式，GPU 組 ÷ CPU 基準）：
- canvas：g-egl 1.07x，g-vk 1.53x
- scroll：g-egl 1.41x，g-vk 1.50x
- webgl：兩組都是 `null`。基準 `c-swiftshader` 的 `free` webgl 在讀結果時逾時，沒有數字。

† 判讀程式判有效，但人工看圖是空白，見下節。

## 人工看圖（看到資料之後才加的欄位，補充 1；不改上表的判讀）
截圖只留在手機本機（`run-*/<組>/*.png`；雜湊在各組 `sha256sums.txt`），不公開。
- `g-vk` webgl 兩段：只有底色，**沒有方塊**。判讀程式用整個視窗算，分頁列和網址列讓它通過了。
- `g-egl` webgl 兩段：方塊完整畫出。
- `c-cpu` webgl：頁面顯示 NO_WEBGL2。
- `c-swiftshader`：
  - `free` webgl 方塊有畫出，但讀結果逾時。
  - `free` canvas 的截圖仍是 webgl 的方塊：上一個負載卡住，頁面沒有換過去。
  - `cap` 三段都正常。
- 其餘 canvas、scroll 都正常。

## 白話結論
- **3D（WebGL）**：
  - 日常設定（`--disable-gpu`）根本沒有 WebGL。
  - CPU 模擬（SwiftShader）只有每秒 6.7 張，還吃 2.7 顆核心。
  - 走 EGL 用 GPU：正常限速下 15 秒平均 60 張、只吃 0.36 核；不限速可到 707 張。
  - 走 Vulkan：數字有，但畫面是空白的，不能用。
  - 同為正常限速下，60 對 6.7 約是 9 倍。這個倍數不是事先凍結的指標，只是觀察。
- **捲動長頁**：GPU 不限速時快 1.4–1.5 倍；正常 60 張時，CPU 從 0.62 核降到 0.43–0.50 核。
- **2D 畫布動畫**：
  - 不限速時，Vulkan 快 1.5 倍，EGL 幾乎沒差。
  - 但在正常限速下，GPU 反而比 CPU 慢：CPU 28.3 張，EGL 11.7 張，Vulkan 14.9 張。這是觀察，不是凍結的指標：凍結檔規定 `cap` 模式只看 CPU 用量。
  - 原因沒有查（未知）。
- 每列只量一次，沒有量變異。

## 已知限制與 NOT_RUN
- NOT_RUN：Stable `:1`、重複量測與變異、耗電、溫度、X 實際收到的張數。
- 每秒張數是網頁的 `requestAnimationFrame` 次數。
- `g-vk` 空白的原因沒有在本實驗查。WEBGPU-BENCH-01 的 `w-noshim` 也走 ANGLE→Vulkan，但沒有開 `VulkanFromANGLE`，畫面就正常有方塊。之前的 WebGPU 研究（`webgpu-shim/README.md`）把無畫面模式下 WebGPU canvas 空白歸因於 `--disable-vulkan-surface` **與** `VulkanFromANGLE` 兩者一起；`g-vk` 沒有用 `--disable-vulkan-surface`，所以這只是可能的線索，屬推論，沒有單獨驗證。

## 公開的子集
各 `run-*` 目錄是手機本機資料的子集。排除了：
- `raw-logcat.txt`、`*.json.raw`、`activity-threads.txt`、`x3-threads*`
- 截圖 `*.png`

`sha256sums.txt` 仍是完整的本地清單。

## 勘誤與補註（PR #290 審查後，2026-12-21）
- 凍結檔兩個補充標題寫的時間不精確：補充 1 標「17:0x」，實際提交 16:59:35（`d9d6470`）；補充 2 標「17:1x」，實際提交 17:07:19（`5c5452d`）。先後順序沒錯（run-02 17:00:08、run-03 17:07:47 開始）。凍結檔是開跑前的紀錄，不回頭改。
- [`judge-control.txt`](judge-control.txt) 是看過 run-01 之後、用補充 1 版的 `eb-judge.py` 產生的，凍結檔沒有預告。補充 1 只改了讀哪個 run 目錄與輸出標籤，判讀規則沒變，所以對照組仍是在驗證凍結的規則。對照組的假輸入原本沒有保留，依當時的內容重建在 [`judge-control-input/`](judge-control-input/)，可以重跑：`python3 -I eb-judge.py judge-control-input`。
