# WEBGPU-SOAK-01 — 凍結（2026-12-21，執行前）

WEBGPU-DIAG-01（`evidence/session/webgpu-diag-20261221/`，waydefu/GPU#292）量到：正常限速（每秒 60 張）下，WebGPU 加上 semaphore 轉接層時，gpu 程序的記憶體跟著 submit 次數增加，約每次 1 KB（`SUBMIT_LINKED` r=0.994），換算約每分鐘 10 MB。但有負載的時間只有約 20 秒，看不出會不會停下來。

使用者指定拿自己的 WebGPU 遊戲 <https://waydefu.github.io/webgpu-anime-game/> 跑長時間測試。本實驗只回答：

1. 正常限速下長時間跑真的 WebGPU 遊戲，記憶體會停在某個值，還是一直線性增長？停在多少？
2. 遊戲畫面是不是真的由 Adreno 畫出來？

這是診斷，不是 gate qualification，也不修任何東西。只在 `:3`／`com.waydefu.x11gpu` 跑，不碰 Stable `:1`。轉接層（`/root/build/electron-probe/webgpu-shim/`）是研究試驗品，不進 repo、不部署。

## 一組

| 組 | 設定 |
|---|---|
| `s-shim-game` | 與 WEBGPU-DIAG-01 `d-shim-webgpu` 相同的瀏覽器與旗標（Playwright Chromium 1228、轉接層 ICD、`libnopci.so`、ANGLE 走 Vulkan、正常限速，不加 `--disable-gpu-vsync --disable-frame-rate-limit`），第二階段改載入遊戲 |

- 不用轉接層的組不跑：WEBGPU-DIAG-01 `d-noshim-webgpu` 已經量到它掉到 swiftshader 再 `DEVICE_LOST`，不能當 GPU 對照。
- 腳本：[`s-chain.sh`](s-chain.sh) 呼叫 `evidence/session/gl/run-gl-bench.sh`（手機本機，KIND=cmd、MODE=C，沿用 WEBGPU-DIAG-01 的 APK 雜湊與畫面大小），由它在新開的 X3 上執行 [`s-cell.sh`](s-cell.sh)。
  - 開始前：MemAvailable 連續 20 秒 ≥ 4700 MB（最多等 600 秒），而且沒有殘留的 X3。
  - 逾時：cell 3300 秒，外層 3600 秒。
- 階段：`blank`（about:blank，20 秒），接著 `game`（遊戲網址，停在標題畫面、不輸入任何操作，**2700 秒＝45 分鐘**）。
- [`s-sample.py`](s-sample.py) 每 1.0 秒記一行，內容與 WEBGPU-DIAG-01 的取樣器相同（MemAvailable、swap、瀏覽器整棵程序樹與 X3 每個程序的 VmRSS、VmSwap、fd 數、轉接層最後的 submit 計數）。
  - 和 `d-sample.py` 只差兩處：間隔 0.5 → 1.0 秒；submit 計數改讀紀錄檔最後 8 KiB（紀錄每 64 次 submit 多一行，45 分鐘會變大）。
- 遊戲階段另外記：
  - 每 60 秒讀一次頁面自己的 `#fps` 文字（[`s-cdp.js`](s-cdp.js) `probe`），寫進 `<組>.probe.tsv`。
  - +60 秒在頁面裡 `requestAdapter({powerPreference:'high-performance'})`，讀法與 `bench.html` 相同（`ADAPTER` 行）。
  - +120、+300、+2670 秒各拍一次內容區截圖（規則同 WEBGPU-BENCH-01：最大的可見視窗、扣掉上方 100 px，統計工具 [`xwd_window_stats.py`](xwd_window_stats.py) 原樣複製）。
  - 開始時抓一次遊戲首頁的 sha256（`game-page.sha256`），記下當時跑的是哪一版。
