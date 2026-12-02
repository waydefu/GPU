# DP-FCNG FREEZE（範本；fake-chroot-ng 對 proot-fast8 複本，研究用）
# 在看到任何 DP-FCNG 資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 dp-fcng-judge.py 依本檔計算。

日期：2026-12-02
執行者：Claude Opus 5.5（手機本機 Claude Code 會話）
授權範圍（使用者原話或授權紀錄連結）：使用者 2026-12-02 在本會話依 `15-HANDOFF-PHONE-20261202.md` 步驟 3：「裝 git 和 gcc」；上游測試期間手機自行重啟後，使用者選「單獨重跑 M5b 一次」「要能留證據」，未重現後選「直接做 DP-FCNG 計時」。A1 因溫度中止（INVALID，基礎設施）後，使用者：「開 A2」「好，自動監看」（等熱點連續 60 s < 65 °C 再預檢、開跑）。研究用，不是部署。
裝置狀態：效能模式＝關（burst-probe 預檢兩次峰值皆 < 85 °C，數值：68.3／70.6 °C，`preflight.txt`；開跑前熱點連續 60 s < 65 °C，`autostart.log`）；Stable `:1` PID＝26480（starttime 13130，X1 inode 2631476；16:06 整機重啟後的新值，`snap-start-run.txt`）
本次 attempt 編號：A2（A1 於 16:23:01 因 CPU 91.5 °C 中止，INVALID，判決保留；A1 的準備紀錄在 A1 job）

## 0. 準備紀錄（凍結前完成；全部只在 job 目錄內）
- fake-chroot-ng 來源：`https://github.com/sylirre/fake-chroot-ng`，commit＝a41aa92e183adbb7806f269369393f229ccdba52（`git fetch --depth 1` 後 `rev-parse HEAD` 核對相符；`prep1.out`）。clang 21.1.8，`make CC=clang -j8`，`build/chroot-ng` sha256 e30927e5…dede（`fcng-build.log`）。
  - 預設用 App Installer 固定的 `a41aa92e183adbb7806f269369393f229ccdba52`（v1.1.0 之後 70 commit，2026-10-04）。
  - 若改測上游較新的版本（例如 `869c42b…`，v1.6.0），寫明原因；兩個版本分開 attempt。
  - 取得方式照 App Installer：`git init` → `git fetch --depth 1 <repo> <commit>` → `git checkout FETCH_HEAD`，再核對 `rev-parse HEAD`。
  - 建置：`make CC=clang -j$(nproc)`，產物 `build/chroot-ng`。記錄 clang 版本與建置紀錄。
- 安裝前驗收（凍結前完成；任一不過 → 記為 NO-GO-COMPAT，不開跑計時）：
  - `chroot-ng --probe` 同時有 `LIKELY VIABLE` 與 `filter RET_ERRNO WORKS` 兩行。`LIKELY VIABLE` 只看核心與 execmem，seccomp 要另外看。
  - `chroot-ng <job>/rootfs /usr/bin/true`（或 `/bin/true`）rc=0。
  - probe 全文存成 `probe.txt`。
  - **結果**：`LIKELY VIABLE` 與 `filter RET_ERRNO WORKS` 都有；`run-B.sh /bin/true` rc=0（`run-A.sh` 亦 0）（`prep2.out`）。
  - **事件（OBSERVED，原因未證實）**：上游 `make test`（記錄用）在 Termux 原生跑到 M5b 時，手機約 16:04:18 整機重啟（開機原因 `reboot`；16:04:15 tombstone 為 M3 預期的堆疊溢位測試；16:04:17 另一 tombstone 損毀無法解讀）。依使用者授權單獨重跑 M5b 一次：248 通過、0 失敗、沒有重啟 → NON-REPRODUCED（`m5b-repro/`、`reboot-diag/`）。計時期間另以 ADB lane 5038 串流 logcat 並每秒落盤心跳（在 `launch.sh`，不影響 runner）。
- **A2 的 rootfs 是 A1 rootfs 的 `cp -a` 複本**（A1 準備完成後的狀態；逐檔 sha256 與 A1 相同；A1 計時只新增了 chroot-ng 的 `.l2s/.lock`，已刪除）。chroot-ng、`out8` 也從 A1 複製，雜湊相同；`run-A.sh`／`run-B.sh` 只把 job 路徑換成 A2。以下是 A1 的準備紀錄：
- rootfs 來源：tarball 路徑＝`alpine.tar.gz`（https://dl-cdn.alpinelinux.org/alpine/v3.22/releases/aarch64/alpine-minirootfs-3.22.8-aarch64.tar.gz）sha256＝36091efacd083c1cf5a8c837272530bff4fc72db1fbfdef559f52de0d890bca4；解壓方式＝Termux 原生 `tar -xzf … --no-same-owner`（tarball 內沒有硬連結）。`/etc/resolv.conf` 寫入 8.8.8.8／8.8.4.4 供 apk 使用。
  - 建議先用 Alpine aarch64 minirootfs：上游在 Android 實機驗證過的就是 Alpine。
  - 也可以用 proot-distro 下載快取的 ubuntu tarball，以 job 內 proot 複本 `-0 --link2symlink` 解壓。
  - `PROOT_L2S_DIR` 放在 `<job>/rootfs/.l2s`。
