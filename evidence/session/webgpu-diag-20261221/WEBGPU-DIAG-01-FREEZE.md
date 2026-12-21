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