- **自停**（照交接檔保留）：swap 比第一筆多 900 MB 以上，或 MemAvailable 低於 3400 MB，取樣器就寫下原因，腳本收掉瀏覽器，記為 `SELF_STOP`。執行器的 mem-guard（swap 增加 1536 MB、下限 3000 MB、X3 上限 3072 MB）照舊。

## 判讀（[`s-judge.py`](s-judge.py)，與本檔一起提交）

時間軸 t＝離 `game` 階段第一筆樣本的秒數。

| 區段 | 範圍 | 用途 |
|---|---|---|
| 暖機 | 0 ≤ t < 300 | 不判（載入、編譯 shader、遊戲自動調解析度） |
| 前段 | 300 ≤ t < 1500（20 分鐘） | 只報斜率，對照用 |
| **後段** | 1500 ≤ t ≤ 2700（20 分鐘） | **判決用** |

每筆樣本算三個量：`gpu`＝gpu 程序的 VmRSS＋VmSwap（MB）；`tree`＝除了 X3 以外整棵瀏覽器程序樹的 VmRSS＋VmSwap（MB）；`fds`＝gpu 程序開著的 fd 數。斜率是該區段所有樣本的最小平方法直線，單位「每分鐘」。

1. **涵蓋**：最後一筆 game 樣本早於 t＝2670，或後段少於 600 筆 → `INCOMPLETE`。
2. **負載**：後段切成 4 個 300 秒的區塊，每塊的 submit 增加速度都要 ≥ 每秒 10 次 → `LOAD_OK`；否則 `INVALID_NO_LOAD`。用意：遊戲如果停止繪圖，記憶體當然不會長，這種「停下來」不能算數。
3. 只有涵蓋 ok 而且 `LOAD_OK` 時才給記憶體判決，否則全部是 `null`：

| 判決 | 依據 | 停住 | 慢慢長 | 線性增長 |
|---|---|---|---|---|
| `GPU_MEM`（主判決） | 後段 gpu 斜率 | `PLATEAU` < 0.5 MB/分 | `SLOW_GROWTH` < 2.0 | `LINEAR_GROWTH` ≥ 2.0 |
| `TREE_MEM` | 後段 tree 斜率 | `PLATEAU` < 1.0 MB/分 | `SLOW_GROWTH` < 4.0 | `LINEAR_GROWTH` ≥ 4.0 |
| `GPU_FDS` | 後段 gpu fd 斜率 | `FD_FLAT` < 0.5 個/分 | — | `FD_GROWTH` ≥ 0.5 |
| `SYSTEM`（次要） | 後段 MemAvailable 斜率 | — | — | ≤ −10 MB/分 `SYSTEM_DRIFT`，否則 `SYSTEM_STEADY` |

   - 門檻的來由：WEBGPU-DIAG-01 的速度約 10 MB/分。0.5 MB/分＝每小時 30 MB，低於它當作停住；2.0 MB/分＝每小時 120 MB，是原速度的五分之一。`tree` 含 renderer 的 JS 回收鋸齒，門檻放寬一倍。
   - `SYSTEM` 只是次要：手機上同時有其他工作（其他會話），MemAvailable 會被它們影響；而且 GPU 記憶體在 kgsl 驅動那側，PRoot 與 ADB shell 都讀不到（2026-12-21 試過 `/sys/class/kgsl/kgsl/page_alloc` 與 `proc/`，兩邊都 Permission denied），所以「程序樹以外」的增長只能從這一項間接看。
4. **停在多少**：報 gpu 與 tree 在暖機結束（240 ≤ t < 300）與最後 300 秒的中位數，以及 fd、MemAvailable、swap、submit 的頭尾值。
5. **畫面在 Adreno 上**（`WEBGPU` 行）：三個條件都成立才判 `WEBGPU_ON_ADRENO`，否則 `WEBGPU_NOT_ON_ADRENO`。
   - `ADAPTER` 的 vendor 含 qualcomm，而且 fallback 是 false。
   - `end` 截圖的 dominant < 0.95 且 colors ≥ 16（同 WEBGPU-BENCH-01 的有畫面規則）。
   - 後段讀到的 `#fps` 數字中位數 ≥ 30。
