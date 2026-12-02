# DP-FCNG：fake-chroot-ng 對 proot-fast8 複本（2026-12-02，手機本機）

- 依據：`15-HANDOFF-PHONE-20261202.md` 步驟 3、`device-packs/README.md` DP-FCNG 節；任務包取 main `d20f438`。
- 授權：使用者在本會話同意步驟 3 並指定「裝 git 和 gcc」；後續決定見下面各節的原話。**研究用，不授權以 chroot-ng 取代 PRoot，也不是任何部署。**
- 執行者：Claude Opus 5.5（手機本機 Claude Code 會話）。

## 判決：A2 **`INCONCLUSIVE`**（`A2/fcng-summary.txt`）

| 工作負載 | A（proot-fast8 複本）中位數 | B（chroot-ng）中位數 | B/A（逐輪中位數） | 判讀 |
|---|---|---|---|---|
| W1 啟動 `/bin/true` ×20 | 1119.5 ms | 935.0 ms | 0.862 | 只報告 |
| **W2 exec 迴圈 300 次** | 665.5 ms | 890.0 ms | **1.449** | 門檻 ≤ 0.5（PROMISING）／≥ 0.8（NOT） |
| **W3 `find /usr`** | 213.0 ms | 114.5 ms | **0.53** | 同上 |
| W4 讀 3000 檔 | 76.5 ms | 61.5 ms | 0.818 | 只報告 |
| W5 git（200 檔 add＋20 次 status） | 1116.5 ms | 542.5 ms | 0.512 | 只報告 |

- 6 輪 ABBA，每臂每個工作負載 12 個樣本，全部 rc 0；W2–W5 的 OUT 在 A、B 完全相同。
- 相容性 15 項 A、B 完全相同（含 hardlink、symlink、pipe、`id -u`=0、git 2.49.1、gcc 編譯）。
- **讀法**：路徑類的工作（W3 stat 走訪、W5 git）chroot-ng 約快 2 倍；**exec 密集的 W2 反而慢約 45%**（chroot-ng 每次 exec 都要以自己的 userland ELF 載入器重新載入）。W2 與 W3 方向相反，依 FREEZE §B 判 INCONCLUSIVE。
- 條件：效能模式關閉；開跑前熱點連續 60 s < 65 °C，預檢峰值 68.3／70.6 °C；執行中 CPU 最高 70.2 °C、電池最高 39.0 °C；guard 沒有中止。Stable `:1` 與現役雜湊前後一致；沒有殘留程序。

## 準備（`prep/`）

- chroot-ng：`git fetch --depth 1` App Installer 固定的 `a41aa92e…`，`rev-parse HEAD` 相符；`make CC=clang -j8`（clang 21.1.8），`build/chroot-ng` sha256 `e30927e5…dede`。
- **安裝前驗收通過**：`--probe` 同時有 `LIKELY VIABLE` 與 `filter RET_ERRNO WORKS`（`probe.txt`）；兩臂都能在 job rootfs 跑 `/bin/true`（rc 0）。
- rootfs：Alpine 3.22.8 aarch64 minirootfs（sha256 `36091efa…bca4`，與雲端相同），Termux 原生解壓。經 A 臂 `apk add git gcc musl-dev`：git 2.49.1、gcc 14.2.0、musl-dev 1.2.5、binutils 2.44。
- **相容性發現：PRoot 與 chroot-ng 的 link2symlink 格式不互通。** PRoot 把硬連結存成指向**主機絕對路徑**（`<job>/rootfs/.l2s/…`）的符號連結；chroot-ng 把絕對連結解析在 guest 根目錄內，所以在 B 下 `gcc: not found`（`prep2.out`）。凍結前把 42 個這類連結換成一般檔案副本（`prep3.sh`、`l2s-converted.txt`），之後兩臂都正常。**含意**：App Installer 那種在同一份日常 rootfs 上切換 `PRUN_RUNTIME` 的用法，PRoot 下建立的硬連結在 chroot-ng 下會失效（反方向未測）。
- 兩個包裝的差異（FREEZE §0 逐項寫明）：B 的 `/proc` 是 chroot-ng 的模擬、`/dev` 是白名單（A 直接綁主機）；guest 環境兩邊完全相同。B 沒用 `-R`。

## 事件：上游測試期間整機重啟（OBSERVED，原因未證實）

- 上游 `make test`（Termux 原生，只做記錄）16:04:13 開始，log 停在 16:04:18 的 M5b，前 143 項都 ok；尾端是 NUL（資料未落盤）。手機約 16:06:28 開機。
- ADB（lane 5038，唯讀）查到：開機原因只寫 `reboot`（不是 `kernel_panic`／`watchdog`）；16:04:15 的 tombstone 是 M3 **故意**做的堆疊溢位測試（`recurse overflow`，預期 SIGSEGV）；16:04:17 另一個 tombstone 檔已損毀、解不開（與未落盤一致）；pstore 沒有權限讀（`reboot/`）。
- 使用者選擇單獨重跑 M5b 一次並要求留證據：每行 fsync 的 log、每秒心跳、ADB logcat 串流。結果 **248 通過、0 失敗、4 略過，沒有重啟** → `NON-REPRODUCED`（`m5b-repro/`）。完整套件沒有重跑（使用者選擇直接計時）。
- 之後 A1、A2 計時期間（共約 3 分鐘 chroot-ng 負載）也沒有重啟。

## Attempt 一覽

| attempt | FREEZE | 結果 |
|---|---|---|
| A1 | `7c87683e…28e4` | **INVALID（基礎設施，溫度中止）**：16:23:01 第 2 輪 B 臂 W2 時熱點 91.5 °C。之後查明是手機重啟後「效能模式」被打開（A2 的第一次預檢在 38–44 °C 的低溫下仍衝到 92.6 °C，`A2/preflight-fail-perfmode-1637.txt`）。判決保留。 |
| A2 | `55dbf4bb…8b3c` | **INCONCLUSIVE**。使用者關掉效能模式後自動監看、預檢、開跑。第一次啟動因 ADB 未連線，在 runner 之前被拒（`A2/refused-1658-launch.out`），沒有產生資料；開回無線偵錯後以同一份 FREEZE 開跑。 |

A2 的 rootfs、chroot-ng、`out8` 都是 A1 準備好的複本（逐檔雜湊相同）。

## 對 D1 的含意

D1（派送）與 chroot-ng（執行環境）互補。本包顯示 chroot-ng 對路徑類工作有約 2 倍的優勢，但 exec 密集的工作反而變慢，且有一次原因未明的整機重啟紀錄。要不要再測（例如 `-R` 改寫模式、上游較新版本、完整套件重現），由使用者決定；任何結果都不授權取代 PRoot。
