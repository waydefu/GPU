# 熱路徑去 ptrace｜第 3 刀：檔案不存在時自己回 ENOENT（2026-12-01 晚）

> 接續 [`PTRACE-HOTPATH-STEP1-20261201.md`](PTRACE-HOTPATH-STEP1-20261201.md)（第 1、2 刀，已發布不再修改）。資料在 [`ptrace-step1c-20261201/`](ptrace-step1c-20261201/)（`sha256sums.txt`）。仍是隔離原型：只改 `libf8fp.c`，PRoot 補丁沒變（10–14），現役 `out8/` 沒動。

## 為什麼
第 2 刀之後，交回 PRoot 的主因是「找不到」（`fallback-reasons-before-*.txt`，測試版函式庫逐項計數）：

| 工作 | 主要原因 | 次數 |
|---|---|---|
| `git grep` | git 用 `open(O_NOFOLLOW)` 探每個目錄的 `.gitattributes` | 585 |
| `git status` | 同上 191 次；stat 找不到 22 次 | 213 |
| python import | stat 找不到 | 60 |
| node require | statx 找不到 | 735（另有 pnpm 連結 498、`.l2s` 開檔 385，不在這一刀） |

## 怎麼做
`resolve()` 開 `O_PATH` 得到 `ENOENT` 時，交給 `missing()`，三個條件都成立才直接回 ENOENT，否則照舊交回 PRoot：
1. 名稱本身不是任何 bind 的上層目錄。PRoot 會讓這些目錄存在：平常是在 rootfs 裡建佔位目錄，rootfs 不可寫時改用臨時 glue rootfs。
2. 父目錄用 `O_PATH|O_DIRECTORY` 開得起來，而且 readlink 讀回的就是它的字面 host 路徑，代表路上沒有連結、也沒有 bind。
3. 在父目錄裡用 `fstatat(…, AT_SYMLINK_NOFOLLOW)` 查最後一個名字，也是 `ENOENT`。如果查到它其實是個連結，PRoot 可能走得到，就交回。

這個答案套用在 stat／lstat／fstatat／statx、open 系列（現在也接受 `O_NOFOLLOW`；物件存在時仍交回，因為讀回的旗標會不同）、`opendir`、`fopen`。自答用的特殊值是 -4096，落在核心錯誤碼範圍外，避免和真正的 `-ENOENT` 混淆（opus 建議）。

## 效能（同一輪交錯量 5 次，中位數 ms；`perf3-interleaved.json`）
PRoot、上一刀、這一刀三者輪流跑，機器負載相同：

| 工作 | PRoot | 上一刀 | 這一刀 | 這一刀省下 | 對 PRoot |
|---|---|---|---|---|---|
| `git grep` | 652.1 | 160.3 | 85.5 | −47% | 4.1× → **7.6×** |
| `git status` | 433.9 | 69.5 | 49.6 | −29% | 6.2× → **8.8×** |
| node require | 609.0 | 553.2 | 459.4 | −17% | 1.10× → **1.33×** |
| python import | 170.6 | 94.1 | 84.1 | −11% | 1.8× → **2.0×** |
| 走訪＋lstat | 975.3 | 84.9 | 78.3 | −8% | 11.5× → **12.5×** |

- 被攔次數（`-v 5` 計數，`counts.json`）：`git grep` 738 → 148、`git status` 474 → 283、node 2793 → 2018、python 363 → 304、走訪 97 → 77。
- 機器負載這段時間變輕，PRoot 基準比第 2 刀報告時快很多（`git status` 755 → 434 ms），所以倍數要拿同一輪的數字比。`perf-noisy-run.json` 那輪雜訊大，只留作紀錄。

## 驗證
- **stat 差異**：124 組，0 差異。新增的「不存在」情況包括：
  - 經過指向 `/` 的連結（`toroot/usr`）、經過指向 Ubuntu 絕對路徑的連結
  - bind 底下、上層目錄也不存在、結尾斜線
  - `/storage`、`/linkerconfig`、`/mnt` 等 bind 的上層目錄底下
- **開檔／讀目錄差異**：146 組，0 差異。
- **glue 測試**：另開一個 PRoot 實例，額外掛兩個 bind。
  - `/fpglue/a/b`：佔位目錄型。
  - `/fpro/a/b`：`/fpro` 唯讀，PRoot 只能改用臨時 glue，因此 `/fpro/a` 在 guest 裡存在、磁碟上沒有。
  - stat 與開檔都是 0 差異。
- **紅色對照**：新增 3 組全紅，原有的 22 組也全紅。
  - 拿掉父目錄驗證：`toroot/usr` 轉紅。
  - 拿掉最後一層連結檢查：`tobind`、`abs-file-link` 轉紅。
  - 拿掉 bind 上層檢查：glue 測試的 `/fpro/a` 轉紅。
  - `mut-nofollow` 隨新的 `O_NOFOLLOW` 處理改寫後轉紅。
- **其他**：
  - 審查案例 0 個非預期結果。
  - 現役 fast9+09c 對 `proot-fp`（兩邊都不掛函式庫）0 差異。比對 `/tmp` 時連目錄區塊數一起忽略，因為其他會話會寫入 `/tmp`。
  - 相容性 9 項相同。
  - Electron 沒崩潰，走快速通道的次數 822 → 1439。
- **opus 審查**：沒有 blocker、major、minor。另外實測 33 組刁鑽情況，0 差異，包括：
  - 父目錄權限 000、100、600
  - 名稱長 255 位元組
  - 經過 `$PREFIX` 那個 bind 的 cwd 與 dirfd
  - 以佔位目錄當 cwd
- 修改 `FP_ENOENT` 的值之後，整套回歸重跑：`reg-enoent-final.log`。

## 限制與下一步
- 已知窗口：readlink 驗證父目錄與 `fstatat` 之間，若有人刻意把父目錄移走、換成連結、再刪掉名字，可能得到一個從未在同一瞬間成立過的 ENOENT。PRoot 自己從路徑轉換到真正 syscall 之間也有同類窗口。
- 沒驗證：`PROOT_DONT_POLLUTE_ROOTFS`、casefold 目錄、並行壓力、長時間 soak。
- 測試 fixture：rootfs 根目錄下留著一個空的唯讀目錄 `/fpro` 供 glue 測試使用。安全檢查不允許自動刪除根目錄層級的目錄，要不要刪由使用者決定。
- 下一刀：
  1. Node 的 pnpm 連結（498 次路徑不符）與 `.l2s` 硬連結（385 次開檔、263 次 statx）。
  2. python 的 `getcwd`（70 次）。
  3. readlinkat。