6. 執行器沒有 `CMD_CAPTURED` 時照樣讀取樣檔，判決前標明狀態。`SELF_STOP` 本身就是資料：照上面的規則判（通常會落在 `INCOMPLETE`），再另外報到停下為止的斜率當觀察。
7. **補跑**：mem-guard 中止、瀏覽器沒起來、或 `INCOMPLETE`／`INVALID_NO_LOAD` 的原因是外部的（例如別的會話把 MemAvailable 壓到 3400 以下而自停、螢幕被切走），可以補跑一次，補跑前先在本檔寫補充說明原因。判讀規則與門檻不因補跑而改。

## 事先寫下的預期（假設，不是判準）

- 交接時的推測是「會停下來」或「一直長」各有可能：WEBGPU-DIAG-01 的增長在 submit 停止後就停了，但負載期間是線性的。沒有偏好的預期，兩者都照規則判。
- `WEBGPU_ON_ADRENO`：WEBGPU-DIAG-01 的 `d-shim-webgpu` 用同一套設定在 `bench.html` 上是 `WEBGPU_ON_ADRENO`；遊戲可能要求更多 WebGPU 功能，拿不到時會顯示錯誤畫面，那就判 `WEBGPU_NOT_ON_ADRENO`。

## 應該要紅的對照組

[`judge-control.txt`](judge-control.txt)：在任何 `:3` 執行之前，由 [`s-make-controls.py`](s-make-controls.py) 產生 8 組合成資料（每 1.5 秒一筆、固定亂數種子，可逐位元重現，所以不公開輸入檔，只記每組 `mem.tsv` 的 sha256），再用 `s-judge.py` 判。8 組全部符合預期（`CONTROLS_ALL_PASS`）：

| 組 | 合成內容 | 應判 |
|---|---|---|
| c1 | gpu 每分鐘線性 +10 MB（WEBGPU-DIAG-01 的速度） | **`LINEAR_GROWTH`**（應紅） |
| c2 | 前 3 分鐘 +30 MB 後持平，±2 MB 雜訊，tree 有 ±20 MB 鋸齒 | `PLATEAU`（不能誤判紅） |
| c3 | gpu 每分鐘 +1 MB | **`SLOW_GROWTH`** |
| c4 | 記憶體持平，但 t＝1800 起 submit 停止 | **`INVALID_NO_LOAD`**，記憶體判決 null（停止繪圖造成的持平不能過） |
| c5 | 只到 t＝1500 | **`INCOMPLETE`** |
| c6 | adapter 是 swiftshader fallback | **`WEBGPU_NOT_ON_ADRENO`** |
| c7 | gpu fd 每分鐘 +2 | **`FD_GROWTH`** |
| c8 | adapter 是 qualcomm，但 `end` 截圖空白 | **`WEBGPU_NOT_ON_ADRENO`** |

## 試跑（計畫，在本檔提交之後、`:3` 正式執行之前）

- 在 Xvfb `:93` 上用 `GAME_S=180` 直接跑 `s-cell.sh` 一次（沒有 X3），只檢查管線：瀏覽器起得來、遊戲載入、`probe`／`ADAPTER` 有值、submit 計數有讀到、沒有殘留程序。Vulkan 在 Xvfb 上不送畫面，截圖與記憶體數字不拿來判讀。
- 試跑要是暴露腳本錯誤，修正前先在本檔寫補充；判讀規則與門檻不改。

## 已知限制（先寫下）

- 只跑一次、45 分鐘。比 45 分鐘更長的行為（例如幾小時後才出現的增長）量不到；判出 `PLATEAU` 只代表這 20 分鐘的後段停住。
- 停在標題畫面、不操作；真的玩的時候場景與負載不同。
- VmRSS 不一定包含驅動直接對應給程序的 GPU 記憶體；kgsl 的統計讀不到，只能看 `SYSTEM`。
- 遊戲會依幀時間自動調解析度（頁面的畫質分級），負載可能在暖機期間變動；這是遊戲本身的行為，照實記錄。
- 遊戲從 GitHub Pages 載入，版本以 `game-page.sha256` 為準。

