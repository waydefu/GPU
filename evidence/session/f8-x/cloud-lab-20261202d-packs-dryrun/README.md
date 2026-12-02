# F8-X 雲端乾跑：DP-CA1B v3（`V2_DAEMON=f8d7`）與 DP-FCNG（2026-12-02，Opus，`CLOUD-x86_64-VM`）

> 雲端 x86_64 的乾跑，只驗證任務包流程與判讀程式，**不是手機實測，數值不能當效能結論**。替身與乾跑專用的覆寫，都記在各子目錄的 `dry-overrides.txt`／`dryrun-runner.diff`。

## `ca1b-f8d7/`：DP-CA1B runner v3，v2 臂使用 Rust `f8d7`
- **job 內容**：`f8d7` 以 `build-f8d7.sh` 預先建置，7／7 PASS（`f8d7.hardening.txt`）；允許清單是 job 內的 `out8/bin/proot-fast8`。client 由 `f8c4.c` 在 guest 內建置。
- **替身**：雲端的 proot 複本（標籤 `v5.1.107.92`＋01–09c，x86）與 `run-copy-l2s.sh`。
- **乾跑覆寫**：輪數縮小，見 `dry-overrides.txt`。
- **結果**：
  - runner 完整跑完，rc=0，孤兒 0。
  - 判讀器輸出 `GO`：v2/v1 p50 0.105、stop 0.023，G 類語意全部 PASS，應紅 v2x 照預期 FAIL。
  - 雲端數值沒有效能意義。
- **`invalid-attempt/`**：第一次 attempt 的雲端替身 `run-copy-l2s.sh` 少了 `"$@"`，PRoot 沒有收到指令，所有 guest 格都空跑。判 INVALID 並保留。原因是我參考原版腳本時，用 `cut` 截斷了顯示（見 `12-REJECTED-AND-FAILURES.md`）。

## `fcng/`：DP-FCNG 判讀驗證
這裡要驗的是判讀程式，所以 B 臂一律用替身（`mk.sh` 產生，`runall.sh` 執行）。chroot-ng 本身另以 ARM64 交叉編譯加 qemu 做部分功能驗證，見 `../cloud-lab-20261202e-chroot-ng-qemu/`。（本段原寫「雲端無法執行」，已依使用者指正更正。）

| 情境 | B 臂替身 | 預期 | 結果 |
|---|---|---|---|
| `aa` | 與 A 相同的 proot 複本 | NOT-PROMISING | **NOT-PROMISING**：W2 1.037、W3 0.994；相容性文字完全一致 |
| `mismatch` | `/usr` 改綁 `/usr/share` | INVALID | **INVALID**：W3、W4 的 OUT 不同 |
| `compatred` | `ulimit -f 0`，寫檔失敗 | NO-GO-COMPAT | **NO-GO-COMPAT** |
| `nested` | A＝PRoot 裡再套一層 PRoot，B＝單層 | PROMISING | **INVALID**：A 的相容性檢查卡在 `seq | head -1`，600 s 逾時，判讀器依規則拒絕。這是替身的問題，判讀行為正確 |

- PROMISING、INCONCLUSIVE 等方向另以 `dp-fcng-judge-selftest.py` 的合成資料驗證，6／6 正確（`judge-selftest.txt`）。
- `compatred`、`nested` 為了省時間，輪數覆寫為 2。
- **工具錯誤留痕**：第一批乾跑（未發布）有三個問題：`sed` 沒拿掉 `-xdev`；相容性檢查回報的是 `tr` 的結束碼；L2S 目錄放在 rootfs 外。三處都已修正，本目錄是最終版的重跑。
- **手機注意**：`PROOT_L2S_DIR` 要放在 rootfs 裡（`<job>/rootfs/.l2s`）。
- 這批乾跑之後，`dp-fcng-guest.sh` 又加了 gcc、go 兩項相容性檢查（依上游 STATUS.md 的實機驗證項目）。新版在 `../cloud-lab-20261202e-chroot-ng-qemu/` 以 qemu 執行過，語法與結果正常。判讀程式沒有改。
