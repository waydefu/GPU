# WEBGPU-SOAK-01 — 結果（2026-12-21）

規則與兩份補充在 [`WEBGPU-SOAK-01-FREEZE.md`](WEBGPU-SOAK-01-FREEZE.md)，判讀輸出在 [`judge.txt`](judge.txt)（`s-judge.py run-01`）。這是診斷，不是 gate qualification。只在 `:3`／`com.waydefu.x11gpu` 跑；`run-01` 與 `trial-01` 前後 Stable `:1` 的 `stable-before.json` 與 `stable-after.json` 都相同（pid 31125、版本 15）。轉接層沒有部署，現役工具沒有改。

## 結論

1. **記憶體停住了**：`GPU_MEM=PLATEAU`、`TREE_MEM=PLATEAU`、`GPU_FDS=FD_FLAT`、`SYSTEM=SYSTEM_STEADY`。涵蓋 ok、`LOAD_OK`。
   - 後段（第 25–45 分鐘）斜率：gpu 程序 −0.42 MB/分、整棵瀏覽器程序樹 −2.46 MB/分、gpu fd 0.00 個/分、MemAvailable +4.99 MB/分。
   - 停在：gpu 程序約 **118 MB**（最後 300 秒中位數；暖機結束時 176 MB），整棵程序樹約 **745 MB**（暖機結束時 1071 MB），gpu fd 123。
   - 這 45 分鐘送了 397,376 次 submit（64 → 397,440），後段每 5 分鐘的速度 142–151 次／秒。
2. **畫面真的由 Adreno 畫出來**：`WEBGPU_ON_ADRENO`。adapter `qualcomm/adreno-8xx`、fallback false；+120、+300、+2670 秒三張內容區截圖的 colors 都在 10 萬以上（dominant ≤ 0.006）。
   - 遊戲自己顯示的幀率：後段中位數 **46 fps**（19 次讀值，範圍約 40–60），不是穩定 60。
3. WEBGPU-DIAG-01 量到的「每次 submit 約 1 KB」沒有一直持續下去。照那個比例，397,376 次 submit 應該多出約 390 MB；實際上 gpu 程序整個工作階段的 VmRSS＋VmSwap 最高約 177 MB，最後約 118 MB（推論，見下方限制）。

## 每 5 分鐘的中位數（觀察，看過資料後算的，不是凍結指標）

| 遊戲時間 | gpu 程序 MB | 程序樹 MB | gpu fd | MemAvailable MB | swap 用量 MB |
|---|---|---|---|---|---|
| 0–5 分（暖機） | 176.9 | 1073.8 | 122 | 4325 | 9078 |
| 5–10 | 175.6 | 1055.3 | 123 | 4125 | 8722 |
| 10–15 | 166.2 | 897.8 | 123 | 4063 | 9215 |
| 15–20 | 134.9 | 829.5 | 123 | 4004 | 9140 |
| 20–25 | 132.6 | 823.7 | 123 | 4082 | 9369 |
| 25–30 | 125.1 | 787.6 | 122 | 3977 | 9282 |
| 30–35 | 122.1 | 760.1 | 123 | 3970 | 9165 |
| 35–40 | 119.8 | 754.8 | 123 | 4024 | 9264 |
| 40–45 | 118.4 | 744.9 | 123 | 4016 | 9509 |

## 判讀與推論

- **已知（量到的）**：負載一直在（submit 每秒 140 以上、畫面有內容、fps 在 40–60），記憶體在後段沒有往上走，gpu fd 從第一個 5 分鐘起就停在 122–123。
- **觀察**：程序的 VmRSS＋VmSwap 反而往下掉（gpu 程序 177 → 118 MB）。同一時間整機 swap 多了約 700 MB、MemAvailable 在 4.0–4.3 GB 之間，手機上同時有許多其他程式（多個 Claude 會話）在跑。
- **推論（沒有直接量到）**：往下掉最可能是記憶體吃緊時，作業系統把程序對應的檔案頁（程式庫、字型等）丟掉；這種頁不會進 swap，所以 RSS＋swap 變小。這次沒有分開記錄匿名記憶體（`RssAnon`）與檔案頁（`RssFile`），所以「檔案頁被丟掉的同時，匿名記憶體有小量增加」這個可能性無法完全排除。
  - 但量級可以排除：如果 WEBGPU-DIAG-01 的速度（約每分鐘 10 MB、每次 submit 約 1 KB）持續 45 分鐘，gpu 程序要多出約 390 MB；gpu 程序全部（含檔案頁）最高才 177 MB，丟掉檔案頁也藏不下這麼多。
- **推論**：WEBGPU-DIAG-01 那 20 秒看到的增長，比較像開始繪圖時的一次性配置（暖機期），不是每次 submit 都留下的漏失。

## 對使用的意義（推論，決定由使用者做）

- 以正常限速跑真的 WebGPU 遊戲 45 分鐘，記憶體沒有一直長，停在 gpu 程序約 120 MB、整個瀏覽器約 750 MB。就記憶體來說，沒有看到阻擋轉接層做成日常工具的問題。
- 但幀率是 40–60 fps（中位數 46），不是穩定 60；這次沒有拿沒有轉接層的 GPU 版本比較，因為沒有轉接層時會掉到 swiftshader 再 `DEVICE_LOST`，根本畫不出來。

## 限制

- 只跑一次 45 分鐘，停在標題畫面、沒有操作。更長時間（幾小時）或真正遊玩時的行為沒量。
- `RssAnon`／`RssFile` 沒有分開記錄；kgsl 驅動那側的 GPU 記憶體讀不到（PRoot 與 ADB shell 都 Permission denied），只能從 `SYSTEM`（MemAvailable 斜率）間接看，而它同時受其他程式影響。
- 第一次排隊時（`chain-run-01-skip1.log`），MemAvailable 在 600 秒內沒有連續 20 秒 ≥ 4700 MB，cell 沒有開始（`CELL_SKIP`，沒有建立 `run-01`，不算消耗）；第二次排隊等 49 秒就開始。
- 執行器的 mem-guard 沒有觸發，取樣器沒有自停（`SELF_STOP` 沒出現）。
- 遊戲版本：開始時首頁的 sha256 是 `a25e6b70…6979576`（`run-01/s-shim-game/game-page.sha256`）。

## 公開的子集

`run-01`、`trial-01` 是手機本機資料的子集，排除 `raw-logcat.txt`、`*.json.raw`、`activity-threads.txt`、`x3-threads*`、截圖 `*.png`、位址空間保留紀錄 `vas-*.log`。`run-01` 的轉接層紀錄 `shim-31747.log`（1.27 MB，超過推送掃描的大小上限）只公開節錄 `shim-31747.excerpt.log`（非 tick 行、每 64 行 tick 取一行、最後一行，檔頭記完整檔的 sha256）；判讀不讀這個檔，submit 計數在 `mem.tsv` 裡。`sha256sums.txt` 仍是完整的本地清單。`trial-01` 是補充 1、2 寫的管線試跑，不判讀。
