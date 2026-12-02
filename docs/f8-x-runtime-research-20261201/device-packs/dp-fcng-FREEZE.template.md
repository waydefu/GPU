# DP-FCNG FREEZE（範本；fake-chroot-ng 對 proot-fast8 複本，研究用）
# 在看到任何 DP-FCNG 資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 dp-fcng-judge.py 依本檔計算。

日期：
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：效能模式＝關（burst-probe 預檢兩次峰值皆 < 85 °C，數值：　　）；Stable `:1` PID＝（記錄，結束時再核對不變）
本次 attempt 編號：

## 0. 準備紀錄（凍結前完成；全部只在 job 目錄內）
- fake-chroot-ng 來源：`https://github.com/sylirre/fake-chroot-ng`，commit＝（完整 sha）。
  - 預設用 App Installer 固定的 `a41aa92e183adbb7806f269369393f229ccdba52`（v1.1.0 之後 70 commit，2026-10-04）。
  - 若改測上游較新的版本（例如 `869c42b…`，v1.6.0），寫明原因；兩個版本分開 attempt。
  - 取得方式照 App Installer：`git init` → `git fetch --depth 1 <repo> <commit>` → `git checkout FETCH_HEAD`，再核對 `rev-parse HEAD`。
  - 建置：`make CC=clang -j$(nproc)`，產物 `build/chroot-ng`。記錄 clang 版本與建置紀錄。
- 安裝前驗收（凍結前完成；任一不過 → 記為 NO-GO-COMPAT，不開跑計時）：
  - `chroot-ng --probe` 同時有 `LIKELY VIABLE` 與 `filter RET_ERRNO WORKS` 兩行。`LIKELY VIABLE` 只看核心與 execmem，seccomp 要另外看。
  - `chroot-ng <job>/rootfs /usr/bin/true`（或 `/bin/true`）rc=0。
  - probe 全文存成 `probe.txt`。
- rootfs 來源：tarball 路徑＝　　sha256＝　　；解壓方式＝。
  - 建議先用 Alpine aarch64 minirootfs：上游在 Android 實機驗證過的就是 Alpine。
  - 也可以用 proot-distro 下載快取的 ubuntu tarball，以 job 內 proot 複本 `-0 --link2symlink` 解壓。
  - `PROOT_L2S_DIR` 放在 `<job>/rootfs/.l2s`。
- rootfs 內額外安裝的套件（若有，例如 git）：清單與版本＝
- `run-A.sh`／`run-B.sh`：兩者的 rootfs、bind（/proc、/dev、`<job>/work`→`/work`）、cwd（/work）、環境（`env -i`＋相同 PATH／HOME／LC_ALL）、假 root 選項是否相同＝（逐項說明；不同處要寫出原因）

FCNG_BIN=（chroot-ng 執行檔，相對 job 的路徑，例：fcng/build/chroot-ng）

## A. 參數與門檻
FCNG_ROUNDS=6               # ABBA 輪數（奇數輪 A B B A，偶數輪 B A A B）
FCNG_ROUNDS_MIN=6           # 完整輪數少於此值 → INVALID
FCNG_TRUE_N=20              # W1：每格啟動 /bin/true 的次數
CELL_TIMEOUT_S=600
FCNG_PROMISING_MAX=0.5      # W2 與 W3 的 B/A 中位數都 ≤ 此值 → PROMISING
FCNG_NOT_PROMISING_MIN=0.8  # W2 與 W3 的 B/A 中位數都 ≥ 此值 → NOT-PROMISING

## B. 判讀（先寫死，與 dp-fcng-judge.py 相同）
- **INVALID**：A 的任何計時格失敗；任一工作負載 A 與 B 的 OUT 不同（W1 除外）；完整輪數不足；guard 中止。
- **NO-GO-COMPAT**：B 無法在每一輪跑完 W1、W2；或 A 通過的相容性檢查在 B 失敗（uname／proc_self 只記錄不計）。SELinux 擋 `execmem` 等環境限制也歸這類，**不得繞過**（不改 SELinux、不用 root）。
- **PROMISING**：W2（exec 迴圈）與 W3（`find /usr`）的 B/A 中位數都 ≤ `FCNG_PROMISING_MAX`。
- **NOT-PROMISING**：兩者都 ≥ `FCNG_NOT_PROMISING_MIN`。
- **INCONCLUSIVE**：其他。
- W1（啟動）、W4（讀檔）、W5（git）只報告比值。
- 任何判決都只是研究結果：**不授權**以 fake-chroot-ng 取代現役 PRoot，也不授權任何現役變更。
- **重跑**：只限基礎設施 INVALID（逾時、溫度或記憶體中止、雜湊不符），新 attempt、新 job、新 FREEZE；原判決保留。

## C. 檔案雜湊（guard_init 逐一驗證）
INPUT_SHA256=<填入>  dp-fcng-run.sh
INPUT_SHA256=<填入>  dp-fcng-guest.sh
INPUT_SHA256=<填入>  dp-fcng-judge.py
INPUT_SHA256=<填入>  f8x-guard.sh
INPUT_SHA256=<填入>  run-A.sh
INPUT_SHA256=<填入>  run-B.sh
INPUT_SHA256=<填入>  out8/bin/proot-fast8
INPUT_SHA256=<填入>  （FCNG_BIN 的路徑）

## D. 已知限制
- fake-chroot-ng（執行檔名 `chroot-ng`）只支援 AArch64，自述不是沙箱：monitor 與 guest 共用位址空間，只防 guest 的失誤，不防惡意。這和 PRoot 的定位相同。本包的 guest 只跑上面固定的腳本，不跑不可信程式碼。
- 雲端可以用 ARM64 交叉編譯加 `qemu-aarch64` 驗證載入器與路徑翻譯（見 `cloud-lab-20261202e-chroot-ng-qemu/`）。但 qemu-user 不執行 guest 安裝的 seccomp 過濾器，所以真實的 seccomp 行為與效能只能在手機量。
- rootfs 是 job 專用的新副本，不是日常的 proot-distro rootfs；Claude Code、claude-desktop 等日常程式不在本包範圍。
- W5 只在 rootfs 有 git 時執行，否則記為 `nogit`。
- 本包只比較兩個 runtime 在同一 rootfs 上的相對時間與相容性，不量整個 agent 回合。
