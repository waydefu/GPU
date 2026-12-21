# WEBGPU-DIAG-01 — 結果（2026-12-21）

規則與兩份補充在 [`WEBGPU-DIAG-01-FREEZE.md`](WEBGPU-DIAG-01-FREEZE.md)，全部判讀在 [`judge.txt`](judge.txt)（`d-judge.py run-01 run-02 run-03`）。這是診斷，不是 gate qualification。所有測試都在 `:3`／`com.waydefu.x11gpu` 上跑；六組前後 Stable `:1` 的 `stable-before.json` 與 `stable-after.json` 都相同（pid 31125、版本 15）。沒有部署任何東西。

## 結論

1. **正常限速（每秒 60 張）時，記憶體完全不漲，有沒有轉接層都一樣。** 4 組都判 `NO_GROWTH`：`d-noshim`、`d-shim`、`d-noshim-webgpu`、`d-shim-webgpu`。
2. **不限速（`--disable-gpu-vsync --disable-frame-rate-limit`）時，記憶體在程序樹之外增長**，兩組都判 `GROWTH_OUTSIDE_TREE`，也都觸發自停。有轉接層時增長速度約快 5 倍。
3. **正常限速下，WebGPU 真的跑在 Adreno 上並畫出畫面**：`d-shim-webgpu` 判 `WEBGPU_ON_ADRENO`，adapter 是 `qualcomm/adreno-8xx`、不是 fallback，60.0 fps，內容區 dominant 0.7669、colors 11084。不用轉接層的 `d-noshim-webgpu` 掉到 swiftshader fallback，接著 `DEVICE_LOST`，內容區全空白。WEBGPU-BENCH-01 一直沒量到這一格，因為 `w-full` 每次都在 `free` 段就被中止。

## 六組

| 組 | 限速 | 頁面 | 判決 | MemAvailable 變化 | swap 變化 | gpu 程序 fd | 備註 |
|---|---|---|---|---|---|---|---|
| `d-noshim` | 正常 | webgl | `NO_GROWTH` | +116 | +73 | 68→71 | 59.99 fps |
| `d-shim` | 正常 | webgl | `NO_GROWTH`，`NOT_SUBMIT_LINKED` r=−0.471 | −134 | −63 | 69→91 | 59.99 fps；submit 64→2432 |
| `d-noshim-free` | 不限 | webgl | `GROWTH_OUTSIDE_TREE` | −1168 | +980 | 68→71 | webgl 開始後 29 秒自停（swap 增長） |
| `d-shim-free` | 不限 | webgl | `GROWTH_OUTSIDE_TREE`，`SUBMIT_LINKED` r=0.913 n=16 | −1921 | +176 | 69→1190 | webgl 開始後 10 秒自停（MemAvailable 3393）；submit 128→4032 |
| `d-noshim-webgpu` | 正常 | webgpu | `NO_GROWTH`；`WEBGPU_NOT_ON_ADRENO` | −172 | −41 | — | swiftshader fallback，`DEVICE_LOST`，空白 |
| `d-shim-webgpu` | 正常 | webgpu | `NO_GROWTH`；`WEBGPU_ON_ADRENO` | +79 | +44 | 69→102 | 59.99 fps；submit 64→3584 |

MemAvailable 與 swap 的單位是 MB，是整個工作階段的頭尾差，含 20 秒的空白頁階段。各程序種類的數字見 `judge.txt` 的 `KIND` 行。所有程序種類（含 X3）的 RSS＋swap 增長都在 43 MB 以內。

### 負載階段的下降速度（觀察，不是凍結指標）

從 webgl／webgpu 階段第一筆到最後一筆，MemAvailable 每秒下降：

| 組 | 每秒下降 |
|---|---|
| `d-shim-free` | 約 209 MB（8.3 秒內少 1745 MB） |
| `d-noshim-free` | 約 39 MB（26.8 秒內少 1044 MB） |
| `d-shim` | 不降，略升 |
| `d-shim-webgpu` | 不降，略升 |

這些速度是看過資料後用同一份取樣檔算的，計算方式寫在這段裡，`d-judge.py` 不輸出這項。

## 判讀與推論

- **已知（量到的）**：
  - 增長不在瀏覽器任何程序的 RSS 或 swap 裡，也不在 X3 的程序裡。
  - 瀏覽器一關，MemAvailable 就回來：`d-noshim-free` 收尾後是 5791 MB，`d-shim-free` 是 6060 MB。
  - 所以這些記憶體屬於瀏覽器那一側、但沒算在程序的 RSS 裡。
- **已知**：增長不是「每次 submit 漏一點」。
  - `d-shim` 在正常限速下 30 秒送了 2368 次 submit，記憶體沒漲。
  - `d-shim-free` 8 秒送了 3904 次，少了 1745 MB。
  - 決定性的差別是送出的速度，不是送出的總數。
  - `d-shim-free` 的 r=0.913 是 gpu 程序 RSS（只多 10 MB）和 submit 的相關，不代表 1.9 GB 的來源。
- **推論（沒有直接量到）**：
  - 最可能是驅動那一側配給 GPU 的記憶體在排隊累積。手機上的 GPU 記憶體透過 kgsl 驅動配置，只有被對應進程序時才算進 RSS。PRoot 裡讀不到 kgsl 的逐程序統計，所以這點沒有證實。
  - 不限速時，畫面產生得比顯示路徑消化得快，工作就排隊。
  - 轉接層用 eventfd 假裝 semaphore，可能讓等待提早放行，少了原本的回壓，所以排得更快。gpu 程序的 fd 在 8 秒內從 69 增加到 1190，和這個推論相符，但沒有證明。
- **對使用的意義（推論）**：
  - 一般網頁和瀏覽器預設都有垂直同步限速，走的是正常限速這條路，這次量到不漲。
  - 只有明確關掉 vsync 的跑分或測試才會走到不限速，而這種情況幾秒內就能吃掉 1–2 GB。

## 限制

- 每組只跑一次。
- 補充 1 和補充 2 都是看到前一輪資料後才加的假設與組別，凍結檔裡照實標明。判讀規則與門檻從 run-01 起就沒改過；補充 2 新增的 `WEBGPU` 判讀沿用 WEBGPU-BENCH-01 的規則。
- 我看過 `d-shim-webgpu` 的內容區截圖：方塊陣列轉到側面，和測試頁的圖形一致。這是看到資料後才加的觀察，不影響判決；截圖只留在手機本機。
- 取樣間隔約 0.5–0.6 秒，`d-shim-free` 的負載階段只有 16 個樣本。
- WebGPU 只測了 [`bench.html`](bench.html) 這一個頁面，沒有測真實的網頁或應用程式。轉接層（`/root/build/electron-probe/webgpu-shim/`）是研究用的試驗品，沒有進 repo，也沒有部署。

## 公開的子集

`run-01`、`run-02`、`run-03` 是手機本機資料的子集。排除的檔案與 WEBGPU-BENCH-01 相同：

- `raw-logcat.txt`、`*.json.raw`、`activity-threads.txt`、`x3-threads*`
- 截圖 `*.png`
- 位址空間保留紀錄 `vas-*.log`

`sha256sums.txt` 仍是完整的本地清單。對照組與輸入：

- [`judge-control.txt`](judge-control.txt)：輸入放在 `judge-control-input/`、`judge-control-input-2/` 與 `smoke-input/`。
- 每輪的判讀快照：[`judge-run-01.txt`](judge-run-01.txt)、[`judge-run-02.txt`](judge-run-02.txt)。