- rootfs 內額外安裝的套件（若有，例如 git）：清單與版本＝經 `run-A.sh` 以 `apk add git gcc musl-dev` 安裝：git 2.49.1-r0、gcc 14.2.0-r6、musl-dev 1.2.5-r13、binutils 2.44-r3（共 24 個套件，`apk-add.log`）。**PRoot 的 link2symlink 把 apk 的硬連結存成指向主機絕對路徑（`<job>/rootfs/.l2s/…`）的符號連結，chroot-ng 把絕對連結解析在 guest 根目錄內，B 下 `gcc: not found`。為了讓兩邊看到同一份 rootfs，凍結前在 Termux 原生把這 42 個連結換成目標的一般檔案副本（名稱、權限、內容不變，只失去共用 inode），清空 `.l2s`（`prep3.sh`、`l2s-converted.txt`）。** 之後 A、B 的 git、gcc（編譯程式回傳 42）都正常（`prep3.out`）
- `run-A.sh`／`run-B.sh`：兩者的 rootfs、bind（/proc、/dev、`<job>/work`→`/work`）、cwd（/work）、環境（`env -i`＋相同 PATH／HOME／LC_ALL）、假 root 選項是否相同＝
  - rootfs：兩者都是 `<job>/rootfs`。
  - bind：A `-b /proc -b /dev -b <job>/work:/work`；B 只 `-b <job>/work:/work`，`/proc` 用 chroot-ng 預設的模擬（隱藏主機程序）、`/dev` 用預設的白名單傳遞。chroot-ng 沒有「原樣綁主機 /proc」的等價選項，這是兩個 runtime 的設計差異。
  - cwd：兩者 `/work`（A `-w /work`，B `-w /work`）。
  - 環境：兩者都在 guest 內再經 `/usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C`，guest 看到的環境完全相同。啟動端：A 以 `env -i` 只給 `PROOT_LOADER`、`PROOT_TMP_DIR=<job>/tmp`、`PROOT_L2S_DIR=<job>/rootfs/.l2s`；B 以 `env -i TMPDIR=<job>/tmp`。
  - 假 root：A `-0`，B `-u`（0:0）。硬連結：A `--link2symlink`，B `-l`（兩者的 store 都在 `<rootfs>/.l2s`，格式不同，見上）。
  - B 不用 `-R`（走 seccomp 主層）。

FCNG_BIN=fcng/build/chroot-ng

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
INPUT_SHA256=2f3a28c1971ae5836a43be9af5ea42213aa1fe367fd6ff3ffdf64eacac59f0d0  dp-fcng-run.sh
INPUT_SHA256=3eb337cd3ded5e522a2358947aa8a397c67d896b4e6140439d4bcfec98c7494e  dp-fcng-guest.sh
INPUT_SHA256=48a6484cae798df17a81f40921e20e06366383d6d40340198fba87f97c4d2641  dp-fcng-judge.py
INPUT_SHA256=af44a7684a0243fe841bdc65e27e6d64df0370884532cb2e3c2a28bd871cb076  f8x-guard.sh
INPUT_SHA256=3587e3a58bb75badef39df014099cda7f88de9333b8eaa76db164339bd66056e  run-A.sh
INPUT_SHA256=90d60f5a9e9f5af4b22bfd1f4a3a9d19a3479b52b94d5cddf43afa98d9f1002d  run-B.sh
INPUT_SHA256=4a6bc67723d9517771ea602e61caa98a4ac7cb7cf75f932d85fa1a5038ae7660  out8/bin/proot-fast8
INPUT_SHA256=e30927e5cbb262cebc59a7cf502a208e5af4f1c51c6c0899860f19ed8ee5dede  fcng/build/chroot-ng

## D. 已知限制
- fake-chroot-ng（執行檔名 `chroot-ng`）只支援 AArch64，自述不是沙箱：monitor 與 guest 共用位址空間，只防 guest 的失誤，不防惡意。這和 PRoot 的定位相同。本包的 guest 只跑上面固定的腳本，不跑不可信程式碼。
- 雲端可以用 ARM64 交叉編譯加 `qemu-aarch64` 驗證載入器與路徑翻譯（見 `cloud-lab-20261202e-chroot-ng-qemu/`）。但 qemu-user 不執行 guest 安裝的 seccomp 過濾器，所以真實的 seccomp 行為與效能只能在手機量。
- rootfs 是 job 專用的新副本，不是日常的 proot-distro rootfs；Claude Code、claude-desktop 等日常程式不在本包範圍。
- W5 只在 rootfs 有 git 時執行，否則記為 `nogit`。
- 本包只比較兩個 runtime 在同一 rootfs 上的相對時間與相容性，不量整個 agent 回合。