## 公開的子集（照 WEBGPU-DIAG-01）

不公開：`raw-logcat.txt`、`*.json.raw`、`activity-threads.txt`、`x3-threads*`、截圖 `*.png`、位址空間保留紀錄 `vas-*.log`、對照組的合成輸入。`sha256sums.txt` 仍是完整的本地清單。

## 補充 1（2026-12-21，Xvfb 試跑之後、任何 `:3` 執行之前）

1. **Xvfb `:93` 試跑的結果**（`GAME_S=180`，只看管線）：
   - 瀏覽器起得來，`INFO` 是 ANGLE Vulkan／Adreno 840，遊戲頁載入成功，`probe` 每 60 秒有值，結束後沒有殘留程序。
   - 但遊戲 180 秒都停在「準備中」：`#fps` 一直是「—」，gpu 程序的轉接層紀錄沒有任何 tick（submit 少於 64 次），`ADAPTER` 呼叫 25 秒逾時（`cdp_timeout_25s`）。
   - 為了分辨是遊戲還是 Xvfb 的問題，在同一個 Xvfb 上用同樣旗標開 WEBGPU-DIAG-01 的 `bench.html?w=webgpu`：一樣拿不到結果（`ok:false, frames:0`），`requestAdapter` 一樣 25 秒逾時。這個頁面在 WEBGPU-DIAG-01 的 `:3` 上是 `WEBGPU_ON_ADRENO`。
   - 推論：Xvfb 上的 WebGPU adapter 要求不會完成，問題不在遊戲；但沒有在 `:3` 上證實遊戲能起來。
   - 該瀏覽器（pid 20109，`--user-data-dir=.../wd/smoke2/profile`）以 SIGTERM 結束，沒有殘留。
2. 因此在正式執行前，加一次 **`:3` 管線試跑**：用 `s-chain.sh` 原樣、只把 `GAME_S` 設成 180、`EB_RUN=trial-01`。
   - 目的只有一個：確認遊戲在 `:3` 上離開「準備中」、submit 有在增加、`ADAPTER` 有值。
   - 試跑資料**不判讀**：180 秒全在暖機區段（t < 300），`s-judge.py` 只讀 `run-01`。
   - 試跑要是一樣卡在「準備中」，就不跑 45 分鐘，直接照判讀規則記 `WEBGPU_NOT_ON_ADRENO`／`INVALID_NO_LOAD` 的原因並結案。
3. `s-chain.sh` 改一處：把 `GAME_S` 傳給 cell（預設仍是 2700），其餘不動。判讀規則、門檻、取樣器都沒改。

## 補充 2（2026-12-21 20:46，`:3` 管線試跑之後、正式執行之前）

- `trial-01`（`GAME_S=180`）`CMD_CAPTURED`，遊戲在 `:3` 上離開「準備中」：
  - `ADAPTER` 是 `qualcomm/adreno-8xx`，fallback false；+120 與 +180 秒的內容區截圖 colors 都超過 10 萬，畫面是遊戲的電車車廂標題畫面（截圖只留在手機本機）。
  - 頁面自己的 `#fps` 讀到 48、46（每 60 秒一次）；submit 計數持續增加。
  - Stable `:1` 的 `stable-before.json` 與 `stable-after.json` 相同（pid 31125、版本 15）；結束後沒有殘留的瀏覽器程序。
- 記憶體數字沒有拿來判讀（180 秒全在暖機區段）。正式執行用 `EB_RUN=run-01`，`GAME_S` 用預設 2700。規則、門檻、腳本都沒再改。
- 觀察：遊戲在這個設定下自報約 46–48 fps，不是 60；判讀的 fps 門檻是 ≥ 30，不受影響。
