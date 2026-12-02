# DP-FCNG FREEZE（範本；fake-chroot-ng 對 proot-fast8 複本，研究用）
# 在看到任何 DP-FCNG 資料之前填好；sha256 記在 job 目錄之外，再以 F8X_FREEZE_SHA256 執行。判決只由 dp-fcng-judge.py 依本檔計算。

日期：2026-12-02（雲端乾跑 compatred，替身，不是 fake-chroot-ng）
執行者：
授權範圍（使用者原話或授權紀錄連結）：
裝置狀態：效能模式＝關（burst-probe 預檢兩次峰值皆 < 85 °C，數值：　　）；Stable `:1` PID＝（記錄，結束時再核對不變）
本次 attempt 編號：

## 0. 準備紀錄（凍結前完成；全部只在 job 目錄內）
- fake-chroot-ng 來源：`https://github.com/sylirre/fake-chroot-ng` commit＝（完整 sha）；建置指令與 clang 版本＝（照它的 README，逐字記錄）
- rootfs 來源：tarball 路徑＝　　sha256＝　　；解壓方式＝（例：以 job 內 proot 複本 `--link2symlink -0 tar -xpf …`，L2S 目錄在 job 內）
- rootfs 內額外安裝的套件（若有，例如 git）：清單與版本＝
- `run-A.sh`／`run-B.sh`：兩者的 rootfs、bind（/proc、/dev、`<job>/work`→`/work`）、cwd（/work）、環境（`env -i`＋相同 PATH／HOME／LC_ALL）、假 root 選項是否相同＝（逐項說明；不同處要寫出原因）

FCNG_BIN=fcng/fake-chroot-ng

## A. 參數與門檻
FCNG_ROUNDS=2               # ABBA 輪數（奇數輪 A B B A，偶數輪 B A A B）
FCNG_ROUNDS_MIN=2           # 完整輪數少於此值 → INVALID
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

## D. 已知限制
- fake-chroot-ng 自述為 early development、僅 AArch64、不是沙箱（monitor 與 guest 共用位址空間）。本包的 guest 只跑上面固定的腳本，不跑不可信程式碼。
- rootfs 是 job 專用的新副本，不是日常的 proot-distro rootfs；Claude Code、claude-desktop 等日常程式不在本包範圍。
- W5 只在 rootfs 有 git 時執行，否則記為 `nogit`。
- 本包只比較兩個 runtime 在同一 rootfs 上的相對時間與相容性，不量整個 agent 回合。
INPUT_SHA256=356df1521dc2fd308446faf59fa578bd4bc74de60005b7ff1f4d9cf82ffb5be5  dp-fcng-run.sh
INPUT_SHA256=2168c4e26a60c61c380cef6945a763378a0ac64dc1b5fc327d1f3e0d4aff75aa  dp-fcng-guest.sh
INPUT_SHA256=48a6484cae798df17a81f40921e20e06366383d6d40340198fba87f97c4d2641  dp-fcng-judge.py
INPUT_SHA256=af44a7684a0243fe841bdc65e27e6d64df0370884532cb2e3c2a28bd871cb076  f8x-guard.sh
INPUT_SHA256=e2a6cf228dfea51d67b208da95603b4f90f670f860dcb2365e37352c8866e282  run-A.sh
INPUT_SHA256=4cf3715ae2b4d2dc5b4f377c44cd2e0d5d138871754506768419b52e418891b6  run-B.sh
INPUT_SHA256=fc17728e535d715592f77fbc687ba45f3a3515a1550bd9ad218a85156b165002  out8/bin/proot-fast8
INPUT_SHA256=8a63c98320173f79e263115e10cefc170155e47d1fd4b5a70e4429d2699cae28  fcng/fake-chroot-ng
