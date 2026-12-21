# WEBGPU-DIAG-01 — 凍結（2026-12-21，執行前）

使用者 2026-12-21：「有需要可以再補測」。WEBGPU-BENCH-01 的 `w-full`（semaphore 轉接層 ICD＋ANGLE 走 Vulkan）在有視窗的 `:3` 上兩次被 mem-guard 中止。run-02 沒有其他干擾，約 7 秒內 swap 漲了 1631 MB。轉接層紀錄顯示，假 semaphore 的數量隨 queue submit 線性增加。同一個轉接層搭配 ANGLE 走 EGL 的 `w-egl` 沒有出現這個情況；不用轉接層的 `w-noshim` 也沒有。

本實驗只回答兩個問題：
1. 記憶體長在哪個程序？
2. 增長是否跟著 submit 次數走？

這是診斷，不是 gate qualification，也不修任何東西。不碰 Stable `:1`。

## 兩組（每組一次 X3，由 [`d-chain.sh`](d-chain.sh) 依序呼叫執行器，先 `d-noshim` 再 `d-shim`）
| 組 | 設定 |
|---|---|
| `d-noshim` | 與 WEBGPU-BENCH-01 `w-noshim` 相同（參考） |
| `d-shim` | 與 WEBGPU-BENCH-01 `w-full` 相同 |

- 每組只開一次瀏覽器，用正常限速。腳本是 [`d-cell.sh`](d-cell.sh)。
- 兩個階段：`blank`（about:blank，20 秒），接著 `webgl`（[`bench.html`](bench.html)`?w=webgl`，30 秒）。
- [`d-sample.py`](d-sample.py) 每 0.5 秒記錄一行：
  - 整機的 MemAvailable 與 swap 用量。
  - 瀏覽器整棵程序樹與 X3 的每個程序：VmRSS、VmSwap、開著的 fd 數。
  - 轉接層最後一筆 submit 計數。
- **自停**：swap 比第一筆多 900 MB 以上，或 MemAvailable 低於 3400 MB，取樣器就寫下原因，腳本收掉瀏覽器，記為 `SELF_STOP`。這兩個門檻比執行器的 mem-guard（swap 增加 1536 MB、下限 3000 MB）早，目的是在保護手機的同時留下資料。

## 判讀（[`d-judge.py`](d-judge.py)，與本檔一起提交）
- 每個樣本依程序種類加總 VmRSS＋VmSwap（MB）。種類有：browser、gpu、renderer、utility、zygote、other、x3。
- 每種類的增長 = 最後一個樣本減第一個樣本，涵蓋整個工作階段。
- 判決：
  - 增長最大的種類 ≥ 300 MB → `GROWS_<種類>`。
  - 否則，MemAvailable 掉了 ≥ 500 MB 或 swap 增加 ≥ 500 MB → `GROWTH_OUTSIDE_TREE`。意思是記憶體不是長在這些程序的 RSS／swap 裡，例如驅動配給 GPU 的記憶體。
  - 否則 → `NO_GROWTH`。
- **submit 關聯**：gpu 種類的 MB 與 shim submit 計數做 Pearson 相關，兩者都有值的樣本要 ≥ 10 個。
  - r ≥ 0.9 → `SUBMIT_LINKED`。
  - r < 0.9 → `NOT_SUBMIT_LINKED`。
  - 樣本不足或沒有轉接層 → `null`。
- 執行器沒有 `CMD_CAPTURED` 時照樣讀取樣檔，但判決前標明狀態。`SELF_STOP` 本身就是資料，不是失敗。
- mem-guard 中止，或瀏覽器沒有起來（沒有樣本）時，記 `NOT_CAPTURED`。這種情況不算消耗，可以補跑一次，補跑前先寫補充。

## 事先寫下的預期（假設，不是判準）
- `d-noshim`：`NO_GROWTH`。
- `d-shim`：記憶體長在 gpu 程序，`GROWS_GPU`，並且 `SUBMIT_LINKED`。
- 如果 `d-shim` 是 `GROWTH_OUTSIDE_TREE`，代表記憶體在驅動那一側，下一步就不同。

## 應該要紅的對照組
[`judge-control.txt`](judge-control.txt)：在任何 `:3` 執行之前產生，輸入放在 [`judge-control-input/`](judge-control-input/) 與 [`smoke-input/`](smoke-input/)。
1. 假的 `d-shim`：gpu 程序隨 submit 線性增加 708 MB → 判 `GROWS_GPU`、`SUBMIT_LINKED`。
2. 假的 `d-noshim`：沒有程序增長，但 MemAvailable 掉 590 MB → 判 `GROWTH_OUTSIDE_TREE`，不能判成 `NO_GROWTH`。
3. Xvfb `:93` 上真的 `d-noshim` 試跑（沒有 X3，Vulkan 合成在 Xvfb 上不送畫面）→ `NO_GROWTH`。

## 試跑
- 第一版用 shell 取樣，一輪約 2.5 秒，跑到 200 秒時被逾時終止。事後檢查沒有留下程序。之後改成 Python 取樣器。
- 第二版在 Xvfb `:93` 上跑 `d-noshim`：
  - 150 個樣本，涵蓋 85 秒，平均 0.57 秒一個。
  - 兩個階段都跑完，沒有留下程序。
  - 輸出在 `smoke-input/`。

## 已知限制（先寫下）
- VmRSS 不一定包含驅動直接對應給程序的 GPU 記憶體，所以另外設了 `GROWTH_OUTSIDE_TREE`。
- 取樣間隔約 0.5–0.6 秒，短於這個時間的尖峰看不到。
- 只量一次。

## 補充 1（2026-12-21 18:07，run-01 之後、run-02 之前）

1. **run-01 的結果和預期不同**：`d-shim` 判為 `NO_GROWTH`，`submit_link=NOT_SUBMIT_LINKED`（r=−0.471）。
   - WebGL 以每秒 60 張跑完 30 秒，submit 從 64 增加到 2432，gpu 程序只多 3.9 MB，swap 反而少了 63 MB。
   - `d-noshim` 也是 `NO_GROWTH`。
   - 兩組都 `CMD_CAPTURED`，沒有自停。
2. 回頭比對 WEBGPU-BENCH-01：`w-full` 兩次被中止，都發生在第一個工作階段 `free`（`--disable-gpu-vsync --disable-frame-rate-limit`）載入 webgl 的時候；`cap` 段從來沒跑到。run-01 只測了正常限速，所以沒有重現。
   - 新的假設：增長要在不限速時才出現。
   - 這是看到 run-01 之後才形成的假設，照實標明。
3. 加兩組，規則與門檻不變：
   - `d-noshim-free`：`d-noshim` 加上上面兩個旗標（參考組）。
   - `d-shim-free`：`d-shim` 加上同樣兩個旗標，等於 WEBGPU-BENCH-01 `w-full` 的 `free` 工作階段。
   - 改動只有三處：`d-cell.sh` 依組名加旗標；`d-judge.py` 的組別清單加這兩組；`d-chain.sh` 用 `EB_ONLY="d-noshim-free d-shim-free"`、`EB_RUN=run-02`。
   - 判讀規則、自停門檻、取樣器都沒改。
   - 用新清單重跑 [`judge-control.txt`](judge-control.txt) 的輸入，只會多出兩行 `NOT_RUN`。
4. 判讀用 `d-judge.py run-01 run-02`。每組讀最後一個有它的目錄：前兩組來自 run-01，新兩組來自 run-02。

## 補充 2（2026-12-21 18:12，run-02 之後、run-03 之前）

1. **run-02 的結果**：兩組都提早自停，也都判成 `GROWTH_OUTSIDE_TREE`。輸出存在 [`judge-run-02.txt`](judge-run-02.txt)。
   - `d-shim-free`：webgl 開始後 10 秒，MemAvailable 少了 1921 MB，swap 只多 176 MB。gpu 程序的 RSS 只多 10 MB，fd 從 69 增加到 1190。`submit_link=SUBMIT_LINKED`（r=0.913，n=16）。
   - `d-noshim-free`：webgl 開始後 29 秒，MemAvailable 少了 1168 MB，swap 多 980 MB。
   - 兩組關掉瀏覽器後，MemAvailable 都回到 5.7 GB 以上，見 `END` 行。
   - 增長不在任何程序的 RSS 或 swap 裡，而且不限速時連沒有轉接層的組也會長。轉接層讓速度快了好幾倍。
2. 還沒回答的實用問題：WEBGPU-BENCH-01 的 `w-full` 從來沒跑到正常限速的 WebGPU，因為兩次都在 `free` 段就被中止了。所以「正常限速下，WebGPU 能不能真的在 Adreno 上出畫面」到現在都沒量過。這一題是看到 run-01、run-02 之後才加的，照實標明。
3. 再加兩組，都用正常限速：
   - `d-shim-webgpu`：`d-shim` 的設定，第二階段改成載入 `bench.html?w=webgpu`。
   - `d-noshim-webgpu`：`d-noshim` 的設定，第二階段做同樣的改動。
   - 第二階段的流程：載入後跑 12 秒，對最大的那個可見視窗拍內容區截圖（扣掉上方 100 px），再跑 18 秒，然後讀結果。做法和 WEBGPU-BENCH-01 相同，截圖統計工具 [`xwd_window_stats.py`](xwd_window_stats.py) 原樣複製過來。
4. **新判讀**（`d-judge.py` 的 `WEBGPU` 行）沿用 WEBGPU-BENCH-01 的規則，不另訂門檻：
   - `valid` 的條件：頁面回報 ok 且有 fps，而且內容區的 dominant < 0.95、colors ≥ 16。
   - `WEBGPU_ON_ADRENO` 的條件：`valid` 成立，adapter 的 vendor 含 qualcomm，而且不是 fallback。不符合就判 `WEBGPU_NOT_ON_ADRENO`。
   - 記憶體判讀沿用原規則。
5. 對照組 4–6 是在跑 run-03 之前加進 [`judge-control.txt`](judge-control.txt) 的，輸入放在 `judge-control-input/` 與 `judge-control-input-2/`：
   - 有畫面、adapter 是 qualcomm → `WEBGPU_ON_ADRENO`。
   - adapter 是 swiftshader fallback → `WEBGPU_NOT_ON_ADRENO`。
   - adapter 是 qualcomm，但內容區是空白 → `WEBGPU_NOT_ON_ADRENO`。
6. 執行：`EB_RUN=run-03 EB_ONLY="d-noshim-webgpu d-shim-webgpu"`。判讀用 `d-judge.py run-01 run-02 run-03`。
